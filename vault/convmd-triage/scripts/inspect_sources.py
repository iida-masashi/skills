"""変換元ファイルの構造を調べる（標準ライブラリのみ）。

使い方:
    python -X utf8 inspect_sources.py <対象フォルダ> [--json 出力先.json]

対象: .xlsx/.xlsm .pptx .vsdx .docx（それ以外は名前とサイズのみ）
出力: ファイルごとの構造情報（シート/スライド/ページ、行範囲、非表示シート、
      図形・コネクタ・画像・グラフ・表の数）。判定材料として使う。
"""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path
from typing import Callable

from _common import list_source_files, write_json, xml_unescape


def _read(z: zipfile.ZipFile, name: str, limit: int | None = None) -> str:
    """zip内のXMLを文字列で読む。limit 指定時は先頭 limit バイトだけ読む。"""
    with z.open(name) as f:
        data = f.read(limit) if limit else f.read()
    return data.decode("utf8", "ignore")


def _count(z: zipfile.ZipFile, pattern: str, names: list[str]) -> int:
    """指定した複数パートで正規表現の一致数を合計する。"""
    return sum(len(re.findall(pattern, _read(z, n))) for n in names)


def _rows_from_dim(dim: str) -> int | None:
    """シートの dimension 参照（A1:C20 など）から行数を求める。"""
    m = re.fullmatch(r"[A-Z]+(\d+)(?::[A-Z]+(\d+))?", dim or "")
    if not m:
        return None
    a = int(m.group(1))
    b = int(m.group(2) or a)
    return b - a + 1


def _rel_targets(rels_xml: str, base: str) -> dict[str, str]:
    """.rels の Id → パート名（zip内の絶対パス）の対応を作る。base は相対参照の基点フォルダ。"""
    out: dict[str, str] = {}
    for rel in re.findall(r"<Relationship [^>]*>", rels_xml):
        rid = re.search(r'Id="([^"]+)"', rel)
        tgt = re.search(r'Target="([^"]+)"', rel)
        if rid and tgt:
            t = tgt.group(1)
            out[rid.group(1)] = t.lstrip("/") if t.startswith("/") else base + t
    return out


def inspect_xlsx(p: Path) -> dict:
    """xlsx/xlsm の構造（シート・非表示・行範囲・図形・コネクタ等）を調べる。"""
    info: dict = {"kind": "xlsx", "sheets": []}
    with zipfile.ZipFile(p) as z:
        names = set(z.namelist())
        wb = _read(z, "xl/workbook.xml")
        relmap = _rel_targets(_read(z, "xl/_rels/workbook.xml.rels"), "xl/")
        for s in re.findall(r"<sheet [^>]*/>", wb):
            nm = xml_unescape(re.search(r'name="([^"]*)"', s).group(1))
            st = re.search(r'state="([^"]*)"', s)
            rid = re.search(r'r:id="([^"]*)"', s)
            path = relmap.get(rid.group(1), "") if rid else ""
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


def _pptx_slide_order(z: zipfile.ZipFile) -> list[str]:
    """スライドのパートを、プレゼンテーション上の並び順（convMDの「スライド N」と同じ）で返す。

    presentation.xml が読めない・食い違う場合は、ファイル名の番号順にする。
    """
    by_number = sorted(
        [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)],
        key=lambda s: int(re.findall(r"\d+", s)[0]),
    )
    try:
        relmap = _rel_targets(_read(z, "ppt/_rels/presentation.xml.rels"), "ppt/")
        pres = _read(z, "ppt/presentation.xml")
        ordered = [relmap.get(r, "") for r in re.findall(r'<p:sldId [^>]*r:id="([^"]+)"', pres)]
    except (KeyError, zipfile.BadZipFile):
        return by_number
    return ordered if sorted(ordered) == sorted(by_number) else by_number


def inspect_pptx(p: Path) -> dict:
    """pptx の構造（スライドごとの文字数・図形・コネクタ・画像・表・グラフ）を調べる。"""
    info: dict = {"kind": "pptx", "slides": []}
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        for no, s in enumerate(_pptx_slide_order(z), 1):
            x = _read(z, s)
            texts = re.findall(r"<a:t>([^<]*)</a:t>", x)
            info["slides"].append({
                "no": no,
                "title_guess": (texts[0][:50] if texts else ""),
                "text_chars": sum(len(t) for t in texts),
                "shapes": len(re.findall(r"<p:sp>", x)),
                "connectors": len(re.findall(r"<p:cxnSp>", x)),
                "pictures": len(re.findall(r"<p:pic>", x)),
                "tables": len(re.findall(r"<a:tbl>", x)),
                "charts": len(re.findall(r"<c:chart [^>]*r:id=", x)),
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
    """vsdx のページ数・図形数・コネクタ数（概数）を調べる。"""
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
    """docx の段落・表・画像・コネクタ数を調べる。"""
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


INSPECTORS: dict[str, Callable[[Path], dict]] = {
    ".xlsx": inspect_xlsx, ".xlsm": inspect_xlsx, ".pptx": inspect_pptx,
    ".vsdx": inspect_vsdx, ".docx": inspect_docx,
}


def inspect_folder(src: Path) -> list[dict]:
    """対象フォルダ直下の全ファイルの構造情報を返す。壊れたファイルは error 欄に理由を入れて続行する。"""
    results: list[dict] = []
    for p in list_source_files(src):
        r: dict = {"file": p.name, "size_mb": round(p.stat().st_size / 1e6, 2), "ext": p.suffix.lower()}
        fn = INSPECTORS.get(p.suffix.lower())
        if fn:
            try:
                r.update(fn(p))
            except Exception as e:  # noqa: BLE001 - 1件の失敗で調査全体を止めない
                r["error"] = f"{type(e).__name__}: {e}"
        results.append(r)
    return results


def print_results(results: list[dict]) -> None:
    """構造情報を人が読む形で標準出力に出す。"""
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


def main() -> int:
    """コマンドライン入口。"""
    ap = argparse.ArgumentParser(description="変換元フォルダの構造を調べる")
    ap.add_argument("src", help="対象フォルダ（直下のファイルだけを見る）")
    ap.add_argument("--json", help="結果をJSONで保存するパス")
    a = ap.parse_args()
    results = inspect_folder(Path(a.src))
    print_results(results)
    if a.json:
        out = Path(a.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        write_json(out, results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
