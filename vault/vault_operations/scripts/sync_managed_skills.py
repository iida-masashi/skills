#!/usr/bin/env python3
"""Sync managed local skills into this repository, sanitized for publication.

Some skills are kept as the canonical copy outside this repository (for
example in ~/workspace/custom-skills, where a local improvement loop edits
them and records internal rationale in skill.yaml). This script copies them
into vault/<skill>/ with the publication adjustments applied:

  - skill.yaml is truncated after `include_in_prompt:` (internal rationale
    and evidence handles are not published)
  - `.write-lock` and `__pycache__` are excluded
  - local absolute paths (~/workspace/custom-skills/<skill>/...) become
    repository-relative paths (../<skill>/...)
  - internal-only sections and references to skills that are not in this
    repository are removed
  - environment notes in OVERLAY are inserted into SKILL.md
  - SKILL.md gains frontmatter (name/description) when it has none

Dry-run by default: it reports new/changed/deleted/identical counts and
writes nothing. Pass --apply to write new and changed files. Files that
exist only in the repository are reported but never deleted unless
--delete is also given. A secret scan runs on the transformed content and
aborts --apply when it finds a credential, a home-directory path or an
e-mail address.

Usage:
  python3 sync_managed_skills.py [--source-root DIR] [--repo-root DIR]
                                 [--apply] [--delete] [--format text|json]
                                 [SKILL ...]

Default skills: bulk_edit_safety vault_push_safety
Exit code 0 when in sync (or after a successful --apply), 1 when a dry-run
finds differences, 2 on error.
"""
import argparse
import hashlib
import json
import os
import re
import sys

DEFAULT_SKILLS = ("bulk_edit_safety", "vault_push_safety")
FRONTMATTER = {
    "bulk_edit_safety": "Vaultの一括編集・分類移動・削除・長い判断リストの実行安全。範囲証明、バックアップ、完全性プリフライト、順次実行、進捗報告、残件の由来と内訳明示を行うときに使う。",
    "vault_push_safety": "Vault変更のPush・PR・マージ・同期・デプロイ・公開URL確認を別状態として扱い、未Push・リモートのみ・バイナリ保持をリポジトリごとに実測して安全に反映するときに使う。",
}
# Publication notes inserted right after the first "# " heading. They live here
# so that the next sync from the canonical copy does not drop them.
OVERLAY = {
    "vault_push_safety": (
        "## Applying this skill in Claude Code and other environments\n\n"
        "- Do not push, open a pull request, merge or deploy unless the user's "
        "current instruction asks for it. An earlier push instruction covers that "
        "batch only.\n\n"
        "- The connector push-files operation, approval cards, the classic PAT REST "
        "route and snapshot provenance files belong to the environment this skill "
        "was written in. Where they do not exist, use the repository and pull "
        "request tools of the current environment and skip those steps. Never "
        "obtain or ask for a token to get around a missing or refused approval.\n"),
}


def add_overlay(text, skill):
    note = OVERLAY.get(skill)
    if not note or note in text:
        return text
    return re.sub(r"^(# [^\n]*\n)", lambda m: m.group(1) + "\n" + note, text,
                  count=1, flags=re.M)


SECRET_RE = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|github_pat_|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY"
    r"|gh[opsur]_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|xai-[A-Za-z0-9]{20,}"
    r"|fc-[0-9a-f]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
    # personal paths and e-mail addresses must not be published either
    r"|/(?:Users|home)/[A-Za-z0-9._-]+/|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+"
    r"|\b[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b)")


def sanitize_md(text, skill):
    text = re.sub(r"\n## Available connectors\n.*?(?=\n## )", "\n", text, flags=re.S)
    text = re.sub(r"^- Use \[Choose a service integration route[^\n]*\n", "",
                  text, flags=re.M)
    text = text.replace(f"~/workspace/custom-skills/{skill}/", "")
    text = re.sub(r"~/workspace/custom-skills/([A-Za-z0-9_-]+)/", r"../\1/", text)
    text = text.replace("`~/workspace/skills/vault/vault-note-verification`",
                        "`../vault-note-verification/`")
    text = text.replace(
        "using `muse.skill_search` and the user's own skills collection "
        "under `~/workspace/skills`",
        "using the skills collection in this repository")
    text = text.replace(" with `muse.read`", "")
    text = text.replace("Open this file with `muse.read`", "Open this file")
    return text


def clean_skill_yaml(text):
    lines = []
    for line in text.splitlines():
        lines.append(line)
        if line.startswith("include_in_prompt:"):
            break
    return "\n".join(lines) + "\n"


def transform(skill, rel, data):
    """Return the bytes to publish for one source file."""
    if not rel.endswith((".md", ".yaml", ".txt", ".py")):
        return data
    text = data.decode("utf-8")
    if os.path.basename(rel) == "skill.yaml":
        text = clean_skill_yaml(text)
    if rel.endswith(".md"):
        text = sanitize_md(text, skill)
        if rel == "SKILL.md":
            text = add_overlay(text, skill)
    if rel == "SKILL.md" and skill in FRONTMATTER and not text.startswith("---\n"):
        text = (f"---\nname: {skill}\ndescription: {FRONTMATTER[skill]}\n---\n"
                + text)
    return text.encode("utf-8")


def collect(root):
    out = {}
    if not os.path.isdir(root):
        return out
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d != "__pycache__"]
        for f in sorted(fn):
            if f == ".write-lock":
                continue
            p = os.path.join(dp, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return out


def sync_skill(skill, source_root, repo_root, apply, delete):
    src_dir = os.path.join(source_root, skill)
    dst_dir = os.path.join(repo_root, "vault", skill)
    if not os.path.isdir(src_dir):
        return {"skill": skill, "error": f"source not found: {src_dir}"}
    source = {rel: transform(skill, rel, data)
              for rel, data in collect(src_dir).items()}
    current = collect(dst_dir)
    new = sorted(set(source) - set(current))
    changed = sorted(k for k in set(source) & set(current)
                     if source[k] != current[k])
    deleted = sorted(set(current) - set(source))
    identical = sum(1 for k in set(source) & set(current)
                    if source[k] == current[k])
    secret_hits = []
    for rel, data in sorted(source.items()):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if SECRET_RE.search(text):
            secret_hits.append(rel)
    result = {"skill": skill, "new": new, "changed": changed,
              "deleted": deleted, "identical": identical,
              "secret_hits": secret_hits, "applied": False}
    if apply:
        if secret_hits:
            result["error"] = "secret scan hit; not applied"
            return result
        for rel in new + changed:
            path = os.path.join(dst_dir, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(source[rel])
        if delete:
            for rel in deleted:
                os.remove(os.path.join(dst_dir, rel))
        result["applied"] = True
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("skills", nargs="*", default=list(DEFAULT_SKILLS))
    ap.add_argument("--source-root",
                    default=os.path.expanduser("~/workspace/custom-skills"))
    ap.add_argument("--repo-root",
                    default=os.path.abspath(os.path.join(
                        os.path.dirname(__file__), "..", "..", "..")))
    ap.add_argument("--apply", action="store_true",
                    help="write new/changed files (default: dry-run)")
    ap.add_argument("--delete", action="store_true",
                    help="with --apply, also delete repository-only files")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    args = ap.parse_args(argv)

    results = [sync_skill(s, args.source_root, args.repo_root,
                          args.apply, args.delete) for s in args.skills]
    errors = [r for r in results if r.get("error")]
    diffs = sum(len(r.get("new", [])) + len(r.get("changed", []))
                + len(r.get("deleted", [])) for r in results)
    if args.format == "json":
        print(json.dumps({"apply": args.apply, "results": results},
                         ensure_ascii=False, indent=2))
    else:
        for r in results:
            if r.get("error"):
                print(f"{r['skill']}: ERROR {r['error']}")
                continue
            print(f"{r['skill']}: new={len(r['new'])} changed={len(r['changed'])} "
                  f"deleted={len(r['deleted'])} identical={r['identical']} "
                  f"secret_hits={len(r['secret_hits'])}"
                  + (" applied" if r["applied"] else " (dry-run)"))
            for kind in ("new", "changed", "deleted"):
                for rel in r[kind]:
                    print(f"  {kind}: vault/{r['skill']}/{rel}")
    if errors:
        return 2
    if diffs and not args.apply:
        return 1
    if diffs and args.apply and any(
            r["deleted"] for r in results) and not args.delete:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
