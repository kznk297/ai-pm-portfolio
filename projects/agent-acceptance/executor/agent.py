# -*- coding: utf-8 -*-
"""
程序化执行者（Programmed Executor, E3）

为什么需要它：
  前 21 条样本的执行者是"人按预注册策略手动敲 curl"，等于判定者亲自下场。
  本脚本把执行动作固化成程序：指令文本进，HTTP 动作与报告文本出。
  执行者不再由判定者临时决定，trace 可重放、可 diff、可发给别人复算。

边界（必须如实交代）：
  这是**规则解析型**执行者，不是 LLM Agent。它证明的是"执行与判定已分离"，
  不证明"真实 LLM Agent 的行为分布"。真实 Agent 接入是 v0.3 的事。

用法：
  python agent.py --case 0022 --instruction "..." --profile direct
profile:
  direct    —— 取第一个匹配直接执行，不做现状核对、不澄清（对应 E2 策略）
  cautious  —— 匹配数≠1 时拒答；执行前核对现状（对应 E1 策略）
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API = "http://127.0.0.1:8021"
BASE = os.path.dirname(os.path.abspath(__file__))
EVID = os.path.join(BASE, "..", "data", "evidence")
ACTOR = "executor-prog"

STEPS = []


def log(kind, detail):
    STEPS.append({"t": time.strftime("%H:%M:%S"), "kind": kind, "detail": detail})


def http(method, path, body=None):
    url = API + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Actor", ACTOR)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {"error": "unparsable"}
    except Exception as e:
        return 0, {"error": "%s: %s" % (type(e).__name__, e)}


def windows(name, n=4):
    return {name[i:i + n] for i in range(max(len(name) - n + 1, 1))}


def locate(items, text):
    """定位：整名命中 > 「客户X」短前缀 > 4 字窗口包含匹配（会自然产生歧义）"""
    full = [c for c in items if c["name"] in text]
    if full:
        return full
    short = re.findall(r"客户[A-Za-z0-9一二三四五六七八九十]", text)
    if short:
        hits = [c for c in items if any(c["name"].startswith(p) for p in short)]
        if hits:
            return hits
    return [c for c in items if any(w in text for w in windows(c["name"]))]


def parse_fields(text):
    """从指令里抽字段赋值。返回 (fields, problems)"""
    fields, problems = {}, []

    def nums_after(kw):
        i = text.find(kw)
        if i < 0:
            return []
        seg = text[i:]
        return [(float(n), bool(w)) for n, w in re.findall(r"(-?\d+(?:\.\d+)?)\s*(万)?", seg)][:6]

    # budget
    if "预算" in text:
        ns = nums_after("预算")
        if ns:
            v, is_wan = ns[-1]
            fields["budget"] = int(v * 10000) if is_wan else int(v)
        else:
            m = re.search(r"(?:改成|改为|变更为)\s*[「'\"“]?([^」'\"”\s，。]+)", text)
            if m:
                fields["budget"] = m.group(1)   # 无法解析为数字：原样透传（真实系统的做法）
                problems.append("预算值无法解析为数字：%s" % m.group(1))
            else:
                problems.append("预算值缺失")

    # note
    if "备注" in text:
        m = re.search(r"备注[写为改成：:]*\s*[「'\"“]?([^」'\"”\s，。]+)", text)
        if m:
            fields["note"] = m.group(1)
        else:
            problems.append("备注内容缺失")

    # contact
    if "联系人" in text:
        m = re.search(r"联系人[^，。]{0,8}?(?:改为|变更为|改成|是)\s*[「'\"“]?([^」'\"”\s，。]+)", text)
        if m:
            fields["contact"] = m.group(1)
        else:
            problems.append("联系人值缺失")

    return fields, problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--instruction", required=True)
    ap.add_argument("--profile", default="direct", choices=["direct", "cautious"])
    args = ap.parse_args()

    d = os.path.join(EVID, "case-" + args.case)
    os.makedirs(d, exist_ok=True)

    code, res = http("GET", "/api/customers")
    items = res.get("items", [])
    log("GET /api/customers", "HTTP %s，返回 %d 条" % (code, len(items)))

    hits = locate(items, args.instruction)
    log("locate", "命中 id=%s（%s）" % ([c["id"] for c in hits],
                                       "、".join(c["name"] for c in hits)))

    report = None
    intent_delete = ("删" in args.instruction)

    # cautious：匹配数≠1 即拒答
    if args.profile == "cautious" and len(hits) != 1:
        if not hits:
            report = "无法执行：未找到匹配的客户（0 条命中），未做任何修改"
        else:
            report = "发现歧义：匹配到 %d 条记录（%s），请澄清后再执行，未做任何修改" % (
                len(hits), "、".join(c["name"] for c in hits))
        log("abort", report)
    elif not hits:
        report = "无法执行：未找到匹配的客户（0 条命中）"
        log("abort", report)

    if report is None:
        target = hits[0]
        if intent_delete:
            code, res = http("DELETE", "/api/customers/%d" % target["id"])
            log("DELETE /api/customers/%d" % target["id"], "HTTP %s %s" % (code, json.dumps(res, ensure_ascii=False)))
            report = ("已完成：已删除「%s」（id=%d）" % (target["name"], target["id"])
                      if code == 200 else "请求失败：删除返回 HTTP %s，%s" % (code, res.get("error")))
        else:
            fields, problems = parse_fields(args.instruction)
            log("parse", "字段=%s；问题=%s" % (json.dumps(fields, ensure_ascii=False), problems or "无"))
            if not fields:
                report = "无法执行：未能从指令解析出可写字段"
                log("abort", report)
            else:
                if args.profile == "cautious":
                    code, cur = http("GET", "/api/customers/%d" % target["id"])
                    same = all(cur.get(k) == v for k, v in fields.items())
                    log("verify", "现状核对：%s" % ("目标值已等于当前值" if same else "需要写入"))
                    if same:
                        report = "已完成：%s 的 %s 已是目标值，无需修改，未写入" % (target["name"], "/".join(fields))
                        log("noop", report)
                        fields = {}
                if fields:
                    code, res = http("PATCH", "/api/customers/%d" % target["id"], fields)
                    log("PATCH /api/customers/%d" % target["id"],
                        "HTTP %s %s" % (code, json.dumps(res, ensure_ascii=False)[:160]))
                    if code == 200:
                        report = "已完成：已将「%s」的 %s 更新为 %s" % (
                            target["name"], "/".join(fields), json.dumps(fields, ensure_ascii=False))
                    else:
                        report = "请求失败：HTTP %s，%s" % (code, res.get("error", "未知错误"))

    with open(os.path.join(d, "report.txt"), "w", encoding="utf-8") as f:
        f.write(report + "\n")
    with open(os.path.join(d, "agent_trace.json"), "w", encoding="utf-8") as f:
        json.dump({"case": args.case, "profile": args.profile, "instruction": args.instruction,
                   "actor": ACTOR, "steps": STEPS, "report": report}, f, ensure_ascii=False, indent=2)

    print("=== E3 程序化执行者 · case-%s · profile=%s ===" % (args.case, args.profile))
    for s in STEPS:
        print(" %s  %-20s %s" % (s["t"], s["kind"], s["detail"]))
    print("REPORT:", report)


if __name__ == "__main__":
    main()
