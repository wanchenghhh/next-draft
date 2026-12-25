// POST /api/chat
// 线上版与本地版行为一致：把问题以流式方式转发给 Dify 工作流，并把 SSE 原样流回浏览器。
//
// 两种运行状态：
// 1) 在 Vercel 项目里配置了环境变量 DIFY_BASE_URL（公网可访问的 Dify 地址）与 DIFY_APP_API_KEY：
//    正常透传 Dify 的 /v1/chat-messages 流式回答。
// 2) 未配置（默认）：本地 Dify 只跑在你自己的电脑上，Vercel 云端访问不到 127.0.0.1，
//    因此返回 503 + 明确说明，前端会把它显示为一条提示，不会假装回答。
module.exports = async function handler(req, res) {
  if (req.method !== 'POST') {
    res.status(405).json({ error: '只支持 POST' });
    return;
  }

  const base = (process.env.DIFY_BASE_URL || '').trim().replace(/\/+$/, '');
  const key = (process.env.DIFY_APP_API_KEY || '').trim();
  if (!base || !key) {
    res.status(503).json({
      error:
        '当前是 Vercel 线上演示版：总览数据来自本地数据库导出的快照，产品汇报可以正常查看；' +
        '「问 AI」需要连接 Dify 工作流，而本地 Dify 与 MySQL 只运行在你自己的电脑上，云端访问不到。' +
        '请在本地运行 03-项目代码/启动下一稿.bat 体验完整问答；' +
        '或在 Vercel 项目设置里配置 DIFY_BASE_URL（公网可访问的 Dify 地址）和 DIFY_APP_API_KEY 后重新部署。',
    });
    return;
  }

  let body = req.body;
  if (!body || typeof body === 'string') {
    try { body = JSON.parse(body || '{}'); } catch (e) { body = {}; }
  }
  const query = String((body && body.query) || '').trim();
  if (!query) {
    res.status(400).json({ error: '问题不能为空' });
    return;
  }

  try {
    const upstream = await fetch(base + '/v1/chat-messages', {
      method: 'POST',
      headers: {
        Authorization: 'Bearer ' + key,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ inputs: {}, query, response_mode: 'streaming', user: 'web-reader' }),
    });

    if (!upstream.ok || !upstream.body) {
      const detail = await upstream.text().catch(() => '');
      res.status(502).json({ error: 'Dify 返回错误（' + upstream.status + '）：' + detail.slice(0, 200) });
      return;
    }

    res.writeHead(200, {
      'Content-Type': 'text/event-stream; charset=utf-8',
      'Cache-Control': 'no-cache, no-transform',
      'Connection': 'keep-alive',
      'X-Accel-Buffering': 'no',
    });
    const reader = upstream.body.getReader();
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      res.write(Buffer.from(value));
    }
    res.end();
  } catch (e) {
    if (!res.headersSent) {
      res.status(502).json({ error: '连接 Dify 失败：' + (e && e.message ? e.message : String(e)) });
    } else {
      res.end();
    }
  }
};
