"""
知识库 Agent - RAG 检索

Pipeline: Query → 意图提取 + Query Rewriting → BGE-M3 Multi-Query Embedding
        → Chroma 向量检索(多路召回) → 去重合并 → BGE-Reranker 重排序 → 结果格式化
"""

import os
import time
from typing import Any, AsyncIterator

import chromadb

from agents.base import BaseAgent, AgentInput, AgentResult, AgentStatus, RetrievalResult
from agents.knowledge_base.embedding import get_embeddings, rerank
from agents.knowledge_base.query_rewriter import rewrite_query, extract_intent


class KnowledgeBaseAgent(BaseAgent):

    def __init__(self, config: dict[str, Any] | None = None):
        super().__init__(
            agent_id="knowledge-base-001",
            name="知识库检索 Agent",
            config=config or {},
        )
        chroma_dir = self.config.get("chroma_dir", os.getenv("CHROMA_PERSIST_DIR", "./data/chroma"))
        self._client = chromadb.PersistentClient(
            path=chroma_dir,
            settings=chromadb.Settings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name="policy_knowledge",
            metadata={"hnsw:space": "cosine"},
        )

    async def invoke(self, input: AgentInput) -> AgentResult:
        self.status = AgentStatus.RUNNING
        start = time.time()

        try:
            query = input.params.get("query", "")
            top_k = input.params.get("top_k", 5)
            province = input.params.get("province")
            category = input.params.get("category")

            if not query:
                self.status = AgentStatus.IDLE
                return AgentResult(
                    agent_id=self.agent_id,
                    agent_name=self.name,
                    status="error",
                    error="query parameter is required",
                )

            collection_count = self._collection.count()
            if collection_count == 0:
                self.status = AgentStatus.IDLE
                return AgentResult(
                    agent_id=self.agent_id,
                    agent_name=self.name,
                    status="success",
                    data={"results": [], "total_found": 0, "query": query},
                    metadata={"total_time_ms": round((time.time() - start) * 1000, 1)},
                )

            # Step 1: 意图提取 + Query Rewriting（并发执行）
            import asyncio
            rewrite_start = time.time()
            intent_task = asyncio.create_task(extract_intent(query))
            rewrite_task = asyncio.create_task(rewrite_query(query, province))
            intent, expanded_queries = await asyncio.gather(intent_task, rewrite_task)
            rewrite_time = (time.time() - rewrite_start) * 1000

            # 用意图补充过滤条件（用户未显式指定时）
            if not province and intent.get("province"):
                province = intent["province"]
            if not category and intent.get("category"):
                category = intent["category"]

            # Step 2: 多路检索 - 对所有展开的 query 分别检索，合并去重
            embed_start = time.time()
            all_queries = [query] + [q for q in expanded_queries if q != query]
            all_embeddings = await get_embeddings(all_queries)
            embed_time = (time.time() - embed_start) * 1000

            where_filter = self._build_filter(province, category)
            recall_per_query = max(top_k * 2, 10)
            recall_per_query = min(recall_per_query, collection_count)

            retrieve_start = time.time()
            seen_docs = {}  # doc_content -> (doc, meta, best_distance)

            for emb in all_embeddings:
                try:
                    results = self._collection.query(
                        query_embeddings=[emb],
                        n_results=recall_per_query,
                        where=where_filter,
                        include=["documents", "metadatas", "distances"],
                    )
                except Exception:
                    continue

                if not results["ids"] or not results["ids"][0]:
                    continue

                for i, doc in enumerate(results["documents"][0]):
                    distance = results["distances"][0][i]
                    meta = results["metadatas"][0][i]
                    doc_key = f"{meta.get('source_path', '')}::{meta.get('chunk_index', 0)}"
                    if doc_key not in seen_docs or distance < seen_docs[doc_key][2]:
                        seen_docs[doc_key] = (doc, meta, distance)

            retrieve_time = (time.time() - retrieve_start) * 1000

            # 构造合并后的结果格式（供 reranker 使用）
            merged_documents = [v[0] for v in seen_docs.values()]
            merged_metadatas = [v[1] for v in seen_docs.values()]

            # Step 3: BGE-Reranker 重排序（用原始 query 做相关性评分）
            rerank_start = time.time()
            if merged_documents:
                merged_results = {
                    "ids": [list(range(len(merged_documents)))],
                    "documents": [merged_documents],
                    "metadatas": [merged_metadatas],
                    "distances": [[v[2] for v in seen_docs.values()]],
                }
                retrieval_results = await self._rerank_results(query, merged_results, top_k)
            else:
                retrieval_results = []
            rerank_time = (time.time() - rerank_start) * 1000

            self.status = AgentStatus.IDLE
            return AgentResult(
                agent_id=self.agent_id,
                agent_name=self.name,
                status="success",
                data={
                    "results": [r.model_dump() for r in retrieval_results],
                    "total_found": len(retrieval_results),
                    "query": query,
                    "expanded_queries": expanded_queries,
                },
                metadata={
                    "query_rewrite_time_ms": round(rewrite_time, 1),
                    "query_embedding_time_ms": round(embed_time, 1),
                    "retrieval_time_ms": round(retrieve_time, 1),
                    "rerank_time_ms": round(rerank_time, 1),
                    "total_time_ms": round((time.time() - start) * 1000, 1),
                    "collection_size": collection_count,
                    "total_recalled": len(merged_documents),
                    "num_queries": len(all_queries),
                },
            )

        except Exception as e:
            self.status = AgentStatus.ERROR
            error_msg = str(e)
            if "API" in error_msg or "connect" in error_msg.lower():
                user_error = f"知识库检索服务连接失败: {error_msg}"
            elif "collection" in error_msg.lower():
                user_error = f"知识库数据未就绪: {error_msg}"
            else:
                user_error = f"知识库检索异常: {error_msg}"
            return AgentResult(
                agent_id=self.agent_id,
                agent_name=self.name,
                status="error",
                error=user_error,
                metadata={"total_time_ms": round((time.time() - start) * 1000, 1)},
            )

    async def stream(self, input: AgentInput) -> AsyncIterator[dict]:
        yield {"event": "start", "agent_id": self.agent_id}
        result = await self.invoke(input)
        yield {"event": "complete", "data": result.model_dump()}

    async def _rerank_results(
        self, query: str, raw_results: dict, top_k: int
    ) -> list[RetrievalResult]:
        """用 BGE-Reranker 对 Chroma 召回结果重排序"""
        if not raw_results["ids"] or not raw_results["ids"][0]:
            return []

        documents = raw_results["documents"][0]
        metadatas = raw_results["metadatas"][0]

        try:
            rerank_results = await rerank(query=query, documents=documents, top_n=top_k)
        except Exception:
            # reranker 失败时降级为原始排序
            return self._format_results(raw_results)[:top_k]

        results = []
        for item in rerank_results:
            idx = item["index"]
            score = item.get("relevance_score", 0)
            meta = metadatas[idx]
            results.append(RetrievalResult(
                content=documents[idx],
                source=meta.get("source_path", ""),
                title=meta.get("title", ""),
                province=meta.get("province", ""),
                category=meta.get("category", ""),
                score=round(score, 4),
                metadata={
                    "publish_date": meta.get("publish_date", ""),
                    "chunk_index": meta.get("chunk_index", 0),
                    "reranked": True,
                },
            ))

        return results

    def _build_filter(self, province: str | None, category: str | None) -> dict | None:
        conditions = []
        if province:
            normalized = self._normalize_province(province)
            if normalized:
                conditions.append({"province": {"$eq": normalized}})
        if category:
            normalized_cat = self._normalize_category(category)
            if normalized_cat:
                conditions.append({"category": {"$eq": normalized_cat}})

        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def _normalize_province(self, province: str) -> str | None:
        """将用户输入的省份名匹配到 metadata 中实际存储的格式（如 '05-山西省'）"""
        if not hasattr(self, "_province_list"):
            try:
                res = self._collection.get(limit=1000, include=["metadatas"])
                provinces = set()
                for m in res["metadatas"]:
                    if m and m.get("province"):
                        provinces.add(m["province"])
                self._province_list = list(provinces)
            except Exception:
                self._province_list = []

        clean = province.replace("省", "").replace("市", "").strip()
        for p in self._province_list:
            if clean in p:
                return p
        return None

    def _normalize_category(self, category: str) -> str | None:
        """将用户输入的类别名匹配到 metadata 中实际存储的格式"""
        if not hasattr(self, "_category_list"):
            try:
                res = self._collection.get(limit=1000, include=["metadatas"])
                categories = set()
                for m in res["metadatas"]:
                    if m and m.get("category"):
                        categories.add(m["category"])
                self._category_list = list(categories)
            except Exception:
                self._category_list = []

        for c in self._category_list:
            if category in c or c in category:
                return c
        return None

    def _format_results(self, raw_results: dict) -> list[RetrievalResult]:
        results = []
        if not raw_results["ids"] or not raw_results["ids"][0]:
            return results

        for i, doc_id in enumerate(raw_results["ids"][0]):
            doc = raw_results["documents"][0][i] if raw_results["documents"] else ""
            meta = raw_results["metadatas"][0][i] if raw_results["metadatas"] else {}
            distance = raw_results["distances"][0][i] if raw_results["distances"] else 0

            # Chroma cosine distance → similarity score
            score = 1 - distance

            results.append(RetrievalResult(
                content=doc,
                source=meta.get("source_path", ""),
                title=meta.get("title", ""),
                province=meta.get("province", ""),
                category=meta.get("category", ""),
                score=round(score, 4),
                metadata={
                    "publish_date": meta.get("publish_date", ""),
                    "chunk_index": meta.get("chunk_index", 0),
                },
            ))

        return results
