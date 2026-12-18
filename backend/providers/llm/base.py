from abc import ABC, abstractmethod

from backend.core.schemas import ActionPlan, ProactiveObservation


class LLMProvider(ABC):
    @abstractmethod
    async def plan(self, text, language, context, image=None) -> ActionPlan: ...

    async def plan_proactive(self, language, context, image) -> ProactiveObservation:
        return ProactiveObservation()

    @abstractmethod
    async def close(self):
        pass
