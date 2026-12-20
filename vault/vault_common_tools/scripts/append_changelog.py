#!/usr/bin/env python3
"""Append one dated entry to a vault CHANGELOG_FactCheck.md safely.

Common tool for awa / religion / cpg vaults.  It replaces one-off scripts such
as /tmp/append_cl.py, which hard-coded one vault, one work directory and one
entry text, appended without duplicate checks, and had no dry-run or atomic
write.

Safety properties:
  * UTF-8 output without BOM (an existing BOM is stripped and reported).
  * The dominant existing newline style (LF or CRLF) is preserved.
  * Duplicate heading / duplicate body / duplicate --entry-id is a no-op.
  * --dry-run never writes.
  * Writes go to a temporary file in the same directory, are fsynced, and are
    installed with os.replace().  If the changelog changed while this tool
    was preparing the new content, the write is aborted and the original is
    left untouched.
  * Any validation error leaves the original file unchanged.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

VAULT_DIRS = {
    "awa": "awa-vault",
    "religion": "religion-vault",
    "cpg": "cpg-vault",
}
VAULT_ENV = {
    "awa": "AWA_VAULT",
    "religion": "RELIGION_VAULT",
    "cpg": "CPG_VAULT",
}
ENTRY_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
ENTRY_ID_COMMENT_RE = re.compile(r"<!--\s*vault-entry-id:\s*(\S+)\s*-->")
DATED_HEADING_RE = re.compile(r"^#{2,6}\s+\d{4}-\d{2}-\d{2}\b")


class ToolError(Exception):
    """User-facing error; the changelog must not be modified."""


def default_vault_root(vault: str) -> Path:
    env = os.environ.get(VAULT_ENV[vault])
    if env:
        return Path(env).expanduser()
    # This VM layout.  On Windows, set AWA_VAULT / RELIGION_VAULT / CPG_VAULT
    # (for example D:\\Vault\\awa) or pass --vault-root / --changelog.
    return Path.home() / "workspace" / VAULT_DIRS[vault]


def resolve_changelog(args: argparse.Namespace) -> Path:
    if args.changelog:
        return Path(args.changelog).expanduser()
    root = Path(args.vault_root).expanduser() if args.vault_root else default_vault_root(args.vault)
    return root / "CHANGELOG_FactCheck.md"


def read_body(args: argparse.Namespace) -> str:
    sources = [bool(args.body_file), bool(args.stdin), args.body is not None]
    if sum(sources) != 1:
        raise ToolError("specify exactly one of --body-file, --stdin, or --body")
    if args.body_file:
        path = Path(args.body_file).expanduser()
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise ToolError(f"cannot read body file {path}: {exc}") from exc
    elif args.stdin:
        raw = sys.stdin.buffer.read()
    else:
        raw = args.body.encode("utf-8")
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        body = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ToolError(f"body is not valid UTF-8: {exc}") from exc
    body = body.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not body.strip():
        raise ToolError("body is empty")
    return body


def validate_date(value: str | None) -> str:
    if value is None:
        return datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat()
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ToolError(f"invalid --date {value!r}; expected YYYY-MM-DD") from exc
    if parsed.isoformat() != value:
        raise ToolError(f"invalid --date {value!r}; expected YYYY-MM-DD")
    return value


def build_entry(args: argparse.Namespace, body: str) -> tuple[str, str, str]:
    """Return (heading_line, entry_text_with_LF, normalized_body)."""
    first_line = body.split("\n", 1)[0].strip()
    body_has_heading = bool(re.match(r"^#{1,6}\s+\S", first_line))

    if args.title:
        title = " ".join(args.title.split())
        if not title:
            raise ToolError("--title is empty")
        if body_has_heading and not args.allow_body_heading:
            raise ToolError(
                "body already starts with a heading; omit --title or pass --allow-body-heading"
            )
        heading = f"{'#' * args.heading_level} {args.date}: {title}"
        entry_body = body
    elif body_has_heading:
        heading = first_line
        entry_body = body.split("\n", 1)[1].strip("\n") if "\n" in body else ""
        if not entry_body.strip():
            raise ToolError("body contains only a heading")
    else:
        raise ToolError("--title is required when the body does not start with a heading")

    if args.entry_id:
        if not ENTRY_ID_RE.match(args.entry_id):
            raise ToolError(
                "--entry-id must start with an alphanumeric character and contain "
                "only letters, digits, '.', '_', ':', '/' or '-' (max 128 chars)"
            )
        marker = f"<!-- vault-entry-id: {args.entry_id} -->"
        entry = f"{heading}\n\n{marker}\n\n{entry_body}\n"
    else:
        entry = f"{heading}\n\n{entry_body}\n"
    return heading, entry, entry_body


def normalize_for_duplicate(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.strip().split("\n")]
    # Collapse runs of blank lines so re-running with cosmetic spacing
    # differences is still recognised as the same entry.
    out: list[str] = []
    blank = False
    for line in lines:
        if not line:
            if not blank:
                out.append("")
            blank = True
        else:
            out.append(line)
            blank = False
    return "\n".join(out).strip()


def find_duplicate(existing: str, heading: str, entry_body: str, entry_id: str | None) -> str | None:
    if entry_id:
        for match in ENTRY_ID_COMMENT_RE.finditer(existing):
            if match.group(1) == entry_id:
                return f"entry-id {entry_id!r} already exists"
    existing_lines = {line.strip() for line in existing.splitlines()}
    if heading.strip() in existing_lines:
        return f"heading already exists: {heading}"
    normalized_existing = normalize_for_duplicate(existing)
    normalized_body = normalize_for_duplicate(entry_body)
    if normalized_body and normalized_body in normalized_existing:
        return "identical body already exists"
    return None


def detect_newline(raw: bytes) -> str:
    crlf = raw.count(b"\r\n")
    lf_only = raw.count(b"\n") - crlf
    return "\r\n" if crlf > lf_only else "\n"


def insert_entry(existing: str, entry: str, position: str, separator: bool) -> str:
    """Insert LF-normalized entry into LF-normalized existing text."""
    sep = "---\n\n" if separator else ""
    if position == "append":
        base = existing.rstrip("\n")
        if not base:
            return entry
        return f"{base}\n\n{sep}{entry}"
    if position == "top":
        lines = existing.split("\n")
        insert_at = None
        for i, line in enumerate(lines):
            if DATED_HEADING_RE.match(line):
                insert_at = i
                break
        if insert_at is None:
            # No dated entry yet: fall back to appending after the intro.
            base = existing.rstrip("\n")
            return f"{base}\n\n{sep}{entry}" if base else entry
        before = "\n".join(lines[:insert_at]).rstrip("\n")
        after = "\n".join(lines[insert_at:]).lstrip("\n")
        return f"{before}\n\n{sep}{entry}\n{after}"
    raise ToolError(f"unknown position: {position}")


def atomic_replace(path: Path, new_bytes: bytes, original_hash: str) -> None:
    """Replace path with new_bytes, aborting if path changed meanwhile."""
    directory = path.parent
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=directory)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(new_bytes)
            handle.flush()
            os.fsync(handle.fileno())
        # Preserve permission bits of the original.
        try:
            mode = stat.S_IMODE(path.stat().st_mode)
            os.chmod(tmp_path, mode)
        except OSError:
            pass
        # Concurrency guard: another process may have appended meanwhile.
        current_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        if current_hash != original_hash:
            raise ToolError(
                "changelog changed while preparing the append; aborted without writing. "
                "Re-run to append to the new content."
            )
        os.replace(tmp_path, path)
        tmp_path = None  # type: ignore[assignment]
        # Best-effort directory fsync (not available everywhere, e.g. Windows).
        try:
            dir_fd = os.open(directory, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Append a dated entry to a vault CHANGELOG_FactCheck.md (awa/religion/cpg common tool)."
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--vault", choices=sorted(VAULT_DIRS), help="vault name")
    target.add_argument("--changelog", help="explicit path to CHANGELOG_FactCheck.md")
    parser.add_argument("--vault-root", help="vault root directory (with --vault; overrides env/default)")
    parser.add_argument("--title", help="entry title; heading becomes '### YYYY-MM-DD: <title>'")
    parser.add_argument("--date", help="entry date YYYY-MM-DD (default: today in Asia/Tokyo)")
    parser.add_argument("--heading-level", type=int, default=3, choices=range(2, 7),
                        help="heading level for the generated heading (default: 3)")
    parser.add_argument("--entry-id", help="unique work ID for idempotency, stored as an HTML comment")
    parser.add_argument("--position", choices=["append", "top"], default="append",
                        help="append at end (default) or insert before the first dated entry")
    parser.add_argument("--separator", action="store_true",
                        help="insert a '---' separator before the entry")
    parser.add_argument("--allow-body-heading", action="store_true",
                        help="allow a body that starts with its own heading together with --title")
    body_group = parser.add_mutually_exclusive_group(required=True)
    body_group.add_argument("--body-file", help="read entry body from this UTF-8 file")
    body_group.add_argument("--stdin", action="store_true", help="read entry body from standard input")
    body_group.add_argument("--body", help="entry body text given on the command line")
    parser.add_argument("--dry-run", action="store_true", help="show what would happen; do not write")
    parser.add_argument("--diff", action="store_true", help="with --dry-run, print a unified diff")
    parser.add_argument("--fail-on-duplicate", action="store_true",
                        help="exit non-zero instead of a successful no-op when the entry already exists")
    parser.add_argument("--json", action="store_true", help="print a JSON result object")
    args = parser.parse_args(argv)
    try:
        args.date = validate_date(args.date)
        changelog = resolve_changelog(args)
        if not changelog.is_file():
            raise ToolError(f"changelog not found: {changelog}")
        raw = changelog.read_bytes()
        original_hash = hashlib.sha256(raw).hexdigest()
        had_bom = raw.startswith(b"\xef\xbb\xbf")
        raw_no_bom = raw[3:] if had_bom else raw
        try:
            existing = raw_no_bom.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError(f"changelog is not valid UTF-8: {changelog}: {exc}") from exc
        newline = detect_newline(raw_no_bom)
        existing_lf = existing.replace("\r\n", "\n").replace("\r", "\n")

        body = read_body(args)
        heading, entry, entry_body = build_entry(args, body)
        duplicate = find_duplicate(existing_lf, heading, entry_body, args.entry_id)

        result = {
            "changelog": str(changelog),
            "heading": heading,
            "entry_id": args.entry_id,
            "position": args.position,
            "newline": "CRLF" if newline == "\r\n" else "LF",
            "bom_stripped": had_bom,
            "dry_run": bool(args.dry_run),
        }

        if duplicate:
            result.update(status="duplicate", reason=duplicate, changed=False)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(f"duplicate: {duplicate}; no change to {changelog}")
            return 3 if args.fail_on_duplicate else 0

        new_lf = insert_entry(existing_lf, entry, args.position, args.separator)
        if not new_lf.endswith("\n"):
            new_lf += "\n"
        new_bytes = new_lf.replace("\n", newline).encode("utf-8")
        result.update(
            status="dry-run" if args.dry_run else "appended",
            changed=not args.dry_run,
            bytes_before=len(raw),
            bytes_after=len(new_bytes),
            added_chars=len(entry),
        )

        if args.dry_run:
            if args.diff:
                diff = difflib.unified_diff(
                    existing_lf.splitlines(keepends=True),
                    new_lf.splitlines(keepends=True),
                    fromfile=str(changelog),
                    tofile=str(changelog) + " (after append)",
                )
                sys.stdout.writelines(diff)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            elif not args.diff:
                print(f"dry-run: would add {heading!r} to {changelog} "
                      f"({len(raw)} -> {len(new_bytes)} bytes, newline={result['newline']})")
            return 0

        atomic_replace(changelog, new_bytes, original_hash)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"appended: {heading} -> {changelog} ({len(raw)} -> {len(new_bytes)} bytes)")
        return 0
    except ToolError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
