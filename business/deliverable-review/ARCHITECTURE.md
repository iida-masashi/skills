# Architecture — deliverable-review

内部構造、データフロー、モジュール責務、および拡張手順を記述する。

## データフロー

```
入力ファイル (.pptx / .docx / .pdf)
         │
         ▼
┌──────────────────────┐
│ extractors.extract() │    形式を判定して適切な実装に分岐
└──────────┬───────────┘
           │
           ▼
     Document オブジェクト
       ├── units: List[TextUnit]   (shape/paragraph 単位のテキスト + ハイパーリンク先URL)
       ├── location_text: dict      (場所idx → テキスト集計)
       ├── location_flags: dict     (場所idx → has_image/has_table/label)
       ├── raw: Presentation/Document (python-pptx等のオブジェクト)
       └── extra: dict              (形式別の補助情報。docx: table_loc)
           │
           ▼
┌─────────────────────────────────────────┐
│ checkers.run_all(doc, checkers=...)     │   既定8チェッカー(+オプション3) + 戦略ルール
└──────────┬──────────────────────────────┘
           │
           ▼
     List[Finding]  ◄──── (Gemini ON時) ────────── llm_review.run_llm_review() → LLMReview
       ├── checker: 識別子                                    ▲
       ├── severity: HIGH/MEDIUM/LOW/INFO                     │
       ├── category: サブ分類                                 │
       ├── location_label: "Slide 3" 等                       │
       ├── location_index: 数値                               │
       ├── evidence: マッチ文字列                             │
       ├── note: 指摘コメント                                 │
       └── source_handle: 元のshape/cellへのポインタ          │
           │                                                  │
     ┌─────┴─────┬─────────┬──────────────────┐               │
     ▼           ▼         ▼                  ▼               │
  レポート    マーキング  サニタイズ    AIチェック JSON ──────┘
  _review.md  _marked     _sanitized    _aicheck.json (+ _aicheck_prompt.md)
  _radar.svg
              .pptx/docx  .pptx/docx/   (Claude Code 自己レビュー / Gemini 入力)
                          pdf
```

## モジュール責務

### `review.py` — CLIエントリ

- 引数解析 (`argparse`: `--out-dir`, `--sanitize`, `--ai-check-json`, `--check-urls`/`--check-claims`/`--check-copyright`/`--all-checks`, `--no-strategy`, `--gemini`/`--model`/`--exhaustive`, `--fail-on`。`--skip-liveness` は互換のため受け付けるだけ)
- 拡張子判定
- 各フェーズの呼び出し順序制御
- Markdownレポート生成（採点表・総評、実行したチェッカーのサマリ表、未実行の一覧、チェッカー別詳細）
- コンソールサマリ表示
- 終了コード: `--fail-on LEVEL` 指定時に該当以上の指摘があれば 1、入力エラー・依存不足・サニタイズ結果破損は 2

### `webui/app.py` — Streamlit Web UI

- `.pptx` / `.docx` / `.pdf` のブラウザアップロードと一時ファイル展開
- サイドバーでのチェッカー個別 ON/OFF（オプション3種と `metadata` は既定OFF）。OFF のチェッカーは実行しない
- Gemini レビューの ON/OFF、モデル選択、全観点言及の切り替え
- 採点表とレーダーチャート（`score_chart.render_radar_svg` を data URI の img で表示）
- `(file_hash, options)` をキーとした `st.session_state` キャッシュ（フィルタ変更時の再実行・API再呼び出しを防止）
- Cloud Run 実行判定（環境変数 `K_SERVICE` の有無によるキャプション切り替え）
- 重要度・チェッカー・スライド別のインタラクティブフィルタと、Markdownレポート / マーキング済みファイル / サニタイズ済みファイル / AIチェック JSON のダウンロード提供

### `extractors.py` — テキスト抽出

| 関数 | 責務 |
|---|---|
| `extract(path)` | 拡張子でディスパッチ |
| `extract_pptx(path)` | python-pptx で shape → TextUnit（run/図形/表セルのハイパーリンク先も `kind="hyperlink"` で追加） |
| `extract_docx(path)` | python-docx で本文を出現順に走査し paragraph/table cell → TextUnit。場所は見出しで区切ったセクション（見出しが無ければ 10 段落ごとのブロック） |
| `extract_pdf(path)` | pdfplumber で page → TextUnit（リンク注釈の URI も `kind="hyperlink"`） |

**重要な不変条件**:
- `Document.location_flags[idx]` は必ず `has_image`/`has_table`/`label` キーを持つ
- `TextUnit.has_image_on_page`/`has_table_on_page` は extract時にlocation_flagsから転写される
- `kind="hyperlink"` の TextUnit は URL 文字列だけを持つ。URL汚染・URL死活以外のチェッカーはスキップする（`location_text` にも入れない）
- PowerPointのグループ化されたシェイプは `extractors.iter_shapes_recursive` 経由で**再帰展開済み**。ネストしたGroupShape内のテキスト・表・チャート・画像も全チェッカーが走査できる

### `patterns.py` — 正規表現集約

全チェッカーが参照する正規表現とパターン群。変更時はここだけ触る。

公開 API:
- `find_url_contamination(text)` → `[(category, match), ...]`
- `extract_all_urls(text)` → `[url, ...]`
- `find_ai_traces(text)` → `[(category, match), ...]`
- `find_slop(text)` → `[(category, match), ...]`（buzzword / stock-phrase / em-dash）
- `has_citation(text)` → `bool`
- `extract_verifiable_claims(text)` → `[(category, match), ...]`
- `LONG_TEXT_THRESHOLD = 100`

### `checkers.py` — 基本チェッカー + 統合

- `Finding` dataclass（全チェッカー共通の結果型）
- Severity 定数 (`SEVERITY_HIGH` 等)
- `check_url_contamination`, `check_ai_traces`, `check_slop`, `check_copyright`, `check_url_liveness`, `check_verifiable_claims`
- `DEFAULT_CHECKERS` / `OPTIONAL_CHECKERS` — 既定で実行する ID とオプションの ID
- `run_all(doc, checkers=None, strategy=True, skip_liveness=False)` — 指定したチェッカーだけを実行（None なら既定）。未知の ID は ValueError

### `numeric_integrity.py` — 数値整合性

- 単位混在（通貨単位、%/pp）検出
- pptx ネイティブチャートの読み取り（python-pptx の chart API）と合計検証
- 表の行/列合計の再計算（pptx/docx/pdfテーブル、年度ヘッダ・計画行・小計二重計上・▲マイナス表記・構成比列の除外ロジック込み）

### `metadata.py` — メタデータ

- **検出** (`check_metadata`): pptx/docx は core properties・`app.xml`（Company/Manager/HyperlinkBase）・`custom.xml`、docx は `word/comments.xml` と全ストーリーパーツの tracked changes、pdf は pdfplumber の metadata。非表示スライドは internal_content 側のみ
- **サニタイズ** (`sanitize`):
  - python-pptx/docx で core properties をクリア
  - パッケージ内 XML は **lxml で編集**（正規表現置換はしない）。`app.xml` の Company/Manager/HyperlinkBase を空に、TotalTime/Revision を 0 に。`custom.xml` は `MSIP_Label_*` 以外のプロパティを削除
  - docx: `word/comments*.xml`/`people.xml` を削除し、本文・ヘッダ・フッタ・脚注の変更履歴を受け入れ（`_accept_tracked_changes`）
  - pptx: `ppt/comments/*`・`commentAuthors.xml`・`authors.xml` を削除
  - 削除パーツを指す relationship（全 `.rels` の Target を解決して判定）と `[Content_Types].xml` Override を除去
  - pdf は pypdf で /Info を丸ごと削除、/Metadata を削除
  - 最後に `verify_sanitized` で出力を再オープン・再検出。開けなければ RuntimeError、残存は actions に `verify: 残存あり` として返す

### `internal_content.py` — 内部コンテンツ

- PPTスピーカーノート、非表示スライド、PPT/Wordコメント
- `_grade`: 危険ワード（`_DANGER_PATTERNS`）→ HIGH、要注意ワード（`_CAUTION_PATTERNS`）→ MEDIUM、それ以外は既定 Severity
- PPTコメントは各スライドの relationship（reltype が `/comments` で終わるもの）から旧形式・新形式（modernComment）とも取得する。`commentN.xml` の N はスライド番号ではない

### `style_checks.py` — コンサル作法(文体) Phase 1

- `check_title_messaging_pptx`: タイトル体言止め検出（除外キーワードリストあり）
- `check_term_inconsistency`: 表記ゆれグループ判定、全半角混在
- `check_prohibited_expressions`: 景表法リスク、曖昧表現多用
- `check_honorific_mixing`: 敬体/常体混在
- `check_date_format_mixing`: 日付書式混在

### `layout_checks.py` — コンサル作法(体裁) Phase 2

- `check_title_page_number_integrity`: タイトル/ページ番号欠落
- `check_font_uniformity`: フォント3種以上/5種以上
- `check_tiny_font`: 8pt/10pt未満検出

### `strategy_checks.py` — 戦略コンサル品質ルール（ローカル完結・10種）

LLMを使わずに正規表現・文字数・構造カウントで高速判定するルール群（`checker="strategy"`, `category="strategy/*"`）:
- `check_title_length`: タイトル長超過（40文字超）
- `check_title_multiple_sentences`: タイトル内の句点・複数文混在（1スライド1メッセージ違反）
- `check_vague_title`: 主語・結論のない曖昧タイトル（「〜について」「現状」「課題」単体など）
- `check_bullet_overload`: 1スライド内の箇条書き/段落過多（Miller's Law: 9個超）
- `check_conclusion_missing`: 資料末尾に結論・まとめ・Next Steps スライドが欠落
- `check_agenda_vs_sections`: アジェンダ項目と本編セクション見出しの乖離
- `check_deck_too_sparse`: 文字量が極端に少なく図表もないスカスカなスライド
- `check_katakana_overload`: カタカナ語密度（25%以上かつ許容語除外後5語以上）の過多検出
- `check_assumptions_missing`: 予測・試算・市場規模等を述べるスライドでの前提条件・算出根拠の未記載
- `check_executive_summary_missing`: 5スライド以上のPPTXで冒頭4スライド以内にエグゼクティブサマリー/要旨が欠落

### `ai_check_extract.py` — AIチェック 構造抽出

外部LLMを呼ばずに、Claude Code の自己レビューや `llm_review.py` の入力となる構造化 JSON (`_aicheck.json`) と手順書 (`_aicheck_prompt.md`) を生成する:
- `extract_structure_pptx`: 各スライドを role 分類（cover/agenda/company-profile/team-profile/problem/solution/benefit/schedule/team/pricing/conclusion/appendix/content）し、`body_paragraphs` / `bullets` / `tables` / `has_image` / `has_chart` / `speaker_notes` を JSON 化
- `extract_structure_docx`: 見出し（Heading/見出しスタイル）単位でセクション分割し、セクションごとの本文段落 (`body_paragraphs`)・箇条書き・表 (`tables`) を抽出
- `extract_structure_pdf`: ページ単位で本文テキスト (`body_paragraphs`) と表 (`tables`) を抽出
- `build_prompt_hint` / `write_prompt_hint`: Claude Code 等のエージェント向けレビュー・採点手順書 (`_aicheck_prompt.md`)

### `llm_review.py` — Gemini 定性レビューと採点

- `VIEWPOINTS`（16観点）、`SCORE_AXES`（5指標と 20/15/10/5/0 の基準）、`build_system_prompt(exhaustive)` が指示の単一ソース。`ai_check_extract.build_prompt_hint` も同じ関数を使う
- `exhaustive=False`（既定）は問題のある観点だけを指摘させる。True で全観点に「該当なし」まで書かせる
- `run_llm_review(json_path, model, exhaustive, hints)` → `LLMReview(findings, scores, overall, model, error)`。hints には機械チェックの SLOP 検出を渡す
- 構造化出力: `response_json_schema`（findings → overall_assessment → scores の順。採点は指摘を書いた後）。`parse_scores` で 0〜20 に丸め、合計は `LLMReview.total` で計算する
- モデル: 既定 `gemini-helium`（`DELIVERABLE_REVIEW_MODEL`）、thinking_level `medium`（`DELIVERABLE_REVIEW_THINKING`）、temperature は指定しない
- API キー: `GOOGLE_API_KEY` / `GEMINI_API_KEY`、または `.env`。Vertex AI 用の環境変数は呼び出し前に除き、`genai.Client(api_key=..., vertexai=False)` で呼ぶ

### `score_chart.py` — 採点表とレーダーチャート

- `render_radar_svg(scores)` — 標準ライブラリだけで SVG を生成（描画ライブラリ不要）
- `score_table_md(scores)` — レポート用の Markdown 表
- CLI: `py scripts/score_chart.py <scores.json> <out.svg>`（Claude Code 経路で採点 JSON からチャートを作る）

### `markers.py` — レビュー用コピー生成

- pptx: 各スライド右上に注釈テキストボックス追加、最悪severity色で枠線
- docx: 文書先頭に指摘サマリを挿入
- pdf: 非対応（レポートのみ）

## 型定義

### `extractors.TextUnit`

```python
@dataclass
class TextUnit:
    kind: str               # "text" | "table-cell" | "hyperlink"
    text: str
    location_label: str     # "Slide 3", "Page 2", "Para 12", "Table 1 R2C3"
    location_index: int     # slide idx / page idx / docx section idx (0 = file-level)
    has_image_on_page: bool
    has_table_on_page: bool
    source_handle: Optional[Any]  # shape/cell/paragraph等への参照
```

### `extractors.Document`

```python
@dataclass
class Document:
    path: str
    ext: str                  # ".pptx" / ".docx" / ".pdf"
    units: List[TextUnit]
    location_text: dict       # idx -> "集計テキスト"
    location_flags: dict      # idx -> {"has_image": bool, "has_table": bool, "label": str}
    raw: Any                  # Presentation / DocxDocument / None
    extra: dict               # docx: {"table_loc": {table_no: location_index}}
```

### `checkers.Finding`

```python
@dataclass
class Finding:
    checker: str              # "url-contamination" 等
    severity: str             # "HIGH" / "MEDIUM" / "LOW" / "INFO"
    category: str             # サブ分類
    location_label: str
    location_index: int
    evidence: str             # マッチ文字列（短く）
    note: str                 # 人間向け説明
    source_handle: Optional[Any]
```

## 拡張の仕方

### 新しい検出パターンを追加

1. **チェッカーを既存カテゴリに足す**:
   - `patterns.py` に正規表現を追加
   - 対応する `find_*` や `check_*` 関数に組み込む
   - Severity と category 名を決める
   - `CHECKS.md` に1行追加

2. **新しいチェッカーを追加**:
   - 新ファイル `scripts/my_check.py` を作成、`run_my_check(doc) -> List[Finding]` を実装
   - `checkers.run_all` の `runners` に登録し、`DEFAULT_CHECKERS` か `OPTIONAL_CHECKERS` に ID を足す
   - `review.py` の `CHECKER_LABEL` と `CHECKER_ORDER`、`webui/app.py` の `CHECKER_GROUPS` に追加
   - `SKILL.md` の Checks 表、`CHECKS.md` にセクション追加

### 新しい形式を追加（例: Excel .xlsx）

1. `extractors.py` に `extract_xlsx(path)` を実装し、`Document` を返す
2. `extractors.extract(path)` の拡張子ディスパッチに追加
3. `markers.py`, `metadata.py`, `numeric_integrity.py` など、形式依存チェッカーに分岐を追加
4. `SKILL.md` の「形式別カバレッジ」表を更新

### Severity の判定基準を変更

- `SKILL.md` → `## Severity Guide`
- `CHECKS.md` → 各チェッカーの表
- 該当チェッカー内の分岐で `SEVERITY_*` を変更
- 3箇所の整合を保つ

### 誤検知を減らす

1. **再現**: 小さなサンプル（smokeテスト）で誤検知パターンを固定
2. **原因特定**: どの正規表現/条件が拾いすぎているか
3. **修正方針**:
   - パターンを厳格化（lookahead/lookbehind 追加、最小/最大量指定）
   - 閾値を上げる（count ≥ 2 等）
   - コンテキスト判定を足す（段落単位、同一ユニット内複数発火のみ 等）
4. **回帰確認**: 修正前後の件数差を実ファイルで比較

## パフォーマンス特性

| 処理 | 計算量 | 典型所要時間（70-90スライド） |
|---|---|---|
| extract_pptx | O(shapes) | 0.5〜2秒 |
| 基本チェッカー（URL/AI/コピ/主張/数値/メタ/内部/作法） | O(n × パターン数) | 1〜3秒 |
| 戦略ルール（strategy_checks 10種） | O(slides × shapes) | 0.2〜0.5秒 |
| URL死活 | O(URL数 / 並列度) | URL数次第、10本並列で5秒程度/20URL |
| レポート生成 | O(findings) | 瞬時 |
| マーキング書き込み | O(slides) | 0.5〜2秒 |
| サニタイズ + 再検証 | O(XMLパーツ数) | 0.5〜2秒 |
| AIチェック JSON | O(shapes) | 0.5〜2秒 |
| Gemini 定性レビュー・採点（`gemini-helium`） | O(トークン数) | 20〜60秒（1 APIコール） |

ローカル処理のボトルネックは URL死活（既定 OFF）。Web UI で Gemini 定性レビューを有効にした場合は API 応答待ちが支配的となる。

## 依存関係

| ライブラリ | 用途 | バージョン |
|---|---|---|
| `python-pptx` | .pptx 読み書き | ≥ 1.0.2 |
| `python-docx` | .docx 読み書き | ≥ 1.2.0 |
| `pdfplumber` | .pdf テキスト/表抽出 | ≥ 0.11.10 |
| `requests` | URL 死活チェック | ≥ 2.34.2 |
| `pypdf` | PDF サニタイズ（/Info・/Metadata 削除）| ≥ 6.21.0 |
| `lxml` | OOXML サニタイズ（XML直接編集） | ≥ 6.1.3 |
| `streamlit` | Web UI | ≥ 1.66.0 |
| `google-genai` | Gemini 定性レビュー・採点 | ≥ 3.6.1 |
| `python-dotenv` | `.env` からAPIキー読込 | ≥ 1.2.4 |

Tesseract / OCR は **未導入**（画像化資料の扱いは別フェーズの検討事項）。

## テスト戦略

`scripts/_smoke_make_sample.py` が各チェッカーを発火させるサンプル pptx を生成する。

```bash
py scripts/_smoke_make_sample.py /tmp/sample.pptx
py scripts/review.py /tmp/sample.pptx --sanitize --ai-check-json
```

自動テスト（外部通信なし）:

```bash
py -m pytest -q tests
```

- `tests/test_smoke.py`: モジュール構成・CLI・戦略ルールのスモーク
- `tests/test_refactor.py`: SLOP の検出/非検出、オプションチェッカー、採点の丸め、スキーマ順序、レーダーチャート
- `tests/test_regressions.py`: 過去に見つかった不具合の再現テスト（docx サニタイズ破損、変更履歴受け入れでの本文消失、リンク先 utm、©フッター、全角括弧URL、表合計の誤検知、危険ワード、pptx コメントのスライド対応、docx/pdf の Gemini 送信内容 等）。誤検知・見落としを直すときはまずここに再現ケースを足す

実際の提案書ファイルでの件数差分も併せて確認する（大きな件数変動があればパターン修正の副作用を疑う）。
