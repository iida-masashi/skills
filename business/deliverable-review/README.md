# deliverable-review

顧客に提出する前のコンサル資料（`.pptx` / `.docx` / `.pdf`）をチェックする。情報漏洩・AI生成の痕跡・空疎な文章（SLOP）・数値の不整合を機械的に検出し、Gemini で定性レビューと5指標の採点（各20点・計100点、レーダーチャート）を行う。

- CLI: `scripts/review.py`
- Web UI: `webui/app.py`（Cloud Run: <https://deliverable-review-wecljomxda-an.a.run.app>、`main` への push で自動デプロイ）
- ドキュメント: [SKILL.md](SKILL.md) / [CHECKS.md](CHECKS.md) / [ARCHITECTURE.md](ARCHITECTURE.md) / [DEPLOYMENT.md](DEPLOYMENT.md)
- 定性レビューのモデル: `gemini-helium`（既定。`--model` / 環境変数 `DELIVERABLE_REVIEW_MODEL` で変更）

---

## チェック体系

### 1. 機械チェック

| チェッカー ID | 名称 | 主な検出内容 | 既定 |
|---|---|---|:---:|
| `metadata` | メタデータ | 作成者・会社名・最終更新者・カスタムプロパティ（`MSIP_Label_*` 除く）・Wordコメント・変更履歴・PDF `/Info` | ON（Web UI は OFF） |
| `internal-content` | 内部コンテンツ | スピーカーノート（危険ワード→HIGH／要注意ワード→MEDIUM）、非表示スライド、PPT/Wordコメント | ON |
| `url-contamination` | URL汚染 | `utm_source=chatgpt.com` 等のAI由来クエリ、AI会話URL、`fbclid`/`gclid` 等（リンク先URLも対象） | ON |
| `ai-trace` | AI生成痕跡 | チャット出力の貼り残し（「AIとして」「Certainly!」等）、knowledge cutoff 言及、Markdown残骸、絵文字過多 | ON |
| `slop` | 空疎な文章 | 「包括的」「シームレス」「新たな価値を創出」「〜が重要です」等の決まり文句・バズワード、em dash。1語ずつではなく、場所ごとの密度（3語以上かつ200文字に1語以上）で判定 | ON |
| `numeric-integrity` | 数値整合性 | 円グラフ合計≠100%、通貨単位混在、`%`/`pp`混在、表の行・列・小計の再計算 | ON |
| `consulting-style` | コンサル作法(文体) | タイトル体言止め、表記ゆれ、景表法リスク表現、曖昧表現多用、敬体/常体混在、日付書式混在、全半角混在、主語（誰が）のない提言文 | ON |
| `consulting-layout` | コンサル作法(体裁) | タイトル/ページ番号欠落、フォント種類過多、極小文字 | ON |
| `copyright` | 著作権リスク | 100文字以上の本文・画像・表で出典記載なし | OFF（`--check-copyright`） |
| `url-liveness` | URL死活 | 全URLへ HEAD/GET（外部通信あり） | OFF（`--check-urls`） |
| `verifiable-claim` | 検証要主張 | 出典のない数値・日付・ランキングを列挙（INFO） | OFF（`--check-claims`） |

`copyright`・`url-liveness`・`verifiable-claim` は指摘の大半が確認不要なノイズになりやすいか、外部通信を伴うため既定 OFF。`--all-checks` で全部有効にする。

### 2. 戦略コンサル品質ルール（`strategy`）

`scripts/strategy_checks.py`。外部通信なし。既定 ON（`--no-strategy` で無効）。タイトル長超過、タイトル内の複数文、曖昧なタイトル、箇条書き過多、結論スライド欠落、アジェンダとの不整合、スライド数不足、カタカナ多用、予測スライドの前提欠落、エグゼクティブサマリー欠落。

### 3. 定性レビューと採点（`llm-review`）

資料の構造データ（`_aicheck.json`）を Gemini に渡し、16観点（pyramid / mece / so-what / issue-tree / logic-leap / data-rigor / framework / action / feasibility / balance / client-view / alternatives / premise / story-line / risk-scenario / slop）で指摘させる。既定では問題のある観点だけを指摘する。全観点に「該当なし」まで書かせる場合は `--exhaustive`（Web UI は「全観点に言及させる」）。

指摘とは別に、次の5指標を各20点で採点する。各指標には 20/15/10/5/0 点の基準を与えており、合計はモデルの申告ではなくコード側で計算する。

| 指標 | 見るもの |
|---|---|
| 構造・ロジック | 論点・選択肢の漏れとダブり（MECE）、事実 → 示唆 → 提言のつながり、飛躍 |
| 示唆（So What） | タイトルが主張になっているか、読み手が取るべき判断が明確か |
| オリジナリティ | 内容の固有性。顧客固有のデータ・固有名詞・独自分析の比重 |
| 具体性・実行可能性 | 担当・期限・費用・成功指標・リスク対策 |
| 文章の具体性（非SLOP） | 書き方。各文に主語・数値・固有名詞があるか。決まり文句・バズワード・根拠のない三点列挙・「〜が重要です」で終わる文がないか |

オリジナリティは「何を書いているか」、文章の具体性は「どう書いているか」を見る。同じ問題で両方を減点しないよう基準を分けている。

出力: レポート（`_review.md`）の先頭に採点表と総評、レーダーチャート `_radar.svg`。Web UI では画面にチャートを表示する。

モデルの選択肢:

| モデル | 用途 | 単価（入力/出力、1M tokens） |
|---|---|---|
| `gemini-helium`（既定） | `gemini-3.8-flash` の公式後継 | $1.50 / $7.50 |
| `gemini-4-carbon` | 精度優先 | $4.00 / $20.00 |
| `gemini-3.5-flash-lite` | 速度・費用優先。指摘の質は落ちる | $0.30 / $2.50 |

thinking_level は `medium`（環境変数 `DELIVERABLE_REVIEW_THINKING` で変更）。temperature は指定しない（Gemini 3 以降は既定 1.0 推奨）。

実行経路:
- Web UI / CLI `--gemini`: `scripts/llm_review.py` が Gemini API を呼ぶ。
- Claude Code（スキルとして呼ばれた場合）: 外部APIは呼ばない。`--ai-check-json` で出力した `_aicheck.json` と `_aicheck_prompt.md` を Claude 自身が読み、同じ基準でレビューと採点を行い、`scripts/score_chart.py` でレーダーチャートを作る。

---

## ローカル実行

### 依存パッケージ
Python 3.14 で動作確認済み。正本は `requirements.txt`。

| パッケージ | 用途 |
|---|---|
| `python-pptx` / `python-docx` / `pdfplumber` | 抽出・マーキング・サニタイズ |
| `pypdf` / `lxml` | サニタイズ |
| `requests` | URL死活（オプション） |
| `streamlit` | Web UI |
| `google-genai` / `python-dotenv` | Gemini レビュー、`.env` からの API キー読込 |

レーダーチャートは標準ライブラリだけで SVG を生成する（描画ライブラリは不要）。

### CLI
```bash
py -m pip install -r requirements.txt
py scripts/review.py path/to/file.pptx

# サニタイズ版と Gemini 採点も出し、HIGH があれば終了コード1
py scripts/review.py path/to/file.pptx --sanitize --gemini --fail-on HIGH
```

| オプション | 説明 |
|---|---|
| `--out-dir DIR` | 出力先（既定: 入力と同じディレクトリ） |
| `--sanitize` | メタデータ・コメント・変更履歴を削除した `<stem>_sanitized.<ext>` を生成し、再検出で検証 |
| `--ai-check-json` | `<stem>_aicheck.json` と `<stem>_aicheck_prompt.md`（Claude Code 等でレビューする場合） |
| `--check-urls` / `--check-claims` / `--check-copyright` | オプションのチェッカーを有効にする |
| `--all-checks` | オプションのチェッカーをすべて有効にする |
| `--no-strategy` | 戦略コンサル品質ルールを実行しない |
| `--gemini` | Gemini で定性レビューと採点（本文を Google に送信） |
| `--model ID` | Gemini モデル（既定 `gemini-helium`） |
| `--exhaustive` | 全観点に言及させる |
| `--fail-on {HIGH,MEDIUM,LOW,INFO}` | 指定レベル以上の指摘があれば終了コード 1（入力・依存エラーは 2） |

`--skip-liveness` は互換のため受け付けるが、URL死活は既定 OFF なので何もしない。

API キーは環境変数 `GOOGLE_API_KEY`（または `GEMINI_API_KEY`）か `.env`（`DELIVERABLE_REVIEW_ENV_FILE` → カレント → スキル直下 → ホームの順に探索）。Vertex AI 用の設定（`GOOGLE_GENAI_USE_VERTEXAI` 等）は呼び出し時に無視する。

### Web UI
```bash
py -m pip install -r requirements.txt
py -m streamlit run webui/app.py
```
ブラウザで `http://localhost:8501` が開く。

### テスト
```bash
py -m pip install -r requirements.txt pytest ruff mypy types-requests
py -m pytest tests/ -v
py -m ruff check .
py -m mypy scripts webui
```
テストは外部APIを呼ばない。Gemini 呼び出しの確認は `py scripts/review.py <sample> --gemini` で手動で行う。

---

## Cloud Run デプロイ

### 現在のデプロイ運用（モノレポ + Workload Identity Federation）

このフォルダは共有スキル集リポジトリ（`iida-masashi/skills`、ローカル名 `claude-gemini-skills`）のサブフォルダとして管理されています。
CI/CD ワークフローはリポジトリ直下の [`.github/workflows/deliverable-review-deploy.yml`](../../.github/workflows/deliverable-review-deploy.yml) で定義されています。

- **トリガー**:
  - `main` ブランチへの push のうち `business/deliverable-review/**` または `.github/workflows/deliverable-review-deploy.yml` が変更されたとき
  - 手動実行: GitHub Actions > **"Deploy deliverable-review to Cloud Run"** > **Run workflow**
- **パイプライン**: `test`（`pytest -q tests`、外部API不要）➔ `build`（Dockerビルド・Artifact Registryへpush）➔ `deploy`（Cloud Runデプロイ）。テスト失敗時はビルド・デプロイを行わない。
- **認証方式**: Workload Identity Federation（リポジトリ Secrets `GCP_WIF_PROVIDER` / `GCP_DEPLOYER_SA`）。サービスアカウントキー（`GCP_SA_KEY`）は使用しない。
- **サービスアカウント分離**:
  - デプロイ実行用: `anaplan-skill-deployer@trim-opus-407712.iam.gserviceaccount.com`
  - Cloud Run ランタイム用: `deliverable-review-runtime@trim-opus-407712.iam.gserviceaccount.com`（権限は Secret Manager の `GEMINI_API_KEY` 読み取りのみ）

### Cloud Run 構成仕様

| 項目 | 値 |
|---|---|
| GCPプロジェクト | `trim-opus-407712` |
| リージョン | `asia-northeast1` (東京) |
| Artifact Registry リポジトリ | `apps` |
| Cloud Run サービス名 | `deliverable-review` |
| コンテナイメージ | `asia-northeast1-docker.pkg.dev/trim-opus-407712/apps/deliverable-review` |
| ベースイメージ | `python:3.14-slim` (`Dockerfile`) |
| ランタイム SA | `deliverable-review-runtime@trim-opus-407712.iam.gserviceaccount.com` |
| Secret マウント | `GOOGLE_API_KEY=GEMINI_API_KEY:latest` |
| 認証 | 認証なしで公開 (`--allow-unauthenticated`)。IAP 化は Backlog |
| メモリ / CPU | 1 GiB / 1 vCPU |
| 最小 / 最大インスタンス | 0 / 1 (セッション一貫性優先、コスト抑制) |
| タイムアウト | 300秒 |

初回構築時の手順や運用コマンド（ログ確認・ロールバック・停止等）の詳細は [DEPLOYMENT.md](DEPLOYMENT.md) を参照。

---

## Backlog（TODO）

- [ ] **認証追加**: IAP (Identity-Aware Proxy) による Google アカウントログイン必須化
- [x] **WIF への移行**: リポジトリ直下のワークフローで Workload Identity Federation を使用（2026-10）
- [x] **ランタイムSAの最小権限化**: 専用SA `deliverable-review-runtime` に分離（2026-10）
- [ ] **監査ログ**: アップロードされたファイル名・処理時刻・ユーザーを Cloud Logging に出力
- [ ] **レート制限**: Cloud Armor または Streamlit 内で同一IPからの連続アップロードを制限
- [ ] **VPC内限定化**: 社内VPNからのみアクセス可能に
- [ ] **容量制限**: Cloud Run のリクエスト上限 32MB を超えるファイルへの対応（Cloud Storage 経由のアップロード等）
- [ ] **OCR対応**: 画像化スライド（テキスト抽出不可）の Tesseract / Vision API 経由チェック
- [ ] **URLの秘匿運用**: 現在は完全公開のため、URLを公開しないように注意喚起する仕組み

---

## セキュリティ注意事項

- Cloud Run 版は認証なしで公開されている。URL を Slack・Issue 等に貼らない。
- アップロードファイルはコンテナの一時領域で処理し、保存しない。
- Gemini レビュー（Web UI は既定 ON）は本文を Google Gemini API に送信する。機密資料では OFF にする。
- 無料枠（課金の有効な Cloud プロジェクトに紐づかない API キー）では、送信内容と応答が Google の製品改善に使われ、人が閲覧することがある（Gemini API 追加利用規約）。顧客資料を扱う場合は有料枠のキーを使う。Cloud Run 版のキーは Secret Manager の `GEMINI_API_KEY`。

---

## ファイル構成

```text
deliverable-review/
├── SKILL.md                  # スキル定義・Claude Code ワークフロー
├── CHECKS.md                 # チェッカーの検出パターン・Severity詳細
├── ARCHITECTURE.md           # 内部設計・データフロー・モジュール責務・拡張ガイド
├── DEPLOYMENT.md             # Cloud Run デプロイ記録・運用コマンド
├── README.md                 # このファイル
├── Dockerfile                # Cloud Run コンテナ定義 (python:3.14-slim)
├── .dockerignore
├── .gitignore
├── requirements.txt          # Python依存パッケージ定義（Docker / CI が使用）
├── pyproject.toml            # ruff / pytest / mypy 設定（依存定義は含まない）
├── scripts/                  # CLI・コアロジック
│   ├── review.py             # CLIエントリポイント・Markdownレポート生成・パイプライン制御
│   ├── extractors.py         # .pptx / .docx / .pdf テキスト・表・ハイパーリンク抽出
│   ├── patterns.py           # 正規表現パターン集約（URL汚染・AI痕跡・SLOP・出典・検証要主張）
│   ├── checkers.py           # 基本チェッカー + Finding型 + run_all()（既定/オプションの切替）
│   ├── numeric_integrity.py  # 数値整合性チェック（グラフ合計・表の行/列/小計再計算・単位混在）
│   ├── metadata.py           # メタデータ検出 + サニタイズ（lxml編集・変更履歴承諾・事後検証）
│   ├── internal_content.py   # ノート・非表示スライド・コメント抽出と危険ワード重要度判定
│   ├── style_checks.py       # コンサル作法(文体)（体言止め・表記ゆれ・景表法・曖昧表現等）
│   ├── layout_checks.py      # コンサル作法(体裁)（タイトル/ページ番号欠落・フォント数・極小文字）
│   ├── strategy_checks.py    # 戦略コンサル品質ルール10項目（ローカル機械判定）
│   ├── ai_check_extract.py   # AIチェック用スライド構造JSON抽出・レビュー手順書生成
│   ├── llm_review.py         # Gemini 定性レビュー・5指標採点（観点・採点基準の単一ソース）
│   ├── score_chart.py        # 採点表・レーダーチャート SVG 生成（CLI あり）
│   ├── markers.py            # .pptx / .docx への指摘マーキング付きコピー生成
│   └── _smoke_make_sample.py # テスト用サンプルPPTX生成スクリプト
├── webui/
│   └── app.py                # Streamlit Web UI（アップロード・チェック・定性レビュー・DL）
└── tests/
    ├── test_smoke.py         # pytest スモークテスト（外部API不要）
    ├── test_regressions.py   # 不具合の回帰テスト（サニタイズ・表計算・コメント対応等）
    └── test_refactor.py      # SLOP・オプションチェッカー・採点のテスト

（Cloud Run 自動デプロイ用ワークフローはリポジトリ直下 .github/workflows/deliverable-review-deploy.yml）
```
