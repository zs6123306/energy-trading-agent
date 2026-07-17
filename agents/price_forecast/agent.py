"""
电价预测 Agent - v1 模型薄封装

核心原则：
- 不改变原有模型 pipeline，仅负责调用调度和结果传递
- 数值直通：预测模型的输入输出保持数值格式，不经过 LLM 文本转换
- 精度零损失：封装层不做任何数值变换
"""

import os
import sys
import time
from typing import Any, AsyncIterator

from agents.base import BaseAgent, AgentInput, AgentResult, AgentStatus


class PriceForecastAgent(BaseAgent):

    def __init__(self, config: dict[str, Any] | None = None):
        super().__init__(
            agent_id="price-forecast-001",
            name="电价预测 Agent",
            config=config or {},
        )
        self._model_path = self.config.get(
            "model_path",
            os.getenv("PRICE_MODEL_PATH", ""),
        )
        self._api_base = self.config.get("api_base", os.getenv("PRICE_API_BASE", "http://127.0.0.1:5001"))
        self._mode = "api"

    async def invoke(self, input: AgentInput) -> AgentResult:
        self.status = AgentStatus.RUNNING
        start = time.time()

        try:
            target_date = input.params.get("target_date", "")
            if not target_date:
                self.status = AgentStatus.IDLE
                return AgentResult(
                    agent_id=self.agent_id,
                    agent_name=self.name,
                    status="error",
                    error="target_date parameter is required (YYYY-MM-DD)",
                )

            result = await self._call_api(target_date)

            self.status = AgentStatus.IDLE
            return AgentResult(
                agent_id=self.agent_id,
                agent_name=self.name,
                status="success",
                data=result,
                metadata={
                    "model_version": result.get("model_version", "v1.0"),
                    "mode": self._mode,
                    "total_time_ms": round((time.time() - start) * 1000, 1),
                },
            )

        except Exception as e:
            self.status = AgentStatus.ERROR
            return AgentResult(
                agent_id=self.agent_id,
                agent_name=self.name,
                status="error",
                error=str(e),
                metadata={"total_time_ms": round((time.time() - start) * 1000, 1)},
            )

    async def stream(self, input: AgentInput) -> AsyncIterator[dict]:
        yield {"event": "start", "agent_id": self.agent_id, "message": "开始电价预测..."}
        result = await self.invoke(input)
        if result.status == "success":
            yield {
                "event": "progress",
                "message": f"预测完成，regime={result.data.get('regime', 'unknown')}",
            }
        yield {"event": "complete", "data": result.model_dump()}

    async def _call_api(self, target_date: str) -> dict:
        """通过已有的 FastAPI 接口调用 v1 模型"""
        import httpx

        url = f"{self._api_base}/predict-api/predict"
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.get(url, params={"date_str": target_date})
            resp.raise_for_status()
            data = resp.json()

        return {
            "predict_date": data.get("predict_date", target_date),
            "model_version": data.get("model_version", "v1.0"),
            "prices": data.get("prices", []),
            "regime": data.get("regime", ""),
            "zero_level": data.get("zero_level", 0),
            "p_base": data.get("p_base", 0),
            "w_physical": data.get("w_physical", 0),
            "w_ml": data.get("w_ml", 0),
        }

    async def health_check(self) -> dict:
        base = await super().health_check()
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{self._api_base}/predict-api/status")
                base["api_reachable"] = resp.status_code == 200
        except Exception:
            base["api_reachable"] = False
            base["healthy"] = False
        return base
