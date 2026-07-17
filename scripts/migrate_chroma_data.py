"""
ChromaDB 数据迁移脚本: 0.3.x parquet → 1.5.9 SQLite

将旧版 chromadb 0.3.x 的 DuckDB+Parquet 格式数据迁移到新版 1.5.9 的 SQLite 格式。
不需要重新调用 embedding API，直接搬运已有的向量数据。

用法:
    python scripts/migrate_chroma_data.py
    python scripts/migrate_chroma_data.py --dry-run
    python scripts/migrate_chroma_data.py --batch-size 5000
"""

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))
load_dotenv()


def migrate(chroma_dir: str, batch_size: int = 5000, dry_run: bool = False):
    import chromadb
    import pyarrow.parquet as pq

    chroma_path = Path(chroma_dir)
    embeddings_file = chroma_path / "chroma-embeddings.parquet"
    collections_file = chroma_path / "chroma-collections.parquet"

    if not embeddings_file.exists():
        print(f"ERROR: {embeddings_file} not found")
        sys.exit(1)

    # Step 1: 读取旧 parquet 数据
    print("=" * 60)
    print("ChromaDB 数据迁移: 0.3.x parquet → 1.5.9 SQLite")
    print("=" * 60)
    print(f"\n[1/4] 读取旧版 parquet 数据: {embeddings_file}")
    print(f"       文件大小: {embeddings_file.stat().st_size / 1024 / 1024:.1f} MB")

    start = time.time()
    table = pq.read_table(str(embeddings_file))
    read_time = time.time() - start
    total_rows = table.num_rows

    print(f"       总行数: {total_rows:,}")
    print(f"       读取耗时: {read_time:.1f}s")

    # 提取各列
    ids_col = table.column("id").to_pylist()
    docs_col = table.column("document").to_pylist()
    embeddings_col = table.column("embedding").to_pylist()
    metadatas_col = table.column("metadata").to_pylist()

    # 验证 embedding 维度
    sample_dim = len(embeddings_col[0]) if embeddings_col and embeddings_col[0] else 0
    print(f"       Embedding 维度: {sample_dim}")

    if dry_run:
        print(f"\n[DRY-RUN] 将迁移 {total_rows:,} 条数据，embedding 维度 {sample_dim}")
        print("[DRY-RUN] 样本数据:")
        for i in range(min(3, total_rows)):
            meta = json.loads(metadatas_col[i]) if metadatas_col[i] else {}
            print(f"  [{i}] id={ids_col[i][:30]}... province={meta.get('province','')} title={meta.get('title','')[:40]}")
        print("\n[DRY-RUN] 结束，未写入任何数据。去掉 --dry-run 执行实际迁移。")
        return

    # Step 2: 备份旧数据
    print(f"\n[2/4] 备份旧数据...")
    backup_dir = chroma_path / "backup_0.3.x"
    if backup_dir.exists():
        print(f"       备份目录已存在，跳过: {backup_dir}")
    else:
        backup_dir.mkdir()
        for f in ["chroma-embeddings.parquet", "chroma-collections.parquet"]:
            src = chroma_path / f
            if src.exists():
                shutil.copy2(src, backup_dir / f)
        index_dir = chroma_path / "index"
        if index_dir.exists():
            shutil.copytree(index_dir, backup_dir / "index")
        print(f"       已备份到: {backup_dir}")

    # Step 3: 清空旧数据，初始化新版 chromadb
    print(f"\n[3/4] 初始化 chromadb {chromadb.__version__} 新格式库...")

    # 删除旧格式文件（但保留 backup）
    for f in ["chroma-embeddings.parquet", "chroma-collections.parquet"]:
        p = chroma_path / f
        if p.exists():
            p.unlink()
    index_dir = chroma_path / "index"
    if index_dir.exists():
        shutil.rmtree(index_dir)
    # 删除旧 sqlite（如果有空的）
    sqlite_file = chroma_path / "chroma.sqlite3"
    if sqlite_file.exists():
        sqlite_file.unlink()

    client = chromadb.PersistentClient(
        path=str(chroma_path),
        settings=chromadb.Settings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(
        name="policy_knowledge",
        metadata={"hnsw:space": "cosine"},
    )
    print(f"       Collection 'policy_knowledge' 创建完成")

    # Step 4: 批量写入
    print(f"\n[4/4] 批量写入数据 (batch_size={batch_size})...")
    write_start = time.time()
    skipped = 0
    written = 0

    for batch_start in range(0, total_rows, batch_size):
        batch_end = min(batch_start + batch_size, total_rows)

        batch_ids = []
        batch_docs = []
        batch_embeddings = []
        batch_metadatas = []

        for i in range(batch_start, batch_end):
            doc_id = ids_col[i]
            doc = docs_col[i]
            embedding = embeddings_col[i]
            meta_str = metadatas_col[i]

            # 跳过无效数据
            if not doc_id or not embedding or not doc:
                skipped += 1
                continue

            # 解析 metadata
            meta = json.loads(meta_str) if meta_str else {}

            # chromadb 1.x metadata 值必须是 str/int/float/bool
            clean_meta = {}
            for k, v in meta.items():
                if isinstance(v, (str, int, float, bool)):
                    clean_meta[k] = v
                elif v is None:
                    clean_meta[k] = ""
                else:
                    clean_meta[k] = str(v)

            batch_ids.append(doc_id)
            batch_docs.append(doc)
            batch_embeddings.append(list(embedding))
            batch_metadatas.append(clean_meta)

        if batch_ids:
            collection.add(
                ids=batch_ids,
                documents=batch_docs,
                embeddings=batch_embeddings,
                metadatas=batch_metadatas,
            )
            written += len(batch_ids)

        elapsed = time.time() - write_start
        speed = written / elapsed if elapsed > 0 else 0
        pct = written / total_rows * 100
        print(f"       进度: {written:,}/{total_rows:,} ({pct:.1f}%) | 速度: {speed:.0f} docs/s | 跳过: {skipped}", end="\r")

    write_time = time.time() - write_start
    print(f"\n\n{'=' * 60}")
    print(f"迁移完成!")
    print(f"  写入: {written:,} 条")
    print(f"  跳过: {skipped:,} 条")
    print(f"  写入耗时: {write_time:.1f}s")
    print(f"  总耗时: {time.time() - start:.1f}s")
    print(f"  新库验证: collection.count() = {collection.count():,}")
    print(f"  备份位置: {backup_dir}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ChromaDB 0.3.x → 1.5.9 数据迁移")
    parser.add_argument("--chroma-dir", default=os.getenv("CHROMA_PERSIST_DIR", "./data/chroma"))
    parser.add_argument("--batch-size", type=int, default=5000)
    parser.add_argument("--dry-run", action="store_true", help="仅预览，不写入")
    args = parser.parse_args()

    migrate(args.chroma_dir, args.batch_size, args.dry_run)
