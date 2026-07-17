"""
Embedding + Reranker 客户端

- Embedding: 硅基流动 BAAI/bge-m3 (1024维)
- Reranker: 硅基流动 BAAI/bge-reranker-v2-m3
"""

import os

import httpx
from openai import AsyncOpenAI, OpenAI

from agents.base.exceptions import EmbeddingError


def _get_config():
    api_key = os.getenv("SILICONFLOW_API_KEY")
    base_url = os.getenv("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1")
    embedding_model = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
    reranker_model = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
    if not api_key:
        raise EmbeddingError("SILICONFLOW_API_KEY not set")
    return api_key, base_url, embedding_model, reranker_model


def create_embedding_client() -> AsyncOpenAI:
    api_key, base_url, _, _ = _get_config()
    return AsyncOpenAI(api_key=api_key, base_url=base_url)


async def get_embeddings(
    texts: list[str],
    client: AsyncOpenAI | None = None,
) -> list[list[float]]:
    """批量获取文本 Embedding 向量 (BGE-M3)"""
    api_key, base_url, model, _ = _get_config()
    if client is None:
        client = create_embedding_client()

    try:
        response = await client.embeddings.create(input=texts, model=model)
        return [item.embedding for item in response.data]
    except Exception as e:
        raise EmbeddingError(f"Embedding API call failed: {e}") from e


def get_embeddings_sync(texts: list[str]) -> list[list[float]]:
    """同步版本 - 用于向量化脚本"""
    api_key, base_url, model, _ = _get_config()
    client = OpenAI(api_key=api_key, base_url=base_url)

    try:
        response = client.embeddings.create(input=texts, model=model)
        return [item.embedding for item in response.data]
    except Exception as e:
        raise EmbeddingError(f"Embedding API call failed: {e}") from e


async def rerank(
    query: str,
    documents: list[str],
    top_n: int = 5,
) -> list[dict]:
    """
    使用 BGE-Reranker-v2-m3 对检索结果重排序

    Returns: [{"index": 0, "relevance_score": 0.95}, ...]
    """
    api_key, base_url, _, reranker_model = _get_config()

    # 硅基流动 reranker 使用 REST API（非 OpenAI 兼容）
    url = f"{base_url}/rerank"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": reranker_model,
        "query": query,
        "documents": documents,
        "top_n": top_n,
        "return_documents": False,
    }

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data.get("results", [])
    except Exception as e:
        raise EmbeddingError(f"Reranker API call failed: {e}") from e


def rerank_sync(query: str, documents: list[str], top_n: int = 5) -> list[dict]:
    """同步版本 reranker"""
    import httpx as httpx_sync

    api_key, base_url, _, reranker_model = _get_config()

    url = f"{base_url}/rerank"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": reranker_model,
        "query": query,
        "documents": documents,
        "top_n": top_n,
        "return_documents": False,
    }

    try:
        resp = httpx_sync.post(url, json=payload, headers=headers, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        return data.get("results", [])
    except Exception as e:
        raise EmbeddingError(f"Reranker API call failed: {e}") from e
