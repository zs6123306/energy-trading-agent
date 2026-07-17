#!/bin/bash
# 知识库全量向量化 - 分省批处理脚本 (断点续传)
# 用法: bash scripts/batch_index_all.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# 省份列表 (按文件数排序，优先跑小的快速积累进度)
PROVINCES=(
  "32-西藏"
  "31-深圳市"
  "29-天津市"
  "14-重庆市"
  "18-甘肃省"
  "19-青海省"
  "22-黑龙江省"
  "21-吉林省"
  "08-河南省"
  "12-福建省"
  "11-江西省"
  "25-宁夏"
  "09-湖北省"
  "27-海南省"
  "16-贵州省"
  "13-四川省"
  "10-湖南省"
  "30-上海市"
  "23-内蒙古"
  "07-河北省"
  "20-辽宁省"
  "06-安徽省"
  "03-江苏省"
  "15-云南省"
  "02-浙江省"
  "17-陕西省"
  "28-北京市"
  "90-区域市场"
  "24-新疆"
  "26-广西"
  "01-广东省"
  "91-培训材料"
  "05-山西省"
  "00-全国"
  "其他文件"
)

CHECKPOINT_FILE="$PROJECT_DIR/data/chroma/.batch_checkpoint"
mkdir -p "$PROJECT_DIR/data/chroma"

# 已完成的省份 (跳过 04-山东省)
declare -A DONE
if [ -f "$CHECKPOINT_FILE" ]; then
  while IFS= read -r line; do
    DONE["$line"]=1
  done < "$CHECKPOINT_FILE"
fi
DONE["04-山东省"]=1  # 已处理

TOTAL=${#PROVINCES[@]}
CURRENT=0
START_TIME=$(date +%s)

echo "========================================"
echo "知识库全量向量化 - 分省批处理"
echo "开始时间: $(date)"
echo "省份总数: $TOTAL"
echo "========================================"
echo ""

for province in "${PROVINCES[@]}"; do
  CURRENT=$((CURRENT + 1))

  if [ -n "${DONE[$province]}" ]; then
    echo "[$CURRENT/$TOTAL] ⏭ 跳过 $province (已完成)"
    continue
  fi

  PROVINCE_START=$(date +%s)
  echo "[$CURRENT/$TOTAL] ▶  开始 $province ... ($(date))"

  python scripts/index_knowledge_base.py --province "$province" --batch-size 32

  PROVINCE_END=$(date +%s)
  DURATION=$((PROVINCE_END - PROVINCE_START))
  echo ""
  echo "[$CURRENT/$TOTAL] ✅ 完成 $province (耗时 ${DURATION}s)"
  echo ""

  # 写 checkpoint
  echo "$province" >> "$CHECKPOINT_FILE"
done

END_TIME=$(date +%s)
TOTAL_DURATION=$((END_TIME - START_TIME))
HOURS=$((TOTAL_DURATION / 3600))
MINUTES=$(((TOTAL_DURATION % 3600) / 60))

echo ""
echo "========================================"
echo "全量向量化完成!"
echo "结束时间: $(date)"
echo "总耗时: ${HOURS}h ${MINUTES}m"
echo "========================================"
