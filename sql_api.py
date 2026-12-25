#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
下一稿 - 只读 SQL 执行接口

特点：
- 仅依赖 Python 标准库 + pymysql（无需 fastapi / uvicorn）
- 只允许单条 SELECT / WITH 查询，双层校验（接口层 + 只读 MySQL 账号）
- 自动补 LIMIT，防止结果集过大撑爆大模型上下文
- 读取同目录 sql_api.env（或系统环境变量）中的数据库连接信息

接口：
  GET  /health  -> {"status":"ok"}
  POST /query   <- {"sql": "SELECT ..."}
                -> {"columns":[...], "rows":[{...}], "row_count": n, "sql": "..."}
"""

import datetime
import decimal
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pymysql

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAX_ROWS = 200
MAX_SQL_LENGTH = 8000


def load_env_file(path: str) -> None:
    """极简 .env 读取：KEY=VALUE，忽略空行与 # 注释，不覆盖已有系统环境变量。"""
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

DB_CONFIG = dict(
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "3306")),
    user=os.getenv("DB_USER", "dify_reader"),
    password=os.getenv("DB_PASSWORD", ""),
    database=os.getenv("DB_NAME", "self_media_analytics"),
    charset="utf8mb4",
    connect_timeout=5,
    read_timeout=20,
    write_timeout=20,
    cursorclass=pymysql.cursors.DictCursor,
)
SERVER_HOST = os.getenv("SQL_API_HOST", "0.0.0.0")
SERVER_PORT = int(os.getenv("SQL_API_PORT", "8000"))

FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|REPLACE|GRANT|REVOKE|"
    r"SET|CALL|LOAD|HANDLER|LOCK|UNLOCK|RENAME|SHOW|DESCRIBE|EXPLAIN|"
    r"SLEEP|BENCHMARK|LOAD_FILE|OUTFILE|DUMPFILE|INFORMATION_SCHEMA|"
    r"MYSQL\.|PERFORMANCE_SCHEMA)\b",
    re.IGNORECASE,
)


def validate_sql(raw_sql: str):
    """返回 (is_safe, sql_or_error)。只读校验 + 自动 LIMIT。"""
    if not isinstance(raw_sql, str):
        return False, "sql 必须是字符串"
    sql = re.sub(r"```(?:sql)?|```", "", raw_sql, flags=re.IGNORECASE).strip()
    sql = sql.rstrip(";").strip()
    if not sql:
        return False, "SQL 为空"
    if len(sql) > MAX_SQL_LENGTH:
        return False, "SQL 过长"
    if ";" in sql:
        return False, "禁止多语句执行"
    if not re.match(r"^(SELECT|WITH)\b", sql, flags=re.IGNORECASE):
        return False, "仅允许 SELECT / WITH 只读查询"
    m = FORBIDDEN.search(sql)
    if m:
        return False, f"检测到危险关键字或函数：{m.group(1)}"
    if not re.search(r"\bLIMIT\s+\d+\s*$", sql, flags=re.IGNORECASE):
        sql += f" LIMIT {MAX_ROWS}"
    return True, sql


def _json_default(obj):
    if isinstance(obj, decimal.Decimal):
        return float(obj)
    if isinstance(obj, (datetime.datetime, datetime.date, datetime.time)):
        return str(obj)
    if isinstance(obj, (bytes, bytearray)):
        return obj.decode("utf-8", errors="replace")
    return str(obj)


def run_query(sql: str):
    conn = pymysql.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute("SET SESSION TRANSACTION READ ONLY")
            cur.execute(sql)
            rows = cur.fetchmany(MAX_ROWS)
            columns = [d[0] for d in cur.description] if cur.description else []
            return columns, rows
    finally:
        conn.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "SelfMediaSQLAPI/1.0"

    def _send(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False, default=_json_default).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] != "/health":
            return self._send(404, {"error": "not found"})
        try:
            conn = pymysql.connect(**DB_CONFIG)
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 AS ok")
                    cur.fetchone()
            finally:
                conn.close()
            return self._send(200, {"status": "ok", "db": DB_CONFIG["database"]})
        except Exception as e:
            return self._send(500, {"status": "error", "message": str(e)})

    def do_POST(self):
        path = self.path.split("?")[0]
        if path not in ("/query", "/"):
            return self._send(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > 64 * 1024:
                return self._send(400, {"error": "invalid body size"})
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception as e:
            return self._send(400, {"error": f"invalid JSON: {e}"})

        ok, sql = validate_sql(data.get("sql", ""))
        if not ok:
            return self._send(400, {"error": sql})

        try:
            columns, rows = run_query(sql)
        except Exception as e:
            return self._send(400, {"error": f"SQL 执行失败: {e}", "sql": sql})

        return self._send(
            200,
            {"columns": columns, "rows": rows, "row_count": len(rows), "sql": sql},
        )

    def log_message(self, fmt, *args):
        sys.stderr.write("[sql_api] " + fmt % args + "\n")


if __name__ == "__main__":
    print(f"[sql_api] DB {DB_CONFIG['user']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}")
    print(f"[sql_api] listening on http://{SERVER_HOST}:{SERVER_PORT}  (health: /health, query: POST /query)")
    ThreadingHTTPServer((SERVER_HOST, SERVER_PORT), Handler).serve_forever()
