"""convmd-triage の回帰テスト（標準ライブラリの unittest。pytest でも実行できる）。

    python -X utf8 -m unittest discover -s tests -v          （スキルのフォルダで）

合成ファイルはテスト内で zipfile から作る。convMD が必要なテストは、環境変数 CONVMD_DIR
（convMDのフォルダ）か ~/convMD が無ければ skip する。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import _common  # noqa: E402
import evaluate_outputs  # noqa: E402
import finalize  # noqa: E402
import inspect_sources  # noqa: E402

CT = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
      '<Default Extension="xml" ContentType="application/xml"/></Types>')
_SS = "application/vnd.openxmlformats-officedocument.spreadsheetml"
XLSX_CT = (f'<Override PartName="/xl/workbook.xml" ContentType="{_SS}.sheet.main+xml"/>'
           f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{_SS}.worksheet+xml"/>'
           f'<Override PartName="/xl/worksheets/sheet2.xml" ContentType="{_SS}.worksheet+xml"/>')
REL_HEAD = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'


def make_xlsx(path: Path) -> None:
    """2シート（うち1つは非表示。名前に & を含む）の最小xlsxを作る。"""
    wb = ('<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          '<sheet name="説明 &amp; 概要" sheetId="1" r:id="rId1"/>'
          '<sheet name="データ" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>')
    rels = (REL_HEAD + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/></Relationships>')
    root = (REL_HEAD + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')

    def sheet(dim: str, cells: str) -> str:
        return (f'<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<dimension ref="{dim}"/><sheetData>{cells}</sheetData></worksheet>')

    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", CT.replace("</Types>", XLSX_CT + "</Types>"))
        z.writestr("_rels/.rels", root)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet("A1:B3", ""))
        z.writestr("xl/worksheets/sheet2.xml", sheet("A1:B500", ""))


def make_pptx(path: Path) -> None:
    """presentation.xml 上の並びが slide2 → slide1 の最小pptxを作る。"""
    pres = ('<?xml version="1.0"?><p:presentation xmlns:p="p" xmlns:r="r"><p:sldIdLst>'
            '<p:sldId id="256" r:id="rId2"/><p:sldId id="257" r:id="rId1"/></p:sldIdLst></p:presentation>')
    rels = (REL_HEAD + '<Relationship Id="rId1" Type="x/slide" Target="slides/slide1.xml"/>'
            '<Relationship Id="rId2" Type="x/slide" Target="slides/slide2.xml"/></Relationships>')

    def slide(title: str, extra: str = "") -> str:
        return (f'<?xml version="1.0"?><p:sld><p:sp><a:p><a:r><a:t>{title}</a:t></a:r></a:p></p:sp>{extra}</p:sld>')

    chart = '<a:graphic><c:chart xmlns:c="c" r:id="rId9"/></a:graphic>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", CT)
        z.writestr("ppt/presentation.xml", pres)
        z.writestr("ppt/_rels/presentation.xml.rels", rels)
        z.writestr("ppt/slides/slide1.xml", slide("後ろのスライド"))
        z.writestr("ppt/slides/slide2.xml", slide("先頭のスライド", chart))


class CommonTest(unittest.TestCase):
    def test_safe_name_removes_symbols(self) -> None:
        self.assertEqual(_common.safe_name("説明&データ(案)"), "説明データ案")
        self.assertEqual(_common.safe_name("..."), "converted")

    def test_xml_unescape_order(self) -> None:
        self.assertEqual(_common.xml_unescape("A &amp;lt; B &quot;x&quot; &lt;"), 'A &lt; B "x" <')

    def test_list_source_files_skips_temp_hidden_and_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for n in ("b.txt", "a.txt", "~$tmp.docx", ".hidden"):
                (root / n).write_text("x", encoding="utf8")
            (root / "sub").mkdir()
            self.assertEqual([p.name for p in _common.list_source_files(root)], ["a.txt", "b.txt"])


class InspectTest(unittest.TestCase):
    def test_xlsx_sheets_state_and_escaped_name(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "日本語.xlsx"
            make_xlsx(p)
            info = inspect_sources.inspect_xlsx(p)
        self.assertEqual([s["name"] for s in info["sheets"]], ["説明 & 概要", "データ"])
        self.assertEqual([s["state"] for s in info["sheets"]], ["visible", "hidden"])
        self.assertEqual([s["rows"] for s in info["sheets"]], [3, 500])

    def test_pptx_uses_presentation_order_and_counts_charts_once(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.pptx"
            make_pptx(p)
            info = inspect_sources.inspect_pptx(p)
        self.assertEqual([s["title_guess"] for s in info["slides"]], ["先頭のスライド", "後ろのスライド"])
        self.assertEqual(info["charts"], 1)

    def test_inspect_folder_reports_broken_file_and_continues(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "broken.xlsx").write_text("not a zip", encoding="utf8")
            make_pptx(root / "ok.pptx")
            res = {r["file"]: r for r in inspect_sources.inspect_folder(root)}
        self.assertIn("error", res["broken.xlsx"])
        self.assertEqual(res["ok.pptx"]["kind"], "pptx")


SAMPLE_XLSX_MD = """---
title: "a.xlsx"
source: "C:\\\\Users\\\\x\\\\a.xlsx"
quality_score: 90
quality_flags:
  - "画像 2 点は本文に含まれません"
  - "表の崩れの疑い（1 箇所）"
tags:
  - "local_file"
---

## OVERVIEW

説明

## データ

| a |
| --- |
| 1 |

## 図形（フローチャート）: データ

```mermaid
flowchart LR
    n1["a"]
    n2["b"]
    n1 --> n2
```

## SmartArt: データ（1）

- 項目

> [!note] シート「データ」: 非表示シート

> [!note] シート「OVERVIEW」: 結合セル 1 件（A1:B1）
"""


class FinalizeTest(unittest.TestCase):
    def test_keep_removes_data_sheet_aux_sections_and_notes(self) -> None:
        out, msg = finalize.apply_trim(SAMPLE_XLSX_MD, {"mode": "keep", "sections": ["OVERVIEW"]})
        self.assertIn("## OVERVIEW", out)
        self.assertNotIn("## データ", out)
        self.assertNotIn("SmartArt", out)
        self.assertNotIn("非表示シート", out)
        self.assertIn("結合セル", out)
        self.assertEqual(msg, "3節を除外")

    def test_drop_keeps_other_sheet_note_and_drops_own_note(self) -> None:
        out, _ = finalize.apply_trim(SAMPLE_XLSX_MD, {"mode": "drop", "sections": ["データ"]})
        self.assertIn("## OVERVIEW", out)
        self.assertNotIn("mermaid", out)
        self.assertNotIn("非表示シート", out)
        self.assertIn("結合セル", out)

    def test_drop_range_with_extra_drop(self) -> None:
        md = "---\ntitle: x\n---\n\n## A\n\n## 雛形\n\n## B\n\n## グラフ: スライド 2（1）\n\nx\n\n## 図形（フローチャート）: スライド 1\n\ny\n"
        out, _ = finalize.apply_trim(md, {"mode": "drop_range", "start": "雛形", "end_prefix": "グラフ",
                                          "extra_drop": ["グラフ: スライド 2（1）"]})
        self.assertIn("## A", out)
        self.assertNotIn("## 雛形", out)
        self.assertNotIn("## B", out)
        self.assertNotIn("グラフ", out)
        self.assertIn("図形（フローチャート）", out)

    def test_missing_heading_stops(self) -> None:
        with self.assertRaises(SystemExit):
            finalize.apply_trim(SAMPLE_XLSX_MD, {"mode": "keep", "sections": ["無い見出し"]})
        with self.assertRaises(SystemExit):
            finalize.apply_trim(SAMPLE_XLSX_MD, {"mode": "drop_range", "start": "無い"})

    def test_output_names_disambiguate_same_stem(self) -> None:
        names = finalize.output_names(["a.xlsx", "a.pptx", "b&c.docx"])
        self.assertEqual(names, {"a.xlsx": "a_xlsx.md", "a.pptx": "a_pptx.md", "b&c.docx": "bc.md"})

    def test_set_source_and_note(self) -> None:
        text = finalize.set_source(SAMPLE_XLSX_MD, "a.xlsx")
        self.assertIn('source: "a.xlsx"', text)
        self.assertNotIn("Users", text)
        self.assertIn("> [!note] convMD変換後に整理: メモ\n", finalize.add_trim_note(text, "メモ"))


class EvaluateTest(unittest.TestCase):
    def test_scan_md_reads_quality_sections_and_mermaid(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "a.md"
            md.write_text(SAMPLE_XLSX_MD, encoding="utf8")
            r = evaluate_outputs.scan_md(md)
        self.assertEqual(r["quality_score"], 90)
        self.assertEqual(r["quality_flags"], ["画像 2 点は本文に含まれません", "表の崩れの疑い（1 箇所）"])
        self.assertEqual([s["heading"] for s in r["sections"]][:2], ["OVERVIEW", "データ"])
        self.assertEqual((r["mermaid_blocks"], r["mermaid_edges"]), (1, 1))

    def test_pptx_paragraphs(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.pptx"
            make_pptx(p)
            self.assertEqual(sorted(evaluate_outputs.pptx_paragraphs(p)), ["先頭のスライド", "後ろのスライド"])


def _convmd_dir() -> Path | None:
    for cand in (os.environ.get("CONVMD_DIR"), str(Path.home() / "convMD")):
        if cand and (Path(cand) / "pyproject.toml").exists():
            return Path(cand)
    return None


@unittest.skipUnless(_convmd_dir() and shutil.which("uv"), "convMD（CONVMD_DIR）と uv が必要")
class EndToEndTest(unittest.TestCase):
    """inspect → trial → evaluate → finalize を、合成した日本語名ファイルで通す。"""

    def run_script(self, name: str, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / name), *args],
                              capture_output=True, text=True, encoding="utf8", timeout=600)

    def test_pipeline(self) -> None:
        convmd = _convmd_dir()
        assert convmd is not None
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src, work, dest = root / "対象 フォルダ", root / "work", root / "out"
            src.mkdir()
            make_xlsx(src / "説明&データ(案).xlsx")
            (src / "メモ.txt").write_text("これはテスト用のメモです。変換できるだけの長さの本文を入れておきます。", encoding="utf8")

            r = self.run_script("inspect_sources.py", str(src), "--json", str(work / "_inspect.json"))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue((work / "_inspect.json").exists())

            r = self.run_script("trial_convert.py", "--convmd", str(convmd), "--src", str(src), "--work", str(work),
                                "--only", "メモ.txt")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = self.run_script("trial_convert.py", "--convmd", str(convmd), "--src", str(src), "--work", str(work),
                                "--only", "説明&データ(案).xlsx")
            self.assertEqual(r.returncode, 0, r.stderr)
            trial = _common.read_json(work / "_trial.json")
            self.assertEqual([t["file"] for t in trial], ["メモ.txt", "説明&データ(案).xlsx"])  # --only で追記マージされる
            self.assertEqual({t["status"] for t in trial}, {"ok"})

            r = self.run_script("evaluate_outputs.py", "--src", str(src), "--work", str(work))
            self.assertEqual(r.returncode, 0, r.stderr)
            report = (work / "_triage_report.md").read_text(encoding="utf8")
            self.assertIn("品質スコア", report)
            self.assertIn("説明 & 概要: 3行", report)

            plan = {"folder_label": "t", "files": [
                {"source": "メモ.txt", "verdict": "対象外", "reason": "テスト"},
                {"source": "説明&データ(案).xlsx", "verdict": "条件付き",
                 "trim": {"mode": "drop", "sections": ["データ"]}, "reason": "データ除外"}]}
            _common.write_json(work / "plan.json", plan)
            r = self.run_script("finalize.py", "--plan", str(work / "plan.json"), "--work", str(work), "--dest", str(dest))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            out = (dest / "説明データ案.md").read_text(encoding="utf8")
            self.assertIn('source: "説明&データ(案).xlsx"', out)
            self.assertNotIn("## データ", out)
            self.assertTrue((dest / "_対応表.md").exists())


if __name__ == "__main__":
    unittest.main()
