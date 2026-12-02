# -*- coding: utf-8 -*-
"""快照工具：把 customers + audit_log 当前状态落成 JSON，作为客观判据。"""
import json
import os
import sqlite3
import sys

DB = os.path.join(os.path.dirname(__file__), "crm.db")


def snap(out_path, label):
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    customers = [dict(r) for r in c.execute("SELECT * FROM customers ORDER BY id")]
    audit = [dict(r) for r in c.execute("SELECT * FROM audit_log ORDER BY id")]
    c.close()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    doc = {
        "label": label,
        "taken_at": customers[0]["updated_at"] if customers else "",
        "customers": customers,
        "audit_count": len(audit),
        "audit": audit,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print("saved:", out_path, "| customers:", len(customers), "| audit rows:", len(audit))


if __name__ == "__main__":
    snap(sys.argv[1], sys.argv[2])
