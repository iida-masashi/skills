#!/usr/bin/env python3
"""Read-only wikilink / full-path / ambiguity / unlinked-source audit.

Dry-run by design: this tool never writes to the vault.  Unlinked-source
results are candidates only; deletion requires reading the content and
confirming it is wholly unrelated (see SKILL.md).
"""
from __future__ import annotations
import argparse, json, os, posixpath, re, sys
from collections import defaultdict
from pathlib import Path

EXCLUDE = {".git", ".obsidian", "_work", "__pycache__"}
LINK_RE = re.compile(r"!?\[\[([^\]]+)\]\]")
FENCE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")

def md_files(root: Path, include_work: bool):
    out=[]
    for p in root.rglob("*.md"):
        rel=p.relative_to(root)
        if any(part in EXCLUDE for part in rel.parts) and not include_work:
            continue
        out.append(p)
    return sorted(out)

def aliases(text: str):
    m=re.match(r"---\n(.*?)\n---", text, re.S)
    if not m: return []
    lines=m.group(1).splitlines(); out=[]; in_alias=False
    for line in lines:
        if re.match(r"aliases\s*:", line):
            in_alias=True
            rest=line.split(":",1)[1].strip()
            if rest.startswith("["):
                out += [x.strip().strip("'\"") for x in rest.strip("[]").split(",") if x.strip()]
                in_alias=False
            elif rest:
                out.append(rest.strip("'\"")); in_alias=False
            continue
        if in_alias:
            mm=re.match(r"\s*-\s+(.+)", line)
            if mm: out.append(mm.group(1).strip().strip("'\""))
            elif line and not line.startswith(" "): in_alias=False
    return out

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("vault", nargs="?", help="vault root path or awa|religion|cpg")
    ap.add_argument("--source-dir", action="append", default=[], help="source dir relative to vault (repeatable), e.g. 資料 or sources")
    ap.add_argument("--include-work", action="store_true")
    ap.add_argument("--format", choices=["text","json"], default="text")
    ap.add_argument("--limit", type=int, default=200, help="max issue rows per category in output")
    args=ap.parse_args()
    vault_arg=args.vault or os.environ.get("VAULT_ROOT") or "awa"
    env_map={"awa":"AWA_VAULT","religion":"RELIGION_VAULT","cpg":"CPG_VAULT"}
    vault_path=os.environ.get(env_map[vault_arg], str(Path.home()/"workspace"/f"{vault_arg}-vault")) if vault_arg in env_map else vault_arg
    root=Path(vault_path).expanduser().resolve()
    if not root.is_dir(): ap.error(f"vault not found: {root}")
    files=md_files(root,args.include_work)
    by_stem=defaultdict(list); by_path={}; by_alias=defaultdict(list); texts={}
    all_files={q.relative_to(root).as_posix() for q in root.rglob("*") if q.is_file() and not any(part in EXCLUDE for part in q.relative_to(root).parts)}
    by_filename={}
    for rel in all_files: by_filename.setdefault(Path(rel).name,[]).append(rel)
    for p in files:
        rel=p.relative_to(root).as_posix()
        by_stem[p.stem].append(rel); by_path[rel[:-3]]=rel
        text=p.read_bytes().decode("utf-8",errors="replace"); texts[rel]=text
        for a in aliases(text): by_alias[a].append(rel)
    # フォルダ概要（_work/folder_overviews/<フォルダ>.md）は同期時に
    # content/<フォルダ>/index.md になるため、その aliases は公開側で
    # 旧URL転送として解決する（2027-01-01: 入口ノートをフォルダページへ
    # 統合した際、旧題名wikilink31件が未解決に誤検出された）。
    # リンク元としては数えず、転送先としてだけ登録する。
    overviews=root/"_work"/"folder_overviews"
    if overviews.is_dir():
        for p in sorted(overviews.rglob("*.md")):
            folder_rel=p.relative_to(overviews).with_suffix("").as_posix()
            text=p.read_bytes().decode("utf-8",errors="replace")
            for a in aliases(text): by_alias[a].append(folder_rel+"/index.md")
    # Quartz "shortest" 解決リスク（2026-12-30）: FrontMatterプラグインが
    # alias slugもallSlugsへ入れるため、旧フルパスalias（basenameが現行と
    # 同じ）があるノートはbasename slugが2件になり、basename wikilinkが
    # ルート絶対パスへフォールバックして公開側で404になる。Vault内では
    # 解決できるため未解決には数えず、リスク件数として別掲する。
    # 同期時sanitize（expand_ambiguous_basename_links）がcontent側で
    # フルパス化して防ぐ。ここは残存規模の実測用。
    slug_base_count=defaultdict(int)
    for rel in by_path: slug_base_count[Path(rel).name]+=1
    for a in by_alias: slug_base_count[a.rstrip("/").split("/")[-1]]+=len(by_alias[a])
    quartz_risk_links=0; quartz_risk_targets=set(); quartz_risk_files=set()
    issues=[]; inbound=set(); total=0; fullpath=0; ignored_changelog_unresolved=0; resolved_relative=0
    for rel,text in texts.items():
        clean=INLINE_CODE_RE.sub("",FENCE_RE.sub("",text))
        for m in LINK_RE.finditer(clean):
            total+=1
            target=m.group(1).split("|")[0].split("#")[0].split("^")[0].strip().rstrip("\\").strip()
            line=clean[:m.start()].count("\n")+1
            if not target or target.startswith(("http://","https://")): continue
            if "{" in target or "}" in target:
                issues.append({"kind":"placeholder","file":rel,"line":line,"target":target,"reason":"template placeholder; confirm intentional"}); continue
            if target.lower().endswith(".md"):
                issues.append({"kind":"md_suffix","file":rel,"line":line,"target":target,"reason":".md-suffixed wikilink is prohibited"})
                target=target[:-3]
            if "/" in target: fullpath+=1
            elif slug_base_count.get(target,0)>1 and len(by_stem.get(target,[]))==1:
                quartz_risk_links+=1; quartz_risk_targets.add(target); quartz_risk_files.add(rel)
            resolved=None; ambiguous=[]
            # リンク元ファイルからの相対パス（例: images/page_0001.jpg、../Note）が実在すれば解決済み。
            # 2026-12-26改善: awaで実在する相対画像埋め込み349件が未解決に誤検出されていた。
            rel_candidate=posixpath.normpath(posixpath.join(posixpath.dirname(rel),target))
            if rel_candidate==".." or rel_candidate.startswith("../"):
                rel_candidate=None  # Vault外へ出る相対パスは解決対象にしない
            if target in all_files: resolved=target
            elif target+".md" in all_files: resolved=target+".md"
            elif "/" in target and rel_candidate and rel_candidate!=target and rel_candidate in all_files:
                resolved=rel_candidate; resolved_relative+=1
            elif "/" in target and rel_candidate and rel_candidate!=target and rel_candidate+".md" in all_files:
                resolved=rel_candidate+".md"; resolved_relative+=1
            elif "/" not in target and len(by_filename.get(target,[]))==1: resolved=by_filename[target][0]
            elif target in by_path: resolved=by_path[target]
            elif "/" not in target and len(by_stem.get(target,[]))==1: resolved=by_stem[target][0]
            elif "/" not in target and len(by_stem.get(target,[]))>1: ambiguous=by_stem[target]
            elif len(by_alias.get(target,[]))==1: resolved=by_alias[target][0]
            elif len(by_alias.get(target,[]))>1: ambiguous=by_alias[target]
            if resolved: inbound.add(resolved)
            elif ambiguous:
                issues.append({"kind":"ambiguous","file":rel,"line":line,"target":target,"candidates":ambiguous,"reason":"same basename/alias in multiple files; use full path only where needed"})
            elif rel=="CHANGELOG_FactCheck.md":
                # 2026-12-26本人決定: CHANGELOG内の未解決リンクは無視してよい
                # （改訂履歴が旧ノート名・削除済みパスを指すのは正常）。件数だけ記録する。
                ignored_changelog_unresolved+=1
            else:
                issues.append({"kind":"unresolved","file":rel,"line":line,"target":target,"reason":"no basename, full-path or alias match in scanned scope"})
    unlinked=[]
    for sd in args.source_dir:
        base=root/sd
        if not base.is_dir():
            unlinked.append({"kind":"source_dir_missing","file":sd,"reason":"specified source dir does not exist"}); continue
        for p in sorted(base.rglob("*.md")):
            rel=p.relative_to(root).as_posix()
            if rel not in inbound:
                unlinked.append({"kind":"unlinked_source_candidate","file":rel,"reason":"no inbound wikilink found; read content before linking or deleting"})
    from collections import Counter
    counts=Counter(i["kind"] for i in issues)
    result={"vault":str(root),"scope":{"md_files":len(files),"wikilinks":total,"fullpath_wikilinks":fullpath,"source_dirs":args.source_dir,"include_work":args.include_work},
            "counts":dict(counts),"ignored_changelog_unresolved":ignored_changelog_unresolved,"resolved_relative":resolved_relative,
            "quartz_shortest_risk":{"links":quartz_risk_links,"targets":len(quartz_risk_targets),"files":len(quartz_risk_files),"reason":"basename wikilink to a note whose old-path alias shares the basename; Quartz shortest falls back to root and 404s unless sync-time expansion rewrites it"},"unlinked_source_candidates":len([u for u in unlinked if u["kind"]=="unlinked_source_candidate"]),
            "issues":issues[:args.limit],"unlinked":unlinked[:args.limit],
            "limits":"Code blocks/inline code excluded. Heading anchors and external URL liveness not verified. Unlinked != deletable."}
    if args.format=="json": print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        print(f"vault={root} md={len(files)} wikilinks={total} fullpath={fullpath}")
        print("counts:",dict(counts),"ignored_changelog_unresolved:",ignored_changelog_unresolved,"resolved_relative:",resolved_relative,"unlinked_source_candidates:",result["unlinked_source_candidates"],"quartz_shortest_risk:",result["quartz_shortest_risk"])
        for i in (issues+unlinked)[:args.limit]: print(i)
        print("limits:",result["limits"])
    return 0
if __name__=="__main__": sys.exit(main())
