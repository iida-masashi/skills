---
name: vault-kg
description: 3Vaultナレッジグラフ索引の入口。vault-kg-search、vault-kg-index-maintenance、vault-kg-link-health、vault-kg-facts-check、vault-kg-bench、md-index-mcpの使い分けを判断するときに使う。
---
# Vault KG 入口

仕様の正本は各Vaultの `_work/KG_TOOLS.md`。本スキルは入口と使い分けだけを持ち、詳細手順は各モジュールに残す。

| 場面 | 使うスキル |
|---|---|
| ノートを探す・読む、scope判断 | `vault-kg-search` |
| 索引の鮮度、差分更新、全件再構築 | `vault-kg-index-maintenance` |
| 未解決wikilinkの棚卸し | `vault-kg-link-health`。判定ロジックの共通監査は `vault_operations/scripts/audit_links.py` |
| 表セル数値と出典の逐語照合、未確認再調査 | `vault-kg-facts-check` |
| 検索品質の測定 | `vault-kg-bench` |
| 任意フォルダ向け汎用Markdown索引・検索作法 | `md-index-mcp`。共通の検索作法・更新運用は同スキルを正本とし、KG側は3Vault固有差分だけを持つ |

`vault_operations` は運用プレイブックと読み取り専用監査、`vault_common_tools` は反復操作ツール登録簿であり、KG索引そのものの保守とは分ける。
