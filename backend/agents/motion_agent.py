from backend.core.agent import ExecutionAgent


class MotionAgent(ExecutionAgent):
    name = "motion"
    types = ("move", "rotate")
