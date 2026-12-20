---
name: vault_common_tools
description: 3Vault共通の反復操作ツール登録簿。CHANGELOG追記（append_changelog.py）など、繰り返し使う一時スクリプトを共通ツールとして固定し、新規の一時スクリプトを書く前に同等ツールがないか確認するときに使う。
---
# Vault共通ツール（awa／religion／cpg）

3Vaultで繰り返し使う一時スクリプトを、共通ツールとして固定する場所。
一時スクリプト（例：`/tmp/append_cl.py`）を新規に書く前に、ここに同等ツールがないか確認する。

## append_changelog.py（CHANGELOG_FactCheck.md への追記）

改訂履歴・作業記録は本文に置かず、各Vaultルートの `CHANGELOG_FactCheck.md` に集約する。
その追記は手書きの `open(..., "a")` や一時スクリプトではなく、このツールで行う。

```bash
python3 ~/workspace/skills/vault/vault_common_tools/scripts/append_changelog.py \
  --vault awa \
  --title "作業タイトル" \
  --entry-id "unique-work-id-2026-12-20" \
  --body-file /tmp/entry_body.md
```

- `--vault awa|religion|cpg`（既定パス `~/workspace/<vault>-vault/CHANGELOG_FactCheck.md`。
  環境変数 `AWA_VAULT`／`RELIGION_VAULT`／`CPG_VAULT` または `--vault-root` で上書き可能）
  または `--changelog <path>` で対象を指定する。
- 本文は `--body-file`／`--stdin`／`--body` のいずれか。見出しは
  `### YYYY-MM-DD: <title>` を自動付与する（`--date` 省略時は Asia/Tokyo の当日）。
- `--entry-id` に一意な作業IDを渡すと、再実行しても二重追記されない（冪等）。
  IDがなくても、同一見出し・同一本文は重複として no-op になる。
- まず `--dry-run`（必要なら `--diff`）で確認してから実行する。
- BOMなしUTF-8で書き、既存の改行形式（LF／CRLF）を尊重する。
  書き込みは一時ファイル＋ `os.replace` の原子的な置換で、
  準備中に元ファイルが変わっていたら中止して元を変更しない。
- 新しいエントリを冒頭側（最初の日付見出しの前）に入れたい場合は `--position top`。
  既定は末尾への追記（`--position append`）。

## 共通化の原則

- Vault固有のパス・作業ディレクトリ・本文をハードコードしない。引数と環境変数で受ける。
- dry-run、重複防止、原子的な書き込み、エラー時に元ファイルを変更しないことを必須とする。
- テストは実ファイルではなく一時コピーで行い、`tests/` に残す。
- ツールを追加したら、このファイルと README に使い方と移行方法を書く。
