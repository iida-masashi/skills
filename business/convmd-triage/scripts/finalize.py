"""承認済みの判定プランに従って、試験変換の出力を絞り込み・保存し、対応表を作る（標準ライブラリのみ）。

使い方:
    python -X utf8 finalize.py --plan <plan.json> --work <作業フォルダ> --dest <保存先フォルダ> [--overwrite]

plan.json の形式（files は対象フォルダの全ファイル。対象外も含める）:
{
  "folder_label": "お客様受領資料_20261116",
  "files": [
    {"source": "a.pptx", "verdict": "MD化してよい", "reason": "本文の再現率100%…"},
    {"source": "b.pptx", "verdict": "条件付き",
     "trim": {"mode": "drop_range", "start": "エグゼクティブサマリー", "end_prefix": "図形（フローチャート）"},
     "reason": "スライド8枚目以降の雛形を除外"},
    {"source": "c.xlsx", "verdict": "条件付き", "trim": {"mode": "keep", "sections": ["OVERVIEW"]}, "reason": "説明シートのみ"},
    {"source": "d.xlsx", "verdict": "条件付き", "trim": {"mode": "drop", "sections": ["データ_例"]}, "reason": "非表示データシートを除外"},
    {"source": "e.xlsx", "verdict": "対象外", "reason": "実績データ"}
  ]
}

trim.mode:
  keep        … 指定した見出し（## の直後の文字列と完全一致）だけ残す
  drop        … 指定した見出しを除く
  drop_range  … start の見出しから、end_prefix で始まる見出しの直前まで除く（end_prefix 省略時は最後まで）
keep / drop では、そのシートに付随する「図形（フローチャート）: X」「図形内テキスト: X」
「コメント: X」「グラフ: X（n）」の節も一緒に残す／除く。
見出しが見つからない場合はエラーで止まる（黙って削らない）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

AUX_RE = re.compile(r"^(図形（フローチャート）|図形内テキスト|コメント|グラフ):\s*(.+?)(（\d+）)?$")
VERDICTS = ["MD化してよい", "条件付き", "対象外"]


def safe_name(stem: str) -> str:
    s = stem.replace("&", "")
    s = re.sub(r"[^\w .\-]", "", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip(" .") or "converted"


def split_h2(text: str):
    parts = re.split(r"(?m)^(?=## )", text)
    secs = []
    for p in parts[1:]:
        head, _, body = p.partition("\n")
        secs.append((head[3:].strip(), f"{head}\n{body}"))
    return parts[0], secs


def owner(title: str) -> str | None:
    m = AUX_RE.match(title)
    return m.group(2).strip() if m else None


def apply_trim(text: str, trim: dict) -> tuple[str, str]:
    mode = trim.get("mode", "all")
    if mode == "all":
        return text, ""
    pre, secs = split_h2(text)
    titles = [t for t, _ in secs]
    if mode in ("keep", "drop"):
        names = set(trim["sections"])
        missing = names - set(titles)
        if missing:
            raise SystemExit(f"見出しが見つかりません: {sorted(missing)}")
        def hit(t: str) -> bool:
            return t in names or (owner(t) in names)
        kept = [b for t, b in secs if (hit(t) if mode == "keep" else not hit(t))]
        removed = len(secs) - len(kept)
        return pre + "".join(kept), f"{removed}節を除外"
    if mode == "drop_range":
        start, endp = trim["start"], trim.get("end_prefix")
        if start not in titles:
            raise SystemExit(f"開始見出しが見つかりません: {start}")
        out, dropping, removed = [], False, 0
        for t, b in secs:
            if t == start:
                dropping = True
            elif dropping and endp and t.startswith(endp):
                dropping = False
            if dropping:
                removed += 1
            else:
                out.append(b)
        return pre + "".join(out), f"{removed}節を除外"
    raise SystemExit(f"未知の trim.mode: {mode}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--overwrite", action="store_true", help="保存先に既存ファイルがあっても上書きする")
    a = ap.parse_args()

    plan = json.loads(Path(a.plan).read_text(encoding="utf8"))
    work, dest = Path(a.work), Path(a.dest)
    trial = {t["file"]: t for t in json.loads((work / "_trial.json").read_text(encoding="utf8"))}

    for f in plan["files"]:
        if f["verdict"] not in VERDICTS:
            raise SystemExit(f"verdict は {VERDICTS} のいずれか: {f}")
    unplanned = sorted(set(trial) - {f["source"] for f in plan["files"]})
    if unplanned:
        print(f"注意: plan.json に含まれていないファイルがあります（対応表に載りません）: {unplanned}")
    targets = [f for f in plan["files"] if f["verdict"] != "対象外"]

    planned = {safe_name(Path(f["source"]).stem) + ".md" for f in targets} | {"_対応表.md"}
    if dest.exists() and not a.overwrite:
        clash = sorted(n for n in planned if (dest / n).exists())
        if clash:
            raise SystemExit(f"保存先に同名ファイルがあります（--overwrite で上書き）: {clash}")
    dest.mkdir(parents=True, exist_ok=True)

    rows = []
    for f in plan["files"]:
        src_name = f["source"]
        if f["verdict"] == "対象外":
            rows.append((f["verdict"], src_name, "なし", f.get("reason", "")))
            continue
        t = trial.get(src_name)
        mds = sorted(Path(t["out_dir"]).glob("*.md"), key=lambda m: m.stat().st_size, reverse=True) if t else []
        if not mds:
            raise SystemExit(f"試験変換の出力がありません: {src_name}")
        text = mds[0].read_text(encoding="utf8", errors="ignore")
        text = re.sub(r'(?m)^source: ".*"$', lambda _m: f'source: "{src_name}"', text, count=1)
        text, removed = apply_trim(text, f.get("trim", {"mode": "all"}))
        note = f.get("reason", "") if f.get("trim", {}).get("mode", "all") != "all" else ""
        if note:
            text = re.sub(r"(?s)\A(---\n.*?\n---\n)", lambda m: m.group(1) + f"\n> [!note] convMD変換後に整理: {note}\n", text, count=1)
        out_name = safe_name(Path(src_name).stem) + ".md"
        (dest / out_name).write_text(text, encoding="utf8")
        rows.append((f["verdict"], src_name, out_name, f.get("reason", "")))
        print(f"保存: {out_name}（{len(text.encode('utf8'))/1e3:.0f}KB）{removed}")

    label = plan.get("folder_label", "")
    counts = {v: sum(1 for r in rows if r[0] == v) for v in VERDICTS}
    L = ["# convMD変換 対応表", "",
         f"「{label}」フォルダ内の全{len(rows)}ファイルについて、MD化の判定と保存したMarkdownファイルの対応をまとめたものです。" if label else
         f"全{len(rows)}ファイルについて、MD化の判定と保存したMarkdownファイルの対応をまとめたものです。", "",
         "- 判定の観点: (1) データのファイル・シートは対象外 (2) フローチャートがMermaidで再現できるか (3) 元ファイルとの文脈の乖離が大きくないか",
         "- Markdownファイル名は記号（&、括弧など）を除いています。",
         "- 件数: " + " / ".join(f"{v} {counts[v]}件" for v in VERDICTS), ""]
    head = {"MD化してよい": "判定根拠", "条件付き": "加工内容・注意点", "対象外": "対象外の理由"}
    for n, v in enumerate(VERDICTS, 1):
        L += [f"## {n}. {v}（{counts[v]}件）", "", f"| 元ファイル | Markdownファイル | {head[v]} |", "| --- | --- | --- |"]
        L += [f"| {s.replace('|', '/')} | {o} | {r.replace('|', '/')} |" for vv, s, o, r in rows if vv == v]
        L.append("")
    if plan.get("notes"):
        L += ["## 補足", ""] + [f"- {x}" for x in plan["notes"]] + [""]
    (dest / "_対応表.md").write_text("\n".join(L), encoding="utf8")
    print(f"対応表: {dest / '_対応表.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
