# 缘有智网 Agent 平台 — 部署文档

> 最后更新: 2026-06-03

---

## 一、访问地址

| 页面 | URL |
|------|-----|
| 首页 | http://<YOUR_SERVER_IP> |
| 智能对话 | http://<YOUR_SERVER_IP>/dashboard |
| 工作流 | http://<YOUR_SERVER_IP>/dashboard/workflow |
| 知识库 | http://<YOUR_SERVER_IP>/dashboard/knowledge |
| 系统配置 | http://<YOUR_SERVER_IP>/dashboard/config |
| 可观测性 | http://<YOUR_SERVER_IP>/dashboard/observability |
| Swagger 文档 | http://<YOUR_SERVER_IP>/docs |
| 健康检查 | http://<YOUR_SERVER_IP>/api/health |
| Agent 列表 | http://<YOUR_SERVER_IP>/api/agents |

---

## 二、服务器信息

| 项目 | 值 |
|------|---|
| 云厂商 | 腾讯云 |
| 公网 IP | `<YOUR_SERVER_IP>` |
| 实例 ID | `ins-65j8e8o2` |
| 内网 IP | `10.1.0.9` |
| 系统 | Ubuntu 24.04 LTS |
| CPU/内存 | 4核 / 3.6GB |
| 磁盘 | 40GB |
| SSH 密钥 | `<YOUR_SSH_KEY_PATH>` |
| SSH 命令 | `ssh -i <YOUR_SSH_KEY_PATH> ubuntu@<YOUR_SERVER_IP>` |

---

## 三、架构

```
浏览器
  │
  ▼
http://<YOUR_SERVER_IP>:80
  │
  ▼
Nginx (80)
  │
  ├── /api/*, /docs, /openapi.json  ──►  Backend :8000 (FastAPI + Uvicorn)
  │
  └── / (其他所有路径)               ──►  Frontend :3000 (Next.js 16)
```

### 服务管理

| 服务 | systemd 单元 | 端口 | 用户 |
|------|-------------|------|------|
| 后端 API | `yuanyou-agent.service` | 8000 | ubuntu |
| 前端页面 | `yuanyou-frontend.service` | 3000 | ubuntu |
| Nginx 反代 | `nginx.service` | 80 | root |

全部已设置开机自启。

### 运维命令

```bash
# 查看服务状态
sudo systemctl status yuanyou-agent
sudo systemctl status yuanyou-frontend
sudo systemctl status nginx

# 重启服务
sudo systemctl restart yuanyou-agent
sudo systemctl restart yuanyou-frontend
sudo systemctl restart nginx

# 查看日志
sudo journalctl -u yuanyou-agent -f
sudo journalctl -u yuanyou-frontend -f
sudo tail -f /var/log/nginx/error.log
```

---

## 四、服务器目录结构

```
/opt/yuanyou-agent/
├── api/                    # FastAPI 路由
│   ├── main.py             # 应用入口 + 首页 HTML
│   ├── routes/
│   │   ├── agents.py       # Agent 注册
│   │   ├── chat.py         # 对话 SSE 端点
│   │   ├── config.py       # 配置管理
│   │   ├── health.py       # 健康检查
│   │   ├── observability.py
│   │   └── workflow.py     # 工作流端点
│   └── observability/
├── agents/
│   ├── base/               # Agent 基类 + Schema
│   ├── knowledge_base/
│   │   ├── agent.py        # RAG 检索 Agent (ChromaDB)
│   │   └── embedding.py    # BGE-M3 Embedding + Reranker
│   ├── price_forecast/
│   └── strategy/
├── orchestrator/
├── scripts/
│   └── index_knowledge_base.py   # 知识库索引脚本
├── frontend/               # Next.js 16 前端 (SSG)
│   └── .next/              # 构建产物
├── data/chroma/            # 向量数据库 (1.8GB)
├── knowledge_base-wiki/    # 知识库源文件 (Markdown, ~322MB)
├── venv/                   # Python 虚拟环境
├── .env                    # 环境变量
└── indexing.log            # 索引运行日志
```

---

## 五、本地 vs 服务器路径对照

| 内容 | 本地 (Mac) | 服务器 (Ubuntu) |
|------|-----------|----------------|
| 项目根目录 | `<PROJECT_ROOT>/yuanyou-agent-platform/` | `/opt/yuanyou-agent/` |
| 知识库源文件 | `<KNOWLEDGE_ROOT>/Mrchoubook/policy/knowledge_base-wiki/` | `/opt/yuanyou-agent/knowledge_base-wiki/` |
| ChromaDB 数据 | `./data/chroma/` | `/opt/yuanyou-agent/data/chroma/` |
| ChromaDB 版本 | 0.3.23 | 1.5.9 |
| Python | 3.13 | 3.12 |
| 访问地址 | `http://localhost:8000` | `http://<YOUR_SERVER_IP>` |

---

## 六、知识库索引

| 项目 | 本地 (macOS) | 服务器 (Ubuntu) |
|------|-------------|----------------|
| 源文件数 | 7,477 | 7,467 (部分文件路径过长被跳过) |
| chunk_size | 1024 字 | 1024 字 |
| 总 chunks | 180,798 | 111,288 |
| 索引大小 | 1.5 GB | 1.8 GB |
| 索引耗时 | 5.8 小时 | 1.7 小时 |
| ChromaDB 版本 | 0.3.23 | 1.5.9 |
| 失败文件 | 7 (API 429 限流) | 112 (API 429 限流) |

### 重建索引（服务器）

```bash
cd /opt/yuanyou-agent
source venv/bin/activate
rm -rf data/chroma/*
PYTHONUNBUFFERED=1 python3 -u scripts/index_knowledge_base.py
```

预估耗时 1.5-2 小时，期间知识库检索不可用。

---

## 七、环境变量 (.env)

```bash
# DeepSeek API (LLM 对话)
DEEPSEEK_API_KEY=sk-xxx
DEEPSEEK_BASE_URL=https://api.deepseek.com

# 硅基流动 API (Embedding + Reranker)
SILICONFLOW_API_KEY=sk-xxx
SILICONFLOW_BASE_URL=https://api.siliconflow.cn/v1
EMBEDDING_MODEL=BAAI/bge-m3
RERANKER_MODEL=BAAI/bge-reranker-v2-m3

# Chroma 向量数据库 (服务器路径)
CHROMA_PERSIST_DIR=/opt/yuanyou-agent/data/chroma

# 知识库源文件 (索引用)
KNOWLEDGE_BASE_PATH=/opt/yuanyou-agent/knowledge_base-wiki

# 电价预测模型 (未配置)
PRICE_MODEL_PATH=

# API 服务
API_HOST=0.0.0.0
API_PORT=8000
```

---

## 八、Nginx 配置

文件位置: `/etc/nginx/sites-available/yuanyou-agent`

```nginx
server {
    listen 80;
    server_name <YOUR_SERVER_IP>;

    # 后端 API + Swagger 文档
    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 300s;
        chunked_transfer_encoding on;
    }
    location /docs {
        proxy_pass http://127.0.0.1:8000/docs;
    }
    location /openapi.json {
        proxy_pass http://127.0.0.1:8000/openapi.json;
    }

    # 前端 Next.js
    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

---

## 九、systemd 服务文件

### 后端 (`/etc/systemd/system/yuanyou-agent.service`)

```ini
[Unit]
Description=缘有智网 Agent 平台
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/yuanyou-agent
ExecStart=/opt/yuanyou-agent/venv/bin/uvicorn api.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

### 前端 (`/etc/systemd/system/yuanyou-frontend.service`)

```ini
[Unit]
Description=缘有智网 Frontend
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/yuanyou-agent/frontend
ExecStart=/usr/bin/pnpm start -p 3000
Restart=always
RestartSec=3
Environment=NODE_ENV=production
Environment=PORT=3000

[Install]
WantedBy=multi-user.target
```

---

## 十、腾讯云安全组

需放行端口:

| 协议 | 端口 | 来源 | 用途 |
|------|------|------|------|
| TCP | 80 | 0.0.0.0/0 | HTTP |
| TCP | 22 | 0.0.0.0/0 | SSH |
| TCP | 443 | 0.0.0.0/0 | HTTPS (备用) |

3000 和 8000 端口不需要对外放开，Nginx 内部代理。

---

## 十一、⚠️ 本地 vs 服务器代码差异

**重要: 本地和服务器代码不完全相同，不要把服务器代码直接覆盖回本地!**

| 文件 | 本地 (Mac, 开发) | 服务器 (Ubuntu, 生产) |
|------|-----------------|---------------------|
| `frontend/src/app/dashboard/*.tsx` | `API_BASE = process.env.NEXT_PUBLIC_API_BASE \|\| "http://localhost:8000"` | `API_BASE = ""` |
| ChromaDB 版本 | 0.3.23 | 1.5.9 |
| `agent.py` ChromaDB 初始化 | `PersistentClient` (新 API) | `PersistentClient` (新 API) |

> `PersistentClient` 是唯一在两边一致的改动，ChromaDB 0.3.23 和 1.5.9 都支持。

---

## 十二、关键修改记录

针对部署做了以下代码修改:

1. **`agents/knowledge_base/agent.py`**
   - 补全 `get_embeddings` async import (原 bug 导致检索报 NameError)
   - ChromaDB 初始化改为 `PersistentClient` (适配 0.4+/1.x API)
   - `recall_k` 加 `min(recall_k, collection_count)` 保护
   - 错误信息分类展示

2. **`scripts/index_knowledge_base.py`**
   - ChromaDB 初始化改为 `PersistentClient`
   - 添加 `NoOpEmbedding` 占位类避免 ChromaDB 加载默认 SentenceTransformer
   - chunk_size 512 → 1024, overlap 64 → 128

3. **`api/main.py`**
   - 添加 `/` 根路径返回品牌首页 HTML

4. **`frontend/src/app/dashboard/*.tsx`**
   - `API_BASE` 硬编码为空字符串 `""`，走 Nginx 反向代理

---

## 十三、部署步骤（供后续参考）

```bash
# 1. 上传源码
rsync -avz --exclude='node_modules' --exclude='.venv' --exclude='.next' \
  --exclude='data/' --exclude='.git' \
  本地项目路径/ ubuntu@<YOUR_SERVER_IP>:/opt/yuanyou-agent/

# 2. 上传知识库源文件
rsync -avz 本地knowledge_base-wiki/ ubuntu@<YOUR_SERVER_IP>:/opt/yuanyou-agent/knowledge_base-wiki/

# 3. 安装依赖
ssh ubuntu@<YOUR_SERVER_IP>
cd /opt/yuanyou-agent
sudo apt install python3.12-venv nginx
python3 -m venv venv
source venv/bin/activate
pip install chromadb openai httpx python-dotenv fastapi 'uvicorn[standard]' pydantic sse-starlette

# 4. 构建前端
cd frontend
sudo npm install -g pnpm
pnpm install
pnpm build

# 5. 配置 .env、Nginx、systemd（参考上文）

# 6. 重建知识库索引
cd /opt/yuanyou-agent
source venv/bin/activate
PYTHONUNBUFFERED=1 python3 -u scripts/index_knowledge_base.py

# 7. 启动服务
sudo systemctl enable --now yuanyou-agent yuanyou-frontend nginx
```

---

## 十四、本地开发

### 本地环境

| 项目 | 值 |
|------|---|
| 操作系统 | macOS |
| 项目路径 | `<PROJECT_ROOT>/yuanyou-agent-platform/` |
| 知识库源文件 | `<KNOWLEDGE_ROOT>/Mrchoubook/policy/knowledge_base-wiki/` |
| ChromaDB 数据 | `./data/chroma/` (相对于项目根目录) |
| Python | 3.13 |
| Node.js | 系统默认 |
| ChromaDB 版本 | 0.3.23 |
| 外接硬盘 | `<EXTERNAL_DRIVE>/` (知识库和项目都在此盘上) |

### 本地访问地址

| 页面 | URL |
|------|-----|
| 后端 API | `http://localhost:8000` |
| Swagger 文档 | `http://localhost:8000/docs` |
| 健康检查 | `http://localhost:8000/api/health` |
| 前端开发服务器 | `http://localhost:3000` |

### 本地启动

```bash
# 1. 进入项目目录
cd "<PROJECT_ROOT>/yuanyou-agent-platform"

# 2. 启动后端 API (端口 8000)
python3 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload

# 3. 启动前端开发服务器 (端口 3000，可选)
cd frontend && pnpm dev
```

### 本地 vs 服务器关键差异

| 项目 | 本地 | 服务器 |
|------|------|--------|
| 访问地址 | `http://localhost:8000` | `http://<YOUR_SERVER_IP>` |
| 前端 API_BASE | `localhost:8000` | `""` (走 Nginx) |
| ChromaDB 版本 | 0.3.23 | 1.5.9 |
| Python 版本 | 3.13 | 3.12 |
| Nginx | ❌ 无需 | ✅ 反代 80→8000/3000 |
| 索引大小 | 180K chunks | 111K chunks |
| 前端启动方式 | `pnpm dev` (开发模式) | `pnpm start` (生产模式) |

> **注意**: 本地 ChromaDB 版本是 0.3.23，服务器是 1.5.9。`agent.py` 和 `index_knowledge_base.py` 已统一使用 `PersistentClient`，在两个版本均可运行。
