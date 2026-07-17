"""
trace_agent 装饰器 — 包裹 Agent.invoke() 自动采集 trace
"""

import time
import uuid
from typing import Any

from api.observability.collector import (
    AgentTrace,
    ExecutionNode,
    MetricsCollector,
    get_collector,
)

TIMING_KEY_MAP = {
    "query_rewrite_time_ms": "意图识别",
    "query_embedding_time_ms": "向量嵌入",
    "retrieval_time_ms": "向量检索",
    "rerank_time_ms": "重排序",
    "llm_time_ms": "LLM推理",
    "total_time_ms": "总耗时",
}

# Agent 特定的自定义节点映射
AGENT_NODE_MAP: dict[str, list[str]] = {
    "knowledge-base-001": ["向量嵌入", "向量检索", "重排序"],
    "price-forecast-001": ["电价预测", "市场状态判断"],
}


def _extract_nodes(metadata: dict[str, Any]) -> list[ExecutionNode]:
    nodes: list[ExecutionNode] = []
    now = time.time()

    for meta_key, node_name in TIMING_KEY_MAP.items():
        duration = metadata.get(meta_key, 0)
        if duration is not None and duration > 0:
            nodes.append(ExecutionNode(
                name=node_name,
                status="done",
                duration_ms=int(duration),
                start_time=now - (int(duration) / 1000),
            ))

    if not nodes and "total_time_ms" not in metadata:
        total = metadata.get("total_time_ms", 0) or metadata.get("elapsed_ms", 0)
        if total:
            nodes.append(ExecutionNode(
                name="Agent调用",
                status="done",
                duration_ms=int(total),
                start_time=now - (int(total) / 1000),
            ))

    return nodes


def trace_agent(agent_id: str, agent_name: str):
    """装饰器：包裹 Agent.invoke() 自动采集执行追踪"""

    def decorator(original_invoke):
        # 注册时立即登记 Agent（确保未调用时也出现在看板中）
        get_collector().register_agent(agent_id, agent_name)

        async def wrapper(input_data):
            collector = get_collector()
            collector.set_agent_running(agent_id, True)

            trace_id = str(uuid.uuid4())
            start = time.time()

            try:
                result = await original_invoke(input_data)

                elapsed = int((time.time() - start) * 1000)
                metadata = getattr(result, "metadata", {}) or {}

                nodes = _extract_nodes(metadata)

                query_text = ""
                params = getattr(input_data, "params", {}) or {}
                if isinstance(params, dict):
                    query_text = str(params.get("query", params.get("message", "")))
                if query_text:
                    collector.record_query(query_text)

                trace = AgentTrace(
                    trace_id=trace_id,
                    agent_id=agent_id,
                    agent_name=agent_name,
                    nodes=nodes,
                    total_duration_ms=elapsed,
                    status="success",
                    error=None,
                    timestamp=time.time(),
                )
                collector.record_trace(trace)

                collector.log_request({
                    "trace_id": trace_id,
                    "agent_id": agent_id,
                    "agent_name": agent_name,
                    "duration_ms": elapsed,
                    "status": "success",
                    "timestamp": time.time(),
                })

                return result

            except Exception as e:
                elapsed = int((time.time() - start) * 1000)
                collector.set_agent_running(agent_id, False)
                collector.record_error(agent_id, str(e))
                collector.log_request({
                    "trace_id": trace_id,
                    "agent_id": agent_id,
                    "agent_name": agent_name,
                    "duration_ms": elapsed,
                    "status": "error",
                    "error": str(e),
                    "timestamp": time.time(),
                })
                raise

        return wrapper

    return decorator
