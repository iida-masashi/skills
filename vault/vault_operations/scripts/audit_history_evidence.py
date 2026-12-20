#!/usr/bin/env python3
"""Read-only audit: history/process text in bodies + evidence labelling gaps.

Never writes.  History hits are candidates: subject-matter history (a shrine's
own chronology, a rate's change history) belongs in the body; only revision
history / work process belongs in CHANGELOG_FactCheck.md.
"""
from __future__ import annotations
import argparse, json, os, re, sys
from collections import Counter
from pathlib import Path
EXCLUDE={".git",".obsidian","_work","__pycache__"}
HISTORY_HEADING=re.compile(r"^#{1,6}\s+.*(改訂履歴|更新履歴|変更履歴|改定履歴|修正履歴|改訂記録|更新記録|追加確認結果|再確認結果|再調査結果|再探索結果|追跡調査記録|再検証記録|調査経過|作業経過|途中経過)")
DATED_PROCESS=re.compile(r"(20\d{2}-\d{2}-\d{2}|20\d{2}年\d{1,2}月\d{1,2}日).{0,40}(追加確認|再確認|再調査|再検証|追記した|更新した|修正した|確認した結果)")
URL_RE=re.compile(r"https?://[^\s)>\]]+")
ROUTE_RE=re.compile(r"(convMD|Parallel|Firecrawl|Monid|取得経路|extraction|source_url|原典URL|取得日|fetched|retrieved)",re.I)
LEVEL_RE=re.compile(r"(原文全文|原文|翻刻|要約|書誌スタブ|検索抜粋|所在調査|evidence_type|エビデンス水準|一次資料|二次資料|未取得)")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("vault", nargs="?", help="vault root path or awa|religion|cpg")
    ap.add_argument("--source-dir",action="append",default=[],help="evidence dir relative to vault (repeatable)")
    ap.add_argument("--format",choices=["text","json"],default="text")
    ap.add_argument("--limit",type=int,default=200)
    args=ap.parse_args(); vault_arg=args.vault or os.environ.get("VAULT_ROOT") or "awa"
    env_map={"awa":"AWA_VAULT","religion":"RELIGION_VAULT","cpg":"CPG_VAULT"}
    vault_path=os.environ.get(env_map[vault_arg], str(Path.home()/"workspace"/f"{vault_arg}-vault")) if vault_arg in env_map else vault_arg
    root=Path(vault_path).expanduser().resolve()
    if not root.is_dir(): ap.error(f"vault not found: {root}")
    source_prefixes=tuple((s.rstrip("/")+"/") for s in args.source_dir)
    issues=[]; body=0; evidence=0
    for p in sorted(root.rglob("*.md")):
        rel=p.relative_to(root).as_posix()
        if any(part in EXCLUDE for part in p.relative_to(root).parts): continue
        raw=p.read_bytes(); text=raw.decode("utf-8",errors="replace")
        if raw.startswith(b"\xef\xbb\xbf"):
            issues.append({"kind":"bom","file":rel,"reason":"UTF-8 BOM present"})
        if "\ufffd" in text:
            issues.append({"kind":"mojibake","file":rel,"count":text.count("\ufffd"),"reason":"U+FFFD replacement characters present"})
        is_source=rel.startswith(source_prefixes) if source_prefixes else False
        if is_source:
            evidence+=1
            if not URL_RE.search(text):
                issues.append({"kind":"evidence_no_url","file":rel,"reason":"no http(s) URL; original may be a book/offline source - confirm provenance is recorded"})
            if not ROUTE_RE.search(text):
                issues.append({"kind":"evidence_no_route","file":rel,"reason":"no fetch-route marker (convMD/Parallel/Firecrawl/取得経路/原典URL/取得日)"})
            if not LEVEL_RE.search(text):
                issues.append({"kind":"evidence_no_level","file":rel,"reason":"no evidence-level marker (原文/翻刻/要約/書誌スタブ/検索抜粋/所在調査/未取得)"})
        elif p.name!="CHANGELOG_FactCheck.md":
            body+=1
            for n,line in enumerate(text.splitlines(),1):
                if HISTORY_HEADING.search(line):
                    issues.append({"kind":"history_heading","file":rel,"line":n,"text":line.strip()[:160],"reason":"candidate: move revision history to CHANGELOG; keep subject-matter history"})
                elif DATED_PROCESS.search(line):
                    issues.append({"kind":"dated_process_line","file":rel,"line":n,"text":line.strip()[:160],"reason":"candidate: dated work-process wording in body; result belongs in body, process in CHANGELOG"})
    counts=Counter(i["kind"] for i in issues)
    result={"vault":str(root),"scope":{"body_md":body,"evidence_md":evidence,"source_dirs":args.source_dir},"counts":dict(counts),"issues":issues[:args.limit],
            "limits":"Keyword audit only. Absence of a marker does not prove absence of provenance; presence does not prove the evidence supports the claim."}
    if args.format=="json": print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        print(f"vault={root} body_md={body} evidence_md={evidence}"); print("counts:",dict(counts))
        for i in issues[:args.limit]: print(i)
        print("limits:",result["limits"])
    return 0
if __name__=="__main__": sys.exit(main())
