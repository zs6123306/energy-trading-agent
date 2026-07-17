"""
Query Rewriter - 意图识别与查询展开

在 RAG 检索前，将用户口语化问题展开为多个精确的检索 query，
解决用户词汇与文档词汇不匹配的问题。

例如：
  用户输入: "山西省的电价趋势"
  展开为: ["山西省 电价政策", "山西 国网代购电价", "山西 目录电价", "山西 输配电价"]
"""

import json
import os

from openai import AsyncOpenAI


REWRITE_SYSTEM_PROMPT = """你是电力行业知识库的查询改写助手。

用户会用口语化方式提问，但知识库中的文档使用的是行业术语和正式名称。
你的任务是将用户问题改写为 3-5 个精确的检索查询词组，确保能命中知识库中的相关文档。

## 电力行业术语映射（你需要熟悉这些对应关系）

- "电价" → 国网代购电价、目录电价、输配电价、销售电价、峰谷电价、分时电价
- "电价趋势/走势" → 电价政策、电价调整、代购电价
- "交易规则" → 市场交易规则、电力交易细则、中长期交易、现货交易
- "市场化交易" → 售电公司、电力用户直接交易、批发市场、零售市场
- "新能源" → 风电、光伏、可再生能源消纳、绿电交易
- "电费" → 电价、输配电价、基金及附加、力调电费
- "怎么省电费" → 需求响应、峰谷电价、分时电价、容需量电价
- "政策" → 通知、实施方案、实施细则、管理办法

## 输出格式

返回 JSON 数组，每个元素是一个检索 query 字符串。不要包含其他内容。

## 示例

输入: "山西省的电价趋势"
输出: ["山西省 国网代购电价", "山西省 电价政策", "山西省 销售电价", "山西 输配电价"]

输入: "广东现货市场怎么参与"
输出: ["广东 现货交易规则", "广东 电力现货市场 准入条件", "广东 市场主体注册", "广东 现货交易 实施方案"]

输入: "工厂怎么降低电费"
输出: ["分时电价政策", "峰谷电价", "需求响应 补贴", "容需量电价 选择"]
"""


async def rewrite_query(
    user_query: str,
    province: str | None = None,
) -> list[str]:
    """
    将用户问题展开为多个检索 query。

    如果 LLM 调用失败，降级为返回原始 query（不阻塞检索流程）。
    """
    api_key = os.getenv("DEEPSEEK_API_KEY", "")
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

    if not api_key:
        return [user_query]

    client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    province_hint = f"（用户可能关注的省份: {province}）" if province else ""
    user_content = f"{province_hint}\n用户问题: {user_query}"

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.3,
            max_tokens=256,
        )
        raw = response.choices[0].message.content.strip()

        # 解析 JSON 数组
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

        queries = json.loads(raw)
        if isinstance(queries, list) and all(isinstance(q, str) for q in queries):
            return queries[:5]

        return [user_query]

    except Exception:
        return [user_query]


async def extract_intent(user_query: str) -> dict[str, str | None]:
    """
    从用户问题中提取结构化意图（省份、类别）。

    用于辅助 metadata 过滤，提升检索精度。
    """
    api_key = os.getenv("DEEPSEEK_API_KEY", "")
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

    if not api_key:
        return {"province": None, "category": None}

    client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "从用户问题中提取省份和文档类别。"
                        "类别包括: 电价政策、交易规则、市场主体、新能源政策、需求响应、其他。"
                        "返回 JSON: {\"province\": \"省份名或null\", \"category\": \"类别名或null\"}"
                        "只返回 JSON，不要其他内容。"
                    ),
                },
                {"role": "user", "content": user_query},
            ],
            temperature=0,
            max_tokens=64,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

        result = json.loads(raw)
        return {
            "province": result.get("province"),
            "category": result.get("category"),
        }

    except Exception:
        return {"province": None, "category": None}
