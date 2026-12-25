# 下一稿 · Vercel 线上演示版

这个目录是给 Vercel 用的独立部署包（项目根目录 = `deploy/`），不改动本地版 `03-项目代码/`。

## 它能做什么、不能做什么

| 能力 | 线上演示版 | 本地版 |
|---|---|---|
| 复盘总览（KPI、趋势、选题对比、平台占比、内容体检） | ✅ 用 `data/overview.json` 快照（从本地 MySQL 导出） | ✅ 实时查 MySQL |
| 产品汇报 `/deck` | ✅ 静态页 `public/deck.html` | ✅ 读取 `01-prd文档/下一稿_产品汇报_编辑部版.html` |
| 问 AI `/api/chat` | ⚠️ 默认未接入（本地 Dify 在 127.0.0.1，云端访问不到）；配置公网 Dify 后可用 | ✅ 代理本地 Dify，SSE 流式 |

## 为什么「问 AI」线上默认不可用

本地版的链路是：浏览器 → `web_server.py` → `http://127.0.0.1/v1/chat-messages`（本机 Docker 里的 Dify）→ MySQL（本机 3306）。
Vercel 的 Serverless Function 跑在云端，`127.0.0.1` 指向的是 Vercel 自己的机器，所以访问不到你电脑上的 Dify 和 MySQL。
因此线上版做了两件事：

1. `/api/overview` 直接返回本地导出的总览快照（模拟数据，2026-11-23 ~ 2026-12-22）；
2. `/api/chat` 在未配置 Dify 时返回 503 + 明确提示，不会伪造回答。

如果以后想让线上也能问 AI：把 Dify 部署到公网（或做内网穿透拿到公网地址），然后在 Vercel 项目设置 → Environment Variables 添加：

- `DIFY_BASE_URL`：公网可访问的 Dify 地址（如 `https://dify.example.com`）
- `DIFY_APP_API_KEY`：Dify 应用「访问 API」里的密钥

无需改代码，`api/chat.js` 会自动走流式透传。

## 文件说明

```
deploy/
├─ vercel.json          # 重写 /deck、/ppt → /deck.html；chat 函数最长 60s
├─ public/
│  ├─ index.html        # 复制自 03-项目代码/web/index.html
│  └─ deck.html         # 复制自 01-prd文档/下一稿_产品汇报_编辑部版.html
├─ api/
│  ├─ overview.js       # GET /api/overview → data/overview.json
│  └─ chat.js           # POST /api/chat → 配置了 Dify 则透传 SSE，否则 503 提示
└─ data/
   └─ overview.json     # 总览快照（由本地 http://127.0.0.1:8001/api/overview 生成）
```

## 更新快照 / 同步前端后重新部署

```bash
# 1) 同步前端与汇报页（在项目根目录执行）
cp 03-项目代码/web/index.html deploy/public/index.html
cp "01-prd文档/下一稿_产品汇报_编辑部版.html" deploy/public/deck.html

# 2) 刷新总览快照（需要本地服务已启动，且 MySQL 有数据）
curl -s http://127.0.0.1:8001/api/overview -o deploy/data/overview.json

# 3) 部署到 Vercel 生产环境
cd deploy && npx vercel deploy --prod
```
