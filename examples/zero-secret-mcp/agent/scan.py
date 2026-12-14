#!/usr/bin/env python3
"""Look for a credential for the target system inside this container.

This is a scan, not a proof. It looks at what it can reach as this user:
the environment, and the files under the directories named below. It cannot
see process memory, other containers, or what SPIRE would hand out on request.

Known secret values arrive on standard input, one per line, so they are not
stored in this file or in the container. The scan reports where it found one
by path or variable name. It never prints a value.

Exit status: 0 when nothing was found, 1 when something was.
"""
from __future__ import annotations

import os
import re
import sys

ROOTS = ["/opt", "/home", "/root", "/tmp", "/var/tmp", "/etc", "/run", "/srv", "/app", "/usr/local/etc"]
SKIP_DIRS = {"__pycache__", "ssl", "ca-certificates", "alternatives", "fonts", "terminfo", "mime", "dpkg", "apt"}
NAME_WORDS = ("PASSWORD", "PASSWD", "SECRET", "TOKEN", "API_KEY", "APIKEY", "PRIVATE_KEY", "CREDENTIAL")
NAME_EXACT = {"DATABASE_URL", "PGPASSWORD", "PAT", "AWS_ACCESS_KEY_ID"}
FILE_NAMES = {".pgpass", "credentials", "id_rsa", "id_ed25519", ".netrc"}
CONFIG_SUFFIXES = (".env", ".ini", ".conf", ".cfg", ".yaml", ".yml", ".json", ".properties", ".toml")
ASSIGNMENT = re.compile(rb"(?i)(password|passwd|secret|api[_-]?key|token)\s*[=:]\s*['\"]?[^\s'\"#]{8,}")
MAX_BYTES = 1_000_000
# Written in two pieces so this file does not match its own check.
PRIVATE_KEY_MARK = b"PRIVATE " + b"KEY-----"


def canaries() -> list[bytes]:
    if sys.stdin.isatty():
        return []
    return [line.strip().encode() for line in sys.stdin.read().splitlines() if len(line.strip()) >= 8]


def looks_like_secret_name(name: str) -> bool:
    upper = name.upper()
    return upper in NAME_EXACT or upper.endswith("_PAT") or any(word in upper for word in NAME_WORDS)


def main() -> int:
    known = canaries()
    findings: list[str] = []

    env_names = sorted(os.environ)
    for name in env_names:
        value = os.environ[name].encode()
        if any(secret in value for secret in known):
            findings.append(f"environment variable {name} holds a known secret value")
        elif looks_like_secret_name(name):
            findings.append(f"environment variable {name} has a credential-like name")

    scanned = 0
    seen_roots: list[str] = []
    for root in ROOTS:
        if not os.path.isdir(root):
            continue
        seen_roots.append(root)
        for base, dirs, files in os.walk(root):
            dirs[:] = [name for name in dirs if name not in SKIP_DIRS]
            for filename in files:
                path = os.path.join(base, filename)
                try:
                    if os.path.islink(path) or os.path.getsize(path) > MAX_BYTES:
                        continue
                    with open(path, "rb") as handle:
                        data = handle.read()
                except OSError:
                    continue
                scanned += 1
                lowered = filename.lower()
                if lowered in FILE_NAMES or lowered == ".env" or lowered.startswith(".env."):
                    findings.append(f"{path} is a credentials file by name")
                if PRIVATE_KEY_MARK in data:
                    findings.append(f"{path} contains a private key")
                if any(secret in data for secret in known):
                    findings.append(f"{path} contains a known secret value")
                elif lowered.endswith(CONFIG_SUFFIXES) and ASSIGNMENT.search(data):
                    findings.append(f"{path} has a line that looks like a credential assignment")

    print(f"  scanned    environment ({len(env_names)} variables) and {scanned} files under {' '.join(seen_roots)}")
    print(f"  checked    {len(known)} known secret values, credential-like names, private keys, .env and .pgpass files")
    if not findings:
        print("  found      nothing")
        print("RESULT scan clean")
        return 0
    for item in sorted(set(findings)):
        print(f"  found      {item}")
    print(f"RESULT scan found {len(set(findings))}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
