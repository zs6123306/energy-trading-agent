"""
配置管理端点 - 前端可读写 API 配置

支持运行时修改 DeepSeek / 硅基流动 API 配置，无需重启服务。
"""

import os
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()

ENV_PATH = Path(__file__).parent.parent.parent / ".env"


class ConfigResponse(BaseModel):
    deepseek_api_key: str
    deepseek_base_url: str
    siliconflow_api_key: str
    siliconflow_base_url: str
    embedding_model: str
    reranker_model: str
    knowledge_base_path: str
    price_model_path: str
    chroma_persist_dir: str


class ConfigUpdateRequest(BaseModel):
    deepseek_api_key: str | None = None
    deepseek_base_url: str | None = None
    siliconflow_api_key: str | None = None
    siliconflow_base_url: str | None = None
    embedding_model: str | None = None
    reranker_model: str | None = None
    knowledge_base_path: str | None = None
    price_model_path: str | None = None


def _mask_key(key: str) -> str:
    """API key 脱敏显示"""
    if not key or len(key) < 10:
        return "***"
    return f"{key[:6]}...{key[-4:]}"


@router.get("")
async def get_config() -> ConfigResponse:
    """获取当前配置（API key 脱敏）"""
    return ConfigResponse(
        deepseek_api_key=_mask_key(os.getenv("DEEPSEEK_API_KEY", "")),
        deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        siliconflow_api_key=_mask_key(os.getenv("SILICONFLOW_API_KEY", "")),
        siliconflow_base_url=os.getenv("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1"),
        embedding_model=os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3"),
        reranker_model=os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3"),
        knowledge_base_path=os.getenv("KNOWLEDGE_BASE_PATH", ""),
        price_model_path=os.getenv("PRICE_MODEL_PATH", ""),
        chroma_persist_dir=os.getenv("CHROMA_PERSIST_DIR", "./data/chroma"),
    )


@router.put("")
async def update_config(request: ConfigUpdateRequest):
    """更新配置（同时写入 .env 文件和运行时环境变量）"""
    updates = {}

    field_to_env = {
        "deepseek_api_key": "DEEPSEEK_API_KEY",
        "deepseek_base_url": "DEEPSEEK_BASE_URL",
        "siliconflow_api_key": "SILICONFLOW_API_KEY",
        "siliconflow_base_url": "SILICONFLOW_BASE_URL",
        "embedding_model": "EMBEDDING_MODEL",
        "reranker_model": "RERANKER_MODEL",
        "knowledge_base_path": "KNOWLEDGE_BASE_PATH",
        "price_model_path": "PRICE_MODEL_PATH",
    }

    for field, env_key in field_to_env.items():
        value = getattr(request, field, None)
        if value is not None:
            os.environ[env_key] = value
            updates[env_key] = value

    # 持久化到 .env 文件
    if updates:
        _update_env_file(updates)

    return {"updated": list(updates.keys()), "message": "配置已更新"}


@router.post("/test-connection")
async def test_connection():
    """测试 API 连接是否正常"""
    results = {}

    # 测试硅基流动 Embedding
    try:
        from agents.knowledge_base.embedding import get_embeddings
        embeddings = await get_embeddings(["测试连接"])
        results["siliconflow_embedding"] = {
            "status": "ok",
            "dimension": len(embeddings[0]),
        }
    except Exception as e:
        results["siliconflow_embedding"] = {"status": "error", "message": str(e)}

    # 测试 DeepSeek LLM
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(
            api_key=os.getenv("DEEPSEEK_API_KEY"),
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        )
        resp = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=5,
        )
        results["deepseek_llm"] = {"status": "ok", "model": resp.model}
    except Exception as e:
        results["deepseek_llm"] = {"status": "error", "message": str(e)}

    return results


def _update_env_file(updates: dict[str, str]):
    """更新 .env 文件中的指定键值"""
    lines = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines()

    updated_keys = set()
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0]
            if key in updates:
                new_lines.append(f"{key}={updates[key]}")
                updated_keys.add(key)
                continue
        new_lines.append(line)

    # 追加新增的 key
    for key, value in updates.items():
        if key not in updated_keys:
            new_lines.append(f"{key}={value}")

    ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
