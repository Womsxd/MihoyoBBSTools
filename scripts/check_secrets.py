#!/usr/bin/env python3
"""Small tracked-file secret scan used by CI.

It is intentionally conservative: placeholders and explicit fake test values are
allowed, while private keys, common token formats, and long cookie/token-looking
assignments fail the scan.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_FILES = {".env", ".env.local", ".env.production"}
PATTERNS = [
    (re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"), "private key"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "GitHub token"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "GitHub PAT"),
    (re.compile(r"xox[baprs]-[A-Za-z0-9-]{20,}"), "Slack token"),
    (re.compile(r"cookie_token_v2?=[A-Za-z0-9_\-]{20,}"), "long cookie_token assignment"),
    (re.compile(r"stoken=[A-Za-z0-9_\-]{20,}"), "long stoken assignment"),
    (re.compile(r"x-rpc-combo_token['\"\s:=]+[A-Za-z0-9_\-]{20,}", re.IGNORECASE), "long cloud combo token"),
]
ALLOWLIST_PARTS = {
    "docs/",
    "tests/",
}


def tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def main() -> int:
    failures: list[str] = []
    for rel in tracked_files():
        path = ROOT / rel
        normalized = rel.replace("\\", "/")
        if Path(normalized).name in FORBIDDEN_FILES:
            failures.append(f"{rel}: forbidden local environment file is tracked")
            continue
        if any(normalized.startswith(part) for part in ALLOWLIST_PARTS):
            continue
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for pattern, label in PATTERNS:
            if pattern.search(text):
                failures.append(f"{rel}: possible {label}")
    if failures:
        print("潜在秘密信息检查失败：")
        for failure in failures:
            print(" -", failure)
        return 1
    print("潜在秘密信息检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
