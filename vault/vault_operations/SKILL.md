---
name: vault_operations
description: 3Vault共通運用プレイブックと読み取り専用監査ツール（audit_links.py／audit_history_evidence.py／audit_publication.py）。awa・religion・cpgの場面別入口として、エビデンス水準、CHANGELOG分離、リンク・索引・公開同期の整合、資料分類、Push・公開の状態区分を判断するときに使う。
---
# 3Vault共通運用プレイブック（awa / religion / cpg）

2026-12-17〜20の作業で繰り返し表面化した失敗を、場面ごとの手順と共通ツールに固定する。
詳細な学び一覧と根拠区分（本人決定／実測／推測）は `references/learnings-2026-12-17-20.md`。

## 最初に読むもの（場面別）

| 場面 | 読むスキル | 使うツール |
|---|---|---|
| 調査・専門ノート・報告・推敲すべて | `anti_hallucination` | `audit_history_evidence.py` |
| 一括編集・分類移動・削除・長い判断リスト | `bulk_edit_safety` | `audit_links.py`、対象一覧ファイル、バックアップ |
| CHANGELOGへ履歴を追記 | 本スキル | `~/workspace/skills/vault/vault_common_tools/scripts/append_changelog.py`（一時スクリプトを書かない） |
| リンク・索引・README・未リンク資料の点検 | 本スキル | `audit_links.py`、`audit_publication.py` |
| 公開範囲・同期・Push・公開確認 | `vault_push_safety`、`vault-publish` | `audit_publication.py` |
| 公開サイトのSEO・description・トップページ正本 | `vault-publish`（SEO節） | 公開URL実取得、`site:` 検索 |
| 文章推敲 | `yomiyasu`（目視のみ、付属スクリプトは本人確認後） | — |
| 企業・人物・宗教・ソリューション調査 | 対象別テンプレートスキル | 表形式で項目を先に並べる |

## 共通監査ツール（すべて読み取り専用・dry-run既定）

```sh
python3 ~/workspace/skills/vault/vault_operations/scripts/audit_links.py ~/workspace/awa-vault --source-dir 資料 --format json
python3 ~/workspace/skills/vault/vault_operations/scripts/audit_history_evidence.py ~/workspace/religion-vault --source-dir 資料 --format json
python3 ~/workspace/skills/vault/vault_operations/scripts/audit_publication.py ~/workspace/cpg-vault --format json
python3 ~/workspace/skills/vault/vault_operations/tests/test_audits.py
```

- 出力は候補一覧であり、判定ではない。各行の `reason` を読み、誤検出理由を報告に残す。
- **CHANGELOG（`CHANGELOG_FactCheck.md`）内の未解決リンクは無視してよい（2026-12-26本人決定）。** 改訂履歴が旧ノート名・削除済みパス・統廃合前の配置を指すのは正常であり、修正対象・残件・未解決リンク増加の判定に含めない。`audit_links.py` はCHANGELOG発の未解決リンクをissuesから除外し、`ignored_changelog_unresolved` に件数だけ記録する。Vault MCP `status` も2026-12-26改善でCHANGELOG分を除外し、core/sources別内訳と同名・alias競合件数を併記する（除外したCHANGELOG分は件数だけ別掲）。
- `audit_links.py` はリンク元からの相対パス（例: `images/page_0001.jpg`、`../Note`）が実在すれば解決済みとし、`resolved_relative` に件数を記録する（2026-12-26改善。awaの実在する相対画像埋め込み349件の誤検出を解消）。数え方は出現回数で、Vault MCP `status` の (src, raw) 単位とは違うため、両者の未解決件数を直接比較しない。
- 未リンク資料は「削除候補」ではなく「内容精査候補」。削除は、どこからもリンクがなく、本文を読んで当該Vaultとまったく関係がない場合だけ（2026-12-20本人許可）。少しでも関係する可能性・判断が分かれる・証拠価値があるものは保持し、理由を記録する。
- 履歴見出し監査は主題自体の歴史・沿革・制度変更履歴を誤検出する。本文に残すのは結果、CHANGELOGへ移すのは改訂履歴・作業過程だけ。
- 公開監査は引用文字列のヒューリスティック。同期スクリプトのロジック、ビルダーのignore、デプロイ結果、公開URLは別々に確認する。

## 固定ルール（2026-12-17〜20の学び）

1. **出典範囲を超えない。** 主張ごとに保存済みエビデンスMDの該当箇所を1対1で指し、エビデンス水準（原文全文／翻刻／要約／書誌スタブ／検索抜粋／所在調査のみ／未取得）を明記する。要約・抜粋・スタブを根拠に「原文で確認」「公式が一致」と書かない。合成引用禁止、留保落ち禁止。
2. **一次資料はMD保存。** 原典URL・取得日・取得経路を記録し、経由テキスト（Parallel／Firecrawl／Monid／検索）は原典そのものではないと明記する。保存できないものは「未取得」と理由・取得範囲を書き、確定扱いしない。古い書籍・原典を優先し、年代の梯子を示す。
3. **数値は主語・分母・定義・時期とセット。** 定義・母集団・期間・単位が違う数値を比較しない。試算は「参考値（筆者試算）」と前提を表題・冒頭に置く。表の行数・件数と本文説明を一致させ、数えたら内訳を書く。
4. **履歴はCHANGELOG、本文は結果のみ。** 日付付き「追加確認結果」「再確認」等の見出し・経緯文を本文に作らない。追記は共通ツール `append_changelog.py` を使い、一時スクリプト（append_cl.py型）を量産しない。
5. **CHANGELOG公開は3Vault共通方針（2026-12-20本人決定）。** cpgは公開済み。awa・religionも公開対象へ追加する決定済みだが、実際の公開はPush・マージ・同期・公開URL確認後であり、決定・ローカル変更・公開完了を混同しない。公開前に認証情報・非公開個人情報・内部情報の混入を点検する。
6. **リンク・索引・README・公開設定は一組で更新。** basename原則、フルパスは同名競合回避など必要な場合のみ、`.md`付きwikilink禁止。新規・移動・改名・分類分けでは、フルパスwikilink、索引・目次・ポータル、READMEの件数・構成、同期whitelist、workflow `paths`、ビルダーignoreを同時に照合する。どれか1つ欠けると公開側で静かに欠落・404・未起動になる。
7. **資料フォルダは主題別に分類。** 日付・バッチ名だけのトップフォルダを作らない。分類移動では内容・証拠水準を変えず、リンク・索引・同期設定を追随させ、未分類は理由を残す。人物は主所属・系譜を主分類1つに定め、他系譜はタグ・リンク・索引で辿れるようにする。所属不明を推測で分類しない。
8. **ロゴ・画像は実在性・出典・権利を確認。** AIで実在ロゴを似せて描かない。使う場合は実在画像そのものを使い、教団名・分類・出典ページ・画像URL・ライセンス／商標・現行性（旧紋章か現行か）・第三者再描画かどうかを一覧化する。確認できないものは差し替え・除外し、「収録対象の例／推奨・公認ではない」と明記する。トップ画像とOGP画像を揃え、代替テキストも正確にする。
9. **詳細報告と残件監査。** 着手前に範囲・順序・やらないこと・検証・報告内容を示し、完了報告は対象・件数・内訳・検証・修正・残件・Push／公開状態まで表形式で出す。判断材料の表は画面に表示してから説明する。完了前に残件を再列挙し、修正可能なものはその場で修正、できないものは未確認・未取得／本人判断／外部取得・現地・有料／Push・公開後確認、に分けて理由と次手を示す。
10. **状態を分けて言う。** ローカル変更、Push、PR、pr-check、マージ、同期、デプロイ、公開URL確認は別状態。マージ成功やワークフロー緑を公開完了と言わない。並行作業で件数が変わるため、報告直前に再測定する。
11. **配置は3軸判定で決める（religionポータル§13）。** 系譜・団体が明確なものは `01_系譜・団体`、人物・概念・原典・事件・施設・拠点は `02_横断研究`（人物／概念・原典・事件・拠点のサブフォルダ）、テーマ横断は `03` 側、総覧・史論・比較・地域概観は横断研究の比較・史論・ハブに置く。単一教団の拠点一覧はその系統フォルダ、団体ノートと総覧・人物ノートを同じフォルダに混ぜない。配置に迷う境界事例は中身を読んで判定し、理由をCHANGELOG・作業記録に残す（2026-12-26再編：魔術団体26件は18、総覧・日本概観は03ハブ、クロウリーは01_人物へ移動）。
12. **一時スクリプトは共通ツールへ昇格。** 2回目に必要になった処理、3Vault共通の処理、誤ると壊れる処理（追記・移動・削除・監査）は、dry-run、対象範囲明示、機械可読出力、誤検出理由、実Vaultを変更しないテストを備えた共通ツールにする。ワンオフは作業フォルダに閉じ、再利用前提のものを `/tmp` に置かない。

## 完了前チェックリスト

- [ ] 主張↔エビデンスMDの1対1対応、水準表示、未取得・未確認・両論併記の保持
- [ ] 表と本文の数、数値の主語・分母・定義・時期、試算表示
- [ ] 履歴見出し・経緯文監査（`audit_history_evidence.py`）、CHANGELOG集約
- [ ] wikilink・フルパス・同名競合・未リンク資料監査（`audit_links.py`）
- [ ] 索引・README・公開whitelist・workflow paths監査（`audit_publication.py`）
- [ ] BOM、`.md`付きwikilink、文字化け、表列崩れ、Mermaid
- [ ] 残件の再列挙と区分、Push／公開／URL確認状態の明記

## 正本と同期方向・Windows利用

- 正本は skills リポジトリの `vault/vault_operations/` と `vault/vault_common_tools/`。
- このVMの `~/workspace/custom-skills/vault_operations` と `~/workspace/custom-skills/vault_common_tools` は正本へのシンボリックリンク。編集は skills 側だけに行い、版ずれを作らない。
- Windowsでは `AWA_VAULT=D:\Vault\awa`、`RELIGION_VAULT=D:\Vault\religion`、`CPG_VAULT=D:\Vault\cpg` を設定する。監査ツールは位置引数に `awa|religion|cpg` または実パスを受け付ける。
- Python標準ライブラリのみで動作し、外部依存はない。

```powershell
$env:AWA_VAULT = "D:\Vault\awa"
python vault\vault_operations\scripts\audit_links.py awa --source-dir 資料 --format json
python vault\vault_common_tools\scripts\append_changelog.py --vault awa --title "作業" --body-file entry.md --dry-run
```

## 2026-12-27の追加学び（分類整備・分割・並行作業）

13. **分類整備は配置軸の内側で先に行う。** フォルダ直下の平置きが増えたら、まず同じ配置軸（系譜・団体／横断研究／テーマ研究）の内側でサブフォルダへ分ける。本文・frontmatterは変えず、移動前バックアップとのハッシュ照合で内容不変を確認し、ポータル・README・カタログ・CHANGELOGを追随させる。wikilinkはbasename原則のため移動だけでは壊れないが、同名競合0件と監査の新規問題0件を実測する。バックアップはPush・公開確認後に削除する。
14. **ノート分割は要約＋リンクを元に残す。** 節の切り出し・1団体1ノート化では、元ノートを一覧表＋リンク構成に再編し、案内ノートを残すかは重複にならないかで決める。件数（専門ノート総数、系統別内訳、資料件数）はポータル・カタログ・README・トップ正本の4か所を同時に実測追随させる。
15. **並行作業では件数を報告直前に再実測する。** 複数作業が同時に資料・ノートを増やすと、README等の件数表記はすぐ陳腐化する。自分の増分と並行作業の増分を分け、Push前の統合作業で再実測して一本化する。Push対象に後発のローカル変更が含まれたかは推測せず実測して分けて報告する。
16. **エビデンス内の脚注記法に注意。** `[[数字]]` 形式はwikilinkとして未解決リンクに数えられる（実例：117件の誤検出）。脚注は `[数字]` 等、wikilinkにならない記法へ直す。
17. **分類判定は自称・系譜・母体の3点で記録する。** 神仏和合のような複合系譜は、名称だけで系統を決めず、公式自称、創始者の母体、運営施設の系譜を表で判定し、主分類1つ＋タグ・判定表で他要素を辿れるようにする。移動しない判断も理由をノートとCHANGELOGに残す。
