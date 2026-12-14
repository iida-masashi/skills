"""試験変換の結果を元ファイルと突き合わせ、判定材料のレポートを作る（標準ライブラリのみ）。

使い方:
    python -X utf8 evaluate_outputs.py --src <対象フォルダ> --work <作業フォルダ>

出力:
    <作業フォルダ>/_triage_report.md   … 人とClaudeが読む判定材料
    <作業フォルダ>/_triage_facts.json  … 同じ内容の機械可読版

数値は「判定材料」であり、合否の閾値は持たない（判定は SKILL.md の観点で行う）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inspect_sources import INSPECTORS  # noqa: E402

EDGE_RE = re.compile(r"-->|---|==>|-\.->")


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def unescape(t: str) -> str:
    return t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')


def pptx_paragraphs(p: Path) -> list[str]:
    out: list[str] = []
    with zipfile.ZipFile(p) as z:
        for n in z.namelist():
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", n):
                x = z.read(n).decode("utf8", "ignore")
                for para in re.findall(r"<a:p>.*?</a:p>", x, flags=re.S):
                    t = unescape("".join(re.findall(r"<a:t>([^<]*)</a:t>", para)))
                    if len(norm(t)) >= 4:
                        out.append(t)
    return out


def scan_md(md: Path) -> dict:
    """1回の走査で frontmatter・見出し・Mermaid・表の行数を集める（巨大ファイル対応）。"""
    fm_lines: list[str] = []
    sections: list[dict] = []
    mermaid_blocks = edges = table_rows = 0
    in_fm = in_mer = False
    with md.open(encoding="utf8", errors="ignore") as f:
        for i, line in enumerate(f):
            if i == 0 and line.strip() == "---":
                in_fm = True
                continue
            if in_fm:
                if line.strip() == "---":
                    in_fm = False
                else:
                    fm_lines.append(line.rstrip("\n"))
                continue
            if line.startswith("```mermaid"):
                in_mer, mermaid_blocks = True, mermaid_blocks + 1
                continue
            if in_mer:
                if line.startswith("```"):
                    in_mer = False
                else:
                    edges += len(EDGE_RE.findall(line))
                continue
            if line.startswith("## "):
                sections.append({"heading": line[3:].strip(), "lines": 0})
            elif sections:
                sections[-1]["lines"] += 1
            if line.startswith("|"):
                table_rows += 1
    fm = "\n".join(fm_lines)
    qs = re.search(r"quality_score:\s*(\d+)", fm)
    flags = re.findall(r'^\s+-\s+"(.*)"$', fm.split("quality_flags:")[1], flags=re.M) if "quality_flags:" in fm else []
    return {
        "quality_score": int(qs.group(1)) if qs else None,
        "quality_flags": flags,
        "sections": sections,
        "mermaid_blocks": mermaid_blocks,
        "mermaid_edges": edges,
        "table_rows": table_rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    src, work = Path(a.src), Path(a.work)
    trial = json.loads((work / "_trial.json").read_text(encoding="utf8"))

    facts = []
    for t in trial:
        p = src / t["file"]
        rec: dict = {"id": t["id"], "file": t["file"], "size_mb": t["size_mb"], "status": t["status"]}
        fn = INSPECTORS.get(p.suffix.lower())
        if fn and p.exists():
            try:
                rec["source"] = fn(p)
            except Exception as e:  # noqa: BLE001
                rec["source_error"] = str(e)
        mds = sorted(Path(t["out_dir"]).glob("*.md"), key=lambda m: m.stat().st_size, reverse=True) if t.get("out_dir") else []
        if mds:
            md = mds[0]
            rec["md_file"] = md.name
            rec["md_kb"] = round(md.stat().st_size / 1e3, 1)
            rec.update(scan_md(md))
            if p.suffix.lower() == ".pptx" and md.stat().st_size < 30e6:
                paras = pptx_paragraphs(p)
                body = norm(md.read_text(encoding="utf8", errors="ignore"))
                missing = [x for x in paras if norm(x) not in body]
                rec["text_recall_pct"] = round(100 * (1 - len(missing) / len(paras)), 1) if paras else None
                rec["text_missing_samples"] = [m[:60] for m in missing[:5]]
        facts.append(rec)

    (work / "_triage_facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf8")

    L = ["# 試験変換の判定材料", "",
         "数値は判定材料です。合否はSKILL.mdの3つの観点（データか／Mermaidで流れが再現できるか／文脈の乖離）で判断します。", ""]
    for r in facts:
        s = r.get("source", {})
        L.append(f"## {r['id']} {r['file']}（{r['size_mb']}MB）")
        L.append(f"- 変換: {r['status']}" + (f" / MD {r.get('md_kb')}KB / 品質スコア {r.get('quality_score')}" if "md_kb" in r else ""))
        if r.get("quality_flags"):
            L.append(f"- 品質フラグ: {' / '.join(r['quality_flags'])}")
        src_conn = s.get("connectors")
        if r.get("mermaid_blocks") or src_conn:
            L.append(f"- Mermaid: {r.get('mermaid_blocks', 0)}ブロック、接続線 {r.get('mermaid_edges', 0)}本（元ファイルのコネクタ {src_conn}本）")
        if s.get("kind") == "pptx":
            L.append(f"- スライド {len(s['slides'])}枚 / 画像 {s['pictures']} / 表 {s['tables']} / グラフ {s['charts']} / 画像主体のスライド {s['image_heavy_slides']}")
        if "text_recall_pct" in r:
            L.append(f"- 本文の再現率: {r['text_recall_pct']}%" + (f"（欠落例: {r['text_missing_samples'][:2]}）" if r.get("text_missing_samples") else ""))
        if s.get("kind") == "xlsx":
            L.append(f"- シート {len(s['sheets'])}枚 / 図形 {s['shapes']} / コネクタ {s['connectors']} / 画像 {s['pictures']} / グラフ {s['charts']}")
            for sh in s["sheets"]:
                hid = "（非表示）" if sh["state"] != "visible" else ""
                L.append(f"  - {sh['name']}{hid}: {sh['rows']}行 {sh['dimension']}")
        if s.get("kind") == "vsdx":
            L.append(f"- ページ {len(s['pages'])} / 図形 {sum(x['shapes'] for x in s['pages'])}")
        secs = r.get("sections", [])
        if secs:
            shown = secs if len(secs) <= 40 else sorted(secs, key=lambda x: -x["lines"])[:40]
            L.append(f"- MDの見出し（## 、{len(secs)}個{'・行数の多い順に40個' if len(secs) > 40 else ''}）:")
            for sec in shown:
                L.append(f"  - {sec['heading']}（{sec['lines']}行）")
        L.append("")
    (work / "_triage_report.md").write_text("\n".join(L), encoding="utf8")
    print(f"レポート: {work / '_triage_report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
