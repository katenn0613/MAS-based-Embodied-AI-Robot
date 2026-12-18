import asyncio
from collections import deque
from time import monotonic

from backend.core.agent import BaseAgent
from backend.core.schemas import uid


class VisionBudget:
    """Guardrail preventing proactive real-time vision from overspending API quota."""

    def __init__(self, min_interval_sec=8.0, max_per_min=6, max_per_session=60):
        self.min_interval_sec = min_interval_sec
        self.max_per_min = max_per_min
        self.max_per_session = max_per_session
        self.used = 0
        self.recent = deque()
        self.last_at = 0.0
        self.backoff_level = 0

    def cooldown_ms(self):
        return int(min(30000, self.min_interval_sec * 1000 * (2**self.backoff_level)))

    def can_proactive(self, now=None):
        now = monotonic() if now is None else now
        if self.max_per_session and self.used >= self.max_per_session:
            return False, "session_limit", 60000
        if self.last_at and (now - self.last_at) * 1000 < self.cooldown_ms():
            remaining = int(self.cooldown_ms() - (now - self.last_at) * 1000)
            return False, "cooldown", max(500, remaining)
        if self.max_per_min:
            while self.recent and self.recent[0] <= now - 60:
                self.recent.popleft()
            if len(self.recent) >= self.max_per_min:
                return False, "rate_limit", max(self.cooldown_ms(), 10000)
        return True, "ok", self.cooldown_ms()

    def record(self, reacted, now=None):
        now = monotonic() if now is None else now
        self.used += 1
        self.last_at = now
        self.recent.append(now)
        self.backoff_level = 0 if reacted else min(2, self.backoff_level + 1)
        return self.cooldown_ms()

    def reset_backoff(self):
        self.backoff_level = 0


class VisionAgent(BaseAgent):
    name = "vision"

    def __init__(self, bus, send, board, settings=None):
        super().__init__(bus)
        self.send, self.board = send, board
        self.pending = None
        self.request_id = None
        self.cue_request_id = None
        self.cached_frame = None
        self.cached_at = 0.0
        self.cache_hits = 0
        self.fresh_cache_ms = getattr(settings, "vision_fresh_cache_ms", 2500)
        self.budget = VisionBudget(
            min_interval_sec=getattr(settings, "vision_live_min_interval_sec", 8.0),
            max_per_min=getattr(settings, "vision_live_max_per_min", 6),
            max_per_session=getattr(settings, "vision_live_max_per_session", 60),
        )
        self.board.set_budget(self.budget.used, self.budget.max_per_session)
        self._last_local_presence = None
        self.bus.on("audio.vision_cue", self.on_audio_cue)

    def fresh_cached(self):
        if self.cached_frame and (monotonic() - self.cached_at) * 1000 <= self.fresh_cache_ms:
            return self.cached_frame
        return None

    def clear_cache(self):
        self.cached_frame = None
        self.cached_at = 0.0
        self.cue_request_id = None

    def on_audio_cue(self, event):
        if not event.payload.get("is_interim"):
            return
        if not self.board.state.camera_active:
            return
        if self.pending or self.cue_request_id or self.fresh_cached():
            return
        self.cue_request_id = uid("cue")
        data = dict(request_id=self.cue_request_id, reason="cue")
        self.bus.emit(self.name, "vision.requested", data, correlation_id=event.correlation_id)
        self.send("camera.capture", data)

    async def capture(self, turn):
        cached = self.fresh_cached()
        if cached:
            self.cache_hits += 1
            self.bus.emit(
                self.name,
                "vision.cache_hit",
                {"cache_hits": self.cache_hits},
                correlation_id=turn,
            )
            return cached
        self.status("running")
        self.pending = asyncio.get_running_loop().create_future()
        if self.cue_request_id:
            self.request_id = self.cue_request_id
        else:
            self.request_id = uid("frame")
            data = dict(request_id=self.request_id, reason="vision")
            self.bus.emit(self.name, "vision.requested", data, correlation_id=turn)
            self.send("camera.capture", data)
        try:
            return await asyncio.wait_for(self.pending, timeout=4)
        finally:
            self.pending = None
            if self.request_id == self.cue_request_id:
                self.cue_request_id = None
            self.status("idle")

    def receive(self, frame):
        if not frame:
            self.cue_request_id = None
            if self.pending and not self.pending.done():
                self.pending.set_result(None)
            return
        matched_cue = bool(self.cue_request_id and frame.request_id == self.cue_request_id)
        matched_pending = bool(
            self.pending and not self.pending.done() and frame.request_id == self.request_id
        )
        if matched_cue or matched_pending:
            self.cached_frame = frame.image_b64
            self.cached_at = monotonic()
            if matched_cue:
                self.cue_request_id = None
                self.bus.emit(self.name, "vision.ready", {"trigger": frame.trigger})
            if matched_pending:
                self.pending.set_result(frame.image_b64)

    def handle_local(self, local):
        prev = self._last_local_presence
        self.board.update_local_vision(local)
        self._last_local_presence = local.person_present
        if prev is not None and prev != local.person_present:
            self.bus.emit(
                self.name,
                "vision.presence",
                {"person_present": local.person_present, "detector": local.detector},
            )
        if local.gesture != "none":
            self.bus.emit(
                self.name,
                "vision.gesture",
                {"gesture": local.gesture, "detector": local.detector},
            )

    def expire(self):
        self.board.snapshot()
        self.bus.emit(self.name, "vision.expired")

    def observe(self, plan, turn):
        self.board.observe(plan)
        self.bus.emit(
            self.name,
            "vision.updated",
            {"objects": plan.detected_objects, "summary": plan.scene_summary},
            correlation_id=turn,
        )
