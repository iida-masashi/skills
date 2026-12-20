---
name: convmd
description: VaultでconvMDを使う場合の追加規則。convMD本体の使い方・対応サイト・オプション・診断はconvMDリポジトリ直下のSKILL.mdを正本とし、本スキルではVault固有のエビデンス保存規則だけを定める。フォルダ一括峻別はconvmd-triageを使う。
---
# convmd（Vault用オーバーレイ）

convMD本体の使い方、対応サイト、オプション、診断方法は、convMDリポジトリ直下の `SKILL.md` を正本として読む。本ファイルにはconvMDの手順を複写せず、Vaultで使う場合の追加規則だけを書く。

## Vault固有のエビデンス保存規則

- 保存先は主題ごとに1ディレクトリとし、日付・バッチ名だけのフォルダを作らない。既存の同主題ディレクトリがあればそこへ寄せる。
- ファイル名は主題・発行主体・文書名が分かる命名にし、同一内容を重複保存しない。統廃合・改名・移動時は旧パス参照を追随させる。
- 主題フォルダへの振り分けには、convMD正本に記載された `--evidence-theme`、`--evidence-auto`、`.convmd-evidence.yaml` を使う。
- Parallel MCP `web_fetch` 経由で取得したテキストは原典ではない。保存ファイルの `extraction: "parallel_web_fetch"`、原典ではない旨、原典URLを確認し、本文や出典表でも原典として扱わない。
- SEC提出書類は対象外とし、`--sec-user-agent` を指定・提案しない。
- フォルダ内のOffice・Visio・PDFを一括峻別する場合は `convmd-triage` を使う。
