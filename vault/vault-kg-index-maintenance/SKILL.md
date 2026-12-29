---
name: vault-kg-index-maintenance
description: 3 Vault（awa／religion／cpg）のナレッジグラフ索引（_work/.vault_index.db）の鮮度確認、差分更新と全件再構築の判断・手順、pull 同期時に .git と索引 DB をローカル専用として保持するルール、再構築後の MCP ハンドシェイク確認を定める。この VM（venv＋空の git init）と Windows（D:\Vault）で手順を書き分ける。
disable-model-invocation: false
---

# vault-kg-index-maintenance

3 Vault の SQLite 索引（`_work/.vault_index.db`、Git 管理外）と MCP サーバの運用手順。仕様の正本は各 Vault の `_work/KG_TOOLS.md`。

## 鮮度の考え方

- MCP サーバは、各ツールの呼び出しの前に差分チェックして自動更新する（既定30秒スロットル、`VAULT_REFRESH_THROTTLE` で変更可。2026-12-27高速化後は変更なしで3Vaultとも約0.3秒、ノート1件変更で約0.4秒）。**通常、鮮度を気にする必要はない**
- ただし大量変更（例：変更168件・削除165件で23.2秒、FTS再投入とfacts更新が支配的）の直後は差分リフレッシュに時間がかかる。大量編集の直後は、先に手動で差分更新を1回走らせておくと初回が速い
- 鮮度の手動確認: `vault_refresh.py` を引数なしで実行し、出力の `changed=`／`removed=` 件数を見る。0 件なら最新

## 差分更新と全件再構築の判断

| 場面 | 方法 |
|---|---|
| 通常の運用・ノートの追加編集後 | 差分更新（自動、または手動で `vault_refresh.py`） |
| 初回構築 | 全件再構築（`--full`） |
| 索引の仕様が変わったとき（`vault_index.py`／`vault_facts.py` の変更後） | 全件再構築 |
| DB の破損・不整合が疑われるとき（件数が合わない、検索結果が明らかにおかしい） | 全件再構築 |
| 大量の改名・フォルダ移動のあと | まず差分更新。未解決リンク数が異常に増えたら全件再構築 |

全件再構築は自動では行われない（索引が無い・仕様が古いときだけ、MCP の起動時に走る）。

## 手順（この VM）

venv は `~/workspace/vault-mcp-venv`（Python 3.12.3、`mcp` 2.3.0）。システム Python には何も入れていない。

```sh
# 差分更新
~/workspace/vault-mcp-venv/bin/python ~/workspace/<vault>-vault/_work/vault_refresh.py
# 全件再構築
~/workspace/vault-mcp-venv/bin/python ~/workspace/<vault>-vault/_work/vault_refresh.py --full
```

- 全件再構築の実測（この VM）: religion 約 70 秒／awa 約 182 秒／cpg 約 50 秒
- DB サイズの目安（この VM、初回構築時）: religion 276MB／awa 667MB／cpg 316MB。桁が違えば不完全な構築を疑う
- MCP ツールの `reindex` でも更新できる（`full=True` は全件再構築。別プロセスが DB を開いていると失敗する）

## 手順（Windows 側）

`D:\Vault\<vault>\` で `python _work/vault_refresh.py [--full]`。所要は KG_TOOLS.md 記載で全件 30〜80 秒（Vault により異なる）。MCP 登録は `claude mcp add <vault>-vault -- python D:/Vault/<vault>/_work/vault_mcp.py`。

## この VM 固有の注意（重要）

- 索引構築（`vault_index.py`）はファイル一覧の取得に `git ls-files` を使うため、各 Vault スナップショット直下に **空の `git init`（コミットなし）** を置いてある。**`.git` を消すと差分更新・再構築ができなくなる**
- **pull 同期の分類では、各 Vault の `.git` と `_work/.vault_index.db` をローカル専用として保持する**（リモート差分で削除・上書きしない）
- 起動メモの正本は `~/workspace/vault-mcp-venv/README.md`

## 再構築・更新後の確認

1. `vault_refresh.py` の出力行を確認する: `index: notes=… chunks=… links=… unresolved=… (changed=… removed=…) …s db=…MB`。前回値と比べて notes／links の急変、unresolved の急増がないか（unresolved の棚卸しは [[vault-kg-link-health]]）
2. MCP のハンドシェイクを確認する: サーバを起動し、`initialize` → `tools/list` で9ツール（`search`／`outline`／`get_note`／`neighbors`／`backlinks`／`list_folder`／`facts`／`reindex`／`status`）が返ること。`status` で索引鮮度と未解決リンク数（CHANGELOG除外）を確認する
3. `search` を 1 回実行し、既知のノートが返ることを確認する

## 複数プロセス・環境変数

- Claude Code と Gemini 等が同時に動いても、`_work/.vault_index.lock` で更新は 1 本に絞られる（ロックを取れなかったプロセスは更新を飛ばし、他プロセスの結果を読む）
- 自動更新の無効化（計測用）: `VAULT_MCP_AUTO_REFRESH=0`。間隔変更: `VAULT_REFRESH_THROTTLE`（秒、既定 30）
- 環境変数名は 3 Vault 共通の `VAULT_*`（`VAULT_ROOT`・`VAULT_INDEX_DB`・`VAULT_MCP_AUTO_REFRESH`・`VAULT_REFRESH_THROTTLE`・`VAULT_NOTE_AND`・`VAULT_SOURCE_PREFIXES`）。旧名 `CPG_*` も読む（新名が優先）。OS 全体には設定せず、MCP 登録の env でサーバごとに渡す

## 関連スキル

- [[vault-kg-search]] — 索引を使う側のツール使い分け
- [[vault-kg-link-health]] — 未解決リンクの棚卸しと対処
- [[vault-kg-bench]] — 再構築・仕様変更後に検索品質が悪化していないかの測定

## 共通作法との配線
入口と使い分けは `vault-kg`、汎用の検索作法・更新運用は `md-index-mcp` を正本とする。本スキルには3Vault固有のscope、索引DB、MCP運用だけを置く。

## 差分更新が遅いときの切り分け（2026-12-27高速化の学び）

変更0件でも遅い場合は、更新本体ではなく集計・再判定の全走査を疑う。実測では変更0件でcpg 3.4秒・religion 2.7秒・awa 29.4秒だった。

| 主因 | 対策（3Vault共通で実施済み） |
|---|---|
| 最終件数の `COUNT(*) FROM chunks` がFTS5全走査（冷えたキャッシュでawa約28〜37秒） | notesのchunk範囲合計で代替する |
| 変更ノートのチャンク削除がFTS全走査（pathがUNINDEXED） | rowid範囲で削除する |
| 解決済みリンク全件の再解決判定 | 削除分のみ再解決する（未解決の再解決は差分でも常に行う） |
| `git ls-files` を複数回実行 | 1回に共用する |
| MCP新規プロセスごとの再走査 | `meta.last_build` によるプロセス跨ぎスロットル |
| SQLite既定設定 | PRAGMA（synchronous=NORMAL、cache 256MB、mmap 1GB） |

- 計測は「変更0件」「1件変更」「大量変更」を分けて行い、冷えた／温まったキャッシュを区別する。大量変更時の残りはFTS再投入とfacts更新で、さらなる高速化は並列化・bigram生成最適化が候補。
- MCP改善は3Vault共通で反映し、Vault固有差（サーバー名、一次資料フォルダ名、目次系判定）を保持する。変更後は実Vaultを変更しないテストとstdio実働確認（initialize→tools/list→tools/call）を行い、`KG_TOOLS.md` に仕様を記録する。機能不足時は直接検索へ戻る前にMCPへ読み取り専用で追加する。
