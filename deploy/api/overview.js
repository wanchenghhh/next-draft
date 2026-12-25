// GET /api/overview
// 线上演示版没有连接本地 MySQL，这里直接返回从本地库导出的快照数据（data/overview.json）。
// 快照由本地服务 http://127.0.0.1:8001/api/overview 生成，字段与本地版完全一致。
const snapshot = require('../data/overview.json');

module.exports = function handler(req, res) {
  res.setHeader('Cache-Control', 'public, s-maxage=300, stale-while-revalidate=600');
  res.status(200).json(snapshot);
};
