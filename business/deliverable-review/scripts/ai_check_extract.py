"""AIチェック: structured JSON extraction of slide/page content for an LLM
(Claude Code / Gemini / etc.) to perform qualitative consulting review —
pyramid principle, MECE, So What? / Why So?, action concreteness, narrative flow.

This module does NOT call any LLM. It produces a structured JSON that a
reviewing agent can read and reason over.
"""
import json
import re
from pathlib import Path
from typing import Any

from extractors import iter_shapes_recursive


def _classify_slide_role(title: str, body: str) -> str:
    """Rough heuristic role classification."""
    (title or "").lower()
    (body or "")[:200]
    if any(k in title for k in ("目次", "アジェンダ", "Agenda", "Contents")):
        return "agenda"
    if any(k in title for k in ("会社概要", "Company", "企業概要")):
        return "company-profile"
    if any(k in title for k in ("経歴", "Profile", "プロフィール")):
        return "team-profile"
    if any(k in title for k in ("まとめ", "Summary", "Conclusion")):
        return "conclusion"
    if any(k in title for k in ("Appendix", "参考", "補足", "付録")):
        return "appendix"
    if any(k in title for k in ("表紙", "Cover")):
        return "cover"
    if any(k in title for k in ("課題", "問題", "現状")):
        return "problem"
    if any(k in title for k in ("提案", "解決", "アプローチ", "方針", "対応")):
        return "solution"
    if any(k in title for k in ("効果", "成果", "ベネフィット", "Benefit", "Impact")):
        return "benefit"
    if any(k in title for k in ("スケジュール", "計画", "Plan", "Roadmap")):
        return "schedule"
    if any(k in title for k in ("体制", "チーム", "Team")):
        return "team"
    if any(k in title for k in ("費用", "金額", "見積", "Cost", "Fee")):
        return "pricing"
    return "content"


def extract_structure_pptx(path: str) -> dict[str, Any]:
    from pptx import Presentation
    prs = Presentation(path)
    slides_json = []

    for idx, slide in enumerate(prs.slides, start=1):
        title = ""
        try:
            t = slide.shapes.title
            if t is not None:
                title = (t.text or "").strip()
        except Exception:
            pass

        body_paragraphs: list[str] = []
        bullets: list[str] = []
        tables: list[list[list[str]]] = []
        has_image = False
        has_chart = False
        has_table = False
        is_hidden = slide.element.get("show") == "0"

        title_shape = None
        try:
            title_shape = slide.shapes.title
        except Exception:
            pass
        for shape in iter_shapes_recursive(slide.shapes):
            if title_shape is not None and shape is title_shape:
                continue
            try:
                if shape.shape_type == 13:
                    has_image = True
            except Exception:
                pass
            if shape.has_chart:
                has_chart = True
            if shape.has_table:
                has_table = True
                rows = []
                for row in shape.table.rows:
                    rows.append([cell.text for cell in row.cells])
                tables.append(rows)
                continue
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    t = "".join(r.text for r in para.runs) or ""
                    t = t.strip()
                    if not t:
                        continue
                    body_paragraphs.append(t)
                    try:
                        if para.level and para.level > 0:
                            bullets.append(t)
                    except Exception:
                        pass

        notes = ""
        if slide.has_notes_slide:
            notes = (slide.notes_slide.notes_text_frame.text or "").strip()

        body_text = "\n".join(body_paragraphs)
        slides_json.append({
            "slide": idx,
            "hidden": is_hidden,
            "title": title,
            "role": _classify_slide_role(title, body_text),
            "body_paragraphs": body_paragraphs,
            "bullets": bullets,
            "tables": tables,
            "has_image": has_image,
            "has_chart": has_chart,
            "has_table": has_table,
            "speaker_notes": notes,
        })

    toc = [{"slide": s["slide"], "title": s["title"], "role": s["role"]}
           for s in slides_json if not s["hidden"]]

    return {
        "format": "pptx",
        "path": path,
        "slide_count": len(slides_json),
        "table_of_contents": toc,
        "slides": slides_json,
    }


def extract_structure_docx(path: str) -> dict[str, Any]:
    from docx import Document as DocxDocument
    d = DocxDocument(path)
    paragraphs = []
    for p in d.paragraphs:
        t = (p.text or "").strip()
        if not t:
            continue
        style = (p.style.name or "") if p.style else ""
        is_heading = style.startswith(("Heading", "見出し"))
        paragraphs.append({
            "text": t,
            "style": style,
            "is_heading": is_heading,
            "level": int(lvl.group(0)) if is_heading and (lvl := re.search(r"\d+", style)) else 0,
        })
    tables = []
    for tbl in d.tables:
        rows = [[cell.text for cell in row.cells] for row in tbl.rows]
        tables.append(rows)
    return {
        "format": "docx",
        "path": path,
        "paragraphs": paragraphs,
        "tables": tables,
    }


def extract_structure_pdf(path: str) -> dict[str, Any]:
    import pdfplumber
    pages = []
    with pdfplumber.open(path) as pdf:
        for idx, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            tables = []
            try:
                tables = page.extract_tables() or []
            except Exception:
                pass
            pages.append({
                "page": idx,
                "text": text,
                "tables": tables,
            })
    return {
        "format": "pdf",
        "path": path,
        "page_count": len(pages),
        "pages": pages,
    }


def extract_structure(path: str) -> dict[str, Any]:
    lower = path.lower()
    if lower.endswith(".pptx"):
        return extract_structure_pptx(path)
    if lower.endswith(".docx"):
        return extract_structure_docx(path)
    if lower.endswith(".pdf"):
        return extract_structure_pdf(path)
    raise ValueError(f"Unsupported file type: {path}")


def write_ai_check_json(path: str, out_path: str) -> None:
    data = extract_structure(path)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


_CLAUDE_CODE_ADDENDUM = """\

# Claude Code で実行する場合

外部 API は呼ばない（`llm_review.py` は実行しない）。Claude 自身がレビューする。

## 入力
同じフォルダの `*_aicheck.json` を `Read` で全量読む（要約しない）。`format` で構造が違う:
- `pptx`: `slides[*]`（title/body_paragraphs/bullets/tables/speaker_notes）と `table_of_contents`
- `docx`: `paragraphs[*]`（is_heading/level で章構成）と `tables`。slide は見出し位置で読み替える
- `pdf`: `pages[*]`。slide はページ番号で読み替える

JSON にない情報は使わない。判断できない点は「判断不能」と書く。

## 出力
1. `*_aicheck_review.md` を次の形式で書く（JSON ではなく Markdown）:

```markdown
# 定性レビュー

## 採点（各20点・計100点）
| 指標 | 点 | 理由 |
|---|---:|---|
| 構造・ロジック | 14/20 | Slide 5 の打ち手3案は… |
| 示唆（So What） | … | … |
| オリジナリティ | … | … |
| 具体性・実行可能性 | … | … |
| 文章の具体性（非SLOP） | … | … |
| **合計** | **…/100** | |

## 総評
- 提出可否: 提出可 / 要修正 / 大幅手直し必要
- Key Question: <資料が答えようとしている問い>
- 答えの明瞭さ: 明確 / 推測可能 / 不明
- ストーリー要旨: <3〜5文>
- 強み / 弱み: …

## 指摘
### [HIGH] Slide 3 — so-what
- 引用: 「…」
- 指摘: …
- 影響: …
- 改善案: …
- 書き換え例: 現状: … → 改善: …

## 優先して直す5点
1. Slide N: …
```

2. 採点を `*_scores.json`（`{"scores": {"logic": {"score": 14, "reason": "..."}, ...}}`、
   キーは logic / insight / originality / actionability / writing）に書き、
   `py scripts/score_chart.py <stem>_scores.json <stem>_radar.svg` でレーダーチャートを作る。
"""


def build_prompt_hint(exhaustive: bool = False) -> str:
    """Claude Code 等のエージェント向けレビュー手順書。指示本文は llm_review と共有する。"""
    from llm_review import build_system_prompt
    return (
        "# AIチェック 定性レビュー手順\n\n"
        "`*_aicheck.json` は deliverable-review が抽出した資料の構造データです。"
        "以下の指示でレビューと採点を行ってください。\n\n---\n\n"
        + build_system_prompt(exhaustive)
        + _CLAUDE_CODE_ADDENDUM
    )


def write_prompt_hint(out_path: str, exhaustive: bool = False) -> None:
    Path(out_path).write_text(build_prompt_hint(exhaustive), encoding="utf-8")
