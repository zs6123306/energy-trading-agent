"""
Agent 状态查询端点
"""

from fastapi import APIRouter

from agents.knowledge_base.agent import KnowledgeBaseAgent
from agents.price_forecast.agent import PriceForecastAgent
from api.observability.decorators import trace_agent

router = APIRouter()

# Agent 注册表（单例）
_agents = {}


def get_agent_registry() -> dict:
    if not _agents:
        kb_agent = KnowledgeBaseAgent()
        pf_agent = PriceForecastAgent()

        # 包裹 trace 装饰器，采集运行指标
        kb_agent.invoke = trace_agent("knowledge-base-001", "知识库检索 Agent")(kb_agent.invoke)
        pf_agent.invoke = trace_agent("price-forecast-001", "电价预测 Agent")(pf_agent.invoke)

        _agents["knowledge-base-001"] = kb_agent
        _agents["price-forecast-001"] = pf_agent
    return _agents


@router.get("")
async def list_agents():
    """列出所有 Agent 及其状态"""
    registry = get_agent_registry()
    results = []
    for agent in registry.values():
        health = await agent.health_check()
        results.append(health)
    return {"agents": results}


@router.get("/{agent_id}/health")
async def agent_health(agent_id: str):
    """单个 Agent 健康检查"""
    registry = get_agent_registry()
    agent = registry.get(agent_id)
    if not agent:
        return {"error": f"Agent {agent_id} not found"}, 404
    return await agent.health_check()
