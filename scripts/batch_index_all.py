"""
知识库全量向量化 - 分省批处理 (断点续传)
用法: python scripts/batch_index_all.py
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

# 省份列表 (按文件数排序，优先跑小的快速积累进度)
PROVINCES = [
    "32-西藏", "31-深圳市", "29-天津市", "14-重庆市",
    "18-甘肃省", "19-青海省", "22-黑龙江省", "21-吉林省",
    "08-河南省", "12-福建省", "11-江西省", "25-宁夏",
    "09-湖北省", "27-海南省", "16-贵州省", "13-四川省",
    "10-湖南省", "30-上海市", "23-内蒙古", "07-河北省",
    "20-辽宁省", "06-安徽省", "03-江苏省", "15-云南省",
    "02-浙江省", "17-陕西省", "28-北京市", "90-区域市场",
    "24-新疆", "26-广西", "01-广东省", "91-培训材料",
    "05-山西省", "00-全国", "其他文件",
]

CHECKPOINT_FILE = Path("data/chroma/.batch_checkpoint")
CHECKPOINT_FILE.parent.mkdir(parents=True, exist_ok=True)


def load_completed():
    completed = set()
    if CHECKPOINT_FILE.exists():
        for line in CHECKPOINT_FILE.read_text().splitlines():
            completed.add(line.strip())
    completed.add("04-山东省")  # 已处理
    return completed


def main():
    from index_knowledge_base import index_knowledge_base

    completed = load_completed()
    total = len(PROVINCES)
    start_time = time.time()

    print("=" * 50)
    print("知识库全量向量化 - 分省批处理")
    print(f"开始时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"省份总数: {total}")
    print(f"已完成: {len(completed)}")
    print("=" * 50)
    print()

    base_path = None
    chroma_dir = None

    for idx, province in enumerate(PROVINCES, 1):
        if province in completed:
            print(f"[{idx}/{total}] ⏭ 跳过 {province} (已完成)")
            continue

        province_start = time.time()
        print(f"[{idx}/{total}] ▶  开始 {province} ... ({time.strftime('%H:%M:%S')})")

        try:
            from dotenv import load_dotenv
            import os
            load_dotenv()

            if base_path is None:
                base_path = os.getenv("KNOWLEDGE_BASE_PATH", "")
                chroma_dir = os.getenv("CHROMA_PERSIST_DIR", "./data/chroma")

            index_knowledge_base(
                base_path=base_path,
                chroma_dir=chroma_dir,
                province_filter=province,
                batch_size=32,
                dry_run=False,
            )
        except Exception as e:
            print(f"  ✗ 错误: {e}")
            import traceback
            traceback.print_exc()
            print(f"  继续下一个省份...")
            continue

        elapsed = time.time() - province_start
        print(f"[{idx}/{total}] ✅ 完成 {province} (耗时 {elapsed:.0f}s)")
        print()

        # checkpoint
        with open(CHECKPOINT_FILE, "a") as f:
            f.write(f"{province}\n")
        completed.add(province)

    total_elapsed = time.time() - start_time
    h = int(total_elapsed // 3600)
    m = int((total_elapsed % 3600) // 60)

    print("=" * 50)
    print("全量向量化完成!")
    print(f"结束时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"总耗时: {h}h {m}m")
    print("=" * 50)


if __name__ == "__main__":
    main()
