"""
知识库向量化脚本

将 Obsidian vault 中的 Markdown 文件切分、向量化、写入 Chroma。

用法:
    python scripts/index_knowledge_base.py
    python scripts/index_knowledge_base.py --province 05-山西省
    python scripts/index_knowledge_base.py --dry-run
"""

import argparse
import hashlib
import os
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))

load_dotenv()


def parse_metadata_from_path(file_path: Path, base_path: Path) -> dict:
    """从文件路径提取元数据（省份、类别）"""
    relative = file_path.relative_to(base_path)
    parts = relative.parts

    province = parts[0] if len(parts) > 0 else "未知"
    category = parts[1] if len(parts) > 1 else "未知"

    title = file_path.stem
    # 尝试从文件名提取日期 (格式: xxx_20260224_094900.md)
    date_match = re.search(r"_(\d{8})_\d{6}$", title)
    publish_date = ""
    if date_match:
        raw = date_match.group(1)
        publish_date = f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
        title = title[: date_match.start()]

    return {
        "province": province,
        "category": category,
        "title": title,
        "publish_date": publish_date,
        "source_path": str(relative),
    }


def clean_markdown(text: str) -> str:
    """清洗 Markdown 文本，去除 Obsidian 特殊语法"""
    text = re.sub(r"\[\[([^\]|]+)(\|[^\]]+)?\]\]", r"\1", text)
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.DOTALL)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, chunk_size: int = 1024, overlap: int = 128) -> list[str]:
    """
    智能切分文本

    优先按段落切分，段落过长则按句子切分，最后按字符数兜底。
    """
    if not text:
        return []

    paragraphs = text.split("\n\n")
    chunks = []
    current_chunk = ""

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        if len(current_chunk) + len(para) + 2 <= chunk_size:
            current_chunk = f"{current_chunk}\n\n{para}" if current_chunk else para
        else:
            if current_chunk:
                chunks.append(current_chunk)

            if len(para) <= chunk_size:
                current_chunk = para
            else:
                # 段落过长，按句子切分
                sentences = re.split(r"(?<=[。！？；\n])", para)
                current_chunk = ""
                for sent in sentences:
                    if len(current_chunk) + len(sent) <= chunk_size:
                        current_chunk += sent
                    else:
                        if current_chunk:
                            chunks.append(current_chunk)
                        if len(sent) <= chunk_size:
                            current_chunk = sent
                        else:
                            # 句子也过长，硬切
                            for i in range(0, len(sent), chunk_size - overlap):
                                chunks.append(sent[i : i + chunk_size])
                            current_chunk = ""

    if current_chunk:
        chunks.append(current_chunk)

    return [c for c in chunks if len(c) > 20]


def generate_chunk_id(source_path: str, chunk_index: int) -> str:
    """生成确定性 chunk ID（用于去重）"""
    raw = f"{source_path}::{chunk_index}"
    return hashlib.md5(raw.encode()).hexdigest()


def collect_markdown_files(base_path: Path, province_filter: str | None = None) -> list[Path]:
    """收集所有 Markdown 文件"""
    files = []
    for f in base_path.rglob("*.md"):
        if ".obsidian" in str(f):
            continue
        if province_filter and province_filter not in str(f):
            continue
        files.append(f)
    return sorted(files)


def index_knowledge_base(
    base_path: str,
    chroma_dir: str,
    province_filter: str | None = None,
    batch_size: int = 32,
    dry_run: bool = False,
):
    """主流程：扫描 → 切分 → Embedding → 写入 Chroma"""
    import chromadb
    from chromadb.config import Settings
    from chromadb.api.types import EmbeddingFunction, Documents, Embeddings
    from agents.knowledge_base.embedding import get_embeddings_sync

    class NoOpEmbedding(EmbeddingFunction):
        """占位 embedding function，脚本手动传入 embeddings 不需要默认函数"""
        def __call__(self, texts: Documents) -> Embeddings:
            return [[0.0] * 1024 for _ in texts]

    base = Path(base_path)
    if not base.exists():
        print(f"Error: knowledge base path not found: {base_path}")
        sys.exit(1)

    files = collect_markdown_files(base, province_filter)
    print(f"Found {len(files)} markdown files")

    if dry_run:
        total_chunks = 0
        for f in files[:10]:
            text = clean_markdown(f.read_text(encoding="utf-8", errors="ignore"))
            chunks = chunk_text(text)
            total_chunks += len(chunks)
            meta = parse_metadata_from_path(f, base)
            print(f"  {meta['province']}/{meta['category']}/{meta['title'][:30]}... → {len(chunks)} chunks")
        avg = total_chunks / min(len(files), 10)
        print(f"\nEstimate: ~{int(avg * len(files))} total chunks")
        print(f"Embedding API calls: ~{int(avg * len(files) / batch_size)} batches")
        return

    # 初始化 Chroma
    client = chromadb.PersistentClient(
        path=chroma_dir,
        settings=chromadb.Settings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(
        name="policy_knowledge",
        metadata={"hnsw:space": "cosine"},
        embedding_function=NoOpEmbedding(),
    )

    existing_count = collection.count()
    print(f"Chroma collection 'policy_knowledge' has {existing_count} existing documents")

    # 批量处理
    total_indexed = 0
    batch_docs = []
    batch_ids = []
    batch_metas = []
    errors = []

    for i, file_path in enumerate(files):
        try:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            text = clean_markdown(text)
            if len(text) < 50:
                continue

            meta = parse_metadata_from_path(file_path, base)
            chunks = chunk_text(text)

            for chunk_idx, chunk in enumerate(chunks):
                # 每个 chunk 前缀加文档标题，增强检索上下文
                prefixed = f"[{meta['province']}] {meta['title']}\n\n{chunk}"

                chunk_id = generate_chunk_id(meta["source_path"], chunk_idx)
                batch_docs.append(prefixed)
                batch_ids.append(chunk_id)
                batch_metas.append({
                    "title": meta["title"][:200],
                    "province": meta["province"],
                    "category": meta["category"],
                    "publish_date": meta["publish_date"],
                    "source_path": meta["source_path"][:500],
                    "chunk_index": chunk_idx,
                })

                # 达到 batch_size 则写入
                if len(batch_docs) >= batch_size:
                    embeddings = get_embeddings_sync(batch_docs)
                    collection.upsert(
                        ids=batch_ids,
                        embeddings=embeddings,
                        documents=batch_docs,
                        metadatas=batch_metas,
                    )
                    total_indexed += len(batch_docs)
                    batch_docs, batch_ids, batch_metas = [], [], []

                    if total_indexed % 200 == 0:
                        print(f"  Progress: {total_indexed} chunks indexed, file {i+1}/{len(files)}")

        except Exception as e:
            errors.append(f"{file_path.name}: {e}")
            continue

    # 处理剩余
    if batch_docs:
        embeddings = get_embeddings_sync(batch_docs)
        collection.upsert(
            ids=batch_ids,
            embeddings=embeddings,
            documents=batch_docs,
            metadatas=batch_metas,
        )
        total_indexed += len(batch_docs)

    print(f"\nDone! Indexed {total_indexed} chunks from {len(files)} files")
    print(f"Collection total: {collection.count()} documents")
    if errors:
        print(f"Errors ({len(errors)}):")
        for e in errors[:10]:
            print(f"  - {e}")


def main():
    parser = argparse.ArgumentParser(description="知识库向量化脚本")
    parser.add_argument(
        "--input",
        default=os.getenv("KNOWLEDGE_BASE_PATH", ""),
        help="知识库 Markdown 文件根目录",
    )
    parser.add_argument(
        "--chroma-dir",
        default=os.getenv("CHROMA_PERSIST_DIR", "./data/chroma"),
        help="Chroma 持久化目录",
    )
    parser.add_argument("--province", default=None, help="只处理指定省份（如 05-山西省）")
    parser.add_argument("--batch-size", type=int, default=32, help="Embedding 批次大小")
    parser.add_argument("--dry-run", action="store_true", help="只统计不写入")
    args = parser.parse_args()

    if not args.input:
        print("Error: --input or KNOWLEDGE_BASE_PATH env required")
        sys.exit(1)

    print(f"Knowledge base: {args.input}")
    print(f"Chroma dir: {args.chroma_dir}")
    print(f"Province filter: {args.province or 'all'}")
    print(f"Batch size: {args.batch_size}")
    print()

    start = time.time()
    index_knowledge_base(
        base_path=args.input,
        chroma_dir=args.chroma_dir,
        province_filter=args.province,
        batch_size=args.batch_size,
        dry_run=args.dry_run,
    )
    elapsed = time.time() - start
    print(f"\nTotal time: {elapsed:.1f}s")


if __name__ == "__main__":
    main()
