from dataclasses import dataclass, field
from time import monotonic

from backend.agents.expression_agent import ExpressionAgent
from backend.agents.gesture_agent import GestureAgent
from backend.agents.motion_agent import MotionAgent
from backend.agents.safety_agent import SafetyAgent

from .schemas import ActionPlan, AtomicAction, Parallel, resources, uid


@dataclass
class TaskRunner:
    plan: ActionPlan
    priority: int
    turn: str
    started: float
    task_id: str = field(default_factory=lambda: uid("task"))
    index: int = 0
    pending: set = field(default_factory=set)
    aborted: bool = False

    def context(self):
        return dict(priority=self.priority, task_id=self.task_id, correlation_id=self.turn)


@dataclass
class Running:
    task: TaskRunner
    action: AtomicAction
    agent: object


class BehaviorCoordinator:
    """One event loop, no await between checking and claiming the entire next group."""

    def __init__(self, bus, world, body, language):
        self.bus, self.world, self.body = bus, world, body
        self.language = language
        self.safety = SafetyAgent(bus, world)
        self.agents = [
            cls(bus, body.get_capabilities()) for cls in (MotionAgent, GestureAgent, ExpressionAgent)
        ]
        self.running: dict[str, Running] = {}
        self.warn_pending = False
        bus.on("safety.stop", self.interrupt)

    def submit(self, plan, priority=70, turn="", started=None, source="system1"):
        task = TaskRunner(plan, priority, turn, started or monotonic())
        self.bus.emit(source, "behavior.proposed", plan.model_dump(), **task.context())
        self.advance(task)
        self.warn()
        return task

    def advance(self, task):
        step = task.plan.actions[task.index]
        actions = step.actions if isinstance(step, Parallel) else [step]
        executors = [next((a for a in self.agents if a.validate(act)), None) for act in actions]
        locks = self.world.locks
        conflicts = {locks[r] for act in actions for r in resources(act) if r in locks}
        if None in executors or any(self.running[i].task.priority > task.priority for i in conflicts):
            task.aborted = True
            self.bus.emit(
                "coordinator",
                "behavior.rejected",
                {"reason": "capability_or_priority"},
                **task.context(),
            )
            return
        allowed = []
        for act, agent in zip(actions, executors, strict=True):
            if self.safety.blocked(act):
                task.aborted = True
                self.warn_pending = True
                self.bus.emit("safety", "behavior.rejected", {"reason": "obstacle"}, **task.context())
                self.bus.emit("safety", "safety.stop", {"reason": "obstacle"}, priority=90)
            else:
                allowed.append((act, agent))
        if not allowed:
            return
        for act, _ in allowed:
            for r in resources(act):
                if r in locks:
                    self.cancel(locks[r], "preempted")
        self.bus.emit("coordinator", "behavior.approved", {"step": task.index}, **task.context())
        task.index += 1
        for act, agent in allowed:
            aid = uid("act")
            self.running[aid] = Running(task, act, agent)
            task.pending.add(aid)
            locks.update(dict.fromkeys(resources(act), aid))
            agent.track(aid, True)
            self.body.dispatch(task.task_id, aid, act, self.timeout)
            self.bus.emit(
                agent.name,
                "action.started",
                {
                    "action_id": aid,
                    "action": act.model_dump(),
                    "step": task.index,
                    "startup_ms": round((monotonic() - task.started) * 1000, 2),
                },
                **task.context(),
            )

    def finish(self, aid, status, reason=""):
        item = self.running.pop(aid)
        task = item.task
        self.body.finish(aid)
        for r in resources(item.action):
            del self.world.locks[r]
        task.pending.remove(aid)
        task.aborted |= status != "completed"
        item.agent.track(aid, False)
        self.bus.emit(
            item.agent.name,
            f"action.{status}",
            {"action_id": aid, "type": item.action.type, "reason": reason},
            **task.context(),
        )
        if not task.pending and not task.aborted and task.index < len(task.plan.actions):
            self.advance(task)

    def feedback(self, msg):
        item = self.running.get(msg.action_id)
        if not item or item.task.task_id != msg.task_id:
            return
        if msg.status in ("running", "accepted"):
            self.bus.emit(
                item.agent.name,
                f"action.{msg.status}",
                {"action_id": msg.action_id, "state_source": msg.state_source},
                **item.task.context(),
            )
            return
        reason = msg.result.get("reason", "")
        if msg.status == "timeout":
            self.timeout(msg.action_id)
            return
        self.finish(msg.action_id, msg.status, str(reason)[:100])
        self.warn()

    def timeout(self, aid):
        if aid in self.running:
            self.body.stop("timeout", resources(self.running[aid].action))
            self.finish(aid, "failed", "timeout")
            self.warn()

    def cancel(self, aid, reason):
        self.body.stop(reason, resources(self.running[aid].action))
        self.finish(aid, "cancelled", reason)

    def interrupt(self, event):
        self.safety.status("running")
        if event.priority == 100:
            self.warn_pending = False
            self.body.stop(event.payload["reason"], [])
            for aid in list(self.running):
                self.finish(aid, "cancelled", "stop")
        else:
            aid = self.world.locks.get("base")
            if aid and self.safety.blocked(self.running[aid].action):
                self.cancel(aid, "obstacle")
                self.warn_pending = True
                self.warn()
        self.safety.status("idle")

    def warn(self):
        if self.warn_pending and "speaker" not in self.world.locks:
            self.warn_pending = False
            lang = self.language()
            text = {
                "zh-CN": "前方有障碍物，已停止前进。",
                "ja-JP": "障害物を検知し、停止しました。",
                "en-US": "Obstacle ahead. Stopped.",
            }[lang]
            self.submit(
                ActionPlan(intent="obstacle", actions=[dict(type="speech", text=text, language=lang)]),
                90,
                source="safety",
            )
