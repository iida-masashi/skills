"""変換元ファイルの構造を調べる（標準ライブラリのみ）。

使い方:
    python -X utf8 inspect_sources.py <対象フォルダ> [--json 出力先.json]

対象: .xlsx/.xlsm .pptx .vsdx .docx（それ以外は名前とサイズのみ）
出力: ファイルごとの構造情報（シート/スライド/ページ、行範囲、非表示シート、
      図形・コネクタ・画像・グラフ・表の数）。判定材料として使う。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

SKIP_PREFIXES = ("~$", ".")


def _read(z: zipfile.ZipFile, name: str, limit: int | None = None) -> str:
    with z.open(name) as f:
        data = f.read(limit) if limit else f.read()
    return data.decode("utf8", "ignore")


def _count(z: zipfile.ZipFile, pattern: str, names: list[str]) -> int:
    return sum(len(re.findall(pattern, _read(z, n))) for n in names)


def _rows_from_dim(dim: str) -> int | None:
    m = re.fullmatch(r"[A-Z]+(\d+)(?::[A-Z]+(\d+))?", dim or "")
    if not m:
        return None
    a = int(m.group(1))
    b = int(m.group(2) or a)
    return b - a + 1


def inspect_xlsx(p: Path) -> dict:
    info: dict = {"kind": "xlsx", "sheets": []}
    with zipfile.ZipFile(p) as z:
        names = set(z.namelist())
        wb = _read(z, "xl/workbook.xml")
        rels = _read(z, "xl/_rels/workbook.xml.rels")
        relmap: dict[str, str] = {}
        for rel in re.findall(r"<Relationship [^>]*>", rels):
            rid = re.search(r'Id="([^"]+)"', rel)
            tgt = re.search(r'Target="([^"]+)"', rel)
            if rid and tgt:
                relmap[rid.group(1)] = tgt.group(1)
        for s in re.findall(r"<sheet [^>]*/>", wb):
            nm = re.search(r'name="([^"]*)"', s).group(1)
            nm = nm.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
            st = re.search(r'state="([^"]*)"', s)
            rid = re.search(r'r:id="([^"]*)"', s)
            tgt = relmap.get(rid.group(1), "") if rid else ""
            path = tgt.lstrip("/") if tgt.startswith("/") else "xl/" + tgt
            dim, size = "", 0
            if path in names:
                size = z.getinfo(path).file_size
                m = re.search(r'<dimension ref="([^"]+)"', _read(z, path, 4000))
                dim = m.group(1) if m else ""
            info["sheets"].append({
                "name": nm,
                "state": st.group(1) if st else "visible",
                "dimension": dim,
                "rows": _rows_from_dim(dim),
                "xml_mb": round(size / 1e6, 2),
            })
        dr = [n for n in names if re.fullmatch(r"xl/drawings/drawing\d+\.xml", n)]
        info["shapes"] = _count(z, r"<xdr:sp[ >]", dr)
        info["connectors"] = _count(z, r"<xdr:cxnSp[ >]", dr)
        info["pictures"] = _count(z, r"<xdr:pic[ >]", dr)
        info["charts"] = len([n for n in names if re.fullmatch(r"xl/charts/chart\d+\.xml", n)])
        info["comments_files"] = len([n for n in names if n.startswith("xl/comments")])
        info["pivot_tables"] = len([n for n in names if re.fullmatch(r"xl/pivotTables/pivotTable\d+\.xml", n)])
    return info


def inspect_pptx(p: Path) -> dict:
    info: dict = {"kind": "pptx", "slides": []}
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        slides = sorted(
            [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)],
            key=lambda s: int(re.findall(r"\d+", s)[0]),
        )
        for s in slides:
            x = _read(z, s)
            texts = re.findall(r"<a:t>([^<]*)</a:t>", x)
            info["slides"].append({
                "no": int(re.findall(r"\d+", s)[0]),
                "title_guess": (texts[0][:50] if texts else ""),
                "text_chars": sum(len(t) for t in texts),
                "shapes": len(re.findall(r"<p:sp>", x)),
                "connectors": len(re.findall(r"<p:cxnSp>", x)),
                "pictures": len(re.findall(r"<p:pic>", x)),
                "tables": len(re.findall(r"<a:tbl>", x)),
                "charts": len(re.findall(r"drawingml/2006/chart", x)),
                "smartart": len(re.findall(r"drawingml/2006/diagram", x)),
            })
        info["notes"] = len([n for n in names if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)])
    for k in ("shapes", "connectors", "pictures", "tables", "charts", "smartart"):
        info[k] = sum(sl[k] for sl in info["slides"])
    # 画像が主体（文字が少なく画像がある）スライド
    info["image_heavy_slides"] = [
        sl["no"] for sl in info["slides"] if sl["pictures"] > 0 and sl["text_chars"] < 300 and sl["tables"] == 0
    ]
    return info


def inspect_vsdx(p: Path) -> dict:
    info: dict = {"kind": "vsdx", "pages": []}
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        pages = sorted(
            [n for n in names if re.fullmatch(r"visio/pages/page\d+\.xml", n)],
            key=lambda s: int(re.findall(r"\d+", s)[0]),
        )
        for n in pages:
            x = _read(z, n)
            info["pages"].append({
                "file": n.split("/")[-1],
                "shapes": len(re.findall(r"<Shape ", x)),
                "connects": len(re.findall(r"<Connect ", x)),
            })
    # Connect要素は線の両端で2つ出るため、線の本数はおよそ半分
    info["connectors"] = sum(pg["connects"] for pg in info["pages"]) // 2
    return info


def inspect_docx(p: Path) -> dict:
    with zipfile.ZipFile(p) as z:
        x = _read(z, "word/document.xml")
        names = z.namelist()
    return {
        "kind": "docx",
        "paragraphs": len(re.findall(r"<w:p[ >]", x)),
        "tables": len(re.findall(r"<w:tbl>", x)),
        "pictures": len(re.findall(r"<pic:pic[ >]", x)),
        "connectors": len(re.findall(r"<wps:cNvCnPr", x)),
        "media": len([n for n in names if n.startswith("word/media/")]),
    }


INSPECTORS = {".xlsx": inspect_xlsx, ".xlsm": inspect_xlsx, ".pptx": inspect_pptx,
              ".vsdx": inspect_vsdx, ".docx": inspect_docx}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--json", help="結果をJSONで保存するパス")
    a = ap.parse_args()
    results = []
    for p in sorted(Path(a.src).iterdir()):
        if not p.is_file() or p.name.startswith(SKIP_PREFIXES):
            continue
        r: dict = {"file": p.name, "size_mb": round(p.stat().st_size / 1e6, 2), "ext": p.suffix.lower()}
        fn = INSPECTORS.get(p.suffix.lower())
        if fn:
            try:
                r.update(fn(p))
            except Exception as e:  # noqa: BLE001
                r["error"] = f"{type(e).__name__}: {e}"
        results.append(r)

    for r in results:
        print(f"### {r['file']} ({r['size_mb']}MB)")
        if "error" in r:
            print("  ERROR", r["error"])
        elif r.get("kind") == "xlsx":
            print(f"  shapes={r['shapes']} connectors={r['connectors']} pictures={r['pictures']} charts={r['charts']} pivot={r['pivot_tables']}")
            for s in r["sheets"]:
                print(f"  - {s['name']} [{s['state']}] rows={s['rows']} dim={s['dimension']} xml={s['xml_mb']}MB")
        elif r.get("kind") == "pptx":
            print(f"  slides={len(r['slides'])} shapes={r['shapes']} connectors={r['connectors']} pictures={r['pictures']} tables={r['tables']} charts={r['charts']} smartart={r['smartart']}")
            print(f"  image_heavy_slides={r['image_heavy_slides']}")
            for sl in r["slides"]:
                print(f"  s{sl['no']:02d} txt={sl['text_chars']} sp={sl['shapes']} cxn={sl['connectors']} pic={sl['pictures']} tbl={sl['tables']} chart={sl['charts']} | {sl['title_guess']}")
        elif r.get("kind") == "vsdx":
            print(f"  pages={len(r['pages'])} connectors~{r['connectors']}")
        elif r.get("kind") == "docx":
            print(f"  paragraphs={r['paragraphs']} tables={r['tables']} pictures={r['pictures']} connectors={r['connectors']}")
        else:
            print("  （構造調査の対象外。convMDの出力で判断）")
    if a.json:
        Path(a.json).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf8")


if __name__ == "__main__":
    sys.exit(main())
