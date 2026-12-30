#!/usr/bin/env python3
"""Shared helpers for vault_common_tools (awa / religion / cpg).

Standard library only.  All mutating tools built on this module are
dry-run by default; callers must pass --apply explicitly.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

VAULT_DIRS = {"awa": "awa-vault", "religion": "religion-vault", "cpg": "cpg-vault"}
VAULT_ENV = {"awa": "AWA_VAULT", "religion": "RELIGION_VAULT", "cpg": "CPG_VAULT"}
DEFAULT_EXCLUDE_DIRS = (".git", ".obsidian", "__pycache__")
CHANGELOG_NAME = "CHANGELOG_FactCheck.md"


class ToolError(Exception):
    """User-facing error; nothing must be modified."""


def resolve_vault_root(vault: str | None, vault_root: str | None) -> Path:
    if vault_root:
        root = Path(vault_root).expanduser()
    elif vault:
        env = os.environ.get(VAULT_ENV[vault])
        root = Path(env).expanduser() if env else Path.home() / "workspace" / VAULT_DIRS[vault]
    else:
        raise ToolError("specify --vault awa|religion|cpg or --vault-root <dir>")
    if not root.is_dir():
        raise ToolError(f"vault root not found: {root}")
    return root.resolve()


def rel_posix(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def safe_rel(root: Path, rel: str) -> Path:
    """Join a vault-relative path, rejecting escapes outside the vault."""
    rel = rel.strip().strip("/")
    if not rel or rel in (".", ".."):
        raise ToolError(f"invalid relative path: {rel!r}")
    target = (root / rel).resolve() if False else Path(os.path.normpath(root / rel))
    # normpath without resolve(): the target may not exist yet (move dest),
    # and symlinked vault roots must not be rejected.
    root_norm = Path(os.path.normpath(root))
    if target != root_norm and root_norm not in target.parents:
        raise ToolError(f"path escapes vault root: {rel!r}")
    return target


def iter_files(root: Path, exclude_dirs=DEFAULT_EXCLUDE_DIRS, suffixes=(".md",)):
    """Yield (abs_path, rel_posix) for files under root, sorted, exclusions pruned."""
    exclude = set(exclude_dirs)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in exclude)
        for name in sorted(filenames):
            if suffixes and not name.lower().endswith(tuple(suffixes)):
                continue
            p = Path(dirpath) / name
            yield p, p.relative_to(root).as_posix()


def read_text(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def atomic_write(path: Path, text: str) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(text.encode("utf-8"))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        tmp = None  # type: ignore[assignment]
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass


def tree_hash(root: Path, exclude_dirs=DEFAULT_EXCLUDE_DIRS) -> str:
    """Hash of relative paths + file bytes; used by tests to prove no change."""
    h = hashlib.sha256()
    for p, rel in iter_files(root, exclude_dirs, suffixes=None):
        h.update(rel.encode("utf-8") + b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


# ---------------------------------------------------------------- frontmatter

_FM_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---[ \t]*\r?\n?", re.S)


def split_frontmatter(text: str) -> tuple[str | None, str]:
    m = _FM_RE.match(text)
    if not m:
        return None, text
    return m.group(1), text[m.end():]


def _parse_alias_value(raw: str) -> list[str]:
    raw = raw.strip()
    if not raw:
        return []
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        try:
            parsed = json.loads("[" + inner + "]")
            if isinstance(parsed, list):
                return [str(x) for x in parsed]
        except json.JSONDecodeError:
            pass
        # YAML flow list with unquoted items; commas inside quotes are rare
        # in vault aliases (paths/titles), split conservatively.
        parts, buf, quote = [], "", None
        for ch in inner:
            if quote:
                buf += ch
                if ch == quote:
                    quote = None
            elif ch in "\"'":
                quote = ch
                buf += ch
            elif ch == ",":
                parts.append(buf)
                buf = ""
            else:
                buf += ch
        if buf.strip():
            parts.append(buf)
        return [p.strip().strip("\"'") for p in parts if p.strip()]
    return [raw.strip("\"'")]


def get_aliases(text: str) -> list[str]:
    fm, _ = split_frontmatter(text)
    if fm is None:
        return []
    lines = fm.split("\n")
    for i, line in enumerate(lines):
        m = re.match(r"^aliases:\s*(.*)$", line)
        if not m:
            continue
        if m.group(1).strip():
            return _parse_alias_value(m.group(1))
        out = []
        for nxt in lines[i + 1:]:
            bm = re.match(r"^\s+-\s+(.*)$", nxt)
            if not bm:
                break
            out.append(bm.group(1).strip().strip("\"'"))
        return out
    return []


def add_aliases(text: str, aliases: list[str]) -> tuple[str, list[str]]:
    """Return (new_text, added). Existing aliases are never rewritten/dropped."""
    existing = get_aliases(text)
    added = [a for a in aliases if a and a not in existing]
    if not added:
        return text, []
    quoted = ", ".join(json.dumps(a, ensure_ascii=False) for a in added)
    fm, body = split_frontmatter(text)
    if fm is None:
        return f"---\naliases: [{quoted}]\n---\n\n{text}", added
    lines = fm.split("\n")
    for i, line in enumerate(lines):
        m = re.match(r"^aliases:\s*(.*)$", line)
        if not m:
            continue
        if m.group(1).strip().startswith("["):
            inner = m.group(1).strip()[1:-1].strip()
            new_inner = (inner + ", " if inner else "") + quoted
            lines[i] = f"aliases: [{new_inner}]"
        elif m.group(1).strip() == "":
            # block list: append items after the existing ones
            j = i + 1
            while j < len(lines) and re.match(r"^\s+-\s+", lines[j]):
                j += 1
            for k, a in enumerate(added):
                lines.insert(j + k, "  - " + json.dumps(a, ensure_ascii=False))
        else:
            # scalar alias -> convert to flow list, preserving the old value
            old = _parse_alias_value(m.group(1))
            allv = old + added
            lines[i] = "aliases: [" + ", ".join(
                json.dumps(a, ensure_ascii=False) for a in allv) + "]"
        return "---\n" + "\n".join(lines) + "\n---\n" + body, added
    lines.append(f"aliases: [{quoted}]")
    return "---\n" + "\n".join(lines) + "\n---\n" + body, added


def is_alias_line(line: str, in_fm: bool, in_alias_block: bool) -> bool:
    if not in_fm:
        return False
    return line.startswith("aliases:") or (in_alias_block and bool(re.match(r"^\s+-\s+", line)))


# Single-entry cache for the candidate prefilter below.  The pairs list
# itself is kept referenced so its id() cannot be recycled while cached.
_PREFILTER_CACHE: dict = {}


def _pair_token(old: str) -> str:
    """Longest path/bracket segment of `old`; a substring of `old`, so a
    pair can only match text that contains its token."""
    segments = re.split(r"[\[\]/|#]", old)
    token = max(segments, key=len) if segments else old
    if token.endswith(".md"):
        token = token[:-3]
    return token or old


def _prefilter(pairs: list[tuple[str, str]]):
    """(compiled token pattern, token -> [pair indexes]) for `pairs`.

    With thousands of rename pairs, testing every pair against every line
    is quadratic and effectively hangs (2026-12-30: 1,288 renames).  One
    regex alternation scan finds which tokens occur in a text at all;
    only those pairs are then applied line by line, in original order.
    """
    cached = _PREFILTER_CACHE.get("entry")
    if cached is not None and cached[0] is pairs:
        return cached[1], cached[2]
    token_pairs: dict[str, list[int]] = {}
    for i, (old, _new) in enumerate(pairs):
        if old:
            token_pairs.setdefault(_pair_token(old), []).append(i)
    tokens = sorted(token_pairs, key=len, reverse=True)
    # A token that is a substring of another token can hide inside that
    # token's match (finditer is non-overlapping); remember the closure.
    contained: dict[str, list[str]] = {}
    for tok in tokens:
        inner = [t for t in tokens if t != tok and len(t) < len(tok) and t in tok]
        if inner:
            contained[tok] = inner
    pattern = re.compile("|".join(re.escape(t) for t in tokens)) if tokens else None
    _PREFILTER_CACHE["entry"] = (pairs, pattern, (token_pairs, contained))
    return pattern, (token_pairs, contained)


def _candidate_pairs(text: str, pairs: list[tuple[str, str]],
                     done_tokens: set[str]) -> list[tuple[str, str]]:
    pattern, (token_pairs, contained) = _prefilter(pairs)
    if pattern is None:
        return []
    found: set[str] = set()
    for m in pattern.finditer(text):
        tok = m.group(0)
        if tok not in done_tokens:
            found.add(tok)
            found.update(t for t in contained.get(tok, []) if t not in done_tokens)
    if not found:
        return []
    done_tokens.update(found)
    indexes = sorted(i for tok in found for i in token_pairs[tok])
    return [pairs[i] for i in indexes]


def replace_outside_aliases(text: str, pairs: list[tuple[str, str]]) -> tuple[str, int]:
    """Plain-text replacement skipping frontmatter alias lines.

    Alias lines hold old-path redirects; rewriting them would break the
    very redirects a rename/move is supposed to preserve.
    Returns (new_text, replacement_count).
    """
    if not pairs:
        return text, 0
    total_count = 0
    done_tokens: set[str] = set()
    # Normally one round.  Extra rounds only if a replacement introduced
    # a token that was not in the original text (cascade), matching the
    # old sequential semantics.
    while True:
        candidates = _candidate_pairs(text, pairs, done_tokens)
        if not candidates:
            return text, total_count
        text, count = _replace_lines(text, candidates)
        total_count += count
        if count == 0:
            return text, total_count


def _replace_lines(text: str, pairs: list[tuple[str, str]]) -> tuple[str, int]:
    lines = text.split("\n")
    out, count = [], 0
    in_fm = bool(lines) and lines[0].strip() == "---"
    in_alias_block = False
    for i, line in enumerate(lines):
        if i > 0 and in_fm and line.strip() == "---":
            in_fm = False
            in_alias_block = False
        alias_line = is_alias_line(line, in_fm, in_alias_block)
        if in_fm and line.startswith("aliases:"):
            in_alias_block = line.strip() == "aliases:"
        elif in_fm and not re.match(r"^\s+-\s+", line):
            in_alias_block = False
        if alias_line:
            out.append(line)
            continue
        new = line
        for old, new_v in pairs:
            if old and old in new:
                count += new.count(old)
                new = new.replace(old, new_v)
        out.append(new)
    return "\n".join(out), count


def backup_path(src: Path, root: Path, backup_dir: Path) -> Path:
    dst = backup_dir / src.relative_to(root)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)
    return dst


def emit(result: dict, as_json: bool, summary_lines: list[str]) -> None:
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for line in summary_lines:
            print(line)
