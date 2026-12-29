#!/usr/bin/env python3
"""Mechanical half of merging notes: aliases + wikilink retargeting.

Merging content (what to keep, what is duplicate) is a judgement call and
stays manual.  What broke repeatedly in one-off merge scripts was the
mechanical follow-through, which this tool fixes:

  * old title, old full path and the old note's own aliases are added to
    the merge target's frontmatter `aliases` (existing aliases kept);
  * wikilinks [[old]], [[old|display]], [[old#anchor]] and the table-cell
    escaped form [[old\\|display]] across the vault are retargeted to
    [[target...]], preserving display text, anchor and the escape;
  * CHANGELOG_FactCheck.md is never rewritten (history keeps old names);
    frontmatter alias lines are never rewritten (redirects stay intact);
  * dry-run by default; --apply requires --backup-dir (or --no-backup);
  * JSON report (--json) with per-file replacement counts and reasons.

The old note file itself is NOT deleted by this tool: delete it (or keep
it as a stub) only after reviewing the dry-run, so a mistaken merge can
still be undone from the backup.

Examples:
  vault_merge_links.py --vault awa --target "理論・研究/.../統合先.md" \
      --from-file ~/workspace/<work>/backup/.../統合元.md     # dry-run
  vault_merge_links.py --vault awa --target ... --old-title 旧題名 \
      --apply --backup-dir ~/workspace/<work>/backup --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vault_common import (  # noqa: E402
    CHANGELOG_NAME, ToolError, add_aliases, atomic_write, backup_path,
    emit, get_aliases, iter_files, read_text, resolve_vault_root, safe_rel,
)


def retarget(text: str, old_stems: list[str], new_stem: str) -> tuple[str, int]:
    """Rewrite [[old]], [[old|disp]], [[old\\|disp]] (table cells),
    [[old#anchor]] outside alias lines."""
    count = 0
    lines = text.split("\n")
    out = []
    in_fm = bool(lines) and lines[0].strip() == "---"
    in_alias_block = False
    patterns = [
        re.compile(r"\[\[" + re.escape(old) + r"(?=\\?\||[\]#])")
        for old in sorted(old_stems, key=len, reverse=True) if old
    ]
    for i, line in enumerate(lines):
        if i > 0 and in_fm and line.strip() == "---":
            in_fm = False
            in_alias_block = False
        alias_line = in_fm and (line.startswith("aliases:")
                                or (in_alias_block and re.match(r"^\s+-\s+", line)))
        if in_fm and line.startswith("aliases:"):
            in_alias_block = line.strip() == "aliases:"
        elif in_fm and not re.match(r"^\s+-\s+", line):
            in_alias_block = False
        if alias_line:
            out.append(line)
            continue
        new_line = line
        for pat in patterns:
            new_line, n = pat.subn("[[" + new_stem, new_line)
            count += n
        out.append(new_line)
    return "\n".join(out), count


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vault", choices=["awa", "religion", "cpg"])
    ap.add_argument("--vault-root")
    ap.add_argument("--target", required=True, help="merge target, vault-relative .md path")
    ap.add_argument("--old-title", action="append", default=[],
                    help="old note title / basename (repeatable)")
    ap.add_argument("--old-path", action="append", default=[],
                    help="old vault-relative path (repeatable; .md optional)")
    ap.add_argument("--from-file", action="append", default=[],
                    help="old note file (e.g. its backup) to harvest title+aliases from")
    ap.add_argument("--exclude-dir", action="append", default=[])
    ap.add_argument("--apply", action="store_true",
                    help="execute (default is dry-run)")
    ap.add_argument("--backup-dir", help="backup destination (required with --apply)")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        root = resolve_vault_root(args.vault, args.vault_root)
        target_rel = args.target.strip("/")
        target = safe_rel(root, target_rel)
        if not target.is_file() or not target_rel.endswith(".md"):
            raise ToolError(f"target note not found: {target_rel}")
        new_stem = Path(target_rel).stem

        old_stems: list[str] = []
        aliases_to_add: list[str] = []

        def note_old(stem: str, alias: str | None = None):
            if stem and stem != new_stem and stem not in old_stems:
                old_stems.append(stem)
            if alias and alias not in aliases_to_add:
                aliases_to_add.append(alias)

        for title in args.old_title:
            note_old(title, title)
        for old_path in args.old_path:
            p = old_path.strip("/")
            stem_path = p[:-3] if p.endswith(".md") else p
            note_old(Path(stem_path).name, stem_path)
        for from_file in args.from_file:
            fp = Path(from_file).expanduser()
            text = read_text(fp)
            if text is None:
                raise ToolError(f"cannot read --from-file: {from_file}")
            note_old(fp.stem, fp.stem)
            for alias in get_aliases(text):
                # Harvested aliases become target aliases; a bare-title alias
                # is also a possible wikilink target, a path alias is not
                # rewritten as a stem (it still resolves via the alias).
                if alias not in aliases_to_add:
                    aliases_to_add.append(alias)
                if "/" not in alias:
                    note_old(alias)
        if not old_stems and not aliases_to_add:
            raise ToolError("specify at least one of --old-title/--old-path/--from-file")

        exclude = tuple([".git", ".obsidian", "_work", "templates"] + args.exclude_dir)
        changes = []
        for p, rel in iter_files(root, exclude):
            if p.name == CHANGELOG_NAME or rel == target_rel:
                continue
            text = read_text(p)
            if text is None:
                continue
            _, n = retarget(text, old_stems, new_stem)
            if n:
                changes.append({"file": rel, "replacements": n,
                                "reason": f"wikilink(s) to merged note {old_stems}"})
        target_text = read_text(target) or ""
        _, would_add = add_aliases(target_text, aliases_to_add)

        result = {
            "tool": "vault_merge_links", "vault_root": str(root),
            "dry_run": not args.apply, "target": target_rel,
            "old_stems": old_stems, "aliases_to_add": would_add,
            "reference_files": changes,
            "note": "old note file is not deleted by this tool",
        }
        if not args.apply:
            result["status"] = "dry-run"
            emit(result, args.json, [
                f"dry-run: target {target_rel}, aliases to add {would_add}, "
                f"{len(changes)} files with {sum(c['replacements'] for c in changes)} "
                f"wikilinks to retarget; nothing written",
            ])
            return 0
        if not args.backup_dir and not args.no_backup:
            raise ToolError("--apply requires --backup-dir (or explicit --no-backup)")
        backup_dir = Path(args.backup_dir).expanduser() if args.backup_dir else None
        backed_up = 0
        if backup_dir:
            backup_path(target, root, backup_dir)
            backed_up += 1
            for c in changes:
                backup_path(root / c["file"], root, backup_dir)
                backed_up += 1
        changed = 0
        for c in changes:
            p = root / c["file"]
            text = read_text(p)
            if text is None:
                continue
            new_text, n = retarget(text, old_stems, new_stem)
            if n and new_text != text:
                atomic_write(p, new_text)
                changed += 1
        new_target, added = add_aliases(read_text(target) or "", aliases_to_add)
        if added:
            atomic_write(target, new_target)
        result.update(status="applied", aliases_added=added,
                      reference_files_changed=changed, backed_up=backed_up)
        emit(result, args.json, [
            f"applied: {len(added)} aliases added to {target_rel}, "
            f"{changed} files retargeted, backup entries {backed_up}. "
            f"Old note file left in place; delete it after review.",
        ])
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
