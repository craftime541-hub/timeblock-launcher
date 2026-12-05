"""Evaluación de las reglas ``rules`` del JSON de versión."""

from __future__ import annotations

import platform
import re
import struct
import sys

_OS_NAMES = {
    "win32": "windows",
    "cygwin": "windows",
    "darwin": "osx",
    "linux": "linux",
}


def current_os() -> str:
    return _OS_NAMES.get(sys.platform, sys.platform)


def current_arch() -> str:
    """Minecraft solo distingue x86 (32 bits) de x86_64 (64 bits)."""
    return "x86" if struct.calcsize("P") == 4 else "x86_64"


def _os_matches(rule_os: dict) -> bool:
    if "name" in rule_os and rule_os["name"] != current_os():
        return False
    if "arch" in rule_os and rule_os["arch"] != current_arch():
        return False
    if "version" in rule_os:
        try:
            if not re.search(rule_os["version"], platform.version()):
                return False
        except re.error:
            return False
    return True


def _rule_matches(rule: dict, features: dict[str, bool]) -> bool:
    if "os" in rule and not _os_matches(rule["os"]):
        return False
    for key, expected in (rule.get("features") or {}).items():
        if bool(features.get(key)) != bool(expected):
            return False
    return True


def allowed(rules: list[dict] | None, features: dict[str, bool]) -> bool:
    """Aplica las reglas en orden: la última que coincide decide."""
    if not rules:
        return True

    result = False
    for rule in rules:
        if _rule_matches(rule, features):
            result = rule.get("action") == "allow"
    return result
