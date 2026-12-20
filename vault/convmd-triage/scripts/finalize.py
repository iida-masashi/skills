"""承認済みの判定プランに従って、試験変換の出力を絞り込み・保存し、対応表を作る（標準ライブラリのみ）。

使い方:
    python -X utf8 finalize.py --plan <plan.json> --work <作業フォルダ> --dest <保存先フォルダ> [--overwrite]

同じ名前で拡張子だけ違うファイル（a.xlsx と a.pptx）は、保存名を a_xlsx.md / a_pptx.md にして衝突を避ける。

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
  drop_range  … start の見出しから、end_prefix で始まる見出しの直前まで除く（end_prefix 省略時は最後まで）。
                extra_drop（任意）に見出しの一覧を渡すと、範囲の外にある節も一緒に除く
                （例: 除いたスライドのグラフ「グラフ: スライド 2（1）」。付随節は末尾にまとまって出るため）。
keep / drop では、そのシートに付随する「図形（フローチャート）: X」「図形内テキスト: X」
「コメント: X」「グラフ: X（n）」「SmartArt: X（n）」の節も一緒に残す／除く。
シートの注記（`> [!note] シート「X」: 非表示シート…` の行。convMDは本文の末尾にまとめて出す）も、
シート X の節と運命を共にする。
pptx の付随節は「スライド N」というラベルで出る（スライドのタイトルではない）ため、
keep / drop で pptx を絞る場合は、タイトルと「スライド N」の両方を sections に入れる。
見出しが見つからない場合はエラーで止まる（黙って削らない）。
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from _common import TRIAL_JSON, VERDICTS, md_outputs, read_json, safe_name

AUX_RE = re.compile(r"^(図形（フローチャート）|図形内テキスト|コメント|グラフ|SmartArt):\s*(.+?)(（\d+）)?$")
SHEET_NOTE_RE = re.compile(r"(?m)^> \[!note\] シート「(.+?)」:.*\n?")


def output_names(sources: list[str]) -> dict[str, str]:
    """元ファイル名 → 保存するMDのファイル名。安全化した名前が衝突する場合は拡張子を付けて区別する。"""
    stems = {s: safe_name(Path(s).stem) for s in sources}
    dup = {k for k, n in Counter(stems.values()).items() if n > 1}
    out: dict[str, str] = {}
    for s, stem in stems.items():
        ext = Path(s).suffix.lstrip(".").lower()
        if stem in dup and ext:
            stem = f"{stem}_{ext}"
        out[s] = stem + ".md"
    return out


def split_h2(text: str) -> tuple[str, list[tuple[str, str]]]:
    """本文を `## ` 見出しで分け、(前置き, [(見出し, 節の全文), ...]) を返す。"""
    parts = re.split(r"(?m)^(?=## )", text)
    secs = []
    for p in parts[1:]:
        head, _, body = p.partition("\n")
        secs.append((head[3:].strip(), f"{head}\n{body}"))
    return parts[0], secs


def owner(title: str) -> str | None:
    """付随節（図形・コメント・グラフ・SmartArt）の見出しから、付随先のシート名/ラベルを返す。"""
    m = AUX_RE.match(title)
    return m.group(2).strip() if m else None


def apply_trim(text: str, trim: dict) -> tuple[str, str]:
    """trim の指定に従って節を絞り込み、(絞り込み後の本文, 除外内容のメモ) を返す。

    見出しが見つからない場合は SystemExit で止める（黙って削らない）。
    """
    mode = trim.get("mode", "all")
    if mode == "all":
        return text, ""
    notes = [(m.group(1), m.group(0)) for m in SHEET_NOTE_RE.finditer(text)]
    pre, secs = split_h2(SHEET_NOTE_RE.sub("", text))
    titles = [t for t, _ in secs]
    if mode in ("keep", "drop"):
        names = set(trim["sections"])
        missing = names - set(titles)
        if missing:
            raise SystemExit(f"見出しが見つかりません: {sorted(missing)}")

        def hit(t: str) -> bool:
            return t in names or (owner(t) in names)

        kept = [b for t, b in secs if (hit(t) if mode == "keep" else not hit(t))]
        kept_notes = [n for o, n in notes if (o in names) == (mode == "keep")]
        removed = len(secs) - len(kept)
    elif mode == "drop_range":
        start, endp = trim["start"], trim.get("end_prefix")
        if start not in titles:
            raise SystemExit(f"開始見出しが見つかりません: {start}")
        extra = set(trim.get("extra_drop", []))
        if extra - set(titles):
            raise SystemExit(f"extra_drop の見出しが見つかりません: {sorted(extra - set(titles))}")
        kept, dropped, dropping = [], [], False
        for t, b in secs:
            if t == start:
                dropping = True
            elif dropping and endp and t.startswith(endp):
                dropping = False
            if dropping or t in extra:
                dropped.append(t)
            else:
                kept.append(b)
        kept_notes = [n for o, n in notes if o not in set(dropped)]
        removed = len(dropped)
    else:
        raise SystemExit(f"未知の trim.mode: {mode}")
    body = pre + "".join(kept)
    if kept_notes:
        body = body.rstrip("\n") + "\n\n" + "".join(kept_notes)
    return body, f"{removed}節を除外"


def set_source(text: str, src_name: str) -> str:
    """frontmatter の `source:` を元ファイル名に直す（convMDは絶対パスを入れるため）。"""
    return re.sub(r'(?m)^source: ".*"$', lambda _m: f'source: "{src_name}"', text, count=1)


def add_trim_note(text: str, note: str) -> str:
    """frontmatter の直後に、絞り込み内容のメモ（callout）を入れる。"""
    return re.sub(r"(?s)\A(---\n.*?\n---\n)", lambda m: m.group(1) + f"\n> [!note] convMD変換後に整理: {note}\n", text, count=1)


def main() -> int:
    """コマンドライン入口。"""
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--overwrite", action="store_true", help="保存先に既存ファイルがあっても上書きする")
    a = ap.parse_args()

    plan = read_json(Path(a.plan))
    work, dest = Path(a.work), Path(a.dest)
    trial = {t["file"]: t for t in read_json(work / TRIAL_JSON)}

    for f in plan["files"]:
        if f["verdict"] not in VERDICTS:
            raise SystemExit(f"verdict は {VERDICTS} のいずれか: {f}")
    unplanned = sorted(set(trial) - {f["source"] for f in plan["files"]})
    if unplanned:
        print(f"注意: plan.json に含まれていないファイルがあります（対応表に載りません）: {unplanned}")
    targets = [f for f in plan["files"] if f["verdict"] != "対象外"]

    names = output_names([f["source"] for f in targets])
    planned = set(names.values()) | {"_対応表.md"}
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
        mds = md_outputs(t["out_dir"]) if t else []
        if not mds:
            raise SystemExit(f"試験変換の出力がありません: {src_name}")
        text = mds[0].read_text(encoding="utf8", errors="ignore")
        text = set_source(text, src_name)
        text, removed = apply_trim(text, f.get("trim", {"mode": "all"}))
        note = f.get("reason", "") if f.get("trim", {}).get("mode", "all") != "all" else ""
        if note:
            text = add_trim_note(text, note)
        left = [h for h, _ in split_h2(text)[1] if (owner(h) or "").startswith("スライド ")]
        if left and f.get("trim", {}).get("mode", "all") != "all":
            print(f"確認: {src_name} に「スライド N」付随節が残っています（除いたスライドのものなら extra_drop で除く）: {left}")
        out_name = names[src_name]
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
