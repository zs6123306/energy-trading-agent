"""
可观测性 API 端点
"""

from fastapi import APIRouter

from api.observability.collector import get_collector, ObservabilitySnapshot

router = APIRouter()


@router.get("/observability", response_model=ObservabilitySnapshot)
async def get_observability():
    """返回 Agent 运行时可观测性完整快照"""
    collector = get_collector()
    return collector.get_snapshot()
