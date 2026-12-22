"""Streamlit Web UI for deliverable-review.

Run:
    streamlit run webui/app.py

Uploads a .pptx / .docx / .pdf, runs the same checks as the CLI, optionally
asks Gemini for a qualitative review with a 5-axis score, and offers the
report, marked copy, sanitized copy and AI-check JSON for download.

Results are cached in st.session_state keyed by (file hash, options), so
changing a filter does not re-run the pipeline or re-call Gemini.
"""
import base64
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import ai_check_extract
import checkers
import extractors
import llm_review
import markers
import metadata as metadata_mod
import streamlit as st
from review import CHECKER_LABEL, CHECKER_ORDER, build_report
from score_chart import render_radar_svg

SEV_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}
MIME = {
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf",
}

st.set_page_config(page_title="Deliverable Review — SLOP Checker", layout="wide")
st.title("Deliverable Review")
st.subheader("SLOP Checker")

_ON_CLOUD_RUN = bool(os.getenv("K_SERVICE"))
st.caption(
    "顧客提出前の資料 (.pptx / .docx / .pdf) を機械チェックし、Gemini で定性レビューと"
    "5指標の採点（各20点・計100点）を行います。"
    + ("Cloud Run 上で動作し、ファイルは処理中だけコンテナの一時領域に置かれます。"
       if _ON_CLOUD_RUN else "ローカルで実行しています。")
)


# ------------------------------------------------------------
# Sidebar
# ------------------------------------------------------------

with st.sidebar:
    st.header("オプション")

    st.subheader("Gemini レビュー")
    enable_llm_review = st.checkbox(
        "定性レビューと採点を行う",
        value=True,
        help="資料の本文を Google Gemini API に送信します。",
    )
    st.caption(
        "本文が Google に送信されます。機密資料ではOFFにしてください。"
        "無料枠の API キーでは、送信内容が Google の製品改善に使われ、人が閲覧することがあります。"
    )
    model_ids = [m for m, _ in llm_review.MODEL_CHOICES]
    default_model = llm_review.DEFAULT_MODEL
    if default_model not in model_ids:
        model_ids.insert(0, default_model)
    model = st.selectbox(
        "モデル",
        model_ids,
        index=model_ids.index(default_model),
        format_func=lambda m: f"{m} — {dict(llm_review.MODEL_CHOICES).get(m, '')}",
        disabled=not enable_llm_review,
    )
    exhaustive = st.checkbox(
        "全観点に言及させる",
        value=False,
        disabled=not enable_llm_review,
        help="問題のない観点にも「該当なし」と根拠を書かせます。指摘件数が増えます。",
    )

    st.subheader("機械チェック")
    CHECKER_GROUPS = [
        ("情報漏洩", ["metadata", "internal-content"]),
        ("AI痕跡", ["url-contamination", "ai-trace", "slop"]),
        ("正確性", ["numeric-integrity"]),
        ("体裁・作法", ["consulting-style", "consulting-layout"]),
        ("オプション", list(checkers.OPTIONAL_CHECKERS)),
    ]
    # メタデータは提出前にサニタイズする運用のため、UI では既定OFF
    ui_default = set(checkers.DEFAULT_CHECKERS) - {"metadata"}
    enabled_checkers = {}
    for group, ids in CHECKER_GROUPS:
        st.markdown(f"**{group}**")
        for c in ids:
            enabled_checkers[c] = st.checkbox(CHECKER_LABEL[c], value=c in ui_default,
                                              key=f"chk_{c}")
    enable_strategy_rules = st.checkbox(
        "戦略コンサル品質（タイトル長・結論欠落など）", value=True, key="chk_strategy")

    st.subheader("出力")
    enable_sanitize = st.checkbox(
        "サニタイズ版（メタデータ・変更履歴・コメント削除）", value=True)
    enable_ai_check = st.checkbox(
        "AIチェック用 JSON と手順書", value=False,
        help="別の LLM や Claude Code でレビューする場合に使います。")


# ------------------------------------------------------------
# Upload
# ------------------------------------------------------------

uploaded = st.file_uploader("資料をアップロード", type=["pptx", "docx", "pdf"])
if not uploaded:
    st.stop()


def run_pipeline(file_bytes: bytes, filename: str, opts: dict) -> dict[str, Any]:
    """全チェックを1回実行し、表示とダウンロードに必要なデータだけを返す。"""
    ext = Path(filename).suffix.lower()
    stem = Path(filename).stem
    out: dict[str, Any] = {"ext": ext, "stem": stem, "marked": None, "sanitized": None,
                           "sanitize_actions": [], "ai_check_json": None,
                           "ai_check_prompt": None, "llm": None}
    with tempfile.TemporaryDirectory() as tmpdir_name:
        tmpdir = Path(tmpdir_name)
        input_path = tmpdir / Path(filename).name
        input_path.write_bytes(file_bytes)

        st.write("テキスト抽出")
        doc = extractors.extract(str(input_path))

        st.write("機械チェック")
        findings = checkers.run_all(doc, checkers=opts["checkers"], strategy=opts["strategy"])
        ran = set(opts["checkers"]) | ({"strategy"} if opts["strategy"] else set())

        json_path = tmpdir / f"{stem}_aicheck.json"
        if opts["ai_check"] or opts["llm"]:
            ai_check_extract.write_ai_check_json(str(input_path), str(json_path))
        if opts["ai_check"]:
            out["ai_check_json"] = json_path.read_bytes()
            out["ai_check_prompt"] = ai_check_extract.build_prompt_hint(opts["exhaustive"])

        if opts["llm"]:
            st.write(f"Gemini レビュー（{opts['model']}）")
            hints = [f"{f.location_label}: {f.evidence}" for f in findings if f.checker == "slop"]
            res = llm_review.run_llm_review(str(json_path), model=opts["model"],
                                            exhaustive=opts["exhaustive"], hints=hints)
            out["llm"] = res
            findings.extend(res.findings)
            ran.add("llm-review")

        out["report_md"] = build_report(doc, findings, filename, ran, out["llm"])

        if ext in (".pptx", ".docx"):
            dst = tmpdir / f"{stem}_marked{ext}"
            (markers.mark_pptx if ext == ".pptx" else markers.mark_docx)(
                str(input_path), str(dst), findings)
            out["marked"] = (dst.name, dst.read_bytes())

        if opts["sanitize"]:
            dst = tmpdir / f"{stem}_sanitized{ext}"
            out["sanitize_actions"] = metadata_mod.sanitize(str(input_path), str(dst), ext)
            out["sanitized"] = (dst.name, dst.read_bytes())

    # python-pptx のハンドルは削除済み一時ファイルを指すので捨てる
    for f in findings:
        f.source_handle = None
    out["findings"] = findings
    return out


file_bytes = uploaded.getvalue()
opts = {
    "checkers": sorted(c for c, on in enabled_checkers.items() if on),
    "strategy": enable_strategy_rules,
    "llm": enable_llm_review,
    "model": model,
    "exhaustive": exhaustive,
    "ai_check": enable_ai_check,
    "sanitize": enable_sanitize,
}
cache_key = (hashlib.sha256(file_bytes).hexdigest(), uploaded.name,
             json.dumps(opts, sort_keys=True))

if st.session_state.get("result_key") != cache_key:
    status = st.status("チェック中", expanded=False)
    try:
        with status:
            result = run_pipeline(file_bytes, uploaded.name, opts)
        status.update(label="完了", state="complete")
    except Exception as e:
        status.update(label=f"エラー: {e}", state="error")
        st.exception(e)
        st.stop()
    st.session_state["result_key"] = cache_key
    st.session_state["result"] = result

result = st.session_state["result"]
findings = result["findings"]
llm = result["llm"]


# ------------------------------------------------------------
# Score
# ------------------------------------------------------------

if llm is not None:
    st.subheader(f"採点（{llm.model}）")
    if llm.error:
        st.error(f"Gemini レビュー失敗: {llm.error}")
    if llm.scores:
        c_chart, c_table = st.columns(2)
        with c_chart:
            svg_b64 = base64.b64encode(render_radar_svg(llm.scores).encode("utf-8")).decode()
            st.markdown(f'<img src="data:image/svg+xml;base64,{svg_b64}" style="width:100%" '
                        f'alt="5指標スコア 合計{llm.total}点">', unsafe_allow_html=True)
        with c_table:
            st.dataframe(
                [{"指標": label, "点": llm.scores.get(k, (0, ""))[0],
                  "理由": llm.scores.get(k, (0, ""))[1]}
                 for k, label, _ in llm_review.SCORE_AXES],
                width="stretch", hide_index=True,
            )
            oa = llm.overall or {}
            for key, label in (("client_readiness", "提出可否"),
                               ("key_question", "Key Question"),
                               ("story_line_summary", "ストーリー要旨")):
                if oa.get(key):
                    st.markdown(f"**{label}**: {oa[key]}")


# ------------------------------------------------------------
# Summary
# ------------------------------------------------------------

sev_counts = Counter(f.severity for f in findings)
cols = st.columns(4)
for col, sev in zip(cols, ("HIGH", "MEDIUM", "LOW", "INFO"), strict=True):
    col.metric(sev, sev_counts.get(sev, 0))
if sev_counts.get("HIGH", 0):
    st.error("HIGH の指摘があります。提出前に直してください。")


# ------------------------------------------------------------
# Gemini findings by viewpoint
# ------------------------------------------------------------

if llm is not None and llm.findings:
    st.subheader("定性レビューの指摘")
    by_cat: dict[str, list] = defaultdict(list)
    for f in llm.findings:
        by_cat[f.category.removeprefix("llm/")].append(f)
    for key, label in llm_review.VIEWPOINT_LABELS.items():
        items = sorted(by_cat.pop(key, []), key=lambda f: SEV_ORDER.get(f.severity, 99))
        if not items:
            continue
        has_issue = any(f.severity != "INFO" for f in items)
        with st.expander(f"{label}（{len(items)}件）", expanded=has_issue):
            for f in items:
                st.markdown(f"**{f.severity}** | {f.location_label} — {f.note}")
    for key, items in by_cat.items():
        with st.expander(f"{key}（{len(items)}件）"):
            for f in items:
                st.markdown(f"**{f.severity}** | {f.location_label} — {f.note}")


# ------------------------------------------------------------
# All findings
# ------------------------------------------------------------

st.subheader("指摘一覧")
present = [c for c in CHECKER_ORDER if any(f.checker == c for f in findings)]
c1, c2 = st.columns([1, 3])
with c1:
    sev_filter = st.multiselect("重要度", list(SEV_ORDER), default=["HIGH", "MEDIUM"])
with c2:
    checker_filter = st.multiselect("チェッカー", present, format_func=CHECKER_LABEL.get)

rows = []
for f in sorted(findings, key=lambda f: (SEV_ORDER.get(f.severity, 99), f.checker)):
    if sev_filter and f.severity not in sev_filter:
        continue
    if checker_filter and f.checker not in checker_filter:
        continue
    rows.append({
        "重要度": f.severity,
        "チェッカー": CHECKER_LABEL.get(f.checker, f.checker),
        "カテゴリ": f.category,
        "場所": f.location_label,
        "該当": f.evidence if len(f.evidence) < 120 else f.evidence[:120] + "…",
        "備考": f.note,
    })
st.caption(f"{len(rows)}件")
if rows:
    st.dataframe(rows, width="stretch", hide_index=True)


# ------------------------------------------------------------
# Downloads
# ------------------------------------------------------------

st.subheader("ダウンロード")
stem, ext = result["stem"], result["ext"]
dl = st.columns(4)
dl[0].download_button("レポート (.md)", data=result["report_md"].encode("utf-8"),
                      file_name=f"{stem}_review.md", mime="text/markdown", width="stretch")
if result["marked"]:
    name, data = result["marked"]
    dl[1].download_button("マーキング付きコピー", data=data, file_name=name,
                          mime=MIME[ext], width="stretch")
if result["sanitized"]:
    name, data = result["sanitized"]
    dl[2].download_button("サニタイズ版", data=data, file_name=name,
                          mime=MIME[ext], width="stretch")
if llm is not None and llm.scores:
    dl[3].download_button("レーダーチャート (.svg)",
                          data=render_radar_svg(llm.scores).encode("utf-8"),
                          file_name=f"{stem}_radar.svg", mime="image/svg+xml", width="stretch")

if result["ai_check_json"]:
    a, b = st.columns(2)
    a.download_button("AIチェック JSON", data=result["ai_check_json"],
                      file_name=f"{stem}_aicheck.json", mime="application/json")
    b.download_button("レビュー手順書 (.md)", data=result["ai_check_prompt"].encode("utf-8"),
                      file_name=f"{stem}_aicheck_prompt.md", mime="text/markdown")

if result["sanitize_actions"]:
    with st.expander("サニタイズの処理内容"):
        for a in result["sanitize_actions"]:
            st.write(f"- {a}")

with st.expander("レポート全文"):
    st.markdown(result["report_md"])
