---
name: vault-kg-bench
description: kg_bench の手動ゴールド 30 問（gold30）と既知アイテム検索で、Vault MCP の検索品質（Hit@1／Hit@5／MRR）を grep ベースラインと比較測定する手順。索引仕様の変更・再構築後の regression 確認、結果の記録形式、悪化時の切り分け（索引鮮度／クエリ起因／順位付け／scope）を定める。
disable-model-invocation: false
---

# vault-kg-bench

検索品質の測定手順。スクリプトは各 Vault の `_work/kg_bench/` にある。仕様と過去の計測結果の正本は cpg の `_work/KG_TOOLS.md`（「計測結果」「検索の改善」節）。

## 測定の種類

| スクリプト | 内容 | 実行方法 |
|---|---|---|
| `gold30.py` | 手動ゴールド 30 問（2〜3 語クエリ、正解ノート付き）。B（git grep 件数順）／M_core（MCP `scope=core`）／M_all（MCP `scope=all`）を比較し Hit@1／Hit@5／MRR を出す | `python _work/kg_bench/gold30.py` |
| `eval_search_accuracy.py` | 既知アイテム検索（題名・見出しから作ったクエリで、そのノートが何位に出るか）＋手動ゴールド。Hit@1／Hit@5／Hit@8／MRR@20 | `python _work/kg_bench/eval_search_accuracy.py --n 150 --seed 0` |
| `bench_vault_index.py` | grep＋Read と MCP の返却量・時間の比較 | `python _work/kg_bench/bench_vault_index.py` |
| `bench_mcp_stdio.py` | MCP を stdio で起動して起動時間・各ツールの latency を実測 | `python _work/kg_bench/bench_mcp_stdio.py` |
| `bench_measures.py` | 検索・facts の対策ごとの有無比較 | `python _work/kg_bench/bench_measures.py search` ／ `facts` |

- 計測中は自動更新がノイズになるため、各スクリプトは `VAULT_MCP_AUTO_REFRESH=0` を自前で設定する。**計測前に索引を最新にしておくこと**（[[vault-kg-index-maintenance]] の差分更新を先に 1 回）
- この VM では venv の python で実行する: `~/workspace/vault-mcp-venv/bin/python ~/workspace/<vault>-vault/_work/kg_bench/gold30.py`
- 基準側の `rg` は単体実行ファイルがない環境では `git grep` で代用している（KG_TOOLS.md の注記どおり）

## いつ測るか

- 索引の仕様を変えたとき（`vault_index.py`／`vault_facts.py` の変更、全件再構築のあと）
- 検索の並べ方・補完ロジック（ノート単位 AND 等）を変えたとき
- 定期確認として、大きなノート追加・改名のまとまった反映のあと

## 基準値（悪化判定の目安）

cpg、手動ゴールド 30 問（2026-12-01〜02）:

| 方式 | Hit@1 | Hit@5 | MRR |
|---|---|---|---|
| MCP `scope=all` | 80% | 97% | 0.875 |
| MCP `scope=core` | — | — | 0.892 |
| grep 件数順 | 67% | 90% | 0.779 |

ノート単位 AND 補完あり（2026-12-02、`scope=core`）: cpg Hit@5 100%／MRR 0.900、awa Hit@5 100%／MRR 0.872、religion Hit@5 90%／MRR 0.864。

この VM での独立実測（`scope=all`、limit=20）: cpg Hit@5 100%、religion Hit@5 83.3%（grep 86.7%）。詳細は `~/workspace/mcp-bench-2026-12-02/summary.md`。

## 結果の記録

- 日付・Vault・変更内容（何を変えた計測か）と、Hit@1／Hit@5／MRR をセットで残す。KG_TOOLS.md の計測結果表の形式に倣う
- ミスしたクエリは、クエリ・正解ノート・実際の順位（圏外か何位か）を個別に記録する。集計値だけでは切り分けできない

## 悪化時の切り分け

順に確認する:

1. **索引の鮮度**: 計測前に差分更新したか。古い索引での計測は無効。やり直す
2. **クエリ起因か**: ミスが表記ゆれ（「ヘブンズゲート」対「ヘヴンズ・ゲート」、「二代本席」対「二代目本席」）や英字表記（「ブラックライン」対「BlackLine」）なら、検索側の悪化ではない。grep 側も 0 件になるのが典型（[[vault-kg-search]] の「0 件・圏外のとき」）
3. **順位付け起因か**: 正解が圏内下位（6〜20 位）なら順位付けの問題。頻出語クエリで専門ノートが埋没する型（religion「世界救世教 浄霊」で 19 位）
4. **scope の違い**: `scope=all` では一次資料が上位を占めることがある（religion の `資料/` の Wikipedia コピーで MRR 0.757 の実測）。M_core と M_all の差で切り分ける
5. **補完ロジックの有無**: ノート単位 AND 補完（語が別々の節にあるノートを後ろへ足す仕組み）が効いているか。環境変数 `VAULT_NOTE_AND=0` で止まるので、計測環境の env を確認する
6. **種別の偏り**: 種別（企業・概念・IT 系等）ごとに MRR を見る。cpg では IT 系が弱い（MRR 0.65、基準 0.90）ことが知られている

## 評価の限界（結果を読むときの注意）

- 手動ゴールドは 30 問で、正解は作成者が決めている。自動クエリは題名・見出しから作るため、実際の質問の精度とは別物
- 数値の小さな変動（1〜2 問分）はノイズの範囲。悪化と判断するのは、同じ条件で再現する明確な低下だけにする

## 関連スキル

- [[vault-kg-search]] — 使い分けと、ミスの型（埋没・表記ゆれ）の対処
- [[vault-kg-index-maintenance]] — 計測前の索引更新、仕様変更時の再構築
