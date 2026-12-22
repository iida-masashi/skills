---
name: deliverable-review
description: "Pre-delivery self-check for consultant PowerPoint/Word/PDF deliverables: information leakage (metadata, hidden slides, notes, comments), AI traces and generic AI-style prose (slop), numeric consistency, consulting style, plus a qualitative review with a 5-axis score (logic incl. MECE, so-what, originality, actionability, non-slop writing; 20 points each) and radar chart."
---

# deliverable-review

顧客に提出する前のコンサル資料（.pptx / .docx / .pdf）をチェックし、Markdown レポート・マーキング付きコピー・サニタイズ済みファイルを作る。定性レビューでは5指標（各20点・計100点）を採点し、レーダーチャートを出す。

## When to Use

- 「資料を顧客に出す前にチェックして」「デリバラブルをレビューして」
- 「AIっぽさ／空疎な文章がないか見て」「`utm_source=chatgpt` が混じってないか」
- 「表の合計が合っているか」「作成者情報やコメントを消して」
- 「ロジック・オリジナリティ・SLOPっぽさで採点して」「ピラミッド原則/So What? でレビューして」
- `/deliverable-review <ファイル>`

## チェック

既定で実行する機械チェック:

| チェッカー | 内容 |
|---|---|
| metadata | 作成者・会社名・最終更新者・カスタムプロパティ・Wordコメント・変更履歴・PDF /Info |
| internal-content | スピーカーノート（危険ワード→HIGH）、非表示スライド、コメント |
| url-contamination | AI由来の `utm_source`、AI会話URL、トラッキングパラメータ（リンク先も対象） |
| ai-trace | チャット出力の貼り残し、knowledge cutoff 言及、Markdown残骸、絵文字過多 |
| slop | 「包括的」「シームレス」「新たな価値を創出」「〜が重要です」等の空疎な語・決まり文句、em dash。場所ごとの密度で判定 |
| numeric-integrity | 円グラフ合計、単位混在、表の行・列・小計 |
| consulting-style | 体言止め、表記ゆれ、景表法リスク、曖昧表現、敬体/常体、日付書式、全半角、主語（誰が）のない提言文 |
| consulting-layout | タイトル/ページ番号欠落、フォント過多、極小文字 |
| strategy | タイトル長・曖昧タイトル・箇条書き過多・結論欠落・サマリー欠落・前提欠落 等 |

オプション（既定 OFF）: `copyright`（出典なしの長文・画像・表、`--check-copyright`）、`url-liveness`（URL死活、外部通信、`--check-urls`）、`verifiable-claim`（出典のない数値・日付の列挙、`--check-claims`）。`--all-checks` で全部。

「場所」は pptx=スライド、pdf=ページ、docx=見出しで区切ったセクション（見出しがなければ10段落ごと）。検出パターンと Severity の詳細は [CHECKS.md](CHECKS.md)。

### 定性レビューと採点

観点（指摘のカテゴリ）: pyramid / mece / so-what / issue-tree / logic-leap / data-rigor / framework / action / feasibility / balance / client-view / alternatives / premise / story-line / risk-scenario / slop。既定では問題のある観点だけを指摘する（`--exhaustive` で全観点に言及）。

採点（各20点、20/15/10/5/0 の基準つき）:

| キー | 指標 |
|---|---|
| logic | 構造・ロジック（MECE を含む） |
| insight | 示唆（So What） |
| originality | オリジナリティ（内容の顧客固有性） |
| actionability | 具体性・実行可能性 |
| writing | 文章の具体性（非SLOP。主語・数値・固有名詞の有無、決まり文句） |

観点・採点基準・指示文は `scripts/llm_review.py` の `VIEWPOINTS` / `SCORE_AXES` / `build_system_prompt()` が単一ソース。Gemini 経路と Claude Code 経路（`_aicheck_prompt.md`）で同じ指示を使う。

## How to Run

```bash
py -m pip install -r ~/.claude/skills/deliverable-review/requirements.txt
py ~/.claude/skills/deliverable-review/scripts/review.py <file> --ai-check-json
```

| フラグ | 目的 |
|---|---|
| `--out-dir DIR` | 出力先（既定: 入力と同じ） |
| `--sanitize` | `<stem>_sanitized.<ext>`（メタデータ・コメント・変更履歴を削除し、再検出で検証）。非表示スライドとノートは削除しない |
| `--ai-check-json` | `<stem>_aicheck.json` と `<stem>_aicheck_prompt.md` |
| `--check-urls` / `--check-claims` / `--check-copyright` / `--all-checks` | オプションのチェッカー |
| `--no-strategy` | 戦略ルールを実行しない |
| `--gemini` / `--model ID` / `--exhaustive` | Gemini で定性レビューと採点（ユーザーが「Geminiで」と言った場合のみ） |
| `--fail-on LEVEL` | 指定以上の指摘で終了コード 1（入力エラー・依存不足は 2） |

Web UI: `py -m streamlit run ~/.claude/skills/deliverable-review/webui/app.py`

出力:

| ファイル | 条件 |
|---|---|
| `<stem>_review.md` | 常時（`--gemini` 時は先頭に採点表と総評） |
| `<stem>_marked.pptx` / `.docx` | pptx / docx |
| `<stem>_sanitized.<ext>` | `--sanitize` |
| `<stem>_aicheck.json` / `_aicheck_prompt.md` | `--ai-check-json` |
| `<stem>_radar.svg` | `--gemini`、または Claude Code が `score_chart.py` を実行したとき |

## Claude's Workflow

Claude Code から呼ばれた場合、外部 LLM API（Gemini 等）は使わない。Claude 自身が `_aicheck.json` を読んで定性レビューと採点を行う。APIキーは不要。

1. 依存が不足していれば review.py が不足パッケージ名を表示して終了コード 2 で止まるので、`py -m pip install -r requirements.txt`。
2. `py scripts/review.py <path> --ai-check-json` を実行する。
3. 機械チェックの結果を報告する。HIGH/MEDIUM の件数と生成ファイルのパス。
4. `<stem>_aicheck.json` と `<stem>_aicheck_prompt.md` を Read し、手順書どおりにレビューする（docx は `paragraphs`、pdf は `pages`。slide は見出し位置/ページ番号で読み替える）。
   - `<stem>_aicheck_review.md` に採点表・総評・指摘（引用・指摘・影響・改善案・書き換え例）・優先して直す5点を書く。
   - `<stem>_scores.json` に採点を書き、`py scripts/score_chart.py <stem>_scores.json <stem>_radar.svg` でレーダーチャートを作る。
   - `llm_review.py` は実行しない。ユーザーが明示的に「Geminiで」と言った場合だけ `review.py --gemini` を使う。
   - 指摘には必ずスライド番号と原文の引用を添える。資料にない数値を書き換え例で創作しない。
5. HIGH の指摘があれば提出前の修正を促し、`--sanitize` を提案する。
6. 機械チェックと定性レビューをまとめ、優先度順の修正リストと合計点を返す。

## Severity

| 重要度 | 意味 | 典型例 |
|---|---|---|
| HIGH | 提出前に必ず直す | 作成者メタデータ、`utm_source=chatgpt.com`、AI定型句、危険ワード入りノート、合計不一致 |
| MEDIUM | 要確認 | トラッキングパラメータ、knowledge cutoff 言及、表記ゆれ、空疎な文章の多用、極小文字 |
| LOW | 軽微 | Markdown残骸、体言止め、日付書式混在 |
| INFO | 参考 | 検証要主張、曖昧表現の多用 |

## Directory Layout

```
deliverable-review/
  SKILL.md / CHECKS.md / ARCHITECTURE.md / README.md / DEPLOYMENT.md
  requirements.txt
  scripts/
    review.py           # CLI、レポート生成
    extractors.py       # pptx/docx/pdf → Document
    patterns.py         # 正規表現（URL汚染・AI痕跡・SLOP・出典・主張）
    checkers.py         # 基本チェッカー、run_all()、既定/オプションの一覧
    numeric_integrity.py / metadata.py / internal_content.py
    style_checks.py / layout_checks.py / strategy_checks.py
    ai_check_extract.py # 構造JSON・レビュー手順書
    llm_review.py       # Gemini レビュー・採点（観点と採点基準の単一ソース）
    score_chart.py      # 採点表・レーダーチャート SVG
    markers.py          # マーキング付きコピー
  webui/app.py          # Streamlit Web UI
  tests/                # pytest（外部API不要）
```

## Notes / Limitations

- SLOP チェックは語彙と密度による判定。どの会社にも当てはまる一般論かどうかの判断は定性レビュー（slop 観点、オリジナリティ指標）が担う。
- 著作権チェックは「長文＋出典欠如」という状況証拠。盗用検出はしない。
- 全面画像のスライドはテキストを取れず、ほとんどのチェックが働かない（OCR 未対応）。
- PDF はマーキング非対応（レポートのみ）。
- URL死活は Bot 対策で 403 を返すサイトを誤検知することがある。
- ©・Copyright 表記は出典扱いしない（テンプレートのフッターで出典チェックが素通りするのを防ぐため）。
- docx の変更履歴受け入れで、段落記号の削除はマーカーのみ削除する（段落は結合しない）。
- Gemini: `google-genai` SDK で Gemini Developer API（`vertexai=False`）を呼ぶ。既定モデル `gemini-helium`、thinking_level `medium`、temperature は指定しない。構造化出力（`response_json_schema`）で採点を受け取り、0〜20に丸めて合計はコードで計算する。
- Gemini レビューは本文を Google に送信する。無料枠のキーでは送信内容が製品改善に使われ、人が閲覧することがある。機密資料では使わないか、有料枠のキーを使う。
