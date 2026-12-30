#!/usr/bin/env python3
"""Read-only audit: sync whitelist vs workflow paths vs index/README mention.

Heuristic: extracts quoted path-like strings from _work/_sync*.py and
.github/workflows/*.yml and compares them with top-level vault entries.
A mention is not proof of publication; absence is a candidate to check.
Never writes.
"""
from __future__ import annotations
import argparse, json, os, re, sys
from pathlib import Path
QUOTED=re.compile(r"""["']([^"'\n]{1,200})["']""")
def pathlike(s):
    return bool(s) and not s.startswith(("http","#","-","$")) and not any(c in s for c in " \t&|;<>\\") and len(s)<=200
def extract(files):
    out=set()
    for f in files:
        if not f.is_file(): continue
        for m in QUOTED.finditer(f.read_text(encoding="utf-8",errors="replace")):
            s=m.group(1).strip()
            if pathlike(s): out.add(s)
    return out
def norm(s): return s.lstrip("!").removesuffix("/**").removesuffix("/*").rstrip("/")
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("vault", nargs="?", help="vault root path or awa|religion|cpg"); ap.add_argument("--format",choices=["text","json"],default="text"); ap.add_argument("--limit",type=int,default=200)
    args=ap.parse_args(); vault_arg=args.vault or os.environ.get("VAULT_ROOT") or "awa"
    env_map={"awa":"AWA_VAULT","religion":"RELIGION_VAULT","cpg":"CPG_VAULT"}
    vault_path=os.environ.get(env_map[vault_arg], str(Path.home()/"workspace"/f"{vault_arg}-vault")) if vault_arg in env_map else vault_arg
    root=Path(vault_path).expanduser().resolve()
    if not root.is_dir(): ap.error(f"vault not found: {root}")
    sync_files=sorted((root/"_work").glob("_sync*.py")) if (root/"_work").is_dir() else []
    wf_files=sorted((root/".github"/"workflows").glob("*.yml"))+sorted((root/".github"/"workflows").glob("*.yaml")) if (root/".github"/"workflows").is_dir() else []
    sync=extract(sync_files); wf=extract(wf_files)
    sync_n={norm(s) for s in sync}; wf_n={norm(s) for s in wf}
    negated={norm(s) for s in wf if s.startswith("!")}
    top=sorted(p.name for p in root.iterdir() if p.name not in {".git",".obsidian"})
    def mentioned(name,pool):
        if "**" in pool and name not in negated: return True
        return any(x==name or x.startswith(name+"/") for x in pool)
    rows=[]
    for name in top:
        rows.append({"entry":name,"in_sync_script":mentioned(name,sync_n),"in_workflow_paths":mentioned(name,wf_n),
                     "workflow_negated":mentioned(name,negated),
                     "reason":"candidate: check intended public/private scope" if mentioned(name,sync_n)!=mentioned(name,wf_n) or mentioned(name,negated) else ""})
    only_sync=sorted(x for x in sync_n-wf_n if not x.startswith(("_work",".github")))[:args.limit]
    only_wf=sorted(x for x in wf_n-sync_n if not x.startswith(("_work",".github")))[:args.limit]
    # Index/README mention check for body notes (candidate only).
    # Index kinds (3-vault common): README, 目次/ポータル/索引/カタログ in the
    # file name at any depth, domain maps (MOC_*), the master index
    # (00_MASTER_INDEX / *MASTER_INDEX*), and company/subfolder indexes
    # (00_INDEX_* / 00_Index / *_INDEX_*). Aggregate pages under an index folder that
    # are not themselves indexes (glossaries, dashboards) do not count.
    # Source/evidence and internal folders never count as indexes.
    def is_index(p):
        rel=p.relative_to(root)
        if any(part in {".git",".github","_work","templates","資料","sources"} for part in rel.parts):
            return False
        stem=p.stem
        if p.name=="README.md": return True
        if any(k in p.name for k in ("目次","ポータル","索引","カタログ")): return True
        if stem.startswith("MOC_") or stem.lower().startswith("00_index") or "_INDEX_" in stem: return True
        if "MASTER_INDEX" in stem: return True
        return False
    index_files=[p for p in root.rglob("*.md") if is_index(p)]
    index_text="\n".join(p.read_text(encoding="utf-8",errors="replace") for p in index_files)
    unmentioned=[]
    for p in sorted(root.rglob("*.md")):
        rel=p.relative_to(root)
        if any(part in {".git",".github","_work","templates","資料","sources"} for part in rel.parts): continue
        if p in index_files or p.name=="CHANGELOG_FactCheck.md": continue
        if p.stem not in index_text and rel.as_posix()[:-3] not in index_text:
            unmentioned.append(rel.as_posix())
    result={"vault":str(root),"sync_scripts":[str(p.relative_to(root)) for p in sync_files],"workflows":[str(p.relative_to(root)) for p in wf_files],
            "top_level":rows,"paths_only_in_sync":only_sync,"paths_only_in_workflow":only_wf,
            "index_files":[str(p.relative_to(root)) for p in index_files],"index_files_count":len(index_files),
            "notes_not_mentioned_in_index_or_readme":unmentioned[:args.limit],"notes_not_mentioned_count":len(unmentioned),
            "limits":"Quoted-string heuristic. Verify against the sync script logic, builder ignore patterns, deploy result and the live public URL separately."}
    if args.format=="json": print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        print(f"vault={root} sync={[p.name for p in sync_files]} workflows={[p.name for p in wf_files]}")
        for r in rows: print(r)
        print("only_in_sync:",only_sync); print("only_in_workflow:",only_wf)
        print("notes_not_mentioned_in_index_or_readme:",len(unmentioned),unmentioned[:args.limit])
        print("limits:",result["limits"])
    return 0
if __name__=="__main__": sys.exit(main())
