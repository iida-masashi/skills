---
name: vault-kg-search
description: 3 Vault（awa／religion／cpg）のナレッジグラフ索引（SQLite＋MCPサーバー）でノートを探す・読むときのツール使い分け。search／outline／get_note／neighbors／backlinks／list_folder／facts の選択、scope の使い方、MCP と grep の使い分け（実測根拠つき）、頻出語クエリの埋没・表記ゆれによる 0 件への対処を定める。
disable-model-invocation: false
---

# vault-kg-search

3 Vault の `_work/vault_mcp.py`（MCP サーバ、stdio）が公開する読み取り専用ツールで、ノート全文を読まずに必要な節だけを取るための使い分け。ツール仕様の正本は各 Vault の `_work/KG_TOOLS.md`（cpg 版が詳細版。awa・religion 版は要約で、一次資料フォルダが `資料/` になる以外は同仕様）。

前提: MCP サーバが常駐していること。起動方法は [[vault-kg-index-maintenance]] を参照。Obsidian 本体＋REST API を使う [[vault-api]] とは別系統（こちらは SQLite 索引が対象で、Obsidian の起動は不要）。

## ツールの選択

| 目的 | ツール | 備考 |
|---|---|---|
| ノートを探す（最初の入口） | `search(query, limit=5〜10, scope)` | 空白区切りは AND。戻り値はパス・見出し・抜粋のみで本文は返らない。0 件は「該当なし」 |
| 読む前に構成・規模を見る | `outline(path)` | 題名・サイズ・要約・見出し一覧・発／被リンク数。未登録は「未登録: path」 |
| 当たりを付けた節だけ読む | `get_note(path, heading)` | `heading` は部分一致。`max_chars` 既定 4000 |
| 関連ノートをたどる | `neighbors(path, depth=1)` | 発・被の両方向。`depth` は最大 3 |
| 誰が参照しているか | `backlinks(path)` | 無ければ「被リンクなし」 |
| フォルダ構成の把握 | `list_folder(folder)` | 空ならトップフォルダごとの件数 |
| 表の数値だけ引く | `facts(entity, metric)` | 手順と照合は [[vault-kg-facts-check]] |

標準の流れ: 数値だけなら `facts` を先に。それ以外は `search` → `outline` → `get_note(path, heading)`。

## scope の使い分け

- `all`（既定）: 整理済みノート＋一次資料（cpg は `sources/`、awa・religion は `資料/`）
- `core`: 整理済みノートのみ。**religion では既定でこれを使う**（`資料/` の Wikipedia コピーが整理済みノートより上に来て、`scope=all` の MRR が 0.757 まで下がる実測がある。KG_TOOLS.md「検索の改善」節）
- `sources`: 一次資料のみ。エビデンス側を確認したいとき

## MCP と grep の使い分け（実測根拠）

実測は 2026-12-01〜02、cpg／religion、手動ゴールド 30 問（`~/workspace/mcp-bench-2026-12-02/summary.md` と KG_TOOLS.md「計測結果」）。

- **トークン効率は MCP が桁違いに小さい**: 全文 Read（上位 3 件）209,255 字に対し、MCP（search＋該当節）は 2,282 字。`facts` は 33,401 字・約 90ms の読みが 1,100 字になる
- **精度**: Hit@5 は cpg で MCP 100%／grep 件数順 86.7%、religion で MCP 83.3%／grep 86.7%。MCP 固有の欠落はなく、完全ミスは表記ゆれ起因で grep も同様に失敗した
- **速度**: 定常状態の中央値は同オーダー（MCP 47〜118ms、grep 92〜101ms）。ただし MCP は順位・見出し・抜粋つきで 1 回で返るため、当たりを付けるまでの実作業は速い
- **コールドスタートが弱点**: 索引が新鮮なら起動→初回検索まで 1.5〜3.3 秒だが、索引に未反映の変更がある初回起動では religion 20 秒前後、cpg 171 秒の実測がある（起動時の差分リフレッシュが走るため）

判断:

- **常駐前提なら MCP**。セッションを通じて何度も引くならこちら
- **使い捨ての 1 回だけの確認**で、索引の鮮度に確信がなければ、先に `vault_refresh.py` を 1 回走らせてから起動するか、grep で済ませる
- grep が向く場面: 索引に無いファイル（`_work/` 配下・非 .md 等）を探すとき、正規表現が要るとき、表記そのものを確認したいとき

## 頻出語クエリで専門ノートが埋没するとき

実例: religion「世界救世教 浄霊」で専門ノート「浄霊.md」が MCP 19 位（grep 件数順では 1 位）。

1. `scope=core` に絞る（一次資料の大量ヒットを外す）
2. 語を追加して AND を強める（固有名・年・場所など）
3. `limit` を上げる（既定 8 では圏外に見えるだけのことがある）
4. 題名の見当が付いているなら `search` を経ず `get_note`／`outline` で直接開く

## 0 件・圏外のとき（AND 検索の限界）

`search` は AND 検索で、言い換え・表記ゆれには弱い（対策しない方針が決まっている。KG_TOOLS.md「既知の課題」）。

- 表記の連結・分割の差: 「ヘブンズゲート」は本文の「ヘヴンズ・ゲート」に一致しない（・入り、ブ／ヴ差）
- 略記と正式記の差: 「二代本席」は本文の「二代目本席」に一致しない
- 英字表記: 「ブラックライン」に対し本文は「BlackLine」で AND から外れる（ゴールドの圏外 1 問）
- 対処: 語を 1 つに減らす、表記を変える、grep で本文の実表記を確認してから打ち直す

## この環境（VM）での注意

- 起動は venv の python のフルパスで: `~/workspace/vault-mcp-venv/bin/python ~/workspace/<vault>-vault/_work/vault_mcp.py`（`<vault>` は religion／awa／cpg）。Vault ルートはスクリプトの場所から自動判定される
- Windows 側（`D:\Vault\<vault>\_work\vault_mcp.py`、`claude mcp add` で登録）とは起動方法が違う。混同しない

## 関連スキル

- [[vault-kg-index-maintenance]] — 索引の鮮度確認・再構築・MCP 起動と疎通確認
- [[vault-kg-facts-check]] — facts で引いた数値の出典照合
- [[vault-kg-link-health]] — 未解決リンクの棚卸し
- [[vault-kg-bench]] — gold30 による検索品質の測定

## 共通作法との配線
入口と使い分けは `vault-kg`、汎用の検索作法・更新運用は `md-index-mcp` を正本とする。本スキルには3Vault固有のscope、索引DB、MCP運用だけを置く。
