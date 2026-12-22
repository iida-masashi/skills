"""Gemini による定性レビューと5指標スコアリング。

送信内容: ai_check_extract.write_ai_check_json で抽出した構造JSON（本文を含む）。
本文が Google に送信されるため、機密資料では使わない。無料枠のキーでは送信内容が
Google の製品改善に使われ、人手で閲覧されうる（Gemini API 追加利用規約）。

Finding は checker="llm-review"、category="llm/<観点>" で発行する。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from checkers import SEVERITY_HIGH, SEVERITY_INFO, SEVERITY_LOW, SEVERITY_MEDIUM, Finding

CHECKER = "llm-review"

# gemini-3.8-flash の公式後継。モデルは環境変数 DELIVERABLE_REVIEW_MODEL で上書きできる。
DEFAULT_MODEL = os.getenv("DELIVERABLE_REVIEW_MODEL", "gemini-helium")
# Helium の既定思考レベルは high。1資料1回の呼び出しなので medium で十分。
DEFAULT_THINKING_LEVEL = os.getenv("DELIVERABLE_REVIEW_THINKING", "medium")

# Web UI の選択肢（ID, 説明）
MODEL_CHOICES = [
    ("gemini-helium", "標準（$1.50/$7.50 per 1M tokens）"),
    ("gemini-4-carbon", "高精度・高価（$4/$20）"),
    ("gemini-3.5-flash-lite", "最安・最速、指摘の質は落ちる（$0.30/$2.50）"),
]

SEV_MAP = {
    "HIGH": SEVERITY_HIGH,
    "MEDIUM": SEVERITY_MEDIUM,
    "LOW": SEVERITY_LOW,
    "INFO": SEVERITY_INFO,
}

# ------------------------------------------------------------
# 観点（指摘カテゴリ）と採点指標 — プロンプト・UI・レポートの単一ソース
# ------------------------------------------------------------

VIEWPOINTS: list[tuple[str, str, str]] = [
    ("pyramid", "ピラミッド原則",
     "タイトル群が「主メッセージ → 支えるメッセージ → 根拠」の階層になっているか。"),
    ("mece", "MECE",
     "論点・選択肢に漏れやダブりがないか。「その他」が3割を超える分類は失敗。"),
    ("so-what", "So What? / Why So?",
     "タイトルが事実の羅列（〜について、〜の状況）ではなく主張になっているか。本文がデータ提示で終わっていないか。"),
    ("issue-tree", "Key Question",
     "中心の問いが冒頭で示され、各章がその問いに答えているか。"),
    ("logic-leap", "ロジックの飛躍",
     "事実 → 示唆 → 提言の連鎖に飛躍がないか。相関を因果として扱っていないか。"),
    ("data-rigor", "数値の出所と粒度",
     "母数、年度、為替、税抜/税込、連結/単体、丸め、出典、取得時点。意思決定を左右する数値の出典欠落。"),
    ("framework", "フレームワーク整合",
     "3C/SWOT/5Forces/2x2 等の要素欠落、軸定義の欠落、粒度の不揃い。"),
    ("action", "アクションの具体性",
     "提言が誰が・いつまでに・何を・いくらで・何をもって成功とするかまで落ちているか。"),
    ("feasibility", "実行可能性",
     "人員・予算・期間、リスクと対策の対、依存関係、Go/No-Go の判断点。"),
    ("balance", "構成バランス",
     "現状 → 課題 → 原因 → 打ち手 → 効果 → 体制/日程/費用 が揃っているか。自社紹介の過多。"),
    ("client-view", "顧客固有性",
     "顧客固有の課題・データ・固有名詞が入っているか。社名を差し替えれば他社にも出せる内容になっていないか。"),
    ("alternatives", "代替案",
     "複数案の比較と採用理由（トレードオフ）が示されているか。"),
    ("premise", "前提・限界",
     "スコープ外、未検証の論点、データの制約が書かれているか。"),
    ("story-line", "ストーリーライン",
     "サマリーだけで結論が分かるか。サマリーと本編の結論が一致しているか。"),
    ("risk-scenario", "リスクシナリオ",
     "前提が崩れた場合の影響と対応、感度分析があるか。"),
    ("slop", "空疎な文章",
     "AI 生成文に多い中身のない言い回し（包括的・シームレス・新たな価値を創出・〜が重要です 等）、"
     "根拠のない三点列挙、どの会社にも当てはまる一般論。原文を引用し、具体的な事実に置き換えた例を示す。"),
]
VIEWPOINT_LABELS = {k: label for k, label, _ in VIEWPOINTS}

SCORE_MAX = 20
SCORE_AXES: list[tuple[str, str, list[str]]] = [
    ("logic", "構造・ロジック", [
        "20: 論点・選択肢に漏れもダブりもなく、事実 → 示唆 → 提言が全章でつながっている",
        "15: 主筋は通るが、1〜2か所に論点の重複・抜けか、根拠の薄い飛躍がある",
        "10: 分類軸が曖昧、または結論の根拠が部分的にしか示されていない",
        "5: 列挙しているだけで構造がない、または相関と因果を取り違えている",
        "0: 論点の整理も結論もない",
    ]),
    ("insight", "示唆（So What）", [
        "20: すべての主要スライドのタイトルが主張で、読み手が取るべき判断が明確",
        "15: 大半のタイトルが主張だが、データ提示で終わるページがある",
        "10: タイトルの半数程度が事実の羅列",
        "5: ほとんどがデータや事実の提示で、示唆がない",
        "0: 何を言いたい資料か分からない",
    ]),
    ("originality", "オリジナリティ", [
        # 何を書いているか（中身）だけを見る。文章の書き方は writing で採点する。
        "20: 顧客固有のデータ・固有名詞・独自分析が中心で、他社に流用できない",
        "15: 顧客固有の要素は多いが、一部に汎用テンプレートの内容が残る",
        "10: 顧客固有の要素と一般論が半々",
        "5: ほぼ一般論。社名を差し替えれば他社にも出せる",
        "0: 汎用テンプレートそのもの",
    ]),
    ("actionability", "具体性・実行可能性", [
        "20: 提言に担当・期限・費用・成功指標・リスク対策が揃っている",
        "15: 主要な提言には揃っているが、一部が欠ける",
        "10: 何をするかはあるが、誰が・いつ・いくらが曖昧",
        "5: 方向性の提示にとどまる",
        "0: 提言がない",
    ]),
    ("writing", "文章の具体性（非SLOP）", [
        # どう書いているか。中身の固有性は originality で採点し、ここでは二重に減点しない。
        "20: 各文に主語・数値・固有名詞があり、決まり文句やバズワードがない",
        "15: 大半の文は具体的だが、数か所に空疎な語（包括的・シームレス・新たな価値 等）がある",
        "10: 具体的な文と、主語や数値のない一般論の文が半々",
        "5: 決まり文句・根拠のない三点列挙・「〜が重要です」で終わる文が大半",
        "0: AI 生成文をそのまま貼ったような文章",
    ]),
]
SCORE_LABELS = {k: label for k, label, _ in SCORE_AXES}


def build_system_prompt(exhaustive: bool = False) -> str:
    """レビュー指示を組み立てる。Claude Code 経路（ai_check_extract）とも共有する。

    exhaustive=True のときだけ、全観点に最低1件の記述を求める。既定は問題の
    ある観点だけを指摘させ、「該当なし」の水増しを出させない。
    """
    viewpoints = "\n".join(
        f"- **{k}**（{label}）: {desc}" for k, label, desc in VIEWPOINTS
    )
    axes = "\n\n".join(
        f"### {k}（{label}）\n" + "\n".join(f"- {b}" for b in bands)
        for k, label, bands in SCORE_AXES
    )
    if exhaustive:
        coverage = (
            "全観点について、最低1件の指摘か、問題がない根拠（スライド番号と該当箇所）を"
            "`severity: \"INFO\"`・`issue: \"(該当なし) <根拠>\"` で書く。"
        )
    else:
        coverage = (
            "問題がある観点だけを指摘する。問題がない観点については何も書かない。"
            "件数を埋めるための指摘、同じ問題の言い換えによる重複指摘はしない。"
        )
    return f"""あなたは戦略コンサルティングファームで提案書をレビューする担当者です。
顧客に提出する前の資料を読み、提出までに直すべき点を指摘してください。

# 観点

{viewpoints}

{coverage}

# Severity

- HIGH: このまま出すと顧客の判断を誤らせる、または信頼を失う。結論がない、提言の根拠がない、
  意思決定を左右する数値に出典や前提がない、提言に主語か期限がない、顧客固有の要素がない、
  相関と因果の取り違えが明白。
- MEDIUM: 提出前に直すべき。タイトルが主張になっていない、リスクに対策がない、代替案がない、
  前提やスコープの開示がない、構成の偏り、数値の単位や丸めの不統一、空疎な言い回しの多用。
- LOW: 表現の磨き込み。
- INFO: 参考。

# 採点（各{SCORE_MAX}点、整数）

指摘を書き終えてから、以下の基準で採点する。基準の中間は補間してよい。
理由には根拠となるスライド番号を入れる。甘く付けない。
originality は内容の固有性、writing は文章の書き方を見る。同じ問題で両方を減点しない。
機械チェックの検出結果に SLOP の件数があれば writing の根拠に使ってよい。

{axes}

# 書き方

あなた自身の文章にも次を守ること。
- 原文を引用し、何が問題かを具体的に書く。「〜の可能性がある」「〜が重要です」で終えない。
- 「包括的」「シームレス」「新たな価値」「最適な」のような中身のない語を使わない。
- 1つの指摘には1つの論点だけを書く。
- 書き換え例は「現状: … → 改善: …」の1行で、顧客固有の具体的な語で書く。
  資料から具体値が取れない場合は「〈要確認: 何の数値か〉」と穴を明示する。数値を創作しない。
- slide は該当スライド（docx は見出し位置、pdf はページ）番号。資料全体への指摘のみ 0。
"""


SYSTEM_PROMPT = build_system_prompt()


def _response_schema() -> dict:
    """構造化出力のスキーマ。findings → overall → scores の順で書かせる。"""
    s = {"type": "string"}
    axis = {
        "type": "object",
        "properties": {
            "score": {"type": "integer", "minimum": 0, "maximum": SCORE_MAX},
            "reason": s,
        },
        "required": ["score", "reason"],
    }
    return {
        "type": "object",
        "properties": {
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "severity": {"type": "string", "enum": list(SEV_MAP)},
                        "category": {"type": "string", "enum": [k for k, _, _ in VIEWPOINTS]},
                        "slide": {"type": "integer"},
                        "quote": s,
                        "issue": s,
                        "why_it_matters": s,
                        "suggestion": s,
                        "rewrite_example": s,
                    },
                    "required": ["severity", "category", "slide", "quote", "issue",
                                 "why_it_matters", "suggestion", "rewrite_example"],
                },
            },
            "overall_assessment": {
                "type": "object",
                "properties": {
                    "key_question": s,
                    "answer_clarity": {"type": "string", "enum": ["明確", "推測可能", "不明"]},
                    "story_line_summary": s,
                    "top_strengths": {"type": "array", "items": s},
                    "top_weaknesses": {"type": "array", "items": s},
                    "client_readiness": {"type": "string",
                                         "enum": ["提出可", "要修正", "大幅手直し必要"]},
                },
                "required": ["key_question", "answer_clarity", "story_line_summary",
                             "top_strengths", "top_weaknesses", "client_readiness"],
            },
            "scores": {
                "type": "object",
                "properties": {k: axis for k, _, _ in SCORE_AXES},
                "required": [k for k, _, _ in SCORE_AXES],
            },
        },
        "required": ["findings", "overall_assessment", "scores"],
    }


# ------------------------------------------------------------
# 結果型
# ------------------------------------------------------------

@dataclass
class LLMReview:
    findings: list[Finding] = field(default_factory=list)
    scores: dict[str, tuple[int, str]] = field(default_factory=dict)  # axis -> (点, 理由)
    overall: dict = field(default_factory=dict)
    model: str = ""
    error: str | None = None

    @property
    def total(self) -> int:
        return sum(v for v, _ in self.scores.values())


def parse_scores(raw) -> dict[str, tuple[int, str]]:
    """モデルの scores を検証する。0〜20 に丸め、合計はコードで計算する。"""
    out: dict[str, tuple[int, str]] = {}
    if not isinstance(raw, dict):
        return out
    for k, _, _ in SCORE_AXES:
        v = raw.get(k)
        if isinstance(v, dict):
            score, reason = v.get("score"), str(v.get("reason", "")).strip()
        else:
            score, reason = v, ""
        try:
            n = round(float(str(score)))
        except (TypeError, ValueError):
            continue
        out[k] = (max(0, min(SCORE_MAX, n)), reason)
    return out


# ------------------------------------------------------------
# API キー
# ------------------------------------------------------------

def _candidate_env_paths(explicit: str | None) -> list[Path]:
    """.env 探索順: 明示指定 → DELIVERABLE_REVIEW_ENV_FILE → カレント → スキル直下 → ホーム。"""
    paths: list[Path] = []
    if explicit:
        paths.append(Path(explicit))
    env_override = os.getenv("DELIVERABLE_REVIEW_ENV_FILE")
    if env_override:
        paths.append(Path(env_override))
    paths.append(Path.cwd() / ".env")
    paths.append(Path(__file__).resolve().parent.parent / ".env")
    paths.append(Path.home() / ".env")
    return paths


def load_env(env_path: str | None = None) -> None:
    """GOOGLE_API_KEY / GEMINI_API_KEY が未設定なら .env から読む（先勝ち）。"""
    if os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"):
        return
    for p in _candidate_env_paths(env_path):
        if not p.exists():
            continue
        try:
            from dotenv import load_dotenv
            load_dotenv(str(p))
        except ImportError:
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        if os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"):
            return


# ------------------------------------------------------------
# プロンプト
# ------------------------------------------------------------

_APPENDIX_BODY_LIMIT = 3
_APPENDIX_BULLETS_LIMIT = 5
_COMPRESS_THRESHOLD = 80000  # 文字数。超えたら appendix 系だけ圧縮する


def _compact_slide(s: dict, compress_appendix: bool) -> dict:
    """スライド1枚を送信用に整形。appendix 系のみ圧縮、それ以外は全量。"""
    role = s.get("role")
    is_appendix = compress_appendix and role in ("appendix", "company-profile", "team-profile")
    body = s.get("body_paragraphs") or []
    bullets = s.get("bullets") or []
    tables = s.get("tables") or []
    notes = s.get("speaker_notes") or ""
    if is_appendix:
        body = body[:_APPENDIX_BODY_LIMIT]
        bullets = bullets[:_APPENDIX_BULLETS_LIMIT]
        tables = []
        notes = ""
    return {
        "slide": s.get("slide") or s.get("slide_number") or s.get("index"),
        "role": role,
        "hidden": s.get("hidden", False),
        "title": s.get("title"),
        "body_paragraphs": body,
        "bullets": bullets,
        "tables": tables,
        "speaker_notes": notes,
        "has_image": s.get("has_image", False),
        "has_chart": s.get("has_chart", False),
        "has_table": bool(s.get("tables")),
    }


def _hints_section(hints: list[str] | None) -> str:
    if not hints:
        return ""
    lines = "\n".join(f"- {h}" for h in hints[:40])
    return f"\n# 機械チェックの検出結果（参考。判断はあなたが本文から行う）\n{lines}\n"


def _build_user_prompt(ai_check_data: dict, hints: list[str] | None = None) -> str:
    """AIチェックJSONをプロンプトに整形する。本文・表・ノートは切り詰めない。"""
    fmt = ai_check_data.get("format", "pptx")
    if fmt in ("docx", "pdf"):
        if fmt == "docx":
            body = {"paragraphs": ai_check_data.get("paragraphs") or [],
                    "tables": ai_check_data.get("tables") or []}
            unit = "見出し・段落（is_heading/level で章構成を判断）"
        else:
            body = {"pages": ai_check_data.get("pages") or []}
            unit = "ページ（slide にはページ番号を入れる）"
        content = f"# 本文\n{json.dumps(body, ensure_ascii=False, indent=2)}\n"
    else:
        slides = ai_check_data.get("slides") or []
        toc = ai_check_data.get("table_of_contents") or []
        payload = json.dumps([_compact_slide(s, False) for s in slides],
                             ensure_ascii=False, indent=2)
        if len(payload) > _COMPRESS_THRESHOLD:
            payload = json.dumps([_compact_slide(s, True) for s in slides],
                                 ensure_ascii=False, indent=2)
        unit = "スライド"
        content = (f"# 目次\n{json.dumps(toc, ensure_ascii=False, indent=2)}\n\n"
                   f"# スライド\n{payload}\n")
    return (
        f"顧客に提出する前の資料（{fmt}）の構造データです。単位は{unit}。\n\n"
        f"{content}{_hints_section(hints)}\n"
        "指示どおりの JSON（findings, overall_assessment, scores）だけを返してください。"
    )


def _parse_llm_response(text: str) -> dict:
    """応答から JSON オブジェクトを取り出す。構造化出力が効かなかった場合の保険。"""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if m:
        text = m.group(1)
    text = text.strip()
    if not text.startswith("{"):
        s, e = text.find("{"), text.rfind("}")
        if s == -1 or e == -1:
            return {}
        text = text[s:e + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _format_finding_note(it: dict) -> str:
    parts = [str(it.get("issue", "")).strip()]
    for key, prefix in (("why_it_matters", "影響"), ("suggestion", "改善案"),
                        ("rewrite_example", "書き換え例")):
        v = str(it.get(key, "")).strip()
        if v:
            parts.append(f"{prefix}: {v}")
    return " / ".join(p for p in parts if p)


def _to_findings(items: list) -> list[Finding]:
    findings: list[Finding] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        sev = SEV_MAP.get(str(it.get("severity", "INFO")).upper(), SEVERITY_INFO)
        cat = str(it.get("category", "other")).lower()
        try:
            slide_idx = int(it.get("slide", 0))
        except (TypeError, ValueError):
            slide_idx = 0
        quote = str(it.get("quote", "")).strip()
        findings.append(Finding(
            checker=CHECKER,
            severity=sev,
            category=f"llm/{cat}",
            location_label=f"Slide {slide_idx}" if slide_idx > 0 else "(全体)",
            location_index=slide_idx,
            evidence=(quote or str(it.get("issue", "")))[:100],
            note=_format_finding_note(it),
        ))
    return findings


def result_from_dict(data: dict, model: str = "") -> LLMReview:
    """JSON（Gemini 応答、または Claude Code が書いた scores JSON）を LLMReview にする。"""
    return LLMReview(
        findings=_to_findings(data.get("findings") or []),
        scores=parse_scores(data.get("scores")),
        overall=data.get("overall_assessment") or {},
        model=model,
    )


# ------------------------------------------------------------
# 実行
# ------------------------------------------------------------

def run_llm_review(
    ai_check_json_path: str,
    model: str = DEFAULT_MODEL,
    env_path: str | None = None,
    exhaustive: bool = False,
    hints: list[str] | None = None,
    thinking_level: str = DEFAULT_THINKING_LEVEL,
) -> LLMReview:
    """Gemini に定性レビューと採点を依頼する。失敗時は error に理由を入れて返す。"""
    load_env(env_path)
    api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        return LLMReview(model=model, error=(
            "GOOGLE_API_KEY (or GEMINI_API_KEY) が環境変数または .env に見つかりません"))

    # GOOGLE_GENAI_USE_VERTEXAI=true 等が残っていると SDK が Vertex AI モードになり、
    # API キーでは 401 になる。Gemini Developer API に固定する。
    for var in ("GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_CLOUD_PROJECT",
                "GOOGLE_CLOUD_LOCATION", "GOOGLE_APPLICATION_CREDENTIALS"):
        os.environ.pop(var, None)

    try:
        from google import genai
        from google.genai import types as genai_types
    except ImportError:
        return LLMReview(model=model,
                         error="google-genai パッケージが未インストール (`pip install google-genai`)")

    try:
        ai_check_data = json.loads(Path(ai_check_json_path).read_text(encoding="utf-8"))
    except Exception as e:
        return LLMReview(model=model, error=f"AIチェックJSON読み込み失敗: {e}")

    client = genai.Client(api_key=api_key, vertexai=False)
    try:
        resp = client.models.generate_content(
            model=model,
            contents=_build_user_prompt(ai_check_data, hints),
            config=genai_types.GenerateContentConfig(
                system_instruction=build_system_prompt(exhaustive),
                # temperature は指定しない（Gemini 3 以降は既定 1.0 推奨。下げるとループ・劣化）
                response_mime_type="application/json",
                response_json_schema=_response_schema(),
                thinking_config=genai_types.ThinkingConfig(
                    thinking_level=thinking_level.upper()),
            ),
        )
    except Exception as e:
        return LLMReview(model=model, error=f"Gemini API 呼び出し失敗: {e}")

    text = getattr(resp, "text", "") or ""
    data = _parse_llm_response(text)
    if not data:
        return LLMReview(model=model, error=f"応答のJSON解析に失敗。応答先頭: {text[:200]}")
    result = result_from_dict(data, model=model)
    if not result.scores:
        result.error = "応答に採点（scores）が含まれていません"
    return result
