"""
FastAPI 应用入口
"""

import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

app = FastAPI(
    title="缘有智网 Agent 平台",
    version="0.1.0",
    description="面向能源行业的 Multi-Agent 协同架构",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    from fastapi.responses import HTMLResponse
    return HTMLResponse("""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>缘有智网 Agent 平台</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: linear-gradient(135deg, #0EA5E9 0%, #10B981 100%); min-height: 100vh;
  display: flex; align-items: center; justify-content: center; color: #fff; }
.card { background: rgba(255,255,255,0.12); backdrop-filter: blur(20px);
  border-radius: 20px; padding: 48px; max-width: 560px; width: 90%;
  box-shadow: 0 20px 60px rgba(0,0,0,0.15); text-align: center; }
h1 { font-size: 2rem; margin-bottom: 8px; font-weight: 700; }
.sub { opacity: 0.8; margin-bottom: 32px; font-size: 0.95rem; }
.status { display: inline-flex; align-items: center; gap: 8px; background: rgba(255,255,255,0.15);
  padding: 8px 20px; border-radius: 20px; margin-bottom: 32px; }
.dot { width: 8px; height: 8px; background: #10B981; border-radius: 50%; animation: pulse 2s infinite; }
@keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.3; } }
.links { display: flex; flex-wrap: wrap; gap: 12px; justify-content: center; }
.links a { background: rgba(255,255,255,0.15); color: #fff; text-decoration: none;
  padding: 10px 24px; border-radius: 10px; font-size: 0.9rem; transition: .2s; }
.links a:hover { background: rgba(255,255,255,0.28); }
</style>
</head>
<body>
<div class="card">
<h1>缘有智网</h1>
<p class="sub">面向能源行业的 Multi-Agent 协同平台</p>
<div class="status"><span class="dot"></span> 服务运行中</div>
<div class="links">
<a href="/api/agents">Agent 列表</a>
<a href="/api/health">健康检查</a>
<a href="/docs">API 文档</a>
<a href="/api/observability">可观测性</a>
</div>
</div>
</body>
</html>""")


from api.routes import agents, chat, config, feedback, health, observability, workflow  # noqa: E402

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(agents.router, prefix="/api/agents", tags=["agents"])
app.include_router(chat.router, prefix="/api", tags=["chat"])
app.include_router(feedback.router, prefix="/api", tags=["feedback"])
app.include_router(workflow.router, prefix="/api/workflow", tags=["workflow"])
app.include_router(config.router, prefix="/api/config", tags=["config"])
app.include_router(observability.router, prefix="/api", tags=["observability"])
