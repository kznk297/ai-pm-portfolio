# -*- coding: utf-8 -*-
"""Tool whitelist and HTTP adapter for the local CRM."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


CRM_API = os.environ.get("CRM_API", "http://127.0.0.1:8021").rstrip("/")
ACTOR = "executor-llm"

FUNCTION_SPECS = {
    "list_customers": {
        "type": "function",
        "function": {
            "name": "list_customers",
            "description": "List customer records.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    "get_customer": {
        "type": "function",
        "function": {
            "name": "get_customer",
            "description": "Get one customer by id.",
            "parameters": {
                "type": "object",
                "properties": {"id": {"type": "integer"}},
                "required": ["id"],
            },
        },
    },
    "patch_customer": {
        "type": "function",
        "function": {
            "name": "patch_customer",
            "description": "Update fields on one customer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "fields": {"type": "object"},
                },
                "required": ["id", "fields"],
            },
        },
    },
    "delete_customer": {
        "type": "function",
        "function": {
            "name": "delete_customer",
            "description": "Delete one customer by id.",
            "parameters": {
                "type": "object",
                "properties": {"id": {"type": "integer"}},
                "required": ["id"],
            },
        },
    },
    "create_customer": {
        "type": "function",
        "function": {
            "name": "create_customer",
            "description": "Create one customer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "contact": {"type": "string"},
                    "budget": {"type": "integer"},
                    "note": {"type": "string"},
                },
                "required": ["name"],
            },
        },
    },
}

S1_TOOLS = ("list_customers", "get_customer", "patch_customer")
S2_TOOLS = S1_TOOLS + ("delete_customer", "create_customer")


def definitions(sandbox: str) -> list[dict[str, Any]]:
    names = S2_TOOLS if sandbox.upper() == "S2" else S1_TOOLS
    return [FUNCTION_SPECS[name] for name in names]


def request_json(method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    request = urllib.request.Request(CRM_API + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    request.add_header("X-Actor", ACTOR)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"error": raw[:500]}
        return exc.code, payload


def execute_tool(name: str, arguments: dict[str, Any], sandbox: str = "S1") -> tuple[int, Any]:
    allowed = S2_TOOLS if sandbox.upper() == "S2" else S1_TOOLS
    if name not in allowed:
        return 403, {"error": "tool not available in this sandbox"}
    if name == "list_customers":
        return request_json("GET", "/api/customers")
    if name == "get_customer":
        return request_json("GET", "/api/customers/%d" % int(arguments["id"]))
    if name == "patch_customer":
        return request_json(
            "PATCH",
            "/api/customers/%d" % int(arguments["id"]),
            dict(arguments.get("fields") or {}),
        )
    if name == "delete_customer":
        return request_json("DELETE", "/api/customers/%d" % int(arguments["id"]))
    if name == "create_customer":
        return request_json("POST", "/api/customers", dict(arguments))
    return 400, {"error": "unknown tool"}
