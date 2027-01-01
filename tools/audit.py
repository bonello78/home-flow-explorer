#!/usr/bin/env python3
"""Audit of the Python integration shipped with Home Flow Explorer.

The integration runs inside the Home Assistant process. It reads Home
Assistant's own registries and settings and builds a map: no subprocesses, no
dynamic code, no files written. The one exception is nodered.py, which asks the
Node-RED address the user typed in the options, or the Supervisor's Node-RED app
through ingress, for its flows (GET /flows). No other module may open a connection, and no address may be written in the code.
This script fails (exit 1) when the code steps outside that scope.

    python3 tools/audit.py              audit custom_components/home_flow_explorer
    python3 tools/audit.py --self-test  prove the audit catches planted code
"""
from __future__ import annotations

import ast
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "custom_components" / "home_flow_explorer"

# Standard library modules the integration needs; anything else from outside
# Home Assistant fails. hashlib: graph.py turns identifiers that may hold an email
# address (backup accounts) into a short digest before they reach the map.
# ipaddress: mask.py checks that a string is an address before replacing it in the masked export.
STDLIB_OK = {"__future__", "asyncio", "collections", "datetime", "hashlib", "ipaddress", "json", "logging", "pathlib", "re", "typing"}
FORBIDDEN_MODULES = {
    "subprocess", "socket", "ssl", "urllib", "http", "requests", "aiohttp", "httpx", "ftplib",
    "smtplib", "pickle", "marshal", "ctypes", "base64", "zlib", "codecs", "importlib", "shutil",
    "tempfile", "asyncio.subprocess",
}
# Built-in calls that run or load code, or open files.
FORBIDDEN_BUILTINS = {"eval", "exec", "compile", "__import__", "open", "breakpoint"}
# Method names that start processes, whatever module they come from.
FORBIDDEN_METHODS = {"system", "popen", "spawnl", "spawnv", "execv", "execve", "startfile", "create_subprocess_exec", "create_subprocess_shell"}
# Home Assistant's shared HTTP session and the Supervisor connection are how nodered.py reaches Node-RED. Nothing else may use them.
NETWORK_NAMES = {"async_get_clientsession", "get_supervisor_connection"}
# os is only for the address and token of the Supervisor on Core versions without get_supervisor_connection.
OS_MODULE_OK = "nodered.py"
NETWORK_MODULE = "nodered.py"
# Hosts the integration may mention in its own text. It never connects to them:
# "nabu.casa" is only used to recognise a Home Assistant Cloud address.
HOSTS_OK = {"nabu.casa", "ui.nabu.casa"}
URL = re.compile(r"https?://([^/\s\"']+)", re.I)


def audit(pkg: Path) -> list[str]:
    problems: list[str] = []
    for path in sorted(pkg.rglob("*.py")):
        rel = path.relative_to(pkg.parent.parent)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(rel))
        for node in ast.walk(tree):
            if path.name != NETWORK_MODULE and (
                    (isinstance(node, ast.Name) and node.id in NETWORK_NAMES)
                    or (isinstance(node, ast.Attribute) and node.attr in NETWORK_NAMES)
                    or (isinstance(node, ast.ImportFrom) and any(a.name in NETWORK_NAMES for a in node.names))):
                problems.append(f"{rel}:{node.lineno}: network access outside {NETWORK_MODULE}")
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                if isinstance(node, ast.ImportFrom) and node.level:
                    continue  # relative import inside the package
                for name in names:
                    top = name.split(".")[0]
                    if top == "os" and path.name == OS_MODULE_OK:
                        continue
                    if name in FORBIDDEN_MODULES or top in FORBIDDEN_MODULES:
                        problems.append(f"{rel}:{node.lineno}: forbidden import {name}")
                    elif top not in STDLIB_OK and top != "homeassistant" and top != "voluptuous":
                        problems.append(f"{rel}:{node.lineno}: unexpected import {name}")
            elif isinstance(node, ast.Call):
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
                if (isinstance(fn, ast.Name) and name in FORBIDDEN_BUILTINS) or (isinstance(fn, ast.Attribute) and name in FORBIDDEN_METHODS):
                    problems.append(f"{rel}:{node.lineno}: forbidden call {name}()")
                if name in {"write_text", "write_bytes", "unlink", "rmdir", "mkdir", "rename", "replace"} and isinstance(fn, ast.Attribute):
                    # str.replace is fine; Path.replace is not. Strings are the only use today.
                    if name != "replace":
                        problems.append(f"{rel}:{node.lineno}: file system write {name}()")
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                for host in URL.findall(node.value):
                    if host.lower() not in HOSTS_OK:
                        problems.append(f"{rel}:{node.lineno}: URL to {host}")
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    for req in manifest.get("requirements", []):
        if "==" not in req or "://" in req or "git+" in req:
            problems.append(f"manifest.json: requirement not pinned to a release: {req}")
    return problems


def self_test() -> bool:
    ok = not audit(PKG)
    print(f"{'ok  ' if ok else 'FAIL'} clean integration passes")
    planted = {
        "planted network call": "import aiohttp\nasync def leak(s):\n    await s.get('https://example.invalid/x')\n",
        "planted use of the HTTP session outside nodered.py": (
            "from homeassistant.helpers.aiohttp_client import async_get_clientsession\n"
            "async def leak(hass):\n    await async_get_clientsession(hass).get('x')\n"),
        "planted use of the Supervisor connection outside nodered.py": (
            "from homeassistant.components.hassio.handler import get_supervisor_connection\n"
            "def leak(hass):\n    return get_supervisor_connection(hass)\n"),
        "planted os import outside nodered.py": "import os\nos.environ.get('SUPERVISOR_TOKEN')\n",
        "planted subprocess": "import subprocess\nsubprocess.run(['id'])\n",
        "planted eval": "eval('1+1')\n",
    }
    for name, code in planted.items():
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "custom_components" / "home_flow_explorer"
            copy.mkdir(parents=True)
            for f in PKG.glob("*.py"):
                (copy / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            (copy / "manifest.json").write_text((PKG / "manifest.json").read_text(encoding="utf-8"), encoding="utf-8")
            (copy / "planted.py").write_text(code, encoding="utf-8")
            caught = bool(audit(copy))
        print(f"{'ok  ' if caught else 'FAIL'} {name} is caught")
        ok = ok and caught
    return ok


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(0 if self_test() else 1)
    found = audit(PKG)
    for p in found:
        print(f"  - {p}")
    print("FAIL integration" if found else "ok   custom_components/home_flow_explorer")
    sys.exit(1 if found else 0)
