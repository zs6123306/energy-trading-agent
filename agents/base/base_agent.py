from abc import ABC, abstractmethod
from typing import AsyncIterator, Any

from .schemas import AgentInput, AgentResult, AgentStatus


class BaseAgent(ABC):
    """所有 Agent 的统一基类"""

    def __init__(self, agent_id: str, name: str, config: dict[str, Any] | None = None):
        self.agent_id = agent_id
        self.name = name
        self.config = config or {}
        self.status = AgentStatus.IDLE

    @abstractmethod
    async def invoke(self, input: AgentInput) -> AgentResult:
        ...

    @abstractmethod
    async def stream(self, input: AgentInput) -> AsyncIterator[dict]:
        ...

    async def health_check(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "status": self.status.value,
            "healthy": self.status != AgentStatus.ERROR,
        }
