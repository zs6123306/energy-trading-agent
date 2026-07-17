class AgentError(Exception):
    """Agent 执行异常"""

    def __init__(self, agent_id: str, message: str):
        self.agent_id = agent_id
        super().__init__(f"[{agent_id}] {message}")


class AgentTimeoutError(AgentError):
    pass


class EmbeddingError(Exception):
    """Embedding 调用失败"""
    pass


class RetrievalError(Exception):
    """向量检索失败"""
    pass
