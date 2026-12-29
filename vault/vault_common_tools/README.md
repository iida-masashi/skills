# vault_common_tools

awa／religion／cpg の3Vault共通ツール置き場。一時スクリプトの置き換え先。

## append_changelog.py

`CHANGELOG_FactCheck.md` へ日付見出し付きエントリを安全に追記する。

### 使い方

```bash
# 本文ファイルから（推奨：長文・表・引用を含む場合）
python3 scripts/append_changelog.py --vault awa \
  --title "本文に残っていた改訂履歴のCHANGELOG移行（Pushなし）" \
  --entry-id "awa-history-move-2026-12-20" \
  --body-file /tmp/entry_body.md --dry-run --diff

# 問題なければ --dry-run を外して実行。再実行しても二重追記されない。

# 標準入力から
cat entry.md | python3 scripts/append_changelog.py --vault religion \
  --title "資料/分類分け" --stdin

# パス直接指定（テスト用コピー等）
python3 scripts/append_changelog.py --changelog /tmp/CHANGELOG_FactCheck.md \
  --title "検証" --body "- 一時コピーへの追記。"
```

### オプション

| オプション | 内容 |
|---|---|
| `--vault awa\|religion\|cpg` | 対象Vault。既定は `~/workspace/<vault>-vault/CHANGELOG_FactCheck.md` |
| `--vault-root <dir>` | Vaultルートを明示（Windows等） |
| `--changelog <path>` | CHANGELOGファイルを直接指定 |
| `--title <text>` | 見出しタイトル。`### YYYY-MM-DD: <title>` になる |
| `--date YYYY-MM-DD` | 見出し日付。省略時は Asia/Tokyo の当日 |
| `--heading-level 2..6` | 見出しレベル（既定3。3Vaultの直近エントリ形式に合わせた） |
| `--entry-id <id>` | 一意な作業ID。HTMLコメントとして埋め込み、再実行を冪等にする |
| `--body-file`／`--stdin`／`--body` | 本文の受け取り方（いずれか1つ必須） |
| `--position append\|top` | 末尾追記（既定）／最初の日付見出しの前へ挿入 |
| `--separator` | エントリ前に `---` を入れる |
| `--dry-run`／`--diff` | 書かずに確認／差分表示 |
| `--fail-on-duplicate` | 重複時に終了コード3で失敗扱いにする |
| `--json` | 結果をJSONで出力 |

### 安全仕様

- BOMなしUTF-8。既存ファイルにBOMがあれば除去し、結果に `bom_stripped` として報告する。
- 既存の支配的な改行形式（LF／CRLF）を尊重する。3Vaultの現行ファイルはいずれもLF・BOMなし。
- 重複防止：同一 `--entry-id`、同一見出し、同一本文（空白行の畳み込み後）のいずれかで no-op。
- 原子的な書き込み：同一ディレクトリの一時ファイルへ書いて fsync し、`os.replace` で置換。
  準備中に元ファイルが変更されていたら中止し、元ファイルを変更しない。
- 検証エラー（日付不正、本文空、UTF-8でない等）では元ファイルを変更しない。

### テスト

```bash
python3 -m unittest discover -s tests -v
```

実ファイルは変更せず、一時ファイルと実CHANGELOGのコピーで検証する。

## vault_move.py / vault_merge_links.py / vault_count.py

2026-12-29の再編作業で繰り返し書かれた一時スクリプトを一般化したもの。
配置・統合・件数表記の判断は人が行い、機械的で壊れやすい部分だけを固定する。
共通仕様：dry-run既定（変更系は `--apply` 明示時のみ）、`--json` 機械可読出力
（各項目に `reason`）、frontmatterのalias行と `CHANGELOG_FactCheck.md` は
書き換えない、変更系は `--apply` 時に `--backup-dir` 必須（`--no-backup` 明示で省略可）。
共有ヘルパーは `scripts/_vault_common.py`（frontmatter alias操作、参照置換、
Vault解決、原子書き込み）。

### vault_move.py（移動・改名）

```bash
# 計画検証のみ（dry-run）
python3 scripts/vault_move.py --vault awa --plan moves.json --json
# 実行
python3 scripts/vault_move.py --vault awa --plan moves.json --apply \
  --backup-dir ~/workspace/<作業>/backup --also-move-overview --json
# 接尾辞スキャンで計画提案（旧 rename_shosai.py の一般化）
python3 scripts/vault_move.py --vault awa --scan-suffix _詳細 \
  --fallback-suffix _各論 --write-plan plan.json
```

| 項目 | 内容 |
|---|---|
| 計画形式 | `{"旧パス": "新パス"}`（moves.json互換）または `[{"old","new","reason"}]`。Vault相対パス |
| 検証 | 送信元実在、宛先衝突、重複、入れ子・重複移動、Vault外脱出。問題時は無変更で終了コード2 |
| alias | 移動した全ノートに旧フルパス（`.md`なし）を追加。既存aliasは不変 |
| 参照置換 | wikilink形式とフルパス言及のみ。地の文の裸の旧題名は `--replace-plain` 明示時のみ（誤検出理由を報告に残す） |
| 接尾辞スキャン | 同名本体ノートが並ぶ場合は `--fallback-suffix`（既定 `_各論`）へ置換、並ばない場合だけ接尾辞を外す。判定理由を計画 `reason` に記録 |
| フォルダ概要 | `--also-move-overview` で `_work/folder_overviews/<旧>` を追随移動し旧パスaliasを付ける |
| 自動化しないもの | 目次・索引・README件数の書き換え（判断）。移動後に `vault_count.py`＋`audit_links.py` で検証する |

### vault_merge_links.py（統合の機械部分）

```bash
python3 scripts/vault_merge_links.py --vault awa \
  --target "理論・研究/.../統合先.md" \
  --from-file ~/workspace/<作業>/backup/.../統合元.md --json   # dry-run
```

旧題名・旧パス・統合元の既存aliasを統合先 `aliases` へ追加し、
`[[旧題名]]`／`[[旧題名|表示]]`／`[[旧題名#節]]`／表内エスケープ形 `[[旧題名\|表示]]` を表示・節・エスケープを保って付け替える（2026-12-30にエスケープ形対応）。
統合元ファイルは削除しない（確認後に人が削除／スタブ化を決める）。

### vault_count.py（件数再実測・読み取り専用）

```bash
python3 scripts/vault_count.py --vault awa \
  --scope 学術基盤 --scope 式内社 --scope 理論・研究 --scope 資料 \
  --mention-file README.md --json
```

スコープ別の再帰・直下・子フォルダ内訳と、除外ディレクトリ（既定
`.git`・`.obsidian`・`_work`・`templates`）を明記して出す。
`--mention-file` の「N件」表記を列挙し、再実測値と突き合わせる。
表記の書き換えはしない（数字の盲目置換は無関係な数値を壊すため）。

### テスト

```bash
python3 -m unittest discover -s tests -v
```

一時ミニVaultで検証する。dry-run前後のツリーハッシュ照合で実Vault不変更
（＝dry-runが何も書かないこと）、衝突時の無変更、alias保持、CHANGELOG不変、
表示・節付きwikilinkの付け替え、件数と表記抽出を確認する。

## 一時スクリプトからの移行

| 旧：一時スクリプト | 新：共通ツール |
|---|---|
| `/tmp/append_cl.py`（awa固定パス、作業JSON固定、本文ハードコード、`open("a")` で直接追記） | 本文生成部分だけを残して本文ファイルを書き、`append_changelog.py --vault awa --title ... --entry-id ... --body-file ...` で追記する |
| 各作業フォルダの `make_changelog.py` 等 | 同上。生成ロジックは作業側、追記・重複防止・原子性は共通ツール側に分ける |
| 手書きの `cat >> CHANGELOG_FactCheck.md` | `--stdin` で置き換える |
| `rename_shosai.py`（`_詳細` 固定、awa/cpg固定パス、作業フォルダ固定） | `vault_move.py --scan-suffix _詳細 --fallback-suffix _各論 --write-plan plan.json` で計画を提案し、確認後に `--plan plan.json --apply --backup-dir ...`。cpgの `redirect_map.json`／`bases_stubs` 追随はVault固有のため対象外（必要なら別途） |
| 各作業の移動スクリプト＋`moves.json` 手書き生成 | 配置判断だけを計画JSONに書き、`vault_move.py --plan` で検証・実行・参照置換・alias付与を行う |
| 統合時のalias追加・リンク置換の一時スクリプト | 本文統合は手作業のまま、機械部分を `vault_merge_links.py --target ... --from-file <統合元バックアップ>` で行う |
| 件数の手数え・grep集計 | `vault_count.py --scope ... --mention-file README.md` で再実測し、表記と突き合わせる |

移行手順：

1. 一時スクリプトの「本文を作る部分」と「CHANGELOGへ書く部分」を分ける。
2. 本文をファイルに書き、`--dry-run --diff` で差分を確認する。
3. `--entry-id` に作業を一意に表すID（例：`awa-history-move-2026-12-20`）を付けて実行する。
4. 再実行して `duplicate` になることを確認したら、一時スクリプトは削除してよい。

## Windows側での配置案

- 正本は skills リポジトリの `vault/vault-common-tools/`（SKILL.md＋scripts/＋tests/）に置き、
  このVMの `~/workspace/skills/vault/vault_common_tools/` と同期するのが望ましい。
- Windowsでは環境変数でVault位置を指定する：
  `AWA_VAULT=D:\Vault\awa`、`RELIGION_VAULT=D:\Vault\religion`、`CPG_VAULT=D:\Vault\cpg`。
- Python 3.9以上（`zoneinfo` 使用）。外部依存なし。改行は既存ファイル形式を尊重するため、
  Windowsで編集されたCRLFファイルにもそのまま追記できる。

## 今後共通化すべき候補

| 候補 | 現状 | 共通化の要点 |
|---|---|---|
| リンク健全性チェック | cpg `_work/check_link_health.py` のみ | basename／フルパス／alias解決を3Vault共通化し、未解決・同名競合を表形式で出す |
| 未確認ダッシュボード生成 | cpg `_work/build_unconfirmed_dashboard.py` のみ | 対象フォルダと除外規則を引数化 |
| Basesデータ生成 | cpg `_work/build_bases_data.py` のみ | Vault別設定を分離 |
| グループ色適用 | 3Vaultに `apply_group_colors.py` が重複 | 1本化し、色定義だけVault別設定にする |
| Vault索引・MCP | 3Vaultに `vault_index.py`／`vault_mcp.py`／`vault_facts.py`／`vault_refresh.py` が重複 | 共通コード＋Vault別設定に分離（影響が大きいため段階移行） |
| Quartz同期 | 3Vaultに `_sync_to_quartz*.py` が個別実装 | 差分判定・sanitize・dewikifyの共通部分を抽出（公開範囲の差は設定で表現） |
| 履歴見出しの棚卸し・移行 | 作業フォルダごとの transform/apply/verify | 検出パターンと移行記録形式を共通化し、dry-runと情報損失照合を必須化 |
| 未リンク資料の判定 | 作業ごとの集計スクリプト | 参照判定（wikilink／Markdownリンク／frontmatter／索引系プレーン記載）を共通化 |

## 正本と同期方向

正本は skills リポジトリの `vault/vault_common_tools/`。このVMの `~/workspace/custom-skills/vault_common_tools` は正本へのシンボリックリンクであり、同期方向は skills → custom-skills（リンク）の一方向。Windowsでは `AWA_VAULT`／`RELIGION_VAULT`／`CPG_VAULT` でVault位置を指定する。Python標準ライブラリのみで外部依存はない。
