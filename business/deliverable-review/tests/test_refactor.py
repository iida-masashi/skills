"""Tests for the 2026-12 refactor: optional checkers, SLOP checker, Gemini scoring.

No network / external API.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import checkers  # noqa: E402
import extractors  # noqa: E402
import llm_review  # noqa: E402
import patterns as P  # noqa: E402
import score_chart  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.util import Inches  # noqa: E402


def _pptx(tmp_path: Path, title: str, body: str) -> Path:
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = title
    s.shapes.add_textbox(Inches(1), Inches(2), Inches(8), Inches(3)).text_frame.text = body
    p = tmp_path / "d.pptx"
    prs.save(p)
    return p


SLOP_TEXT = ("包括的なソリューションでシームレスな連携を実現し、新たな価値を創出します。"
             "変革を加速させることが重要です。")
PLAIN_TEXT = ("A社の2025年度売上は前年比12%減。主因は九州工場の稼働率低下（78%→64%）。"
              "2026年3月までに第2ラインを停止し、固定費を年4.2億円削減する。")


# ------------------------------------------------------------
# SLOP
# ------------------------------------------------------------

def test_slop_fires_on_generic_prose(tmp_path):
    doc = extractors.extract(str(_pptx(tmp_path, "提案概要", SLOP_TEXT)))
    fs = checkers.check_slop(doc)
    assert len(fs) == 1
    assert fs[0].checker == "slop"
    assert "包括的" in fs[0].evidence


def test_slop_silent_on_concrete_consulting_text(tmp_path):
    doc = extractors.extract(str(_pptx(tmp_path, "九州工場の第2ラインを停止すべき", PLAIN_TEXT)))
    assert checkers.check_slop(doc) == []


def test_slop_density_threshold_ignores_sparse_hits(tmp_path):
    # 3語あっても長文に薄く散っていれば出さない
    body = ("包括的。" + PLAIN_TEXT * 4 + "シームレス。" + PLAIN_TEXT * 4 + "革新的。")
    doc = extractors.extract(str(_pptx(tmp_path, "t", body)))
    assert checkers.check_slop(doc) == []


def test_slop_does_not_overlap_vague_patterns():
    # style_checks の曖昧表現（的な／様々な）は SLOP に入れない
    assert P.find_slop("様々な観点から効果的な施策を検討する") == []


# ------------------------------------------------------------
# Optional checkers
# ------------------------------------------------------------

def test_optional_checkers_off_by_default(tmp_path):
    doc = extractors.extract(str(_pptx(tmp_path, "市場は年率12%で成長する", "x" * 150)))
    fs = checkers.run_all(doc)
    assert not {f.checker for f in fs} & set(checkers.OPTIONAL_CHECKERS)
    fs = checkers.run_all(doc, checkers={"verifiable-claim", "copyright"})
    assert {"verifiable-claim", "copyright"} <= {f.checker for f in fs}


def test_run_all_rejects_unknown_checker(tmp_path):
    doc = extractors.extract(str(_pptx(tmp_path, "t", "b")))
    with pytest.raises(ValueError):
        checkers.run_all(doc, checkers={"no-such"})


def test_cli_report_lists_skipped_checkers(tmp_path):
    p = _pptx(tmp_path, "t", "b")
    r = subprocess.run([sys.executable, str(SCRIPTS_DIR / "review.py"), str(p),
                        "--skip-liveness", "--out-dir", str(tmp_path)],
                       capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr
    report = (tmp_path / "d_review.md").read_text(encoding="utf-8")
    assert "未実行:" in report and "URL死活" in report
    assert "(url-liveness)" not in report


# ------------------------------------------------------------
# Gemini prompt / schema / scores
# ------------------------------------------------------------

def test_prompt_exhaustive_is_opt_in():
    assert "(該当なし)" not in llm_review.build_system_prompt()
    assert "(該当なし)" in llm_review.build_system_prompt(exhaustive=True)


def test_prompt_has_score_anchors_and_slop_viewpoint():
    p = llm_review.SYSTEM_PROMPT
    for k, _, _ in llm_review.SCORE_AXES:
        assert f"### {k}" in p
    assert "**slop**" in p


def test_schema_orders_findings_before_scores():
    schema = llm_review._response_schema()
    keys = list(schema["properties"])
    assert keys.index("findings") < keys.index("scores")
    assert set(schema["properties"]["scores"]["required"]) == {k for k, _, _ in llm_review.SCORE_AXES}


def test_parse_scores_clamps_and_ignores_model_total():
    raw = {"writing": {"score": 25, "reason": "a"}, "logic": {"score": -3, "reason": "b"},
           "originality": {"score": 12.6, "reason": "c"}, "insight": 10,
           "actionability": {"score": "x"}, "mece": 20, "total": 99}
    s = llm_review.parse_scores(raw)
    assert s["writing"] == (20, "a")
    assert s["logic"] == (0, "b")
    assert "mece" not in s  # 旧キーは無視
    assert s["originality"][0] == 13
    assert s["insight"] == (10, "")
    assert "actionability" not in s
    r = llm_review.LLMReview(scores=s)
    assert r.total == 43


def test_result_from_dict_builds_findings():
    data = {"findings": [{"severity": "high", "category": "slop", "slide": "3",
                          "quote": "包括的な", "issue": "空疎", "why_it_matters": "",
                          "suggestion": "", "rewrite_example": ""}],
            "overall_assessment": {"client_readiness": "要修正"},
            "scores": {k: {"score": 10, "reason": ""} for k, _, _ in llm_review.SCORE_AXES}}
    r = llm_review.result_from_dict(data, model="m")
    assert r.total == 50
    f = r.findings[0]
    assert (f.severity, f.category, f.location_index) == ("HIGH", "llm/slop", 3)


def test_radar_svg_and_cli(tmp_path):
    scores = {k: (i * 4, "") for i, (k, _, _) in enumerate(llm_review.SCORE_AXES)}
    svg = score_chart.render_radar_svg(scores)
    assert svg.startswith("<svg") and "合計 40 / 100" in svg
    j = tmp_path / "s.json"
    j.write_text(json.dumps({"scores": {k: {"score": 20, "reason": "r"}
                                        for k, _, _ in llm_review.SCORE_AXES}}), encoding="utf-8")
    out = tmp_path / "r.svg"
    r = subprocess.run([sys.executable, str(SCRIPTS_DIR / "score_chart.py"), str(j), str(out)],
                       capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    assert "100/100" in r.stdout and out.exists()


def test_report_includes_score_table(tmp_path):
    import review
    doc = extractors.extract(str(_pptx(tmp_path, "t", "b")))
    llm = llm_review.LLMReview(scores={k: (15, "理由") for k, _, _ in llm_review.SCORE_AXES},
                               overall={"client_readiness": "要修正"}, model="gemini-helium")
    md = review.build_report(doc, [], "d.pptx", ran={"slop"}, llm=llm)
    assert "## 採点（gemini-helium）" in md and "75/100" in md and "提出可否: 要修正" in md


def test_prompt_hint_shares_system_prompt(tmp_path):
    import ai_check_extract
    out = tmp_path / "h.md"
    ai_check_extract.write_prompt_hint(str(out))
    text = out.read_text(encoding="utf-8")
    assert llm_review.build_system_prompt() in text
    assert "score_chart.py" in text


def test_score_axes_logic_absorbs_mece_and_writing_added():
    keys = [k for k, _, _ in llm_review.SCORE_AXES]
    assert keys == ["logic", "insight", "originality", "actionability", "writing"]
    logic = {k: b for k, _, b in llm_review.SCORE_AXES}["logic"]
    assert "漏れ" in logic[0] and "ダブり" in logic[0]
    # 二重減点を避ける: originality の基準に文章の書き方（空疎な言い回し）を入れない
    orig = " ".join({k: b for k, _, b in llm_review.SCORE_AXES}["originality"])
    assert "言い回し" not in orig and "AI 生成文" not in orig


# ------------------------------------------------------------
# Missing subject (主語不明の提言文)
# ------------------------------------------------------------

def test_missing_subject_fires_on_agentless_action(tmp_path):
    import style_checks
    body = "物流拠点の統合を推進する。\n在庫を削減すべきである。\n2025年度売上は前年比12%減。"
    doc = extractors.extract(str(_pptx(tmp_path, "打ち手", body)))
    fs = style_checks.check_missing_subject(doc)
    assert len(fs) == 1
    assert fs[0].category == "missing-subject"
    assert "2文" in fs[0].evidence and "物流拠点の統合を推進する" in fs[0].evidence


def test_missing_subject_silent_when_subject_or_owner_present(tmp_path):
    import style_checks
    doc = extractors.extract(str(_pptx(tmp_path, "打ち手",
                                       "SCM本部が2027年4月までに在庫を削減する。\n当社は統合を推進する。")))
    assert style_checks.check_missing_subject(doc) == []
    doc = extractors.extract(str(_pptx(tmp_path, "打ち手", "担当: SCM本部\n在庫を削減する必要がある。")))
    assert style_checks.check_missing_subject(doc) == []


def test_missing_subject_ignores_grammatical_ga():
    import style_checks
    # 「必要がある」の「が」は主語ではない
    assert style_checks._action_sentences_without_subject("削減する必要がある。")


def test_radar_wraps_long_labels():
    svg = score_chart.render_radar_svg({k: (10, "") for k, _, _ in llm_review.SCORE_AXES})
    assert ">文章の具体性</text>" in svg and ">（非SLOP）</text>" in svg
    # どのテキストも上端より下に置く
    import re
    assert all(float(y) > 0 for y in re.findall(r'<text x="[\d.]+" y="([-\d.]+)"', svg))


def test_webui_title_and_subtitle():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(SKILL_ROOT / "webui" / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "Deliverable Review"
    assert at.subheader[0].value == "SLOP Checker"
