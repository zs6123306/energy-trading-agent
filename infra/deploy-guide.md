# 缘有智网 Agent 平台 — 腾讯云部署配置

> 服务器: <YOUR_SERVER_IP>
> 前端: Next.js 16 (端口 3000)
> 后端: FastAPI + Uvicorn (端口 8000)
> 反向代理: Nginx (端口 80)

---

## 1. 安装依赖

```bash
# Node.js 20+
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs

# pnpm
npm install -g pnpm

# PM2 进程守护
npm install -g pm2

# Nginx
sudo apt-get install -y nginx

# Python 依赖（如果还没装）
pip install -r requirements.txt
```

---

## 2. 构建前端

```bash
cd /root/yuanyou-agent-platform/frontend

# 安装依赖
pnpm install

# 构建生产版本
pnpm build
```

---

## 3. PM2 进程管理配置

在项目根目录创建 `ecosystem.config.js`:

```javascript
// /root/yuanyou-agent-platform/ecosystem.config.js
module.exports = {
  apps: [
    {
      name: "yuanyou-backend",
      cwd: "/root/yuanyou-agent-platform",
      script: "run.py",
      interpreter: "python3",
      args: "",
      env: {
        PORT: 8000,
      },
    },
    {
      name: "yuanyou-frontend",
      cwd: "/root/yuanyou-agent-platform/frontend",
      script: "node_modules/.bin/next",
      args: "start -p 3000",
      env: {
        NODE_ENV: "production",
        PORT: 3000,
      },
    },
  ],
};
```

启动服务:

```bash
cd /root/yuanyou-agent-platform
pm2 start ecosystem.config.js
pm2 save
pm2 startup  # 开机自启
```

---

## 4. Nginx 反向代理配置

```nginx
# /etc/nginx/sites-available/yuanyou-agent
server {
    listen 80;
    server_name <YOUR_SERVER_IP>;

    # 前端页面 - 所有请求默认走前端
    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
    }

    # 后端 API - /api 路径走后端
    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # SSE 流式响应支持
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 300s;
        chunked_transfer_encoding on;
    }

    # FastAPI Swagger 文档
    location /docs {
        proxy_pass http://127.0.0.1:8000/docs;
        proxy_set_header Host $host;
    }

    location /openapi.json {
        proxy_pass http://127.0.0.1:8000/openapi.json;
        proxy_set_header Host $host;
    }
}
```

启用配置:

```bash
sudo ln -sf /etc/nginx/sites-available/yuanyou-agent /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx
```

---

## 5. 前端环境变量

在前端目录创建 `.env.production`:

```bash
# /root/yuanyou-agent-platform/frontend/.env.production
NEXT_PUBLIC_API_URL=http://<YOUR_SERVER_IP>/api
```

如果前端代码里直接请求 `/api/xxx`（相对路径），则不需要这个文件，Nginx 会自动代理。

---

## 6. 一键部署脚本

```bash
#!/bin/bash
# /root/yuanyou-agent-platform/deploy.sh

set -e

echo "=== 缘有智网 Agent 平台部署 ==="

cd /root/yuanyou-agent-platform

echo "[1/4] 更新代码..."
git pull origin main

echo "[2/4] 构建前端..."
cd frontend
pnpm install --frozen-lockfile
pnpm build
cd ..

echo "[3/4] 重启服务..."
pm2 restart all

echo "[4/4] 重载 Nginx..."
sudo nginx -t && sudo systemctl reload nginx

echo "=== 部署完成 ==="
echo "前端: http://<YOUR_SERVER_IP>"
echo "API:  http://<YOUR_SERVER_IP>/api"
echo "文档: http://<YOUR_SERVER_IP>/docs"
```

```bash
chmod +x deploy.sh
```

---

## 7. 常用运维命令

```bash
# 查看服务状态
pm2 status

# 查看日志
pm2 logs yuanyou-frontend
pm2 logs yuanyou-backend

# 重启单个服务
pm2 restart yuanyou-frontend
pm2 restart yuanyou-backend

# 查看 Nginx 错误日志
tail -f /var/log/nginx/error.log
```

---

## 8. 腾讯云安全组

确保以下端口已开放:

| 端口 | 协议 | 用途 |
|------|------|------|
| 80   | TCP  | HTTP 访问 |
| 443  | TCP  | HTTPS（如后续配置 SSL） |

3000 和 8000 端口不需要对外开放，Nginx 会在内部代理。

---

## 排查顺序

如果访问仍有问题：

1. `pm2 status` — 确认两个服务都是 online 状态
2. `curl http://127.0.0.1:3000` — 前端是否正常响应
3. `curl http://127.0.0.1:8000/api/health` — 后端是否正常
4. `sudo nginx -t` — Nginx 配置是否有语法错误
5. `pm2 logs` — 查看具体报错
