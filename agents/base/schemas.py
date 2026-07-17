from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class AgentStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    ERROR = "error"


class AgentInput(BaseModel):
    workflow_id: str = ""
    step_id: str = ""
    params: dict[str, Any] = Field(default_factory=dict)
    context: dict[str, Any] = Field(default_factory=dict)


class AgentResult(BaseModel):
    agent_id: str
    agent_name: str
    status: str  # "success" | "error" | "timeout"
    data: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.now)
    error: str | None = None


class RetrievalResult(BaseModel):
    content: str
    source: str
    title: str
    province: str = ""
    category: str = ""
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)
