"""Basic checkers for deliverable-review + run_all() orchestration.

Each checker consumes a Document and returns a list of Finding records.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any

import patterns as P

SEVERITY_HIGH = "HIGH"
SEVERITY_MEDIUM = "MEDIUM"
SEVERITY_LOW = "LOW"
SEVERITY_INFO = "INFO"


@dataclass
class Finding:
    checker: str                   # checker ID (see DEFAULT_CHECKERS / OPTIONAL_CHECKERS)
    severity: str                  # HIGH | MEDIUM | LOW | INFO
    category: str                  # sub-category within checker
    location_label: str
    location_index: int
    evidence: str                  # matched string / snippet
    note: str = ""                 # extra context
    source_handle: Any | None = None


# ------------------------------------------------------------
# 1. URL contamination
# ------------------------------------------------------------

def check_url_contamination(doc) -> list[Finding]:
    findings = []
    seen = set()  # same URL as visible text + hyperlink target → report once
    for u in doc.units:
        for category, evidence in P.find_url_contamination(u.text):
            if (u.location_index, evidence) in seen:
                continue
            seen.add((u.location_index, evidence))
            sev = SEVERITY_HIGH if category != "general-tracking-param" else SEVERITY_MEDIUM
            findings.append(Finding(
                checker="url-contamination",
                severity=sev,
                category=category,
                location_label=u.location_label,
                location_index=u.location_index,
                evidence=evidence,
                note="顧客提出資料にAIツール/トラッキングの痕跡URLが混入しています。",
                source_handle=u.source_handle,
            ))
    return findings


# ------------------------------------------------------------
# 2. AI generation traces
# ------------------------------------------------------------

def check_ai_traces(doc) -> list[Finding]:
    findings = []
    for u in doc.units:
        if u.kind == "hyperlink":
            continue
        for category, evidence in P.find_ai_traces(u.text):
            sev = SEVERITY_HIGH if category in ("AI-phrase-ja", "AI-phrase-en") else SEVERITY_MEDIUM
            if category == "markdown-remnant":
                sev = SEVERITY_LOW
            findings.append(Finding(
                checker="ai-trace",
                severity=sev,
                category=category,
                location_label=u.location_label,
                location_index=u.location_index,
                evidence=evidence[:200],
                note="AI生成物の貼り付け痕跡の可能性があります。",
                source_handle=u.source_handle,
            ))
    return findings


# ------------------------------------------------------------
# 3. Copyright risk
# ------------------------------------------------------------

def check_copyright(doc) -> list[Finding]:
    """Long text without citation, plus images/tables without citation on page."""
    findings = []

    # (a) Per-location: long text without citation
    for loc_idx, text in doc.location_text.items():
        flags = doc.location_flags.get(loc_idx, {})
        label = flags.get("label", f"Loc {loc_idx}")
        if len(text) >= P.LONG_TEXT_THRESHOLD and not P.has_citation(text):
            findings.append(Finding(
                checker="copyright",
                severity=SEVERITY_MEDIUM,
                category="long-text-without-citation",
                location_label=label,
                location_index=loc_idx,
                evidence=text[:150] + ("…" if len(text) > 150 else ""),
                note=f"{P.LONG_TEXT_THRESHOLD}文字以上の本文があるが、出典記載 (出典/Source/URL等) が見当たりません。",
            ))

    # (b) Images on page without citation
    for loc_idx, flags in doc.location_flags.items():
        text = doc.location_text.get(loc_idx, "")
        label = flags.get("label", f"Loc {loc_idx}")
        if flags.get("has_image") and not P.has_citation(text):
            findings.append(Finding(
                checker="copyright",
                severity=SEVERITY_MEDIUM,
                category="image-without-citation",
                location_label=label,
                location_index=loc_idx,
                evidence="(image present)",
                note="画像があるが、出典記載が見当たりません。自作・フリー素材でない場合は出典明記を検討してください。",
            ))
        if flags.get("has_table") and not P.has_citation(text):
            findings.append(Finding(
                checker="copyright",
                severity=SEVERITY_LOW,
                category="table-without-citation",
                location_label=label,
                location_index=loc_idx,
                evidence="(table present)",
                note="表があるが、出典記載が見当たりません。データ引用の場合は出典明記を検討してください。",
            ))

    return findings


# ------------------------------------------------------------
# 4. URL liveness (HEAD request)
# ------------------------------------------------------------

def check_url_liveness(doc, timeout: float = 5.0, max_workers: int = 10) -> list[Finding]:
    import requests

    # Collect unique URLs with their locations
    url_to_locations: dict[str, list] = {}  # url -> list of (label, idx, handle)
    for u in doc.units:
        for url in P.extract_all_urls(u.text):
            url_to_locations.setdefault(url, []).append(
                (u.location_label, u.location_index, u.source_handle)
            )

    def probe(url: str):
        try:
            headers = {"User-Agent": "Mozilla/5.0 deliverable-review"}
            r = requests.head(url, timeout=timeout, allow_redirects=True, headers=headers)
            # Some servers reject HEAD; retry GET
            if r.status_code >= 400:
                r = requests.get(url, timeout=timeout, allow_redirects=True, headers=headers, stream=True)
                r.close()
            return url, r.status_code, None
        except requests.RequestException as e:
            return url, None, str(e.__class__.__name__)

    findings: list[Finding] = []
    if not url_to_locations:
        return findings

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = [ex.submit(probe, url) for url in url_to_locations]
        for fut in as_completed(futures):
            url, status, err = fut.result()
            if err is not None:
                for label, idx, handle in url_to_locations[url]:
                    findings.append(Finding(
                        checker="url-liveness",
                        severity=SEVERITY_HIGH,
                        category="unreachable",
                        location_label=label,
                        location_index=idx,
                        evidence=url,
                        note=f"URLに到達できません ({err})。ハルシネーションの可能性。",
                        source_handle=handle,
                    ))
            elif status is not None and status >= 400:
                sev = SEVERITY_HIGH if status in (404, 410) else SEVERITY_MEDIUM
                for label, idx, handle in url_to_locations[url]:
                    findings.append(Finding(
                        checker="url-liveness",
                        severity=sev,
                        category=f"http-{status}",
                        location_label=label,
                        location_index=idx,
                        evidence=url,
                        note=f"HTTP {status}。URLが存在しないか、アクセス不可。",
                        source_handle=handle,
                    ))
    return findings


# ------------------------------------------------------------
# 5. Verifiable claims (numbers/dates/rankings WITHOUT citation nearby)
# ------------------------------------------------------------

def check_verifiable_claims(doc) -> list[Finding]:
    findings = []
    for u in doc.units:
        if u.kind == "hyperlink":
            continue
        # Skip units whose location has a citation — those claims are nominally sourced
        loc_text = doc.location_text.get(u.location_index, "")
        if P.has_citation(loc_text):
            continue
        claims = P.extract_verifiable_claims(u.text)
        for category, evidence in claims:
            findings.append(Finding(
                checker="verifiable-claim",
                severity=SEVERITY_INFO,
                category=category,
                location_label=u.location_label,
                location_index=u.location_index,
                evidence=evidence,
                note="出典記載がない箇所の検証要主張です。裏取りしてください。",
                source_handle=u.source_handle,
            ))
    return findings


# ------------------------------------------------------------
# 6. SLOP (generic AI-style prose)
# ------------------------------------------------------------

SLOP_MIN_HITS = 3          # 1つの場所で3語以上
SLOP_CHARS_PER_HIT = 200   # かつ 200文字あたり1語以上の密度
SLOP_MEDIUM_HITS = 6


def check_slop(doc) -> list[Finding]:
    """空疎な決まり文句・バズワードの密度が高い場所を指摘する。

    1語ずつ報告すると指摘自体がノイズになるため、場所（スライド/ページ/
    セクション）単位で密度が閾値を超えたときだけ1件出す。
    """
    findings = []
    for loc_idx, text in doc.location_text.items():
        hits = P.find_slop(text)
        if len(hits) < SLOP_MIN_HITS:
            continue
        if len(hits) * SLOP_CHARS_PER_HIT < len(text):
            continue
        label = doc.location_flags.get(loc_idx, {}).get("label", f"Loc {loc_idx}")
        words = list(dict.fromkeys(m for _, m in hits))
        findings.append(Finding(
            checker="slop",
            severity=SEVERITY_MEDIUM if len(hits) >= SLOP_MEDIUM_HITS else SEVERITY_LOW,
            category="slop/" + Counter(c for c, _ in hits).most_common(1)[0][0],
            location_label=label,
            location_index=loc_idx,
            evidence=f"{len(hits)}件: " + " / ".join(words[:8]),
            note="中身のない決まり文句が多い。主語・数値・顧客固有の事実に置き換える。",
        ))
    return findings


# ------------------------------------------------------------
# Orchestration
# ------------------------------------------------------------

# 既定で実行するチェッカー（CLI・Web UI 共通）
DEFAULT_CHECKERS = (
    "metadata",
    "internal-content",
    "url-contamination",
    "ai-trace",
    "slop",
    "numeric-integrity",
    "consulting-style",
    "consulting-layout",
)
# 指摘の大半がノイズになりやすい、または外部通信するため既定OFF
OPTIONAL_CHECKERS = ("copyright", "url-liveness", "verifiable-claim")


def run_all(doc, checkers=None, strategy: bool = True,
            skip_liveness: bool = False) -> list[Finding]:
    """チェッカーを実行する。

    checkers: 実行するチェッカーIDの集合。None なら DEFAULT_CHECKERS。
    skip_liveness: True なら url-liveness を checkers に含めても実行しない。
    """
    import internal_content
    import layout_checks
    import metadata as metadata_mod
    import numeric_integrity
    import style_checks

    runners = {
        "metadata": metadata_mod.check_metadata,
        "internal-content": internal_content.run_internal_content,
        "url-contamination": check_url_contamination,
        "ai-trace": check_ai_traces,
        "slop": check_slop,
        "numeric-integrity": numeric_integrity.run_numeric_integrity,
        "consulting-style": style_checks.run_style_checks,
        "consulting-layout": layout_checks.run_layout_checks,
        "copyright": check_copyright,
        "url-liveness": check_url_liveness,
        "verifiable-claim": check_verifiable_claims,
    }
    enabled = set(DEFAULT_CHECKERS if checkers is None else checkers)
    unknown = enabled - runners.keys()
    if unknown:
        raise ValueError(f"unknown checker: {sorted(unknown)}")
    if skip_liveness:
        enabled.discard("url-liveness")

    findings = []
    for name, run in runners.items():
        if name in enabled:
            findings.extend(run(doc))
    if strategy:
        import strategy_checks
        findings.extend(strategy_checks.run_strategy_checks(doc))
    return findings
