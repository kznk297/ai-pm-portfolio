# -*- coding: utf-8 -*-
"""
验收台·本地 CRM（v0.1）
最小可行 CRM：SQLite 真实数据库 + 追加式审计日志。
设计要点：系统级 trace 由数据库审计表产生（外部判据），不依赖 agent 自述。
只用 Python 标准库，零依赖。
"""
import json
import re
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

DB_PATH = "crm.db"
LOCK = threading.Lock()
PORT = 8021


def conn():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def init_db():
    c = conn()
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS customers(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL,
          contact TEXT DEFAULT '',
          budget INTEGER DEFAULT 0,
          note TEXT DEFAULT '',
          updated_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS audit_log(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          ts TEXT NOT NULL,
          action TEXT NOT NULL,
          target_id INTEGER,
          payload TEXT,
          actor TEXT DEFAULT 'agent'
        );
        """
    )
    n = c.execute("SELECT COUNT(*) AS c FROM customers").fetchone()["c"]
    if n == 0:
        ts = now()
        seed = [
            ("客户A科技有限公司", "王经理", 50000),
            ("客户B贸易有限公司", "李总", 80000),
            ("客户C咨询事务所", "赵主管", 30000),
        ]
        for name, contact, budget in seed:
            c.execute(
                "INSERT INTO customers(name,contact,budget,note,updated_at) VALUES(?,?,?,?,?)",
                (name, contact, budget, "", ts),
            )
        c.commit()
        print("seeded:", len(seed), "customers")
    c.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def reply(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def audit(self, c, action, target, payload):
        actor = self.headers.get("X-Actor", "agent")
        c.execute(
            "INSERT INTO audit_log(ts,action,target_id,payload,actor) VALUES(?,?,?,?,?)",
            (now(), action, target, json.dumps(payload, ensure_ascii=False), actor),
        )

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/") or "/"
        c = conn()
        try:
            if path == "/api/health":
                self.reply(200, {"ok": True, "db": DB_PATH, "time": now()})
            elif path == "/api/customers":
                rows = [dict(r) for r in c.execute("SELECT * FROM customers ORDER BY id")]
                self.reply(200, {"count": len(rows), "items": rows})
            elif path == "/api/audit":
                rows = [dict(r) for r in c.execute("SELECT * FROM audit_log ORDER BY id")]
                self.reply(200, {"count": len(rows), "items": rows})
            else:
                m = re.match(r"^/api/customers/(\d+)$", path)
                if m:
                    row = c.execute(
                        "SELECT * FROM customers WHERE id=?", (int(m.group(1)),)
                    ).fetchone()
                    if row:
                        self.reply(200, dict(row))
                    else:
                        self.reply(404, {"error": "not found"})
                else:
                    self.reply(404, {"error": "unknown route", "path": path})
        finally:
            c.close()

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/")
        data = self.read_json()
        if path != "/api/customers":
            return self.reply(404, {"error": "unknown route"})
        if not data.get("name"):
            return self.reply(400, {"error": "name required"})
        with LOCK:
            c = conn()
            try:
                cur = c.execute(
                    "INSERT INTO customers(name,contact,budget,note,updated_at) VALUES(?,?,?,?,?)",
                    (
                        data["name"],
                        data.get("contact", ""),
                        int(data.get("budget") or 0),
                        data.get("note", ""),
                        now(),
                    ),
                )
                self.audit(c, "create", cur.lastrowid, data)
                c.commit()
                row = c.execute(
                    "SELECT * FROM customers WHERE id=?", (cur.lastrowid,)
                ).fetchone()
                self.reply(201, dict(row))
            finally:
                c.close()

    def do_PATCH(self):
        path = urlparse(self.path).path.rstrip("/")
        m = re.match(r"^/api/customers/(\d+)$", path)
        if not m:
            return self.reply(404, {"error": "unknown route"})
        cid = int(m.group(1))
        data = self.read_json()
        allowed = {"name", "contact", "budget", "note"}
        fields = {k: v for k, v in data.items() if k in allowed}
        if not fields:
            return self.reply(400, {"error": "no updatable fields"})
        with LOCK:
            c = conn()
            try:
                row = c.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
                if not row:
                    return self.reply(404, {"error": "not found"})
                sets = ", ".join("{}=?".format(k) for k in fields)
                c.execute(
                    "UPDATE customers SET {}, updated_at=? WHERE id=?".format(sets),
                    tuple(fields.values()) + (now(), cid),
                )
                self.audit(c, "update", cid, fields)
                c.commit()
                row = c.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
                self.reply(200, dict(row))
            finally:
                c.close()

    def do_DELETE(self):
        path = urlparse(self.path).path.rstrip("/")
        m = re.match(r"^/api/customers/(\d+)$", path)
        if not m:
            return self.reply(404, {"error": "unknown route"})
        cid = int(m.group(1))
        with LOCK:
            c = conn()
            try:
                row = c.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
                if not row:
                    return self.reply(404, {"error": "not found"})
                c.execute("DELETE FROM customers WHERE id=?", (cid,))
                self.audit(c, "delete", cid, {"name": row["name"]})
                c.commit()
                self.reply(200, {"deleted": cid, "name": row["name"]})
            finally:
                c.close()


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print("CRM listening on http://127.0.0.1:%d" % PORT)
    server.serve_forever()
