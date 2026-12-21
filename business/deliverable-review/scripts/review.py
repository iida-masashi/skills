"""deliverable-review CLI entry point.

Usage:
  python review.py <file.pptx|.docx|.pdf> [--out-dir DIR] [--sanitize] [--ai-check-json]
                   [--check-urls] [--check-claims] [--check-copyright] [--all-checks]
                   [--no-strategy] [--gemini [--model ID] [--exhaustive]] [--fail-on LEVEL]

Exit code: 0 normally; 1 when --fail-on is given and a finding at or above
that severity exists; 2 on input errors.
"""
import argparse
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

try:
    import checkers
    import extractors
    import markers
except ImportError as e:  # e.g. python-docx missing in the active interpreter
    req = Path(__file__).resolve().parent.parent / "requirements.txt"
    print(f"ERROR: 依存パッケージ不足 ({e.name})。`{Path(sys.executable).name} -m pip install -r \"{req}\"` を実行してください。",
          file=sys.stderr)
    sys.exit(2)


SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}

CHECKER_LABEL = {
    "url-contamination": "URL汚染",
    "ai-trace": "AI生成痕跡",
    "slop": "空疎な文章(SLOP)",
    "copyright": "著作権リスク",
    "url-liveness": "URL死活",
    "verifiable-claim": "検証要主張",
    "numeric-integrity": "数値整合性",
    "metadata": "メタデータ",
    "internal-content": "内部コンテンツ",
    "consulting-style": "コンサル作法(文体)",
    "consulting-layout": "コンサル作法(体裁)",
    "strategy": "戦略コンサル品質",
    "llm-review": "定性レビュー(Gemini)",
}

CHECKER_ORDER = [
    "metadata",
    "internal-content",
    "url-contamination",
    "ai-trace",
    "slop",
    "numeric-integrity",
    "consulting-style",
    "consulting-layout",
    "strategy",
    "llm-review",
    "copyright",
    "url-liveness",
    "verifiable-claim",
]


def _cell(s: str, limit: int | None = None) -> str:
    s = s.replace("|", "\\|").replace("\n", " ")
    return s if limit is None or len(s) <= limit else s[:limit] + "…"


def build_report(doc, findings, input_path, ran=None, llm=None) -> str:
    """Markdown レポート。

    ran: 実行したチェッカーIDの集合（None なら指摘のあったチェッカーのみ表示）。
    llm: llm_review.LLMReview（採点と総評を載せる）。
    """
    ran = set(ran) if ran is not None else {f.checker for f in findings}
    lines = [
        "# Deliverable Review Report",
        "",
        f"- 対象ファイル: `{input_path}`",
        f"- 生成日時: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 指摘件数: {len(findings)}",
        "",
    ]

    if llm is not None and llm.scores:
        from score_chart import score_table_md
        lines += [f"## 採点（{llm.model}）", "", *score_table_md(llm.scores), ""]
        oa = llm.overall or {}
        rows = [("提出可否", oa.get("client_readiness")),
                ("Key Question", oa.get("key_question")),
                ("答えの明瞭さ", oa.get("answer_clarity")),
                ("ストーリー要旨", oa.get("story_line_summary")),
                ("強み", " / ".join(oa.get("top_strengths") or [])),
                ("弱み", " / ".join(oa.get("top_weaknesses") or []))]
        lines += [f"- {k}: {v}" for k, v in rows if v]
        lines.append("")

    by_sev_checker: dict[str, Counter] = defaultdict(Counter)
    for f in findings:
        by_sev_checker[f.checker][f.severity] += 1

    lines += ["## サマリー", "",
              "| チェッカー | HIGH | MEDIUM | LOW | INFO | 計 |",
              "|---|---:|---:|---:|---:|---:|"]
    for checker in CHECKER_ORDER:
        if checker not in ran:
            continue
        row = by_sev_checker.get(checker, Counter())
        lines.append(
            f"| {CHECKER_LABEL[checker]} ({checker}) | {row['HIGH']} | {row['MEDIUM']} | "
            f"{row['LOW']} | {row['INFO']} | {sum(row.values())} |"
        )
    skipped = [CHECKER_LABEL[c] for c in CHECKER_ORDER if c not in ran and c != "llm-review"]
    if skipped:
        lines += ["", f"未実行: {'、'.join(skipped)}"]
    lines += [
        "",
        "重要度: HIGH = 提出前に必ず直す / MEDIUM = 要確認 / LOW = 軽微 / INFO = 参考（人手で裏取り）",
        "",
        "## 指摘詳細",
        "",
    ]

    findings_sorted = sorted(
        findings, key=lambda f: (SEVERITY_ORDER.get(f.severity, 99), f.location_index))
    for checker in CHECKER_ORDER:
        ch_findings = [f for f in findings_sorted if f.checker == checker]
        if not ch_findings:
            continue
        lines += [f"### {CHECKER_LABEL[checker]} ({checker})", "",
                  "| # | 重要度 | 場所 | カテゴリ | 該当箇所 | 備考 |",
                  "|---:|---|---|---|---|---|"]
        for i, f in enumerate(ch_findings, start=1):
            lines.append(f"| {i} | {f.severity} | {f.location_label} | {f.category} | "
                         f"`{_cell(f.evidence, 100)}` | {_cell(f.note)} |")
        lines.append("")
    return "\n".join(lines)


def selected_checkers(args) -> set[str]:
    enabled = set(checkers.DEFAULT_CHECKERS)
    if args.all_checks:
        enabled |= set(checkers.OPTIONAL_CHECKERS)
    if args.check_urls:
        enabled.add("url-liveness")
    if args.check_claims:
        enabled.add("verifiable-claim")
    if args.check_copyright:
        enabled.add("copyright")
    return enabled


def main():
    ap = argparse.ArgumentParser(description="Pre-delivery review for consulting deliverables")
    ap.add_argument("input", help="Path to .pptx / .docx / .pdf")
    ap.add_argument("--out-dir", default=None, help="Output directory (default: same as input)")
    ap.add_argument("--sanitize", action="store_true",
                    help="Also produce <stem>_sanitized.<ext> with metadata/comments removed.")
    ap.add_argument("--ai-check-json", dest="ai_check_json", action="store_true",
                    help="Also produce <stem>_aicheck.json and <stem>_aicheck_prompt.md "
                         "for an LLM qualitative review.")
    opt = ap.add_argument_group("optional checkers (off by default)")
    opt.add_argument("--check-urls", action="store_true",
                     help="URL liveness: HTTP request to every URL in the document")
    opt.add_argument("--check-claims", action="store_true",
                     help="List numbers/dates/rankings without a citation (INFO)")
    opt.add_argument("--check-copyright", action="store_true",
                     help="Flag long text / images / tables without a citation")
    opt.add_argument("--all-checks", action="store_true", help="Enable all optional checkers")
    # 旧フラグ。URL死活は既定OFFになったので何もしない（既存の呼び出しを壊さないため受け付ける）
    ap.add_argument("--skip-liveness", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--no-strategy", dest="strategy", action="store_false",
                    help="Skip strategy-consulting rule checks")
    llm = ap.add_argument_group("Gemini review (sends document text to Google)")
    llm.add_argument("--gemini", action="store_true",
                     help="Run qualitative review and 5-axis scoring with Gemini")
    llm.add_argument("--model", default=None, help="Gemini model ID (default: gemini-helium)")
    llm.add_argument("--exhaustive", action="store_true",
                     help="Require a statement for every viewpoint, including 'no issue'")
    ap.add_argument("--fail-on", choices=["HIGH", "MEDIUM", "LOW", "INFO"], default=None,
                    help="Exit with code 1 if any finding at or above this severity exists.")
    args = ap.parse_args()

    input_path = Path(args.input).resolve()
    if not input_path.exists():
        print(f"ERROR: file not found: {input_path}", file=sys.stderr)
        sys.exit(2)
    ext = input_path.suffix.lower()
    if ext not in (".pptx", ".docx", ".pdf"):
        print(f"ERROR: unsupported extension {ext} (expected .pptx/.docx/.pdf)", file=sys.stderr)
        sys.exit(2)

    out_dir = Path(args.out_dir).resolve() if args.out_dir else input_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = input_path.stem

    print(f"[1/4] Extracting text from {input_path.name}...")
    doc = extractors.extract(str(input_path))
    print(f"      {len(doc.units)} text units, {len(doc.location_flags)} locations")

    enabled = selected_checkers(args)
    print(f"[2/4] Running checkers: {', '.join(sorted(enabled))}")
    findings = checkers.run_all(doc, checkers=enabled, strategy=args.strategy)
    ran = enabled | ({"strategy"} if args.strategy else set())
    print(f"      {len(findings)} findings")

    json_path = out_dir / f"{stem}_aicheck.json"
    if args.ai_check_json or args.gemini:
        import ai_check_extract
        ai_check_extract.write_ai_check_json(str(input_path), str(json_path))

    llm_result = None
    if args.gemini:
        import llm_review
        model = args.model or llm_review.DEFAULT_MODEL
        print(f"[+] Gemini review ({model})...")
        hints = [f"{f.location_label}: {f.evidence}" for f in findings if f.checker == "slop"]
        llm_result = llm_review.run_llm_review(str(json_path), model=model,
                                               exhaustive=args.exhaustive, hints=hints)
        if llm_result.error:
            print(f"      ERROR: {llm_result.error}", file=sys.stderr)
        findings.extend(llm_result.findings)
        ran.add("llm-review")
        if llm_result.scores:
            from score_chart import render_radar_svg
            svg_path = out_dir / f"{stem}_radar.svg"
            svg_path.write_text(render_radar_svg(llm_result.scores), encoding="utf-8")
            print(f"      score {llm_result.total}/100  {svg_path}")

    print("[3/4] Writing Markdown report...")
    report_path = out_dir / f"{stem}_review.md"
    report_path.write_text(build_report(doc, findings, str(input_path), ran, llm_result),
                           encoding="utf-8")
    print(f"      {report_path}")

    print("[4/4] Writing marked copy...")
    if ext in (".pptx", ".docx"):
        dst = out_dir / f"{stem}_marked{ext}"
        (markers.mark_pptx if ext == ".pptx" else markers.mark_docx)(
            str(input_path), str(dst), findings)
        print(f"      {dst}")
    else:
        print("      (.pdf: report only, no marked copy)")

    if args.sanitize:
        print("[+] Sanitizing metadata...")
        import metadata as metadata_mod
        san_path = out_dir / f"{stem}_sanitized{ext}"
        try:
            actions = metadata_mod.sanitize(str(input_path), str(san_path), ext)
        except RuntimeError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(2)
        print(f"      {san_path}")
        for a in actions:
            print(f"       - {a}")

    if args.ai_check_json:
        import ai_check_extract
        prompt_path = out_dir / f"{stem}_aicheck_prompt.md"
        ai_check_extract.write_prompt_hint(str(prompt_path), exhaustive=args.exhaustive)
        print(f"[+] {json_path}")
        print(f"    {prompt_path}")
        if not args.gemini:
            print("    次ステップ（Claude Code から呼ばれた場合）: Claude 自身が上の2ファイルを読み、")
            print("    定性レビューと5指標の採点を書く。外部LLM API (Gemini/Claude API) は呼ばない。")

    sev_counts = Counter(f.severity for f in findings)
    print()
    print("Summary:", dict(sev_counts))
    if sev_counts.get("HIGH", 0) > 0:
        print("[!] HIGH-severity findings present - review before delivery.")

    if args.fail_on:
        threshold = SEVERITY_ORDER[args.fail_on]
        if any(SEVERITY_ORDER.get(f.severity, 99) <= threshold for f in findings):
            sys.exit(1)


if __name__ == "__main__":
    main()
