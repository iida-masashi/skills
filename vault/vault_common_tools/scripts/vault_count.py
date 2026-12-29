#!/usr/bin/env python3
"""Recount vault notes and surface stale count mentions for reconciliation.

Count figures in README / portal / SEO index drift whenever parallel
work adds, moves or merges notes; every 2026-12-29 batch had to recount
by hand before reporting or pushing.  This tool is read-only:

  * counts .md files per scope (recursive and direct), with the exact
    exclusion set printed in the report so figures are comparable;
  * extracts existing count mentions (lines containing a number + 件)
    from --mention-file files, so each printed figure can be checked
    against the recount instead of being trusted;
  * never writes to the vault.  Updating the mentions stays manual:
    which figure belongs where is a judgement call, and a blind
    search-replace of numbers would corrupt unrelated figures.

Examples:
  vault_count.py --vault awa \
      --scope 学術基盤 --scope 式内社 --scope 理論・研究 --scope 資料 \
      --mention-file README.md --json
  vault_count.py --vault religion --scope 01_宗教・宗派研究 \
      --mention-file README.md
  vault_count.py --vault cpg --mention-file README.md \
      --exclude-dir sources
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vault_common import (  # noqa: E402
    ToolError, emit, iter_files, read_text, resolve_vault_root, safe_rel,
)

MENTION_RE = re.compile(r"([0-9][0-9,]*)\s*件")


def count_scope(root: Path, scope: str, exclude: tuple[str, ...]) -> dict:
    base = root if scope in (".", "") else safe_rel(root, scope)
    if not base.is_dir():
        raise ToolError(f"scope not found: {scope}")
    recursive = direct = 0
    by_child: dict[str, int] = {}
    for p, rel in iter_files(base, exclude):
        recursive += 1
        parts = rel.split("/")
        if len(parts) == 1:
            direct += 1
        else:
            by_child[parts[0]] = by_child.get(parts[0], 0) + 1
    return {"scope": scope, "recursive_md": recursive, "direct_md": direct,
            "by_child_folder": dict(sorted(by_child.items()))}


def mentions(root: Path, rel: str) -> list[dict]:
    p = safe_rel(root, rel)
    text = read_text(p)
    if text is None:
        raise ToolError(f"mention file not readable: {rel}")
    out = []
    for lineno, line in enumerate(text.split("\n"), 1):
        for m in MENTION_RE.finditer(line):
            out.append({"file": rel, "line": lineno,
                        "value": int(m.group(1).replace(",", "")),
                        "text": line.strip()[:200],
                        "reason": "printed count mention; verify against recount"})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vault", choices=["awa", "religion", "cpg"])
    ap.add_argument("--vault-root")
    ap.add_argument("--scope", action="append", default=[],
                    help="vault-relative folder to count recursively (repeatable; "
                         "default: whole vault)")
    ap.add_argument("--exclude-dir", action="append", default=[],
                    help="extra directory name to exclude (repeatable)")
    ap.add_argument("--mention-file", action="append", default=[],
                    help="file whose printed 'N件' figures should be listed (repeatable)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        root = resolve_vault_root(args.vault, args.vault_root)
        exclude = tuple([".git", ".obsidian", "_work", "templates"] + args.exclude_dir)
        scopes = args.scope or ["."]
        counts = [count_scope(root, s, exclude) for s in scopes]
        mention_list = []
        for rel in args.mention_file:
            mention_list.extend(mentions(root, rel))
        result = {
            "tool": "vault_count", "vault_root": str(root), "read_only": True,
            "excluded_dirs": list(exclude), "counts": counts,
            "count_mentions": mention_list,
        }
        lines = [f"recount (excluded: {', '.join(exclude)}):"]
        for c in counts:
            lines.append(f"  {c['scope']}: {c['recursive_md']} md "
                         f"(direct {c['direct_md']})")
            for child, n in c["by_child_folder"].items():
                lines.append(f"    {child}: {n}")
        if mention_list:
            lines.append(f"printed count mentions to verify: {len(mention_list)}")
            for m in mention_list:
                lines.append(f"  {m['file']}:{m['line']}  {m['value']}件  {m['text']}")
        emit(result, args.json, lines)
        return 0
    except ToolError as exc:
        if args.json:
            print(json.dumps({"status": "error", "error": str(exc)},
                             ensure_ascii=False, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
