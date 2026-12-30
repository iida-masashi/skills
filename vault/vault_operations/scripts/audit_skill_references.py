#!/usr/bin/env python3
"""Audit that skills referenced from this repository actually exist in it.

Checks, read-only:
  1. Every skill directory (business/dev/vault/<name>) has SKILL.md whose
     frontmatter `name` matches the directory name.
  2. Every skill is linked from the root README, and every README link to a
     skill directory resolves.
  3. Backtick-quoted names mentioned as skills (near words such as スキル,
     併用, 読んで, 適用, 入口, 正本) in README.md and each SKILL.md exist as
     skill directories. This is a heuristic: names that are not skills can be
     allowlisted with --allow, and unresolved names are candidates to check,
     not verdicts.

Usage:
  python3 audit_skill_references.py [repo-root] [--format text|json]
                                    [--allow NAME ...]

Exit code 0 when no issue is found, 1 otherwise.
"""
import argparse
import json
import os
import re
import sys

CATEGORIES = ("business", "dev", "vault")
# Backtick tokens that look like skill names but are known non-skills.
DEFAULT_ALLOW = {
    # Retired skill names mentioned as history, and non-skill words that
    # happen to appear near skill-reference wording.
    "vault-sync", "vault-search", "build-tools", "description", "doctor",
    "feedback_backlog_closure_staleness", "flutter", "function",
    "paragraphs", "reason",
}
TOKEN_RE = re.compile(r"`([a-z][a-z0-9]*(?:[_-][a-z0-9]+)*)`")
CONTEXT_RE = re.compile(r"スキル|併用|読んで|読み|適用|入口|正本")
FRONTMATTER_NAME_RE = re.compile(r"^---\n.*?^name:\s*(\S+)\s*$", re.S | re.M)
README_LINK_RE = re.compile(r"\]\(\./(business|dev|vault)/([A-Za-z0-9_-]+)/?\)")


def read_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def collect_skills(root):
    skills = {}
    for cat in CATEGORIES:
        cat_dir = os.path.join(root, cat)
        if not os.path.isdir(cat_dir):
            continue
        for name in sorted(os.listdir(cat_dir)):
            if os.path.isdir(os.path.join(cat_dir, name)):
                skills[name] = os.path.join(cat, name)
    return skills


def audit(root, allow):
    issues = []
    skills = collect_skills(root)

    for name, rel in sorted(skills.items()):
        skill_md = os.path.join(root, rel, "SKILL.md")
        if not os.path.isfile(skill_md):
            issues.append({"kind": "missing_skill_md", "skill": name, "path": rel})
            continue
        text = read_text(skill_md)
        m = FRONTMATTER_NAME_RE.search(text)
        if not m:
            issues.append({"kind": "missing_frontmatter_name", "skill": name,
                           "path": os.path.join(rel, "SKILL.md")})
        elif m.group(1) != name:
            issues.append({"kind": "frontmatter_name_mismatch", "skill": name,
                           "frontmatter_name": m.group(1),
                           "path": os.path.join(rel, "SKILL.md")})

    readme_path = os.path.join(root, "README.md")
    readme = read_text(readme_path) if os.path.isfile(readme_path) else ""
    linked = {(cat, name) for cat, name in README_LINK_RE.findall(readme)}
    for name, rel in sorted(skills.items()):
        cat = rel.split(os.sep)[0]
        if (cat, name) not in linked:
            issues.append({"kind": "not_linked_from_readme", "skill": name, "path": rel})
    for cat, name in sorted(linked):
        if name not in skills:
            issues.append({"kind": "readme_link_unresolved", "skill": name,
                           "path": f"{cat}/{name}"})

    scan_files = [("README.md", readme)]
    for name, rel in sorted(skills.items()):
        p = os.path.join(root, rel, "SKILL.md")
        if os.path.isfile(p):
            scan_files.append((os.path.join(rel, "SKILL.md"),
                               read_text(p)))
    referenced = {}
    for path, text in scan_files:
        for m in TOKEN_RE.finditer(text):
            token = m.group(1)
            if "_" not in token and "-" not in token and len(token) < 6:
                continue
            window = text[max(0, m.start() - 40):m.end() + 40]
            if not CONTEXT_RE.search(window):
                continue
            if token not in skills and token not in allow:
                referenced.setdefault(token, set()).add(path)
    for token, paths in sorted(referenced.items()):
        issues.append({"kind": "referenced_skill_missing", "skill": token,
                       "referenced_from": sorted(paths)})

    return {"root": root, "skills": len(skills),
            "by_category": {c: sum(1 for r in skills.values()
                                   if r.split(os.sep)[0] == c)
                            for c in CATEGORIES},
            "issues": issues}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", nargs="?", default=".",
                    help="skills repository root (default: current directory)")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--allow", action="append", default=[],
                    help="backtick name that is not a skill (repeatable)")
    args = ap.parse_args(argv)

    result = audit(os.path.abspath(args.root), DEFAULT_ALLOW | set(args.allow))
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"skills: {result['skills']} {result['by_category']}")
        if not result["issues"]:
            print("issues: 0")
        for issue in result["issues"]:
            print(f"issue: {issue['kind']}: {issue['skill']}"
                  + (f" ({issue.get('path', '')})" if issue.get("path") else "")
                  + (f" referenced from {', '.join(issue['referenced_from'])}"
                     if issue.get("referenced_from") else ""))
    return 1 if result["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())
