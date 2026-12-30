# claude-gemini-skills

Claude Code と Gemini CLI の両方から共有して使う、自作エージェントスキル集。

## 構成

スキルは分類フォルダ（`vault/` `business/` `dev/`）の下に置く。分類フォルダ直下の各サブフォルダが1つのスキル。`SKILL.md`（フロントマターに `name`/`description`）が本体。エージェントは`description`を見て自動的にスキルを発見・適用するため、通常は明示的に呼び出す必要はない。

| 分類フォルダ | 内容 | スキル数 |
|---|---|---|
| `vault/` | Obsidian Vault の操作・公開・検証、Vault向けの各種調査（企業・業界・市場・宗教文化など） | 31 |
| `business/` | コンサル業務ツール、提出物の自己点検、成果物（レポート・帳票・画面など）の現状整理 | 4 |
| `dev/` | 開発・デプロイ・品質ゲート・Web検索・Anaplan連携・MD全文索引（MCP） | 8 |

いずれのSKILL.mdも `<vault>`、`<quartz-repo>`、`<convmd-repo>`、`<your-org>/<your-repo>` のようなプレースホルダを含む。自分の環境の実パス・リポジトリ名に置き換えて使う。

### Vault連携・調査系（`vault/`）

| スキル | 使う場面 | 前提条件 |
|---|---|---|
| [`convmd`](./vault/convmd/) | Web記事（Zenn/Qiita/note/X/Wikipedia/GitHub/Reddit/はてな/Substack/Medium等）・EDINET有価証券報告書・動画/音声・ローカルOffice/PDFファイルをObsidian向けMarkdownに変換・取り込みたいとき。convMD本体の使い方はconvMDリポジトリ直下の`SKILL.md`を正本とし、ここではVault固有のエビデンス命名・主題フォルダ集約等の追加規則を扱う | [convMD CLI](https://github.com/iida-masashi/convMD)（`<convmd-repo>`、uv管理、本体リポジトリ直下にも`SKILL.md`同梱）。機能別に`GEMINI_API_KEY`（OCR/自動リンク）、`XAI_API_KEY`（X/Twitter）、`EDINET_API_KEY`（EDINET API v2）、`uv sync --extra whisper`+FFmpeg（音声文字起こし）、pandoc（epub/pdf/docx変換） |
| [`convmd-triage`](./vault/convmd-triage/) | フォルダ内のOffice・Visio・PDFをconvMDでMD化する前に、MD化すべきファイルかを判定し、承認後に変換・絞り込み・対応表作成まで行う | `uv` と convMD |
| [`vault-publish`](./vault/vault-publish/) | 阿波説(awa)・宗教研究(religion)・業務ソリューション調査(solution)・CPG統合ナレッジ(cpg) の各Vaultを、Quartz経由で公開（sync→build検証→commit→push）したいとき。公開先は GitHub Pages、cpg は GitHub Actions 経由の Cloudflare Pages。`--sync-only`でcommit/pushせずローカル同期・ビルド確認・プレビューだけも可（旧`vault-sync`スキルはこれに統合され廃止済み） | Vault側の同期スクリプト、Node.js/npx（`quartz build`）、対象Quartzリポジトリ、`gh` CLI（任意） |
| [`anti_hallucination`](./vault/anti_hallucination/) | 調査・専門ノート作成・報告・推敲のすべてに先立って読むハルシネーション防止手順。主張と保存済みエビデンスの1対1対応、エビデンス水準の明記、未確認・両論併記の保持、重大度別自己チェック | 特になし（指示書のみ）。各調査スキルと併用 |
| [`yomiyasu`](./vault/yomiyasu/) | AIが生成した日本語の推敲。意味・事実・数値・固有名詞・未確認の留保を変えずにAIくささを消す。第三者製（nanaism/yomiyasu、MIT、LICENSE同梱） | 付属スクリプトの実行は利用者の確認後 |
| [`bulk_edit_safety`](./vault/bulk_edit_safety/) | 一括編集・分類移動・削除・長い判断リストの実行安全。範囲証明、バックアップ、完全性プリフライト、順次実行、進捗報告、残件の内訳明示 | 特になし（指示書のみ）。詳細は同フォルダの3ファイル |
| [`vault_push_safety`](./vault/vault_push_safety/) | Push・PR・マージ・同期・デプロイ・公開URL確認を別状態として扱う安全手順。未Push・リモートのみ・バイナリ保持のリポジトリ別実測 | 特になし（指示書のみ） |
| [`vault-research-common`](./vault/vault-research-common/) | Vault向け調査系スキルの共通作法（一次資料保存、未確認表記、表形式、CHANGELOG分離、索引登録、anti_hallucination／yomiyasu配線） | 対象別調査スキルと併用 |
| [`vault-kg`](./vault/vault-kg/) | 3Vaultナレッジグラフ索引の入口と、vault-kg-*／md-index-mcpの使い分け | 各Vaultの `_work/KG_TOOLS.md` |
| [`vault_common_tools`](./vault/vault_common_tools/) | 3Vault共通の反復操作ツール（CHANGELOG追記等）。正本は本フォルダで、VMのcustom-skillsはリンク | Python標準ライブラリのみ。Windowsでは `AWA_VAULT`／`RELIGION_VAULT`／`CPG_VAULT` |
| [`vault_operations`](./vault/vault_operations/) | 3Vault共通運用プレイブックと読み取り専用監査ツール3本。正本は本フォルダで、VMのcustom-skillsはリンク | Python標準ライブラリのみ。Windowsでは `AWA_VAULT`／`RELIGION_VAULT`／`CPG_VAULT` |
| [`shrine-note-template`](./vault/shrine-note-template/) | 神社・神格の専門ノートを標準12セクション構造で新規作成したいとき | 特になし |
| [`vault-note-verification`](./vault/vault-note-verification/) | 阿波説Vaultの既存ノートの事実照合・訂正をしたいとき | 特になし |
| [`mermaid-hygiene`](./vault/mermaid-hygiene/) | Vault/Quartz の Mermaid 図の構文エラー（Mermaid 11 のレキサー制約、subgraph ID の記号、`%%` コメント等）と、暗い背景色のノードの文字色コントラストを検査・自動修正（`--fix`）したいとき | Python（`scripts/validate_mermaid.py` にファイルまたはフォルダを渡す） |
| [`vault-api`](./vault/vault-api/) | Obsidian Local REST API経由でVaultを直接操作（全文検索・読み取り・一覧・追記・見出し挿入・リネーム・削除）、または孤立ノート/薄ノート検出等のメンテナンスをしたいとき | Obsidian本体起動中＋Local REST APIプラグイン、PowerShell 7（`pwsh`、UTF-8対応）、`_secrets/obsidian.json`にAPIキー設定（孤立ノート/薄ノート検出等のメンテナンスツールはAPI不要、対象Vaultパスの指定が必要） |
| [`essay-note-template`](./vault/essay-note-template/) | 神格論・氏族論・伝承等の論考型ノートを新規作成・整備したいとき（shrine-note-templateの論考版） | 特になし。検証はリンク・alias監査で行う |
| [`religion-research`](./vault/religion-research/) | 宗教（天理教・その分派異端運動等）・食文化（郷土料理・儀礼食）・音楽（民族音楽・伝承歌謡）・土着の民族文化（親族制度・通過儀礼）を文化人類学的に調査し、宗教研究Vault（`religion-garden`）に構造化ノートを構築・維持したいとき | 特になし（指示書のみ、スクリプトは持たない）。領域別の詳細は`references/`配下（religion/food/music/ethnic-culture） |
| [`magic-group-research`](./vault/magic-group-research/) | 現代の魔術団体（テレマ、黄金の夜明け、ウィッカ・ペイガン、混沌魔術、薔薇十字、神智学、左道・サタニズム等）の活動実態を日本・海外で調査し、religion-vaultに専門ノートを作成・維持したいとき（団体は18_魔術・オカルト系、人物は横断研究01_人物、総覧・史論は03_比較・史論・ハブ）。活動中／休止中／消滅／候補・未確認の判定、架空団体・自称系譜の区別、規模・法人格の扱いを含む | 特になし（指示書のみ）。`vault-research-common`、`anti_hallucination`と併用 |
| [`grimoire-translation`](./vault/grimoire-translation/) | 海外の魔術書（グリモワール、魔術便覧、ヘルメス文書等）で公開・ダウンロードできるものをVaultに入れて和訳し、専門ノートを作成したいとき。PD判定、既存日本語訳の確認、底本書誌とPD根拠、機械翻訳と原文保持範囲、著作権存続資料のローカル保持を含む | 特になし（指示書のみ）。`vault-research-common`、`anti_hallucination`と併用 |
| [`vault-kg-search`](./vault/vault-kg-search/) | 3 Vault のナレッジグラフ索引（SQLite＋MCP）でノートを探す・読むとき。search／outline／get_note／neighbors／backlinks／list_folder／facts の使い分け、scope の選択、MCP と grep の使い分け（実測根拠つき）、頻出語クエリの埋没・表記ゆれによる 0 件への対処 | 各 Vault の `_work/vault_mcp.py`（MCP サーバ常駐）。仕様の正本は `_work/KG_TOOLS.md` |
| [`vault-kg-index-maintenance`](./vault/vault-kg-index-maintenance/) | KG 索引（`_work/.vault_index.db`）の鮮度確認、差分更新と全件再構築の判断・実行、再構築後の MCP ハンドシェイク確認をしたいとき。pull 同期時に `.git` と索引 DB をローカル専用として保持するルールを含む | Python 3.12+、`mcp` 2.x。この VM では専用 venv（`~/workspace/vault-mcp-venv`）と各スナップショットの空の `git init` が前提 |
| [`vault-kg-link-health`](./vault/vault-kg-link-health/) | 未解決 wikilink を索引 DB から棚卸しし、本物のリンク切れと索引側の数え方（資料内文字列・添付の不在・解釈不具合）を切り分けて分類・対処したいとき。PR の validate チェックとの役割分担を含む | 最新の KG 索引（`links` テーブル）。読み取り用の sqlite3 |
| [`vault-kg-facts-check`](./vault/vault-kg-facts-check/) | facts ツールで表セルの値と出典（path:行）を取り、ノート内の数値を一次資料・出典行と逐語照合したいとき。値が取れない場合の切り分けを含む | 各 Vault の `_work/vault_mcp.py`（facts テーブル入り索引） |
| [`vault-kg-bench`](./vault/vault-kg-bench/) | kg_bench の gold30・既知アイテム検索で検索品質（Hit@1／Hit@5／MRR）を grep ベースラインと比較測定したいとき。索引仕様の変更・再構築後の regression 確認、悪化時の切り分けを含む | 各 Vault の `_work/kg_bench/` スクリプト群、最新の KG 索引 |
| [`pe-market-research`](./vault/pe-market-research/) | PE投資先候補調査（プレイヤーマップ構築→資本構造・株主確認→M&A/OEM適性評価→ファクトチェック）を業界横断で行いたいとき | Workflowツール（`market_map_workflow.js`をagent実行）、WebSearch/WebFetch相当のツールアクセス |
| [`solution-market-research`](./vault/solution-market-research/) | 特定機能領域（WMS/TMS/ERP/MES/CRM等）向けのソフトウェア/システムソリューションを業界横断で調査し、RFP候補一覧・ベンダー比較表・Fit/Gap適合度マトリクスを作りたいとき。AI生成の既存調査資料の裏取り・ハルシネーション（実在しない製品名等）チェックにも使う | `web-search`スキル |
| [`industry-summary-research`](./vault/industry-summary-research/) | 産業カテゴリごとに業界の現状と課題（市場規模・構造・供給側・制度・課題・将来見通し・営業への接続の7層）を一次資料で調査し、カテゴリ配下のサマリーノートにまとめたいとき。企業調査・ITソリューション調査の上流の前提知識として使う | `web-search`、`convmd`スキル |
| [`businessperson-research`](./vault/businessperson-research/) | 見込み顧客企業の意思決定者・キーパーソン個人を公開情報のみで調査し（同定・役職と管掌・経歴・関与プロジェクト・発言・経営課題との接続・接点の作り方の7層）、所属企業の専門ノート群配下に人物専門ノートを作りたいとき。企業徹底調査の意思決定者の深掘りとして使う | `web-search`、`convmd`スキル |
| [`value-chain-research`](./vault/value-chain-research/) | 業界のバリューチェーン/サプライチェーン構造（組織ガバナンス、S&OP等のプロセス、企業別ITスタック、学術論文サーベイ、地域権限分界）を体系調査したいとき | `web-search`スキル |
| [`new-business-research`](./vault/new-business-research/) | 企業の新規事業・M&A候補・中長期戦略シナリオを、一次資料を保存して外部環境・PPM・市場・規制・競合M&A・候補の実在確認まで体系調査したいとき | `convmd`、`web-search`スキル |
| [`company-deep-research`](./vault/company-deep-research/) | 企業グループの構造・沿革・事業と売上構成・財務・課題・生産物流IT体制を、決算短信や有価証券報告書などの一次情報だけで調査し、出典つきレポートにまとめたいとき。企業専門ノートの横断比較ビュー作成・未確認セルの再調査にも使う | 特になし（指示書のみ）。`web-search`、`convmd`スキルがあると取得・保存が楽 |

### コンサル業務・成果物系（`business/`）

| スキル | 使う場面 | 前提条件 |
|---|---|---|
| [`consultant-toolkit`](./business/consultant-toolkit/) | コンサル向け財務データ取得・SCM/財務ダッシュボード生成、企業分析レポート、ERP PMO自動化を行いたいとき | Python 3.12+、`uv sync`で依存をインストール（yfinance、Prophet、streamlit等）。事前に`references/scripts_usage.md`を読む |
| [`deliverable-review`](./business/deliverable-review/) | クライアント提出前のPowerPoint/Word/PDFを自己点検（情報漏洩・AI生成痕跡・数値整合性・コンサルスタイル・戦略の質）し、メタデータを消したサニタイズ版を作りたいとき。Claude Code からは CLI＋Claude 自身の定性レビュー、ブラウザからは Cloud Run の Web UI（Gemini 3.8 Flash 定性レビュー既定ON） | Python 3.14（`python-pptx`/`python-docx`/`pdfplumber`/`pypdf`/`lxml`等をrequirements.txtからインストール）。Web UI の Gemini 定性レビュー利用時のみ`GOOGLE_API_KEY` |
| [`report-asis-requirements`](./business/report-asis-requirements/) | レポート・帳票・ダッシュボード・画面などの成果物の現状(As-Is)要件を、画面録画・定義書・データファイルなどから整理し1本のMarkdownにまとめる | なし |
| [`report-dataflow-asis`](./business/report-dataflow-asis/) | 成果物（レポート・帳票・ダッシュボードなど）に届くデータの出どころと連携経路を、データ区分ごとに表と図で整理する | なし |

定番需要と販促リフトの分離分析（旧 `promo-forecast-skill`）は、別リポジトリの [darts-forecast-skill](https://github.com/iida-masashi/darts-forecast-skill) に統合し、このリポジトリからは削除した（真値付きベンチマーク・欠品補正・価格スイープ・ポートフォリオ・販促カレンダーを含む）。

### 開発・運用・データ基盤系（`dev/`）

| スキル | 使う場面 | 前提条件 |
|---|---|---|
| [`python-safe-coding`](./dev/python-safe-coding/) | Pythonコードを安全にリファクタリングし、厳格な型チェック・統一品質ゲート（`psc`）を通したいとき | `psc` CLI、Ruff、MyPy、pytest+coverage、uv、Bandit。Polars必須（pandas禁止方針） |
| [`context-compression-skill`](./dev/context-compression-skill/) | ビルド・テスト・巨大ファイル・表データ・広域検索・Web調査など大量出力をコンテキストに入れる前に圧縮したいとき（中核ルールはグローバル CLAUDE.md / GEMINI.md に常駐、本スキルは詳細版。Claude Code では `hook-guard.ps1` の PreToolUse ガードと連携） | なし |
| [`web-search`](./dev/web-search/) | Web検索・URL取得で事実を確定したいとき（出典ページをClaudeのWebFetchで直接読むのが基本。ClaudeのWebSearchで候補が出ないニッチな日本語情報だけ`gemini_websearch.py`で候補出し、convMDで取得できない一次資料はParallel MCPで回収。`gemini_parallel.py`は使わない） | 基本は不要。候補出しには`<gemini-scripts-dir>`の`gemini_websearch.py`と`.env`、Parallel MCP（`https://mcp.parallel.ai/mcp`、キー不要。組織ポリシーで追加できない場合あり）、保存には`convMD` uvプロジェクト |
| [`md-index-mcp`](./dev/md-index-mcp/) | 大量のMarkdown（Vault・資料フォルダ）をSQLite全文索引にし、読み取り専用のMCPサーバーで「探す→構成を見る→必要な節だけ読む」を行ってコンテキストを節約したいとき | Python 3.10+、`uv`（SQLite 3.43+） |
| [`gcp-docker-deploy`](./dev/gcp-docker-deploy/) | Dockerizedアプリ（Streamlit/FastAPI/Node.js等）をGitHub Actions経由でGoogle Cloud（Cloud RunまたはVM）にデプロイしたいとき、Cloud Run/VMの選定に迷うとき、WIF/サービスアカウント鍵のどちらで認証するか決めたいとき | `gcloud`/`gh` CLI、Artifact Registry、Workload Identity Federation設定（またはサービスアカウントJSON鍵）。手順のみでスクリプトは持たない |
| [`azure-docker-deploy`](./dev/azure-docker-deploy/) | リポジトリをAzure DevOps Reposに登録し、Azure Container Registry (ACR) でDockerイメージをビルドしてAzure Container Apps (ACA) に自動デプロイするCI/CD（Azure Pipelines + ユーザー割り当てマネージドIDによるWorkload Identity Federation）を構築したいとき | `az` CLI（`azure-devops`拡張）、WAM有効化（`enable_broker_on_windows=true`）、Azureサブスクリプション（`CP-Knowledge`等）。手順とYAML/JSONテンプレート一式 |
| [`android-app-dev`](./dev/android-app-dev/) | Androidアプリ（Kotlin / Jetpack Compose、Flutter、Capacitor）の環境診断・実装・ビルド・テスト・実機/エミュレータデバッグ（`adb`）・リリース準備（AAB/署名/難読化）を行いたいとき | Android SDK / JDK / Gradle（Kotlin/Capacitor）または Flutter SDK（Flutter）、`adb`、環境診断スクリプト `scripts/check_android_env.ps1`、`references/` 配下に4つのリファレンス |
| [`anaplan-skill`](./dev/anaplan-skill/) | Anaplanの履歴監査（ユーザーアクティビティ分析）やモデル構造解析・依存関係可視化を行いたいとき | `uv`（venv構築）、Polars/NetworkX/PyVis等、`ANAPLAN_USER`/`ANAPLAN_PASSWORD`環境変数、streamlit（ダッシュボード） |

## 自動デプロイ（GitHub Actions）

GitHub Actions はリポジトリ直下の `.github/workflows/` だけを実行する（スキルのサブフォルダ内に置いた workflow は動かない）。各 workflow は `paths` で対象スキルのフォルダに絞っている。

| workflow | 対象 | デプロイ先 | 認証 |
|---|---|---|---|
| `anaplan-skill-deploy.yml` | `dev/anaplan-skill/**` | Cloud Run `anaplan-model-analyzer` | Workload Identity Federation |
| `deliverable-review-deploy.yml` | `business/deliverable-review/**` | Cloud Run `deliverable-review`（pytest 通過後にビルド・デプロイ） | Workload Identity Federation |

WIF 用のリポジトリ Secrets（`GCP_WIF_PROVIDER` / `GCP_DEPLOYER_SA`）は両 workflow で共通。

## 両ツールから使う仕組み

Claude Code は `~/.claude/skills/<name>/`、Gemini CLI は `~/.gemini/skills/<name>/` をそれぞれ個人スキルディレクトリとして読む。このリポジトリはその実体を1箇所（ここ）に集約し、両方のディレクトリからWindowsのディレクトリジャンクション（`mklink /J`）で参照させることで、片方を編集すれば両方に反映される状態にしている。

### Vaultテンプレート・検証（`vault/`）

| スキル | 使う場面 | 前提条件 |
|---|---|---|

### セットアップ（新しい環境での復元）

```bat
git clone https://github.com/iida-masashi/skills.git C:\Users\<you>\claude-gemini-skills

for %c in (vault business dev) do for /D %s in ("C:\Users\<you>\claude-gemini-skills\%c\*") do (
  mklink /J "C:\Users\<you>\.claude\skills\%~ns" "%s"
  mklink /J "C:\Users\<you>\.gemini\skills\%~ns" "%s"
)
```

（スキルは分類フォルダの1階層下にあるので、リンクは分類フォルダの中身に対して張る。リンク名はスキル名のままにする＝Claude Code / Gemini CLI が探索する `skills/<name>/SKILL.md` の形を保つ）。

`mklink /J`（junction）は管理者権限不要。`/D`（シンボリックリンク）は管理者権限が必要なため使っていない。

確認方法:

```bat
fsutil reparsepoint query "C:\Users\<you>\.claude\skills\convmd"
```

`Reparse Tag: Mount Point` と、実体のパスが表示されれば正しくリンクされている。
