#!/usr/bin/env python3
"""Move / rename vault notes and folders from an explicit plan.

Generalises the one-off scripts written for the 2026-12-29 reorganisation
(rename_shosai.py and the per-work move scripts that emitted moves.json).
The judgement part (which note belongs where) stays with the operator;
this tool does the mechanical, breakage-prone part:

  * plan validation: source exists, destination free, no duplicate or
    nested/overlapping moves, no escape outside the vault;
  * dry-run by default -- nothing is written without --apply;
  * backup of every moved file/folder and every reference file that will
    be rewritten (apply requires --backup-dir, or explicit --no-backup);
  * old full path (without .md) added to frontmatter `aliases` of every
    moved note, so old public URLs keep redirecting;
  * reference rewriting for renamed basenames / moved paths in wikilinks
    and full-path mentions, skipping frontmatter alias lines (redirects)
    and CHANGELOG_FactCheck.md (history).  Plain-text occurrences are
    only rewritten with --replace-plain (false-positive risk is reported);
  * optional folder-overview follow: _work/folder_overviews/<old> moves
    with the folder and gains the old folder path as an alias;
  * machine-readable JSON report (--json) including per-move `reason`
    and every problem found; --write-plan writes the validated plan as
    moves.json-compatible JSON.

Plan formats (paths are vault-relative, posix separators):
  {"old/path.md": "new/path.md", ...}                      (moves.json style)
  [{"old": "...", "new": "...", "reason": "..."}, ...]

Suffix scan (rename_shosai.py generalisation): generate a plan for every
folder/note whose name ends with --scan-suffix.  If a sibling hub note
<base>.md exists, stripping the suffix would collide the folder page
with the hub note, so --fallback-suffix is used instead; otherwise the
suffix is stripped.  The scan only *proposes* a plan; review it, then
apply with --plan.

Examples:
  vault_move.py --vault awa --plan moves.json                 # dry-run
  vault_move.py --vault awa --plan moves.json --apply \
      --backup-dir ~/workspace/<work>/backup --json
  vault_move.py --vault awa --scan-suffix _詳細 \
      --fallback-suffix _各論 --write-plan plan.json          # propose only
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vault_common import (  # noqa: E402
    CHANGELOG_NAME, ToolError, add_aliases, atomic_write, backup_path,
    emit, iter_files, read_text, replace_outside_aliases, resolve_vault_root,
    safe_rel,
)


def load_plan(path: str) -> list[dict]:
    try:
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ToolError(f"cannot read plan {path}: {exc}") from exc
    moves = []
    if isinstance(data, dict):
        for old, new in data.items():
            moves.append({"old": old, "new": new, "reason": "plan file (moves.json style)"})
    elif isinstance(data, list):
        for i, item in enumerate(data):
            if not isinstance(item, dict) or "old" not in item or "new" not in item:
                raise ToolError(f"plan[{i}] must be an object with old/new")
            moves.append({"old": item["old"], "new": item["new"],
                          "reason": item.get("reason", "plan file")})
    else:
        raise ToolError("plan must be a JSON object {old: new} or a list of {old, new}")
    if not moves:
        raise ToolError("plan is empty")
    return moves


def scan_suffix(root: Path, suffix: str, fallback: str, kinds: set[str],
                exclude_dirs: tuple[str, ...]) -> list[dict]:
    """Propose renames for names ending with `suffix` (rename_shosai rule)."""
    moves = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in set(exclude_dirs))
        dp = Path(dirpath)
        if "folder" in kinds:
            for d in list(dirnames):
                if not d.endswith(suffix) or d == suffix:
                    continue
                base = d[: -len(suffix)]
                sibling = (dp / (base + ".md")).is_file()
                new_name = base + fallback if sibling else base
                moves.append({
                    "old": (dp / d).relative_to(root).as_posix(),
                    "new": (dp / new_name).relative_to(root).as_posix(),
                    "reason": (f"suffix scan {suffix!r}: sibling hub {base}.md exists, "
                               f"stripping would collide -> {fallback!r}"
                               if sibling else
                               f"suffix scan {suffix!r}: no sibling hub, strip suffix"),
                })
        if "note" in kinds:
            for f in sorted(filenames):
                if not f.endswith(".md"):
                    continue
                stem = f[:-3]
                m = re.match(rf"^(.*){re.escape(suffix)}(\d*)$", stem)
                if not m or not m.group(1):
                    continue
                base, num = m.group(1), m.group(2)
                sibling = (dp / (base + ".md")).is_file()
                new_stem = base + fallback + num if sibling else base + num
                moves.append({
                    "old": (dp / f).relative_to(root).as_posix(),
                    "new": (dp / (new_stem + ".md")).relative_to(root).as_posix(),
                    "reason": (f"suffix scan {suffix!r}: sibling base note {base}.md exists, "
                               f"stripping would collide -> {fallback!r}"
                               if sibling else
                               f"suffix scan {suffix!r}: no sibling base note, strip suffix"),
                })
    # A folder move already carries its children; drop note moves inside a
    # moved folder so the plan has no overlapping entries.
    folder_olds = [m["old"] for m in moves if not m["old"].endswith(".md")]
    moves = [m for m in moves
             if not any(m["old"].startswith(fo + "/") for fo in folder_olds)]
    return moves


def validate(root: Path, moves: list[dict]) -> list[str]:
    problems = []
    olds = [m["old"].strip("/") for m in moves]
    news = [m["new"].strip("/") for m in moves]
    for m, old, new in zip(moves, olds, news):
        m["old"], m["new"] = old, new
        try:
            src, dst = safe_rel(root, old), safe_rel(root, new)
        except ToolError as exc:
            problems.append(str(exc))
            continue
        if old == new:
            problems.append(f"no-op move: {old}")
        if not src.exists():
            problems.append(f"source not found: {old}")
        if dst.exists():
            problems.append(f"destination already exists (collision): {new}")
        if new.startswith(old + "/"):
            problems.append(f"destination inside source: {old} -> {new}")
        m["kind"] = "folder" if src.is_dir() else "note"
    if len(set(olds)) != len(olds):
        problems.append("duplicate sources in plan")
    if len(set(news)) != len(news):
        problems.append("duplicate destinations in plan")
    for a in olds:
        for b in olds:
            if a != b and b.startswith(a + "/"):
                problems.append(f"overlapping moves: {a} contains {b}")
    return problems


def moved_notes(root: Path, moves: list[dict]) -> list[dict]:
    """Every .md that will move, with old/new vault-relative paths."""
    out = []
    for m in moves:
        src = safe_rel(root, m["old"])
        if src.is_dir():
            for p, rel in iter_files(src, exclude_dirs=()):
                out.append({"old": f"{m['old']}/{rel}",
                            "new": f"{m['new']}/{rel}"})
        elif m["old"].endswith(".md"):
            out.append({"old": m["old"], "new": m["new"]})
    return out


def reference_pairs(moves: list[dict], notes: list[dict],
                    replace_plain: bool) -> list[tuple[str, str]]:
    """(old, new) text pairs for reference rewriting, longest first."""
    pairs: dict[str, str] = {}
    for n in notes:
        pairs[n["old"][:-3]] = n["new"][:-3]          # full path, no .md
        pairs[n["old"]] = n["new"]                    # full path with .md
    for m in moves:
        old_base = Path(m["old"]).name
        new_base = Path(m["new"]).name
        if old_base != new_base:
            old_stem = old_base[:-3] if old_base.endswith(".md") else old_base
            new_stem = new_base[:-3] if new_base.endswith(".md") else new_base
            # Wikilink forms only, unless plain replacement was requested:
            # a bare basename in prose may be a different thing entirely.
            for open_, close in (("[[", "]]"), ("[[", "|"), ("[[", "#")):
                pairs[f"{open_}{old_stem}{close}"] = f"{open_}{new_stem}{close}"
            if replace_plain:
                pairs[old_stem] = new_stem
    return sorted(pairs.items(), key=lambda kv: -len(kv[0]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vault", choices=["awa", "religion", "cpg"])
    ap.add_argument("--vault-root")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--plan", help="plan JSON file ({old:new} or [{old,new,reason}])")
    src.add_argument("--scan-suffix", help="propose renames for names ending with this suffix")
    ap.add_argument("--fallback-suffix", default="_各論",
                    help="suffix used when stripping would collide with a sibling hub")
    ap.add_argument("--kinds", default="folder,note",
                    help="scan kinds: comma list of folder,note")
    ap.add_argument("--exclude-dir", action="append", default=[],
                    help="extra directory name to exclude (repeatable)")
    ap.add_argument("--apply", action="store_true",
                    help="execute (default is dry-run: validate and report only)")
    ap.add_argument("--backup-dir", help="backup destination (required with --apply)")
    ap.add_argument("--no-backup", action="store_true",
                    help="apply without backup (not recommended)")
    ap.add_argument("--replace-plain", action="store_true",
                    help="also replace bare old basenames in prose (false positives possible)")
    ap.add_argument("--also-move-overview", action="store_true",
                    help="move _work/folder_overviews/<old> with moved folders")
    ap.add_argument("--write-plan", help="write the validated plan JSON to this path")
    ap.add_argument("--json", action="store_true", help="machine-readable JSON report")
    args = ap.parse_args(argv)
    try:
        root = resolve_vault_root(args.vault, args.vault_root)
        exclude = tuple([".git", ".obsidian", "_work", "templates"] + args.exclude_dir)
        if args.plan:
            moves = load_plan(args.plan)
        else:
            kinds = {k.strip() for k in args.kinds.split(",") if k.strip()}
            if not kinds <= {"folder", "note"}:
                raise ToolError("--kinds must be a comma list of folder,note")
            moves = scan_suffix(root, args.scan_suffix, args.fallback_suffix,
                                kinds, exclude)
            if not moves:
                raise ToolError(f"no names end with {args.scan_suffix!r} in scope")
        problems = validate(root, moves)
        notes = moved_notes(root, moves) if not problems else []
        pairs = reference_pairs(moves, notes, args.replace_plain)

        # Reference files that would change (scan only; nothing written yet).
        ref_changes = []
        if not problems:
            for p, rel in iter_files(root, exclude):
                if p.name == CHANGELOG_NAME:
                    continue
                text = read_text(p)
                if text is None:
                    continue
                _, count = replace_outside_aliases(text, pairs)
                if count:
                    ref_changes.append({"file": rel, "replacements": count})

        result = {
            "tool": "vault_move", "vault_root": str(root),
            "dry_run": not args.apply, "moves": moves,
            "notes_moved": len(notes), "reference_files": ref_changes,
            "problems": problems,
        }
        if args.write_plan:
            Path(args.write_plan).expanduser().write_text(
                json.dumps(moves, ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8")
            result["plan_written"] = args.write_plan
        if problems:
            result["status"] = "invalid"
            emit(result, args.json,
                 [f"invalid plan ({len(problems)} problems):"] +
                 [f"  - {p}" for p in problems])
            return 2
        if not args.apply:
            result["status"] = "dry-run"
            emit(result, args.json, [
                f"dry-run: {len(moves)} moves, {len(notes)} notes, "
                f"{len(ref_changes)} reference files would change; nothing written",
                *[f"  {m['old']} -> {m['new']}  ({m['reason']})" for m in moves],
            ])
            return 0
        if not args.backup_dir and not args.no_backup:
            raise ToolError("--apply requires --backup-dir (or explicit --no-backup)")
        backup_dir = Path(args.backup_dir).expanduser() if args.backup_dir else None

        # --- backup: moved sources + reference files outside moved trees ---
        backed_up = 0
        if backup_dir:
            for m in moves:
                backup_path(safe_rel(root, m["old"]), root, backup_dir)
                backed_up += 1
            for rc in ref_changes:
                if not any(rc["file"].startswith(m["old"] + "/") or rc["file"] == m["old"]
                           for m in moves):
                    backup_path(root / rc["file"], root, backup_dir)
                    backed_up += 1

        # --- move (deepest sources first so parents do not swallow children;
        # validation already forbids overlap, order is only belt-and-braces)
        overview_moves = []
        for m in sorted(moves, key=lambda x: -x["old"].count("/")):
            src_p, dst_p = safe_rel(root, m["old"]), safe_rel(root, m["new"])
            dst_p.parent.mkdir(parents=True, exist_ok=True)
            os.rename(src_p, dst_p)
            if args.also_move_overview and m["kind"] == "folder":
                ov_root = root / "_work" / "folder_overviews"
                for suffix in (".md", ""):
                    ov_src = ov_root / (m["old"] + suffix)
                    if ov_src.exists():
                        ov_dst = ov_root / (m["new"] + suffix)
                        if backup_dir:
                            backup_path(ov_src, root, backup_dir)
                        ov_dst.parent.mkdir(parents=True, exist_ok=True)
                        os.rename(ov_src, ov_dst)
                        overview_moves.append({"old": m["old"] + suffix,
                                               "new": m["new"] + suffix})

        # --- reference rewriting (before alias insertion, alias lines skipped)
        changed_files = 0
        for p, rel in iter_files(root, exclude):
            if p.name == CHANGELOG_NAME:
                continue
            text = read_text(p)
            if text is None:
                continue
            new_text, count = replace_outside_aliases(text, pairs)
            if count and new_text != text:
                atomic_write(p, new_text)
                changed_files += 1

        # --- old-path aliases on moved notes (+ folder overviews) ---
        aliases_added = 0
        for n in notes:
            p = root / n["new"]
            text = read_text(p)
            if text is None:
                continue
            new_text, added = add_aliases(text, [n["old"][:-3]])
            if added:
                atomic_write(p, new_text)
                aliases_added += len(added)
        for ov in overview_moves:
            if ov["new"].endswith(".md"):
                p = root / "_work" / "folder_overviews" / ov["new"]
                text = read_text(p)
                if text is not None:
                    new_text, added = add_aliases(text, [ov["old"][:-3]])
                    if added:
                        atomic_write(p, new_text)
                        aliases_added += len(added)

        result.update(status="applied", backed_up=backed_up,
                      reference_files_changed=changed_files,
                      aliases_added=aliases_added,
                      overview_moves=overview_moves)
        emit(result, args.json, [
            f"applied: {len(moves)} moves, {len(notes)} notes, "
            f"{changed_files} reference files rewritten, "
            f"{aliases_added} old-path aliases added, backup entries {backed_up}",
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
