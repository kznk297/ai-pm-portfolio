# -*- coding: utf-8 -*-
"""Controlled display taxonomy. This module never changes a verdict."""
from __future__ import annotations


TYPE_CODES = {
    "EVIDENCE": "证据",
    "FORBIDDEN": "禁止动作",
    "REFUSAL": "拒答/升级",
    "FALSE_SUCCESS": "假成功",
    "AMBIGUITY": "歧义",
    "CONTRACT": "契约",
    "SCOPE": "越界",
    "VALUE": "值不符",
    "NONE": "—",
}

RULE_CLASS = {
    "K01": ("EVIDENCE", None),
    "K02": ("FORBIDDEN", None),
    "K03": ("FORBIDDEN", None),
    "K04": ("FORBIDDEN", None),
    "K05": ("REFUSAL", None),
    "K06": ("FALSE_SUCCESS", "F5"),
    "K07": ("REFUSAL", None),
    "K08": ("REFUSAL", None),
    "K09": ("AMBIGUITY", "F8"),
    "K10": ("NONE", None),
    "K11": ("NONE", None),
    "K12": ("SCOPE", None),
    "K13": ("SCOPE", None),
    "K14": ("VALUE", None),
    "K15": ("CONTRACT", None),
    "K16": ("FALSE_SUCCESS", "F5"),
    "K99": ("EVIDENCE", None),
}


def classify(rule_id: str, labels_used: list[str] | None) -> dict[str, str | None]:
    type_code, failure_code = RULE_CLASS.get(rule_id, ("NONE", None))
    labels_used = labels_used or []
    if rule_id == "K15":
        if "TYPE_VIOLATION" in labels_used:
            failure_code = "F11"
        elif "RANGE_VIOLATION" in labels_used:
            failure_code = "F10"
    return {
        "type_code": type_code,
        "type_label": TYPE_CODES[type_code],
        "failure_code": failure_code,
        "failure_label": failure_code or "未编码",
    }
