#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
下一稿 - 前端本地服务

作用：
1. 提供网页：GET /  ->  web/index.html；GET /deck ->  ../01-prd文档/下一稿_产品汇报_编辑部版.html（翻页汇报）
2. 转发提问：POST /api/chat  <- {"query": "..."}  ->  以流式方式转发给 Dify，并把结果原样流回网页
   （Dify 访问密钥只保存在本服务，不写进网页）
3. 提供总览数据：GET /api/overview  ->  用只读账号查询 MySQL，算出总览页需要的数字

依赖：Python 标准库 + pymysql
配置：同目录 web_server.env（Dify 地址与访问密钥、端口）、sql_api.env（数据库只读账号）
启动：python web_server.py   然后浏览器打开 http://127.0.0.1:8001
"""

import datetime
import decimal
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pymysql

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)
WEB_DIR = os.path.join(BASE_DIR, "web")
DECK_FILE = os.path.join(PROJECT_ROOT, "01-prd文档", "下一稿_产品汇报_编辑部版.html")
CHAT_USER = "web-reader"


def load_env_file(path):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v


load_env_file(os.path.join(BASE_DIR, "sql_api.env"))
load_env_file(os.path.join(BASE_DIR, "web_server.env"))

DIFY_BASE_URL = os.getenv("DIFY_BASE_URL", "http://127.0.0.1").rstrip("/")
DIFY_APP_API_KEY = os.getenv("DIFY_APP_API_KEY", "")
# 监听地址：0.0.0.0 允许同一局域网的其他设备访问；只想本机访问时改成 127.0.0.1
WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0").strip() or "0.0.0.0"
PORT = int(os.getenv("WEB_PORT", "8001"))

DB_CONFIG = dict(
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "3306")),
    user=os.getenv("DB_USER", "dify_reader"),
    password=os.getenv("DB_PASSWORD", ""),
    database=os.getenv("DB_NAME", "self_media_analytics"),
    charset="utf8mb4",
    connect_timeout=5,
    read_timeout=20,
    cursorclass=pymysql.cursors.DictCursor,
)

# 每条都是固定写死的只读查询
OVERVIEW_SQL = {
    "range": "SELECT MIN(stat_date) AS start_date, MAX(stat_date) AS end_date, COUNT(DISTINCT content_id) AS contents FROM content_metrics_daily LIMIT 1",
    "totals": "SELECT SUM(impressions) AS impressions, SUM(views) AS views, SUM(new_followers) AS followers, SUM(views * completion_rate) AS completed FROM content_metrics_daily LIMIT 1",
    "leads": "SELECT SUM(leads) AS leads, SUM(revenue) AS revenue FROM content_conversions LIMIT 1",
    "daily": "SELECT stat_date AS d, SUM(views) AS views, SUM(new_followers) AS followers FROM content_metrics_daily GROUP BY stat_date ORDER BY stat_date LIMIT 100",
    "topics": """SELECT c.topic_tag AS topic, SUM(m.views) AS views, ROUND(SUM(m.favorites) / NULLIF(SUM(m.views), 0) * 100, 2) AS save_rate,
                ROUND(SUM(m.new_followers) / NULLIF(SUM(m.views), 0) * 100, 2) AS fol_rate,
                ROUND(SUM(k.leads) / NULLIF(SUM(m.views), 0) * 100, 2) AS lead_rate, SUM(k.leads) AS leads
                FROM contents c
                JOIN content_metrics_daily m ON m.content_id = c.content_id
                LEFT JOIN content_conversions k ON k.content_id = m.content_id AND k.stat_date = m.stat_date
                GROUP BY c.topic_tag ORDER BY leads DESC LIMIT 20""",
    "platforms": """SELECT a.platform AS platform, SUM(k.leads) AS leads, SUM(m.views) AS views
                    FROM contents c
                    JOIN accounts a ON a.account_id = c.account_id
                    JOIN content_metrics_daily m ON m.content_id = c.content_id
                    LEFT JOIN content_conversions k ON k.content_id = m.content_id AND k.stat_date = m.stat_date
                    GROUP BY a.platform ORDER BY leads DESC LIMIT 20""",
    "top_contents": """SELECT c.content_id AS id, a.platform AS platform, c.title AS title, c.topic_tag AS topic,
                       SUM(m.impressions) AS imp, SUM(m.views) AS views, SUM(m.new_followers) AS fol,
                       ROUND(AVG(m.completion_rate) * 100, 2) AS avg_comp, SUM(k.leads) AS leads
                       FROM contents c
                       JOIN accounts a ON a.account_id = c.account_id
                       JOIN content_metrics_daily m ON m.content_id = c.content_id
                       LEFT JOIN content_conversions k ON k.content_id = m.content_id AND k.stat_date = m.stat_date
                       GROUP BY c.content_id, a.platform, c.title, c.topic_tag
                       ORDER BY views DESC LIMIT 10""",
    "alerts": """SELECT c.content_id AS id, SUM(m.impressions) AS imp, SUM(m.new_followers) AS fol
                 FROM contents c
                 JOIN content_metrics_daily m ON m.content_id = c.content_id
                 GROUP BY c.content_id
                 HAVING AVG(m.completion_rate) < 0.30 LIMIT 100""",
}


def _json_default(obj):
    """MySQL 返回的小数统一转成数字，日期转成文字。"""
    if isinstance(obj, decimal.Decimal):
        return float(obj)
    if isinstance(obj, (datetime.date, datetime.datetime)):
        return str(obj)
    return str(obj)


def query_all():
    """依次执行总览查询；返回 (结果字典, 错误信息)。"""
    out = {}
    conn = pymysql.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            for key, sql in OVERVIEW_SQL.items():
                cur.execute(sql)
                out[key] = cur.fetchall()
        return out, None
    except Exception as e:
        return None, f"读取数据库失败：{e}"
    finally:
        conn.close()


def build_overview(raw):
    totals, leads, rng = raw["totals"][0], raw["leads"][0], raw["range"][0]
    views = int(totals["views"] or 0)
    imp = int(totals["impressions"] or 0)
    fol = int(totals["followers"] or 0)
    completed = int(float(totals["completed"] or 0))
    n_leads = int(leads["leads"] or 0)
    alerts = raw["alerts"]
    best = raw["topics"][0]
    most_read = max(raw["topics"], key=lambda t: t["views"])
    alert_imp = sum(int(a["imp"] or 0) for a in alerts)
    alert_fol = sum(int(a["fol"] or 0) for a in alerts)
    share = round(best["leads"] / n_leads * 100) if n_leads else 0
    per_100 = round(imp / views, 1) if views else 0
    per_read = round(views / fol, 1) if fol else 0
    best_per_read = round(1 / best["fol_rate"] * 100, 1) if best["fol_rate"] else 0
    most_per_read = round(1 / most_read["fol_rate"] * 100) if most_read["fol_rate"] else 0
    daily = raw["daily"]
    peak = max(daily, key=lambda d: d["views"]) if daily else None
    start, end = str(rng["start_date"]), str(rng["end_date"])
    return {
        "range": {"start": start, "end": end, "contents": int(rng["contents"] or 0)},
        "period": f"{start[5:]} 至 {end[5:]}",
        "totals": {"impressions": imp, "views": views, "followers": fol, "completed": completed, "leads": n_leads, "revenue": float(leads["revenue"] or 0)},
        "kpi_notes": {
            "impressions": f"每 100 次被看到，带来 {round(views / imp * 100) if imp else 0} 次阅读",
            "completed": f"共被打开 {views:,} 次，约 {round(completed / views * 100) if views else 0}% 读完",
            "followers": f"「{best['topic']}」每 {best_per_read:g} 个读者带来 1 个粉丝",
            "leads": "加微信、私信、领资料等",
        },
        "daily": [{"date": str(d["d"]), "views": int(d["views"] or 0), "fol": int(d["followers"] or 0)} for d in daily],
        "topics": [dict(t) for t in raw["topics"]],
        "platforms": [dict(p) for p in raw["platforms"]],
        "topContents": [dict(c, isAlert=float(c["avg_comp"]) < 30) for c in raw["top_contents"]],
        "alerts": {"count": len(alerts), "impressions": alert_imp, "followers": alert_fol},
        "trend_note": (f"阅读最多的一天是 {str(peak['d'])[5:]}（{int(peak['views']):,} 次阅读）" if peak else ""),
        "findings": [
            {
                "tone": "emerald", "icon": "trending-up", "number": int(best["leads"] or 0),
                "title": f"「{best['topic']}」最值得多发",
                "text": f"带来 {{n}} 条咨询和线索，占全部线索的 {share}%",
            },
            {
                "tone": "rose", "icon": "alert-triangle", "number": alert_imp,
                "title": f"{len(alerts)} 篇读完比例偏低的内容在浪费流量",
                "text": f"被推荐了 {{n}} 次，只换来 {alert_fol} 个粉丝",
            },
            {
                "tone": "amber", "icon": "eye", "number": int(most_read["views"] or 0),
                "title": f"「{most_read['topic']}」看着热闹",
                "text": f"阅读量最高（{{n}}），但每 {most_per_read} 个读者只有约 1 个关注",
            },
        ],
        "advice": f"下周建议：把「{best['topic']}」这类选题的发稿量提上来，阅读高但不涨粉的选题少发。",
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "ReviewAssistantWeb/1.0"

    def _send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False, default=_json_default).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_path(self, path, ctype):
        if not os.path.isfile(path):
            return self._send_json(404, {"error": f"找不到 {path}"})
        body = open(path, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, name, ctype):
        return self._send_path(os.path.join(WEB_DIR, name), ctype)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/overview":
            raw, err = query_all()
            if err:
                return self._send_json(500, {"error": err})
            return self._send_json(200, build_overview(raw))
        if path == "/health":
            return self._send_json(200, {"status": "ok", "dify_key_configured": bool(DIFY_APP_API_KEY)})
        if path in ("/", "/index.html"):
            return self._send_file("index.html", "text/html")
        if path in ("/deck", "/deck.html", "/ppt", "/ppt.html"):
            return self._send_path(DECK_FILE, "text/html")
        return self._send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0] != "/api/chat":
            return self._send_json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            question = (data.get("query") or "").strip()
            if not question:
                raise ValueError("问题不能为空")
            if not DIFY_APP_API_KEY:
                raise RuntimeError("还没有配置 Dify 访问密钥（web_server.env 的 DIFY_APP_API_KEY）")
        except Exception as e:
            return self._send_json(400, {"error": str(e)})

        payload = json.dumps({
            "inputs": {},
            "query": question,
            "response_mode": "streaming",
            "user": CHAT_USER,
        }).encode("utf-8")
        request = urllib.request.Request(
            DIFY_BASE_URL + "/v1/chat-messages",
            data=payload,
            headers={"Authorization": "Bearer " + DIFY_APP_API_KEY, "Content-Type": "application/json"},
        )
        try:
            upstream = urllib.request.urlopen(request, timeout=300)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:300]
            return self._send_json(502, {"error": f"Dify 返回了错误（{e.code}）：{detail}"})
        except Exception as e:
            return self._send_json(502, {"error": f"连不上 Dify（{DIFY_BASE_URL}）：{e}"})

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            while True:
                chunk = upstream.read(4096)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            upstream.close()

    def log_message(self, fmt, *args):
        pass


def _lan_ips():
    """列出本机可用的局域网 IPv4（仅用于启动时打印访问地址，跳过回环与代理/虚拟网卡的基准段）。"""
    import ipaddress
    import socket
    ips = []
    sources = []
    try:
        sources.extend(socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            sources.append((None, None, None, None, (s.getsockname()[0], 0)))
        finally:
            s.close()
    except Exception:
        pass
    for src in sources:
        ip = src[4][0]
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if addr.is_loopback or addr.is_link_local or addr in ipaddress.ip_network("198.18.0.0/15"):
            continue
        if not addr.is_private:
            continue
        if ip not in ips:
            ips.append(ip)
    # 常见的家庭/办公网段（192.168.x.x）排前面，其次 10.x / 172.16-31.x
    def rank(ip):
        return (0 if ip.startswith("192.168.") else 1 if ip.startswith("10.") else 2, ip)
    return sorted(ips, key=rank)


if __name__ == "__main__":
    print(f"[web] 本机访问: http://127.0.0.1:{PORT}")
    if WEB_HOST in ("0.0.0.0", "::", ""):
        lans = _lan_ips()
        if lans:
            for ip in lans:
                print(f"[web] 局域网访问: http://{ip}:{PORT}")
            if len(lans) > 1:
                print("[web] 本机有多个网卡/虚拟网卡，请选与同事在同一 Wi-Fi / 同一网段的那个地址")
        else:
            print(f"[web] 监听 {WEB_HOST}:{PORT}（已允许局域网访问，请用本机局域网 IP 打开）")
    else:
        print(f"[web] 监听 {WEB_HOST}:{PORT}（仅该地址可访问；要给局域网其他设备看请设 WEB_HOST=0.0.0.0）")
    print(f"[web] Dify: {DIFY_BASE_URL}  （访问密钥{'已' if DIFY_APP_API_KEY else '未'}配置）")
    print(f"[web] 数据库: {DB_CONFIG['user']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}")
    ThreadingHTTPServer((WEB_HOST, PORT), Handler).serve_forever()
