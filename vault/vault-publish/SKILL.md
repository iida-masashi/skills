---
name: vault-publish
description: Vault公開の現行手順、sync-onlyプレビュー、公開サイトのSEO（description・トップページ正本・sitemap・Search Console）。awa・religion・cpgをprivate *-vaultへPRし、Actions同期・デプロイ・公開URL確認まで行うとき、pushせず同期・ビルド確認だけ行うとき、公開サイトが検索エンジンに検索されやすくするときに使う。gardenへの直接pushはしない。
---
# vault-publish（現行運用）

正本はprivateの `*-vault`。公開側 `*-garden` はActions同期先であり、通常作業で直接編集・直接pushしない。旧Windows直接push手順は `references/legacy-windows-direct-push.md` に退避済みで、現行手順として使わない。

## 現行フロー
1. 対象Vaultと変更範囲を確定し、リモートmainとの差分、索引・README、同期whitelist、workflow `paths`、ビルダーignoreを照合する。監査は `vault_operations/scripts/audit_publication.py` と `audit_links.py` を使う。
2. トピックブランチ `feature/<作業名>` を作り、対象ファイルを明示して追加する。`git add -A` は使わない。
3. PRを作成し、pr-check（Mermaid、BOM、`.md`付きwikilink等）を確認する。
4. マージ後、同期・デプロイの成否をActionsで確認し、公開URLで実物を確認する。マージ成功を公開完了と言わない。
5. Push・公開の安全判断は `vault_push_safety` を正本とする。

## sync-onlyプレビュー
pushせず確認する場合は、各Vaultの `_work/_sync_to_quartz*.py` をdry-runまたはローカル出力先で実行し、Quartzビルドとリンク・Mermaid監査だけ行う。contentミラー先はリポジトリの`.gitignore`に一致させない。日本語ファイル名はUTF-8で255バイト以内か確認する。

## 公開範囲の注意
- 新規トップレベルフォルダは同期スクリプトのwhitelistとworkflow `paths` の両方へ追加しないと静かに欠落する。
- cpg `sources/` はテキストエビデンス（MD・HTML）のみ公開対象。バイナリとツール副産物は公開しない。
- awa・religionの `CHANGELOG_FactCheck.md` も公開対象方針だが、実際の公開は同期・デプロイ・公開URL確認後である。
- Mermaidフェンス内の `%%` はQuartzで図を壊すため使わない。詳細は `mermaid-hygiene`。

## 公開サイトのSEO

診断はトップページと代表ノートを実取得し、次の項目を表で確認する。推測で設定を書かず、Quartzの公式ドキュメントまたはコードで仕様を確認してから変更する。

| 項目 | 確認・対処 |
|---|---|
| インデックス | `site:` 検索等、公開手段で確認できる範囲で調べる。Search Consoleの実数とは区別する |
| sitemap.xml／RSS | Quartz生成物の有無とURL数・lastmodを確認する |
| meta description／OGP | QuartzのDescriptionプラグインはfrontmatter `description` があればそれを使い、なければ本文から自動生成する。自動生成は画像説明文や留保文から始まることがあるため、専門ノートには `description` を付ける |
| title | `pageTitleSuffix` が空だとノート名のみになり、検索結果で出所が分かりにくい。設定はgarden側Quartz設定にあり、vaultからは変更できない |
| canonical／構造化データ | Quartz標準では付かない。必要ならgarden側の改修として切り分ける |
| robots.txt | GitHub Pagesのプロジェクトサイト（`/<repo>/` 配下）のrobots.txtは検索エンジンに読まれず、効くのはドメイン直下のみ。cpg（Cloudflare Pages）はこの制約がなく、ドメイン直下に置ける |
| トップページ | 正本はvault側に置く（例: `_work/seo/index.md` を同期スクリプトのMIRROR_FILESへ登録し、garden側 `content/index.md` へ上書きする）。garden側にのみ正本があるとvaultから更新できず、収録件数等の表記が古くなる。説明文と件数は実測の概数で書き、サイトの評価・留保を歪めない |

### description付与の手順

- 抽出は本文の要旨・冒頭文から行い、新たな事実の主張を作らない。数値・固有名詞を変えず、留保・両論併記・未確認の限定を落として断定化しない。留保文・表の断片・見出しの羅列から始まる抽出は品質不良として直す。
- 一括適用はdry-run既定のスクリプトで行い、候補件数・候補なし件数を先に実測する。全対象をバックアップし、適用後はサンプルで品質確認、frontmatter構文とBOMを全件検証する（`bulk_edit_safety`）。
- 候補なしのノートは本文を確認して手作業で付けるか、付けられない理由を記録する。
- 新規ノート作成時にも `description` を付ける運用にすると、後追いの一括適用が不要になる。

### 本人作業との切り分け

- Google Search Console登録とsitemap送信、Bing Webmaster Tools登録は本人のアカウント作業。URLプレフィックス型でサイトURLを登録し、所有権確認の方式（HTMLファイルはgarden側追加、Analytics連携は既存タグで確認できる場合がある）とsitemap URLを手順として提示する。
- garden側Quartz設定（`pageTitleSuffix`、OGP画像生成等）の変更、カスタムドメイン設定もvault側作業とは分けて提案する。
- 資料（エビデンス）ページも検索対象になる。専門ノートより上位に出る場合は、資料ページのnoindex化を判断材料として提示する（実施は本人判断）。
