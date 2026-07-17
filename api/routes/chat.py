"""
统一对话端点 - 接收用户消息 + Agent 选择，流式返回思考过程和最终回答
"""

import json
import os
from typing import AsyncGenerator

from fastapi import APIRouter
from openai import AsyncOpenAI
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from agents.base import AgentInput
from agents.knowledge_base.experience_store import (
    find_similar_experience,
    generate_feedback_id,
    get_disliked_context,
    save_experience_entry,
)
from api.observability.collector import get_collector
from api.routes.agents import get_agent_registry

router = APIRouter()

_llm_client: AsyncOpenAI | None = None


def get_llm_client() -> AsyncOpenAI:
    global _llm_client
    if _llm_client is None:
        _llm_client = AsyncOpenAI(
            api_key=os.getenv("DEEPSEEK_API_KEY", ""),
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        )
    return _llm_client


class ChatRequest(BaseModel):
    message: str
    agent: str = "knowledge_base"


AGENT_MAP = {
    "knowledge_base": "knowledge-base-001",
    "price_forecast": "price-forecast-001",
}

SYSTEM_PROMPTS = {
    "knowledge_base": (
        "你是缘有智网的电力市场政策分析助手。"
        "用户会提出关于电力市场政策、交易规则等问题。"
        "你将收到知识库检索结果作为参考资料，请基于这些资料回答用户问题。"
        "如果资料不足以回答，请如实说明。回答要专业、准确、有条理。"
    ),
    "price_forecast": (
        "你是缘有智网的电价预测分析助手。"
        "用户会询问电价预测相关问题。"
        "你将收到电价预测模型的输出数据，请基于数据为用户提供分析解读。"
        "包括价格走势、市场状态判断、报价建议等。"
        "重要：如果参考数据中标注了预测日期与用户询问的日期不同，"
        "请在第一句话就明确告知用户'当前展示的是 X 日的预测数据，Y 日的数据尚未生成'。"
    ),
    "full_pipeline": (
        "你是缘有智网的全流程分析助手。"
        "你将综合电价预测数据和知识库政策资料，为用户提供完整的市场分析和报价策略建议。"
        "请结合预测数据和政策规则，给出有理有据的分析。"
    ),
}


async def _run_knowledge_agent(query: str) -> dict:
    registry = get_agent_registry()
    agent = registry.get("knowledge-base-001")
    if not agent:
        return {"error": "知识库 Agent 未就绪"}

    input_data = AgentInput(
        workflow_id="chat",
        step_id="knowledge_base",
        params={"query": query, "top_k": 5},
    )
    result = await agent.invoke(input_data)
    return result.model_dump(mode="json")


async def _run_price_agent(query: str) -> dict:
    registry = get_agent_registry()
    agent = registry.get("price-forecast-001")
    if not agent:
        return {"error": "电价预测 Agent 未就绪"}

    import re
    from datetime import date, timedelta

    target_date = None

    # YYYY-MM-DD 格式
    date_match = re.search(r"\d{4}-\d{2}-\d{2}", query)
    if date_match:
        target_date = date_match.group()

    # 中文格式: X月Y日 / X月Y号
    if not target_date:
        cn_match = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]", query)
        if cn_match:
            month = int(cn_match.group(1))
            day = int(cn_match.group(2))
            year = date.today().year
            try:
                target_date = date(year, month, day).isoformat()
            except ValueError:
                pass

    if not target_date:
        if "明日" in query or "明天" in query:
            target_date = (date.today() + timedelta(days=1)).isoformat()
        elif "今日" in query or "今天" in query:
            target_date = date.today().isoformat()
        elif "后天" in query:
            target_date = (date.today() + timedelta(days=2)).isoformat()
        else:
            target_date = (date.today() + timedelta(days=1)).isoformat()

    input_data = AgentInput(
        workflow_id="chat",
        step_id="price_forecast",
        params={"target_date": target_date},
    )
    result = await agent.invoke(input_data)
    return result.model_dump(mode="json")


async def _run_full_pipeline(query: str) -> dict:
    price_result = await _run_price_agent(query)
    kb_result = await _run_knowledge_agent(query)
    return {
        "price_forecast": price_result,
        "knowledge_base": kb_result,
    }


async def _gather_agent_data(agent_type: str, message: str) -> tuple[str, str, dict | None]:
    """调用 Agent 获取数据，返回 (thinking_text, context_for_llm, chart_data)"""
    chart_data = None

    if agent_type == "knowledge_base":
        result = await _run_knowledge_agent(message)
        if result.get("status") == "success":
            results_data = result.get("data", {}).get("results", [])
            expanded = result.get("data", {}).get("expanded_queries", [])
            context_parts = []
            for i, r in enumerate(results_data, 1):
                context_parts.append(
                    f"[{i}] {r.get('title', '未知文档')} (相关度: {r.get('score', 0):.1%})\n{r.get('content', '')[:800]}"
                )
            context = "\n\n".join(context_parts)
            if not results_data:
                thinking = "知识库中未找到相关文档"
                context = "未检索到与该问题相关的资料，请尝试更换关键词或缩小检索范围。"
            else:
                expand_info = f"（检索词: {', '.join(expanded[:3])}）" if expanded else ""
                thinking = f"已检索到 {len(results_data)} 条相关文档{expand_info}"
        else:
            error_detail = result.get("error", "未知错误")
            context = f"知识库检索暂时不可用，错误信息: {error_detail}"
            thinking = f"知识库检索失败: {error_detail}"

    elif agent_type == "price_forecast":
        result = await _run_price_agent(message)
        if result.get("status") == "success":
            data = result.get("data", {})
            prices = data.get("prices", [])
            _internal_keys = {"p_base", "zero_level", "w_physical", "w_ml", "regime"}
            context_data = {k: v for k, v in data.items() if k not in _internal_keys}
            context_data["_note"] = (
                f"注意：以上为 {data.get('predict_date', '')} 的预测数据"
                f"（最新可用），用户可能问的是其他日期，请如实说明。"
            )
            context = json.dumps(context_data, ensure_ascii=False, indent=2)
            thinking = f"预测完成: {data.get('predict_date', '')} 共{len(prices)}个时段"
            chart_data = {
                "predict_date": data.get("predict_date", ""),
                "prices": prices,
                "p_base": data.get("p_base", 0),
            }
        else:
            context = f"预测失败: {result.get('error', '未知错误')}"
            thinking = "电价预测调用失败"

    elif agent_type == "full_pipeline":
        result = await _run_full_pipeline(message)
        price_data = result.get("price_forecast", {})
        kb_data = result.get("knowledge_base", {})

        parts = []
        if price_data.get("status") == "success":
            p_data = price_data.get("data", {})
            _internal_keys = {"p_base", "zero_level", "w_physical", "w_ml", "regime"}
            p_context = {k: v for k, v in p_data.items() if k not in _internal_keys}
            parts.append(f"【电价预测数据】\n{json.dumps(p_context, ensure_ascii=False, indent=2)}")
            chart_data = {
                "predict_date": p_data.get("predict_date", ""),
                "prices": p_data.get("prices", []),
                "p_base": p_data.get("p_base", 0),
            }
        if kb_data.get("status") == "success":
            kb_results = kb_data.get("data", {}).get("results", [])
            kb_text = "\n".join(
                f"[{i}] {r.get('title', '')}: {r.get('content', '')[:500]}"
                for i, r in enumerate(kb_results, 1)
            )
            parts.append(f"【知识库检索结果】\n{kb_text}")

        context = "\n\n".join(parts) if parts else "数据获取失败"
        thinking = "已完成电价预测和知识库检索"

    else:
        context = ""
        thinking = "未知 Agent 类型"

    return thinking, context, chart_data


@router.post("/chat")
async def chat(request: ChatRequest):
    """统一对话接口，流式返回思考过程和最终回答"""

    async def event_generator() -> AsyncGenerator[dict, None]:
        # Step 0: 对知识库类问题，先查经验库
        if request.agent == "knowledge_base":
            yield {"data": json.dumps({"type": "thinking", "content": "正在匹配经验库..."}, ensure_ascii=False)}
            try:
                experience = await find_similar_experience(request.message)
            except Exception:
                experience = None

            if experience is not None:
                yield {"data": json.dumps({"type": "thinking", "content": f"命中经验库（原问: {experience.question}，已优化 {experience.optimize_count} 次）"}, ensure_ascii=False)}
                yield {"data": json.dumps({"type": "experience_hit", "original_question": experience.question, "optimize_count": experience.optimize_count}, ensure_ascii=False)}
                yield {"data": json.dumps({"type": "content", "content": experience.answer}, ensure_ascii=False)}
                return

        # Step 1: 未命中经验库，走正常 RAG 流程
        yield {"data": json.dumps({"type": "thinking", "content": "正在调用 Agent 获取数据..."}, ensure_ascii=False)}

        thinking_text, context, chart_data = await _gather_agent_data(request.agent, request.message)

        yield {"data": json.dumps({"type": "thinking", "content": thinking_text}, ensure_ascii=False)}

        if chart_data:
            yield {"data": json.dumps({"type": "chart", "data": chart_data}, ensure_ascii=False)}

        system_prompt = SYSTEM_PROMPTS.get(request.agent, SYSTEM_PROMPTS["knowledge_base"])

        # 注入差评经验作为负面约束
        disliked_hints = get_disliked_context(request.message) if request.agent == "knowledge_base" else []
        negative_context = "\n".join(disliked_hints)
        if negative_context:
            system_prompt += f"\n\n【注意】以下是用户曾标记为无用的回答风格，请避免:\n{negative_context}"

        user_content = f"用户问题: {request.message}\n\n参考数据:\n{context}"

        client = get_llm_client()

        # Step 2: LLM 生成回答，同时收集完整回答文本
        full_answer_parts = []

        try:
            stream = await client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                stream=True,
                stream_options={"include_usage": True},
                temperature=0.7,
                max_tokens=2048,
            )

            async for chunk in stream:
                delta = chunk.choices[0].delta if chunk.choices else None
                if delta and delta.content:
                    full_answer_parts.append(delta.content)
                    yield {"data": json.dumps({"type": "content", "content": delta.content}, ensure_ascii=False)}
                if chunk.usage:
                    token_count = (chunk.usage.prompt_tokens or 0) + (chunk.usage.completion_tokens or 0)
                    if token_count > 0:
                        collector = get_collector()
                        agent_id = AGENT_MAP.get(request.agent, "")
                        stats = collector._agent_stats.get(agent_id)
                        if stats:
                            stats.total_tokens += token_count

        except Exception as e:
            yield {"data": json.dumps({"type": "error", "content": str(e)}, ensure_ascii=False)}
            return

        # Step 3: 对知识库回答，沉淀到经验库 + 返回 feedback_id 供前端使用
        if request.agent == "knowledge_base" and full_answer_parts:
            full_answer = "".join(full_answer_parts)
            if "未检索到" not in full_answer and "无法回答" not in full_answer:
                try:
                    save_experience_entry(
                        question=request.message,
                        answer=full_answer,
                    )
                except Exception:
                    pass

        # 始终返回 feedback_id，前端用它来提交点赞/差评
        feedback_id = generate_feedback_id(request.message)
        yield {"data": json.dumps({"type": "feedback_prompt", "feedback_id": feedback_id, "question": request.message}, ensure_ascii=False)}

    return EventSourceResponse(event_generator(), media_type="text/event-stream")
