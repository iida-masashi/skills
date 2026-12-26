---
name: vault-research-common
description: Vault向け調査系スキル共通作法。企業・人物・産業・ソリューション・宗教等の専門ノート調査で、一次資料保存、未確認表記、表形式、CHANGELOG分離、索引登録、anti_hallucinationとyomiyasuの配線を統一するときに使う。
---
# Vault調査共通作法

対象別スキル（company-deep-research、businessperson-research、industry-summary-research、solution-market-research、value-chain-research、new-business-research、pe-market-research、religion-research）の固有観点は各スキルに残し、共通作法は本スキルを正本とする。

## 必須配線
- 調査・専門ノート作成・報告・推敲の前に `anti_hallucination` を読んで適用する。主張と保存済みエビデンスMDを1対1で対応させ、エビデンス水準、原典URL、取得日、取得経路を明記する。
- 更新・作成する専門ノートには `yomiyasu` の目視推敲を適用する。意味、主張の強さ、事実、数値、固有名詞、未確認・未検証の留保、両論併記を変えず、情報を増補しない。付属スクリプトは本人確認後まで実行しない。
- 一括編集・分類移動・削除では `bulk_edit_safety`、公開・Pushでは `vault_push_safety`、場面別運用と監査では `vault_operations` を併用する。

## 共通手順
1. 既存ノート、索引、保存済みエビデンスを棚卸しし、調査項目を表形式で先に並べる。
2. 一次情報・公式資料・公的資料・学術資料を優先し、一次情報はMDで主題別フォルダへ保存する。保存できないものは未取得と理由、確認できない項目は未確認と探索範囲を明記する。
3. 確認できる事実、主張側の解釈、学術的評価・反論、調査者の分析を分ける。確定情報がない場合は両論併記する。
4. 数値は主語・分母・定義・時期・単位とセットで書き、比較不能な数値を比べない。試算は参考値（筆者試算）と前提を明記する。
5. 表は1行1対象とし、似た表は正本を1つに定め、カテゴリ表は共通評価軸で判定する。表と本文の件数・内訳を一致させる。
6. 本文には結果だけを残し、改訂履歴・経緯は各Vaultルートの `CHANGELOG_FactCheck.md` へ共通ツールで追記する。
7. wikilinkはbasenameを基本とし、フルパスは同名競合回避など必要な場合のみ使う。索引・目次・ポータル・READMEへ登録し、未解決リンクと同名競合を検証する。CHANGELOG内の未解決リンクは無視してよい（2026-12-26本人決定、正本は `vault_operations`）。
8. 完了前に残件を再列挙し、未確認・未取得、本人判断、外部取得、Push・公開後確認に分けて報告する。
