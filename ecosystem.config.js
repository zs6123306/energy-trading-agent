// /root/yuanyou-agent-platform/ecosystem.config.js
module.exports = {
  apps: [
    {
      name: "yuanyou-backend",
      cwd: "/root/yuanyou-agent-platform",
      script: "run.py",
      interpreter: "python3",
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
