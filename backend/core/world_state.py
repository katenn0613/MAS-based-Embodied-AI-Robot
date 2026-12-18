from .schemas import WorldState, now_ms


class StateBoard:
    def __init__(self, ttl_ms=15000, budget_limit=60):
        self.state = WorldState(vision_budget_limit=budget_limit)
        self.ttl_ms = ttl_ms

    def update(self, sensor):
        for k in type(sensor).model_fields:
            setattr(self.state, k, getattr(sensor, k))

    def observe(self, plan):
        self.state.observed_at_ms = now_ms()
        self.state.scene_summary = plan.scene_summary
        self.state.detected_objects = plan.detected_objects
        if plan.scene_summary and (
            not self.state.recent_scenes or self.state.recent_scenes[-1] != plan.scene_summary
        ):
            self.state.recent_scenes = [*self.state.recent_scenes[-2:], plan.scene_summary]

    def update_local_vision(self, local):
        self.state.person_present = local.person_present
        self.state.last_gesture = local.gesture

    def set_camera_active(self, active):
        self.state.camera_active = active
        if not active:
            self.state.person_present = False
            self.state.last_gesture = "none"

    def set_budget(self, used, limit):
        self.state.vision_budget_used = used
        self.state.vision_budget_limit = limit

    def snapshot(self):
        s = self.state
        if s.observed_at_ms is not None and now_ms() - s.observed_at_ms >= self.ttl_ms:
            s.observed_at_ms = None
            s.scene_summary = ""
            s.detected_objects = []
        return s.model_dump()
