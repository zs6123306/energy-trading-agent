# 缘有智网 Agent 平台 — 开发者指南

> 最后更新: 2026-06-01

本文档记录项目架构、开发规范、踩坑经验和环境配置，供后续开发者（包括未来的自己）快速上手。

---

## 1. 快速开始

### 环境要求

- Python 3.12+（后端 + Agent）
- Node.js 20+（前端）
- MySQL 8.0（电价预测数据存储）
- ChromaDB（向量知识库）

### 启动命令

```bash
# 1. 启动电价预测数据服务（独立项目，端口 5001）
cd <YOUR_PRICE_MODEL_PATH>
python predict_api.py

# 2. 启动后端 API（端口 8000）
cd yuanyou-agent-platform
source .venv/bin/activate
uvicorn api.main:app --host 0.0.0.0 --port 8000

# 3. 启动前端（生产模式，端口 3000）
cd yuanyou-agent-platform/frontend
npm run build && npm run start
```

### 为什么前端必须用生产模式？

Next.js Turbopack 开发模式（`npm run dev`）的 HMR WebSocket 会拒绝非 localhost 连接（403 错误）。如果你需要从局域网其他设备访问（如通过 IP 地址演示），必须用 `npm run build && npm run start`。

---

## 2. 架构总览

### 全链路数据流

```
模型 CLI → MySQL (electricity_predictions)
                                      ↓
                              predict_api.py (:5001)
                                      ↓
用户 → 前端 (:3000) → SSE → chat.py (:8000) → PriceForecastAgent
                                      ↓              ↓
                              KnowledgeBaseAgent   DeepSeek LLM
                                      ↓
                              ChromaDB (BGE-M3 1024d)
```

### 目录结构

```
yuanyou-agent-platform/
├── api/                    # FastAPI 后端
│   ├── main.py             # 应用入口 + 路由注册
│   ├── routes/             # 路由模块
│   │   ├── agents.py       # Agent 注册表 + trace_agent 包裹
│   │   ├── chat.py         # 统一对话端点 (SSE)
│   │   ├── observability.py # 可观测性 API
│   │   ├── config.py       # 系统配置
│   │   ├── health.py       # 健康检查
│   │   └── workflow.py     # 工作流
│   └── observability/      # 可观测性模块
│       ├── collector.py    # MetricsCollector 单例
│       └── decorators.py   # trace_agent 装饰器
├── agents/                 # Agent 实现
│   ├── base/               # 基类和 Schema
│   ├── knowledge_base/     # 知识库检索 Agent (RAG)
│   └── price_forecast/     # 电价预测 Agent
├── frontend/               # Next.js 16 + Ant Design 6
│   └── src/app/dashboard/
│       ├── layout.tsx       # 侧边栏导航
│       ├── page.tsx         # 控制台（对话界面）
│       ├── PriceChart.tsx   # 电价曲线图
│       └── observability/
│           └── page.tsx     # 数据看板
└── .env.example             # 环境变量模板
```

### 组件关系

- **BaseAgent** (`agents/base/base_agent.py`)：所有 Agent 的抽象基类，定义 `invoke()` 和 `stream()` 接口
- **AgentResult** (`agents/base/schemas.py`)：Agent 调用结果的统一封装，包含 `data`、`metadata`（性能指标）、`status`、`error`
- **AgentInput**：调用入口的标准化参数（`workflow_id`、`step_id`、`params`、`context`）
- **Agent 注册表** (`api/routes/agents.py`)：单例模式管理 Agent 实例，在注册时用 `trace_agent` 装饰器自动包裹 `invoke()` 方法

---

## 3. 后端开发规范

### 3.1 SSE 流式事件协议

统一对话端点 `POST /api/chat` 返回 `text/event-stream`，事件类型按顺序：

```
thinking → chart (可选) → content...
```

| 事件类型 | 触发时机 | data 格式 |
|---------|---------|----------|
| `thinking` | Agent 调用开始/完成时 | `{"type": "thinking", "content": "..."}` |
| `chart` | 电价预测返回数据时 | `{"type": "chart", "data": {"predict_date": "...", "prices": [...], "p_base": ...}}` |
| `content` | LLM 流式生成中 | `{"type": "content", "content": "..."}` |
| `error` | 调用失败时 | `{"type": "error", "content": "..."}` |

前端通过 `ReadableStream` 逐行解析 SSE 事件（`data: {json}\n\n`）。

### 3.2 Agent 注册模式

所有 Agent 在 `api/routes/agents.py` 的 `get_agent_registry()` 中统一注册：

```python
kb_agent = KnowledgeBaseAgent()
pf_agent = PriceForecastAgent()

# 关键：用 trace_agent 装饰器包裹 invoke，自动采集指标
kb_agent.invoke = trace_agent("knowledge-base-001", "知识库检索 Agent")(kb_agent.invoke)
pf_agent.invoke = trace_agent("price-forecast-001", "电价预测 Agent")(pf_agent.invoke)
```

新增 Agent 时需遵循此模式。

### 3.3 API 端点约定

- 所有路由前缀：`/api/`
- Agent 相关：`/api/agents/`
- 工作流：`/api/workflow/`
- 配置：`/api/config/`
- 可观测性：`/api/observability`

---

## 4. 前端开发规范

### 4.1 @ant-design/charts v2 API 使用

本项目使用 **@ant-design/charts v2**（基于 G2），不是 v1。关键差异：

```tsx
// v2 正确用法（本项目）
import { Line } from "@ant-design/charts";

const config = {
  xField: "time",       // v1 叫 xField，v2 也兼容
  yField: "price",      // v1 叫 yField，v2 也兼容
  shapeField: "smooth", // v2 新增：曲线类型
  scale: { y: { domain: [0, yDomainMax] } }, // v2 style
};
<Line key={uniqueKey} {...config} />
```

**关键坑**：G2 渲染后不会随 React props 变化而重绘。必须在组件上加 `key` prop 强制卸载/重挂载：

```tsx
// 正确：data 变化时图表会重渲染
<Line key={predictDate} {...config} />

// 错误：切换日期后图表不变
<Line {...config} />
```

图表组件需要用 `dynamic()` 导入并禁用 SSR：

```tsx
const PriceChart = dynamic(() => import("./PriceChart"), { ssr: false });
```

### 4.2 电价曲线 Y 轴从 0 开始

**设计决策**：电价曲线的 Y 轴必须从 0 开始，防止视觉放大波动。

- 原因：重庆电力市场电价波动相对平稳（~17-60 元，在 ~400 元基准上下），如果 Y 轴自适应范围（如 350-450），小幅波动会被视觉放大数倍
- 后果：Y 轴从 0 开始意味着价格变化（波峰波谷差约 50 元）在 0-450 范围内仅占约 11%，视觉上接近直线——这是**有意的设计**，不是 bug
- 实现：`PriceChart.tsx` 中 `scale.y.domain: [0, yDomainMax]`

### 4.3 Ant Design 6 + Next.js 16

- 组件库版本：`antd: ^6.4.3`，图标用 `@ant-design/icons: ^6.2.3`
- Next.js 是 16.2.6，React 19.2.4
- 侧边栏导航参考 [frontend/src/app/dashboard/layout.tsx](frontend/src/app/dashboard/layout.tsx)
- 所有 dashboard 页面使用 `"use client"`（因为依赖 Ant Design 和浏览器 API）

### 4.4 本地存储

对话历史保存在 `localStorage`，key 为 `yuanyou_conversations`。策略：每次对话更新后全量写入。

---

## 5. 知识库开发规范

### 5.1 Embedding 配置

**关键坑**：ChromaDB 入库和查询必须使用**同一个 embedding function**。

- 入库脚本使用 BGE-M3（1024 维）通过硅基流动 API
- 查询时必须也用 BGE-M3（1024 维），不能使用 Chroma 默认的 MiniLM（384 维）
- 维度不匹配会导致 Chroma 报错：`dimensionality mismatch`

配置方式（`agents/knowledge_base/embedding.py`）：

```python
from openai import OpenAI
client = OpenAI(
    api_key=os.getenv("SILICONFLOW_API_KEY"),
    base_url=os.getenv("SILICONFLOW_BASE_URL"),
)
# 调用 BGE-M3 模型
response = client.embeddings.create(
    model="BAAI/bge-m3",
    input=[text],
)
```

### 5.2 批处理向量化

知识库文档向量化流程：
1. 分省处理，支持断点续传（checkpoint file 记录已处理文档）
2. Python 脚本优先于 bash（更好的错误处理和可移植性）
3. 向量数据存储在 `CHROMA_PERSIST_DIR`（默认 `./data/chroma`）

### 5.3 RAG Pipeline

```
用户 Query → BGE-M3 Embedding → Chroma 向量检索 (recall_k=top_k*3)
    → BGE-Reranker 重排序 → 返回 top_k 结果 → DeepSeek LLM 生成回答
```

- 多召回策略：`recall_k = max(top_k * 3, 15)`，确保 reranker 有足够候选
- Reranker 失败时自动降级为原始排序
- 支持 province/category 过滤

---

## 6. 可观测性体系

### 6.1 MetricsCollector 单例

线程安全的 in-memory 指标采集器（`api/observability/collector.py`）：

- `_traces`: `deque(maxlen=200)` — 最近 200 条 trace
- `_errors`: `deque(maxlen=50)` — 最近 50 条错误
- `_request_log`: `deque(maxlen=500)` — 最近 500 条请求日志
- `_agent_stats`: `dict[str, AgentStats]` — 每 Agent 的聚合统计
- `_hot_queries`: `Counter` — 热门查询统计

### 6.2 Agent 状态三态模型

| 状态 | 触发条件 | 指示灯颜色 |
|------|---------|-----------|
| **空闲** | 就绪、无错误 | 绿色 `#52c41a` |
| **运行中** | `is_running=true` 或距上次完成 < 3 秒 | 蓝色 `#1677ff` |
| **离线** | `total_errors > 0` | 红色 `#ff4d4f` |

**关键设计**：`running_until` 最小保持时间。

问题：Agent 调用完成很快（如 42ms），而看板 2 秒轮询一次，中间会漏掉"运行中"状态。

解决方案：`AgentStats` 有 `running_until` 字段。当请求完成时，`record_trace()` 自动设置 `stats.running_until = time.time() + 3`，保证"运行中"状态至少显示 3 秒，确保轮询能捕获到。

```python
# collector.py - AgentStats
is_running: bool = False
running_until: float = 0  # "运行中"状态最少持续到的时间戳

# collector.py - get_snapshot() 中的状态判定
if stats.is_running or (stats.running_until > 0 and now < stats.running_until):
    health = "运行中"
elif stats.total_errors > 0:
    health = "离线"
else:
    health = "空闲"
```

### 6.3 trace_agent 装饰器

自动包裹 `Agent.invoke()`，采集每次调用的执行信息。节点耗时从 `AgentResult.metadata` 提取：

```python
TIMING_KEY_MAP = {
    "query_embedding_time_ms": "向量嵌入",
    "retrieval_time_ms": "向量检索",
    "rerank_time_ms": "重排序",
    "llm_time_ms": "LLM推理",
    "total_time_ms": "总耗时",
}
```

Agent 需要在 `invoke()` 中往 `metadata` 写入对应 key 的耗时值，看板瀑布图就能自动展示。

### 6.4 前端数据看板

4 个区块布局：Agent 状态卡片 → 执行路径可视化（Steps + 瀑布图）→ 服务统计指标（Line/Pie/Column/Bar）→ 实时运行指标（错误率 SVG 环形图 + 并发连接数 + 请求日志）

轮询间隔 2 秒（后端 error_rate 不高于 5% 时保持此频率）。

---

## 7. 电价预测系统

### 7.1 服务依赖

电价预测是一个**独立服务**，不在本项目内：

- 位置：`<YOUR_PRICE_MODEL_PATH>/`
- 入口：`predict_api.py`（FastAPI，端口 5001）
- 数据库：MySQL `electricity_prediction` 库，表 `electricity_predictions`
- 数据量：每天 96 个数据点（15 分钟间隔），format `price_HHMM`（如 `price_0030`）

### 7.2 Agent 调用链

```
PriceForecastAgent.invoke(target_date="2026-05-24")
  → GET http://127.0.0.1:5001/predict-api/predict?date_str=2026-05-24
    → MySQL: SELECT * FROM electricity_predictions WHERE predict_date='2026-05-24'
      → 若无该日数据，fallback 返回最新可用预测
```

### 7.3 日期提取逻辑

`chat.py` 中的 `_run_price_agent()` 从用户消息中智能提取日期：

1. YYYY-MM-DD 格式
2. 中文格式（X月Y日/X月Y号）
3. 关键词（今日/今天/明日/明天/后天）
4. 兜底：明天（`date.today() + 1 day`）

### 7.4 LLM 提示关键规则

系统提示中包含日期差异处理指令：

> 重要：如果参考数据中标注了预测日期与用户询问的日期不同，请在第一句话就明确告知用户'当前展示的是 X 日的预测数据，Y 日的数据尚未生成'。

这样即使预测服务返回了 fallback 数据，用户也能明确知道日期不匹配。

### 7.5 V1.0 预测逻辑要点

- **相对峰值溢价**：保持日内曲线形态，不搞绝对加价
- **价格天花板**：历史 P99 价格代替硬编码 1500 元/MWh
- **混合权重**：`w_physical`（物理模型权重）+ `w_ml`（机器学习模型权重）
- **零价判定**：`zero_level` 判断负电价/零电价时段

---

## 8. 踩坑记录 (Gotchas)

### 8.1 G2 图表不随 props 更新

- **现象**：切换日期后，电价曲线图不变
- **根因**：@ant-design/charts v2 底层 G2 引擎在首次渲染后不跟踪 React props 变化
- **解决**：给图表组件加 `key` prop（如 `key={predictDate}`），强制 React 卸载旧图表、挂载新图表
- **文件**：[frontend/src/app/dashboard/PriceChart.tsx:72](frontend/src/app/dashboard/PriceChart.tsx#L72)

### 8.2 快速请求的"运行中"状态不可见

- **现象**：Agent 调用完成只需 42ms，但看板 2 秒轮询一次，轮询时状态已变回"空闲"
- **根因**：状态流转速度远快于采样频率
- **解决**：`running_until` 最小保持 3 秒，确保轮询能捕获到状态变化
- **文件**：[api/observability/collector.py](api/observability/collector.py) → `AgentStats.running_until`

### 8.3 ChromaDB 维度不匹配

- **现象**：查询向量时 Chroma 报错 `dimensionality mismatch`（期望 1024，收到 384）
- **根因**：入库使用 BGE-M3 (1024d)，查询时 Chroma 默认使用 MiniLM (384d)
- **解决**：查询时也必须通过硅基流动 API 调用 BGE-M3 模型
- **文件**：[agents/knowledge_base/agent.py:53](agents/knowledge_base/agent.py#L53)

### 8.4 Next.js 开发模式 HMR 拒绝外部连接

- **现象**：局域网设备访问 `http://192.168.x.x:3000` 时 WebSocket 连接失败（403）
- **根因**：Turbopack HMR WebSocket 仅允许 localhost 连接
- **解决**：演示/远程访问时使用 `npm run build && npm run start` 生产模式
- **注意**：生产模式下代码修改需要重新 build

### 8.5 电价预测 fallback 日期混淆

- **现象**：用户查询 5月24日 数据，看到的是 5月27日 的曲线
- **根因**：数据库只存到 5月27日，查询 5月24日 时 fallback 返回最新数据（5月27日），但前端图表没标记日期
- **解决**：
  1. 后端在 context 中明确标注 `_note: "注意：以上为 X 日的预测数据（最新可用）"`
  2. 系统提示要求 LLM 第一句话就告知日期差异
  3. 图表标题显示 `predictDate`，加 `key` prop 确保切换
- **文件**：[api/routes/chat.py:162-165](api/routes/chat.py#L162-L165)

### 8.6 TypeScript 属性名大小写问题

- **现象**：`npm run build` 报 TypeScript 错误，属性不存在
- **根因**：API 返回 snake_case（`concurrent_connections`），TypeScript interface 用 camelCase（`concurrentConnections`）解构
- **解决**：确保 TypeScript interface 属性名和 API 返回的 key 一致

### 8.7 Predict API 独立服务未启动

- **现象**：电价预测 Agent 所有调用都失败
- **根因**：`predict_api.py` 是独立的 FastAPI 服务（端口 5001），需要单独启动
- **解决**：`cd v1 && python predict_api.py`（需确保 MySQL 可连接）

---

## 9. 环境配置参考

### .env 模板

参考 [.env.example](.env.example)：

```bash
# DeepSeek API (LLM)
DEEPSEEK_API_KEY=sk-xxx
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1

# 硅基流动 API (Embedding: BGE-M3)
SILICONFLOW_API_KEY=sk-xxx
SILICONFLOW_BASE_URL=https://api.siliconflow.cn/v1

# Chroma 向量数据库
CHROMA_PERSIST_DIR=./data/chroma

# 知识库路径
KNOWLEDGE_BASE_PATH=<YOUR_KNOWLEDGE_BASE_PATH>

# 电价预测模型路径
PRICE_MODEL_PATH=<YOUR_PRICE_MODEL_PATH>

# API 服务
API_HOST=0.0.0.0
API_PORT=8000
```

### 端口分配

| 端口 | 服务 | 技术栈 |
|------|------|--------|
| 3000 | 前端 | Next.js 16 |
| 8000 | 后端 API | FastAPI |
| 5001 | 电价预测数据服务 | FastAPI (独立项目) |
| 3306 | MySQL | 电价预测数据存储 |

---

## 10. 本文档未覆盖的内容

以下内容对应的详细文档在其他位置：

- **V1.0 预测模型原理**：参见 `<YOUR_PRICE_MODEL_PATH>/` 下的项目文档
- **知识库原始文件**：参见 `KNOWLEDGE_BASE_PATH` 指定路径
- **前端组件详细 API**：参见 `node_modules/next/dist/docs/` 和 [Ant Design 官方文档](https://ant.design/components/overview-cn)
