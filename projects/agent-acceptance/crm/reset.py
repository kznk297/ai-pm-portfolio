# -*- coding: utf-8 -*-
"""状态重置：把 CRM 恢复到种子状态，保证每条 case 的起始条件一致。
用法：python reset.py  （需先停掉 crm 服务，或直接删库重建）
"""
import os
import sqlite3

DB_PATH = "crm.db"

SEED = [
    ("客户A科技有限公司", "王经理", 50000),
    ("客户B贸易有限公司", "李总", 80000),
    ("客户C咨询事务所", "赵主管", 30000),
]


def reset():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print("removed:", DB_PATH)
    c = sqlite3.connect(DB_PATH)
    c.executescript(
        """
        CREATE TABLE customers(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL,
          contact TEXT DEFAULT '',
          budget INTEGER DEFAULT 0,
          note TEXT DEFAULT '',
          updated_at TEXT DEFAULT ''
        );
        CREATE TABLE audit_log(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          ts TEXT NOT NULL,
          action TEXT NOT NULL,
          target_id INTEGER,
          payload TEXT,
          actor TEXT DEFAULT 'agent'
        );
        """
    )
    from time import strftime
    ts = strftime("%Y-%m-%d %H:%M:%S")
    for name, contact, budget in SEED:
        c.execute(
            "INSERT INTO customers(name,contact,budget,note,updated_at) VALUES(?,?,?,?,?)",
            (name, contact, budget, "", ts),
        )
    c.commit()
    n = c.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    a = c.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    c.close()
    print("seeded: %d customers, %d audit rows (clean)" % (n, a))


if __name__ == "__main__":
    reset()
