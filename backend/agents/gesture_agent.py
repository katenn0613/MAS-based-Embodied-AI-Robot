from backend.core.agent import ExecutionAgent


class GestureAgent(ExecutionAgent):
    name = "gesture"
    types = ("gesture",)

    def validate(self, action):
        return super().validate(action) and action.gesture_id in self.capabilities["gestures"]
