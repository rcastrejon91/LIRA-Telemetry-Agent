"""Bounded static architecture inspection of explicitly supplied, authorized artifacts."""
from __future__ import annotations

import ast
import hashlib
import json
import re

MAX_BYTES = 12000
MAX_NODES = 3000
MAX_ITEMS = 40
MAX_DEPTH = 24

TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "analyze_artifact",
        "description": "Describe the structure of authorized Python source or JSON data supplied by the user. No execution, file access, network access, or reconstruction of secrets.",
        "parameters": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["python", "json"]},
                "source": {"type": "string", "maxLength": MAX_BYTES},
                "authorized": {"type": "boolean", "description": "User explicitly confirmed permission to analyze this artifact."}
            },
            "required": ["kind", "source", "authorized"],
            "additionalProperties": False,
        },
    },
}

def bounded_name(name):
    # Do not echo arbitrary text or string literals as identifier labels.
    if isinstance(name, str) and len(name) <= 80 and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", name):
        return name
    return "<omitted>"

def inspect_python(source):
    try:
        tree = ast.parse(source, mode="exec")
    except (SyntaxError, RecursionError, ValueError) as exc:
        raise ValueError("Invalid or excessively nested Python source") from exc
    imports, definitions = [], []
    count = 0
    stack = [(tree, 0)]
    while stack:
        node, depth = stack.pop()
        count += 1
        if count > MAX_NODES or depth > MAX_DEPTH:
            raise ValueError("Artifact exceeds structural complexity limit")
        if isinstance(node, ast.Import):
            for alias in node.names:
                if len(imports) < MAX_ITEMS:
                    imports.append({"module": bounded_name(alias.name), "line": node.lineno})
        elif isinstance(node, ast.ImportFrom):
            if len(imports) < MAX_ITEMS:
                imports.append({"module": "." * min(node.level, 8) + bounded_name(node.module or ""), "line": node.lineno})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if len(definitions) < MAX_ITEMS:
                entry = {
                    "name": bounded_name(node.name),
                    "kind": "class" if isinstance(node, ast.ClassDef) else "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function",
                    "line": node.lineno,
                    "end_line": node.end_lineno,
                    "nesting_depth": depth,
                }
                if not isinstance(node, ast.ClassDef):
                    args = node.args
                    entry["parameter_count"] = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs) + int(args.vararg is not None) + int(args.kwarg is not None)
                definitions.append(entry)
        stack.extend((child, depth + 1) for child in reversed(list(ast.iter_child_nodes(node))))
    return {
        "imports": imports,
        "definitions": definitions,
        "ast_nodes": count,
        "top_level_statements": len(tree.body),
        "note": "Static syntax structure only; runtime behavior and dependency versions are not verified.",
    }

def inspect_json(source):
    try:
        obj = json.loads(source, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON constant")))
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid or excessively nested JSON") from exc
    counts = {k: 0 for k in ("object", "array", "string", "number", "boolean", "null")}
    stack = [(obj, 0)]
    count = 0
    max_depth = 0
    while stack:
        value, depth = stack.pop()
        count += 1
        if count > MAX_NODES or depth > MAX_DEPTH:
            raise ValueError("Artifact exceeds structural complexity limit")
        max_depth = max(max_depth, depth)
        if isinstance(value, dict):
            counts["object"] += 1
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, list):
            counts["array"] += 1
            stack.extend((v, depth + 1) for v in value)
        elif isinstance(value, bool):
            counts["boolean"] += 1
        elif value is None:
            counts["null"] += 1
        elif isinstance(value, str):
            counts["string"] += 1
        else:
            counts["number"] += 1
    return {
        "value_types": counts,
        "maximum_depth": max_depth,
        "root_type": "object" if isinstance(obj, dict) else "array" if isinstance(obj, list) else "scalar",
        "root_fields": len(obj) if isinstance(obj, dict) else None,
        "note": "JSON structural statistics only; keys and values are not disclosed.",
    }

def analyze_artifact(kind, source, authorized=False):
    if authorized is not True:
        raise ValueError("Explicit authorization required")
    if kind not in ("python", "json") or not isinstance(source, str):
        raise ValueError("Provide Python source or JSON text")
    try:
        encoded = source.encode("utf-8")
    except UnicodeError as exc:
        raise ValueError("Invalid text encoding") from exc
    if not 0 < len(encoded) <= MAX_BYTES:
        raise ValueError("Artifact size must be 1–12000 UTF-8 bytes")
    report = inspect_python(source) if kind == "python" else inspect_json(source)
    return {
        "tool": "analyze_artifact",
        "kind": kind,
        "sha256": hashlib.sha256(encoded).hexdigest(),
        "bytes": len(encoded),
        "analysis": report,
        "scope": "authorized static inspection; no artifact execution or external access",
    }

def dispatch_tool(name, arguments):
    if name != "analyze_artifact" or not isinstance(arguments, dict) or set(arguments) != {"kind", "source", "authorized"}:
        raise ValueError("Unsupported tool or arguments")
    return analyze_artifact(**arguments)
