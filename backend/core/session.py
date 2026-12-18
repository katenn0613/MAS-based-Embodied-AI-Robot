import asyncio
import secrets
from collections import deque
from time import monotonic

from openai import OpenAIError
from pydantic import ValidationError

from backend.agents.audio_agent import AudioAgent
from backend.agents.memory_agent import MemoryAgent
from backend.agents.system1_agent import STOP, VISION, System1Agent
from backend.agents.system2_agent import System2Agent
from backend.agents.vision_agent import VisionAgent
from backend.body.virtual import VirtualBodyAdapter
from backend.providers.llm.deepseek import DeepSeekProvider

from .coordinator import BehaviorCoordinator
from .event_bus import EventBus
from .schemas import INPUTS, Message, now_ms, uid
from .world_state import StateBoard


class SessionRuntime:
    def __init__(self, settings, send, provider=None):
        self.settings = settings
        self.send = send
        self.id = uid("sess")
        self.token = secrets.token_urlsafe(32)
        self.bus = EventBus(self.id, settings.log_dir)
        self.board = StateBoard(budget_limit=settings.vision_live_max_per_session)
        self.world = self.board.state
        self.language = settings.default_language
        if not provider and settings.deepseek_api_key.get_secret_value():
            provider = DeepSeekProvider(settings)
        self.offline = provider is None
        self.virtual_obstacle = False
        self.live_voice = False
        self.wake_word = True
        self.barge_in = False
        self.live_vision = False
        self.body = VirtualBodyAdapter(send)
        self.audio = AudioAgent(self.bus)
        self.vision = VisionAgent(self.bus, send, self.board, settings)
        self.memory = MemoryAgent(self.bus)
        self.s1 = System1Agent(self.bus)
        self.s2 = System2Agent(self.bus, provider, self.memory, self.board)
        self.coordinator = BehaviorCoordinator(self.bus, self.world, self.body, lambda: self.language)
        self.agents = [
            self.audio,
            self.vision,
            self.memory,
            self.s1,
            self.s2,
            self.coordinator.safety,
            *self.coordinator.agents,
        ]
        self.metrics = {}
        self.last_turn = ""
        self.expiry = None
        self.requests = deque()
        self.planning = None
        self.ambient_task = None
        self.proactive_suppressed = 0
        self.bus.on("*", self.dashboard)
        self.bus.on("safety.stop", self.on_stop)

    def config(self):
        return dict(
            language=self.language,
            offline_mode=self.offline,
            cloud_available=self.s2.provider is not None,
            virtual_obstacle_enabled=self.virtual_obstacle,
            live_voice_enabled=self.live_voice,
            wake_word_enabled=self.wake_word,
            barge_in_enabled=self.barge_in,
            live_vision_enabled=self.live_vision,
            camera_active=self.world.camera_active,
        )

    def ready(self):
        self.send(
            "session.ready",
            dict(
                session_id=self.id,
                export_token=self.token,
                server_time_ms=now_ms(),
                capabilities=self.body.get_capabilities(),
                world_state=self.board.snapshot(),
                config=self.config(),
            ),
        )
        self.bus.emit("session", "session.started")

    def dashboard(self, event):
        if event.type == "action.started" and event.correlation_id == self.last_turn and self.last_turn:
            self.metrics.setdefault("startup_ms", event.payload["startup_ms"])
        self.send(
            "dashboard.update",
            dict(
                event=event.model_dump(),
                agents_status={a.name: a.state for a in self.agents},
                metrics=self.metrics.copy(),
                world_state=self.board.snapshot(),
                config=self.config(),
            ),
        )

    def cancel_ambient(self):
        if self.ambient_task and not self.ambient_task.done():
            self.ambient_task.cancel()
        self.ambient_task = None

    def cancel_planning(self):
        self.cancel_ambient()
        if self.planning and not self.planning.done():
            self.planning.cancel()
        self.planning = None

    def on_stop(self, event):
        if event.priority == 100:
            self.cancel_planning()
            self.memory.current = ""
            self.world.route = "idle"
            self.bus.emit("session", "session.stopped", priority=100)

    def limited(self):
        now = monotonic()
        limit = self.settings.rate_limit_per_min
        if not limit:
            return False
        while self.requests and self.requests[0] <= now - 60:
            self.requests.popleft()
        if len(self.requests) >= limit:
            self.bus.emit("session", "input.rejected", {"reason": "rate_limit"})
            return True
        self.requests.append(now)
        return False

    def obstacle(self, before):
        if not before and self.world.obstacle_ahead:
            self.bus.emit("session", "sensor.obstacle", priority=90)

    def schedule_expiry(self):
        if self.expiry:
            self.expiry.cancel()
        self.expiry = asyncio.get_running_loop().call_later(
            self.board.ttl_ms / 1000 + 0.01, self.vision.expire
        )

    def receive(self, raw):
        try:
            msg = Message.model_validate_json(raw)
            data = INPUTS[msg.type].model_validate(msg.payload)
        except (KeyError, ValidationError):
            self.bus.emit("session", "input.rejected", {"reason": "invalid_message"})
            return
        kind = msg.type
        if kind == "user.stop":
            self.coordinator.safety.emergency(data.reason)
        elif kind == "audio.barge_in":
            self.handle_barge_in(data)
        elif kind == "audio.interim":
            if (
                not self.offline
                and self.world.camera_active
                and "speaker" not in self.world.locks
            ):
                self.audio.emit_vision_cue(data.text, camera_active=True, is_interim=True)
        elif kind == "action.feedback":
            self.coordinator.feedback(data)
        elif kind == "sensor.update":
            before = self.world.obstacle_ahead
            self.board.update(data)
            self.obstacle(before)
            if before != self.world.obstacle_ahead:
                self.bus.emit("session", "sensor.changed", data.model_dump())
        elif kind == "config.update":
            self.language = data.language or self.language
            if data.offline_mode is not None:
                self.offline = data.offline_mode or self.s2.provider is None
                if not self.offline:
                    self.world.route = "idle"
                else:
                    self.cancel_planning()
                    self.world.route = "offline"
            if data.virtual_obstacle_enabled is not None:
                before = self.world.obstacle_ahead
                self.virtual_obstacle = self.world.obstacle_ahead = data.virtual_obstacle_enabled
                self.obstacle(before)
            if data.live_voice_enabled is not None:
                self.live_voice = data.live_voice_enabled
            if data.wake_word_enabled is not None:
                self.wake_word = data.wake_word_enabled
            if data.barge_in_enabled is not None:
                self.barge_in = data.barge_in_enabled
            if data.live_vision_enabled is not None:
                self.live_vision = data.live_vision_enabled
                self.board.ttl_ms = 30000 if self.live_vision else 15000
                if not self.live_vision:
                    self.cancel_ambient()
            if data.camera_active is not None:
                self.board.set_camera_active(data.camera_active)
                if not data.camera_active:
                    self.vision.clear_cache()
                    self.cancel_ambient()
            self.bus.emit("session", "config.updated", self.config())
        elif kind == "vision.local":
            self.handle_local_vision(data)
        elif kind == "vision.error":
            self.vision.receive(None)
        elif kind == "vision.frame":
            if data.trigger == "manual":
                text = {"zh-CN": "看看面前有什么", "ja-JP": "見てください", "en-US": "What do you see?"}
                self.input(text[self.language], image=data.image_b64)
            elif data.trigger == "proactive":
                self.handle_proactive_frame(data)
            else:
                self.vision.receive(data)
        else:
            if data.language:
                self.language = data.language
            self.input(data.text, kind == "user.speech", data.asr_latency_ms)

    def handle_barge_in(self, data):
        if data.text and STOP.search(data.text):
            self.coordinator.safety.emergency("voice")
            return
        self.cancel_planning()
        self.bus.emit("audio", "audio.barge_in", {"text": data.text, "reason": data.reason}, priority=80)
        for resource in ("speaker", "face", "left_arm", "right_arm"):
            aid = self.world.locks.get(resource)
            if aid and aid in self.coordinator.running:
                if self.coordinator.running[aid].task.priority <= 80:
                    self.coordinator.cancel(aid, "barge_in")

    def handle_local_vision(self, local):
        self.vision.handle_local(local)
        if not self.live_vision or local.gesture == "none":
            return
        if (self.planning and not self.planning.done()) or self.world.locks:
            return
        plan = self.s1.react_local_gesture(local.gesture, self.language)
        if not plan:
            return
        turn = self.last_turn = uid("turn")
        self.world.route = "system1"
        self.bus.emit(
            "system1",
            "intent.detected",
            {"intent": plan.intent, "needs_vision": False, "source_gesture": local.gesture},
            correlation_id=turn,
            priority=30,
        )
        self.submit(f"[gesture:{local.gesture}]", plan, turn, monotonic(), priority=30)

    def handle_proactive_frame(self, frame):
        def ack(accepted, reacted=False, reason="ok", cooldown_ms=None):
            self.send(
                "vision.ack",
                dict(
                    request_id=frame.request_id,
                    accepted=accepted,
                    reacted=reacted,
                    reason=reason,
                    cooldown_ms=cooldown_ms or self.vision.budget.cooldown_ms(),
                    budget_used=self.vision.budget.used,
                    budget_limit=self.vision.budget.max_per_session,
                ),
            )

        if self.offline or not self.live_vision or not self.s2.provider:
            self.proactive_suppressed += 1
            return ack(False, reason="disabled")
        if (
            (self.planning and not self.planning.done())
            or (self.ambient_task and not self.ambient_task.done())
            or self.world.locks
        ):
            self.proactive_suppressed += 1
            self.bus.emit(
                "vision",
                "vision.proactive_skipped",
                {"reason": "busy", "suppressed": self.proactive_suppressed},
            )
            return ack(False, reason="busy", cooldown_ms=3000)
        allowed, reason, cooldown_ms = self.vision.budget.can_proactive()
        if not allowed:
            self.proactive_suppressed += 1
            self.bus.emit(
                "vision",
                "vision.proactive_skipped",
                {"reason": reason, "suppressed": self.proactive_suppressed},
            )
            return ack(False, reason=reason, cooldown_ms=cooldown_ms)
        self.ambient_task = asyncio.create_task(self.proactive_cloud(frame, self.language))

    async def proactive_cloud(self, frame, lang):
        started = monotonic()
        turn = uid("ambient")
        reacted = False
        reason = "ok"
        cooldown_ms = self.vision.budget.cooldown_ms()
        try:
            async with asyncio.timeout(self.settings.deepseek_timeout_sec):
                obs = await self.s2.observe_proactive(lang, frame.image_b64)
            if (
                asyncio.current_task() is not self.ambient_task
                or self.offline
                or not self.live_vision
            ):
                return
            plan = obs.to_action_plan()
            reacted = bool(plan)
            cooldown_ms = self.vision.budget.record(reacted=reacted)
            self.board.set_budget(self.vision.budget.used, self.vision.budget.max_per_session)
            self.vision.observe(obs, turn)
            self.schedule_expiry()
            self.bus.emit(
                "system2",
                "vision.proactive_done",
                {
                    "reacted": reacted,
                    "llm_ms": round((monotonic() - started) * 1000, 2),
                    "budget_used": self.vision.budget.used,
                    "budget_limit": self.vision.budget.max_per_session,
                },
                correlation_id=turn,
                priority=30,
            )
            if plan and not self.world.locks and not (self.planning and not self.planning.done()):
                self.world.route = "system2"
                self.submit("[proactive]", plan, turn, started, priority=30)
        except (OpenAIError, TimeoutError, ValueError, OSError, IndexError, TypeError) as exc:
            if asyncio.current_task() is not self.ambient_task:
                return
            reason = type(exc).__name__
            self.bus.emit("system2", "planning.failed", {"reason": reason}, correlation_id=turn)
        finally:
            if asyncio.current_task() is self.ambient_task:
                self.ambient_task = None
            self.send(
                "vision.ack",
                dict(
                    request_id=frame.request_id,
                    accepted=reason == "ok",
                    reacted=reacted,
                    reason=reason,
                    cooldown_ms=cooldown_ms,
                    budget_used=self.vision.budget.used,
                    budget_limit=self.vision.budget.max_per_session,
                ),
            )

    def input(self, text, speech=False, asr=None, image=None):
        started = monotonic()
        if STOP.search(text):
            self.coordinator.safety.emergency("voice" if speech else "text")
            return
        text = self.audio.normalize(text, speech and "speaker" in self.world.locks)
        if not text or self.limited():
            return
        self.cancel_planning()
        self.vision.budget.reset_backoff()
        turn = self.last_turn = uid("turn")
        self.metrics = {"asr_ms": asr} if asr is not None else {}
        self.bus.emit(
            "audio",
            "speech.recognized" if speech else "text.received",
            {"text": text, "language": self.language, **self.metrics},
            correlation_id=turn,
        )
        matched_wake, remainder = self.audio.strip_wake_word(text)
        if matched_wake and not remainder:
            plan = self.s1.social("wake", self.language)
            self.world.route = "system1"
            self.bus.emit(
                "system1",
                "intent.detected",
                {"intent": "wake", "needs_vision": False},
                correlation_id=turn,
                priority=70,
            )
            self.submit(text, plan, turn, started, 70)
            return
        if matched_wake and remainder:
            text = remainder
        self.s1.status("running")
        cue = (
            None
            if image
            else self.audio.emit_vision_cue(
                text, self.world.camera_active, turn=turn, is_interim=False
            )
        )
        vision = bool(image or cue or VISION.search(text))
        try:
            plan = None if vision else self.s1.match(text, self.language)
            self.world.route = "system1" if plan else "offline" if self.offline else "system2"
            self.bus.emit(
                "system1",
                "intent.detected",
                {"intent": plan.intent if plan else self.world.route, "needs_vision": vision},
                correlation_id=turn,
                priority=70 if plan else 50,
            )
            if plan:
                self.submit(text, plan, turn, started, 70)
            elif self.offline:
                self.submit(text, self.s1.fallback(text, self.language), turn, started)
            else:
                self.planning = asyncio.create_task(
                    self.cloud(text, turn, started, vision, image, self.language)
                )
        except ValueError:
            self.bus.emit(
                "system1", "behavior.rejected", {"reason": "invalid_action"}, correlation_id=turn
            )
        finally:
            self.s1.status("idle")

    def submit(self, text, plan, turn, started, priority=50):
        self.memory.remember(text, plan)
        self.coordinator.submit(plan, priority, turn, started, self.world.route)

    async def cloud(self, text, turn, started, vision, image, lang):
        camera_failed = False
        try:
            if vision:
                try:
                    image = image or await self.vision.capture(turn)
                except TimeoutError:
                    image = None
                self.metrics["vision_ms"] = round((monotonic() - started) * 1000, 2)
                if not image:
                    camera_failed = True
                    raise ValueError("camera")
            begin = monotonic()
            async with asyncio.timeout(self.settings.deepseek_timeout_sec):
                plan = await self.s2.plan(text, lang, image)
            if turn != self.last_turn or self.offline or asyncio.current_task() is not self.planning:
                return
            self.metrics["llm_ms"] = round((monotonic() - begin) * 1000, 2)
            self.bus.emit("system2", "planning.completed", self.metrics.copy(), correlation_id=turn)
            if image:
                self.vision.observe(plan, turn)
                self.schedule_expiry()
        except (OpenAIError, TimeoutError, ValueError, OSError, IndexError, TypeError) as exc:
            if asyncio.current_task() is not self.planning:
                return
            self.world.route = "offline"
            reason = "camera" if camera_failed else type(exc).__name__
            self.bus.emit("system2", "planning.failed", {"reason": reason}, correlation_id=turn)
            try:
                plan = self.s1.social("camera", lang) if camera_failed else self.s1.fallback(text, lang)
            except ValueError:
                self.bus.emit(
                    "system1", "behavior.rejected", {"reason": "invalid_action"}, correlation_id=turn
                )
                return
        self.submit(text, plan, turn, started)

    async def close(self):
        if self.expiry:
            self.expiry.cancel()
        pending = [t for t in (self.planning, self.ambient_task) if t]
        self.coordinator.safety.emergency("disconnect")
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        if self.s2.provider:
            await self.s2.provider.close()
        await self.bus.drain()


class SessionManager:
    def __init__(self, settings):
        self.settings = settings
        self.active = {}

    def open(self, send):
        cap = self.settings.max_sessions
        if cap and len(self.active) >= cap:
            return None
        runtime = SessionRuntime(self.settings, send)
        self.active[runtime.token] = runtime
        return runtime

    async def close(self, runtime):
        self.active.pop(runtime.token, None)
        await runtime.close()
