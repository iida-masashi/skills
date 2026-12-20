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

## 一時スクリプトからの移行

| 旧：一時スクリプト | 新：共通ツール |
|---|---|
| `/tmp/append_cl.py`（awa固定パス、作業JSON固定、本文ハードコード、`open("a")` で直接追記） | 本文生成部分だけを残して本文ファイルを書き、`append_changelog.py --vault awa --title ... --entry-id ... --body-file ...` で追記する |
| 各作業フォルダの `make_changelog.py` 等 | 同上。生成ロジックは作業側、追記・重複防止・原子性は共通ツール側に分ける |
| 手書きの `cat >> CHANGELOG_FactCheck.md` | `--stdin` で置き換える |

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
