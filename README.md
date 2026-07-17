# 缘有智网 Agent 平台

面向能源行业的 Multi-Agent 协同架构 MVP。

## 快速开始

```bash
# 1. 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 2. 安装依赖
pip install -e ".[dev,forecast]"

# 3. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 SILICONFLOW_API_KEY 和 DEEPSEEK_API_KEY

# 4. 向量化知识库（首次运行，约 30-60 分钟）
python scripts/index_knowledge_base.py --dry-run  # 先预览
python scripts/index_knowledge_base.py            # 正式执行

# 5. 启动 API 服务
python run.py
# 访问 http://localhost:8000/docs 查看 API 文档
```

## 项目结构

```
agents/          Agent 实现层（BaseAgent + 各 Agent）
api/             FastAPI 服务层
orchestrator/    LangGraph 编排层（Q3）
frontend/        Next.js 前端（Q2 W7-8）
scripts/         运维脚本
tests/           测试
```

## Agent 列表

| Agent | 状态 | 说明 |
|-------|------|------|
| 电价预测 Agent | MVP | v1 模型薄封装，96点日前电价预测 |
| 知识库 Agent | MVP | RAG 检索，7477 篇电力政策文档 |
| 策略 Agent | Q3 | LLM + Few-shot 报价建议 |

## API 端点

- `GET /api/health` — 健康检查
- `GET /api/agents` — 所有 Agent 状态
- `POST /api/workflow/run` — 触发工作流（SSE）
