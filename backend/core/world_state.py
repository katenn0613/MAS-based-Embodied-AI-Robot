from .schemas import WorldState, now_ms


class StateBoard:
    def __init__(self, ttl_ms=15000):
        self.state = WorldState()
        self.ttl_ms = ttl_ms

    def update(self, sensor):
        for k in type(sensor).model_fields:
            setattr(self.state, k, getattr(sensor, k))

    def observe(self, plan):
        self.state.observed_at_ms = now_ms()
        self.state.scene_summary = plan.scene_summary
        self.state.detected_objects = plan.detected_objects

    def snapshot(self):
        s = self.state
        if s.observed_at_ms is not None and now_ms() - s.observed_at_ms >= self.ttl_ms:
            s.observed_at_ms = None
            s.scene_summary = ""
            s.detected_objects = []
        return s.model_dump()
