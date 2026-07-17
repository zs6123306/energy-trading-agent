"""
工作流触发端点 - SSE 流式返回
"""

import json
import uuid
from typing import AsyncGenerator

from fastapi import APIRouter
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from agents.base import AgentInput
from api.routes.agents import get_agent_registry

router = APIRouter()


class WorkflowRunRequest(BaseModel):
    workflow_type: str = "price_forecast"  # "price_forecast" | "knowledge_query" | "full_pipeline"
    params: dict = {}


@router.post("/run")
async def run_workflow(request: WorkflowRunRequest):
    """触发工作流，返回 SSE 事件流"""
    workflow_id = str(uuid.uuid4())[:8]

    async def event_generator() -> AsyncGenerator[dict, None]:
        registry = get_agent_registry()

        yield {"event": "workflow_start", "data": json.dumps({"workflow_id": workflow_id})}

        if request.workflow_type == "price_forecast":
            agent = registry.get("price-forecast-001")
            if agent:
                yield {
                    "event": "step_start",
                    "data": json.dumps({"step": "price_forecast", "agent_id": agent.agent_id}),
                }
                input_data = AgentInput(
                    workflow_id=workflow_id,
                    step_id="price_forecast",
                    params=request.params,
                )
                result = await agent.invoke(input_data)
                yield {
                    "event": "step_complete",
                    "data": json.dumps({
                        "step": "price_forecast",
                        "result": result.model_dump(mode="json"),
                    }),
                }

        elif request.workflow_type == "knowledge_query":
            agent = registry.get("knowledge-base-001")
            if agent:
                yield {
                    "event": "step_start",
                    "data": json.dumps({"step": "knowledge_base", "agent_id": agent.agent_id}),
                }
                input_data = AgentInput(
                    workflow_id=workflow_id,
                    step_id="knowledge_base",
                    params=request.params,
                )
                result = await agent.invoke(input_data)
                yield {
                    "event": "step_complete",
                    "data": json.dumps({
                        "step": "knowledge_base",
                        "result": result.model_dump(mode="json"),
                    }),
                }

        elif request.workflow_type == "full_pipeline":
            # 完整工作流：预测 → 知识库 → (策略 Agent Q3)
            forecast_agent = registry.get("price-forecast-001")
            kb_agent = registry.get("knowledge-base-001")

            # Step 1: 电价预测
            if forecast_agent:
                yield {
                    "event": "step_start",
                    "data": json.dumps({"step": "price_forecast", "agent_id": forecast_agent.agent_id}),
                }
                forecast_input = AgentInput(
                    workflow_id=workflow_id,
                    step_id="price_forecast",
                    params={"target_date": request.params.get("target_date", "")},
                )
                forecast_result = await forecast_agent.invoke(forecast_input)
                yield {
                    "event": "step_complete",
                    "data": json.dumps({
                        "step": "price_forecast",
                        "result": forecast_result.model_dump(mode="json"),
                    }),
                }

            # Step 2: 知识库检索（基于预测结果构造查询）
            if kb_agent and forecast_result.status == "success":
                regime = forecast_result.data.get("regime", "")
                query = f"电力现货市场 {regime} 交易规则 报价策略"
                yield {
                    "event": "step_start",
                    "data": json.dumps({"step": "knowledge_base", "agent_id": kb_agent.agent_id}),
                }
                kb_input = AgentInput(
                    workflow_id=workflow_id,
                    step_id="knowledge_base",
                    params={"query": query, "top_k": 3},
                    context={"forecast_result": forecast_result.data},
                )
                kb_result = await kb_agent.invoke(kb_input)
                yield {
                    "event": "step_complete",
                    "data": json.dumps({
                        "step": "knowledge_base",
                        "result": kb_result.model_dump(mode="json"),
                    }),
                }

        yield {
            "event": "workflow_complete",
            "data": json.dumps({"workflow_id": workflow_id}),
        }

    return EventSourceResponse(event_generator())
