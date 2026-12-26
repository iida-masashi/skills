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
| title | `pageTitleSuffix` が空だとノート名のみになり、検索結果で出所が分かりにくい。設定はgarden側Quartz設定にありvaultからは変更できないため、変更はgarden側設定のみを対象とする例外作業として本人指示を受けて行う（content/配下は触らない）。トップページのfrontmatter titleがサイト名と同一だとtitleが重複するので、トップ正本側のtitleも合わせて確認する |
| canonical／構造化データ | Quartz標準では付かない。必要ならgarden側の改修として切り分ける |
| robots.txt | GitHub Pagesのプロジェクトサイト（`/<repo>/` 配下）のrobots.txtは検索エンジンに読まれず、効くのはドメイン直下のみ。cpg（Cloudflare Pages）はこの制約がなく、ドメイン直下に置ける |
| トップページ | 正本はvault側に置く（例: `_work/seo/index.md` を同期スクリプトのMIRROR_FILESへ登録し、garden側 `content/index.md` へ上書きする）。garden側にのみ正本があるとvaultから更新できず、収録件数等の表記が古くなる。説明文と件数は実測の概数で書き、サイトの評価・留保を歪めない |

### description付与の手順

- 抽出は本文の要旨・冒頭文から行い、新たな事実の主張を作らない。数値・固有名詞を変えず、留保・両論併記・未確認の限定を落として断定化しない。留保文・表の断片・見出しの羅列から始まる抽出は品質不良として直す。
- 抽出ガード：要旨calloutを最優先し、warning等のcallout・出典リスト行・導入文・ラベル行・留保のみの文を除外する。wikilink・URL・太字記号を除去し、文単位で最大160字程度まで保持する。留保のない強い断定文（唯一・証明・確定・独占・真実等を含み、説・主張・未確認・仮説等の留保語がない文）は、評価が割れる主題では除外する。
- 一括適用はdry-run既定のスクリプトで行い、候補件数・候補なし件数を先に実測する。全対象をバックアップし、適用後はサンプルで品質確認、frontmatter構文とBOMを全件検証する（`bulk_edit_safety`）。
- 候補なしのノートは本文を確認して手作業で付けるか、付けられない理由を記録する。
- 新規ノート作成時にも `description` を付ける運用にすると、後追いの一括適用が不要になる。

### Search Console所有権確認とsitemap送信

- プロパティはURLプレフィックス型で登録する。所有権確認はHTMLファイル方式を標準とする（awa-gardenの既存カスタムプラグイン `GoogleVerification` がファイル方式のため、他サイトも同じ方式に揃える）。確認ファイル名はアカウント単位で共通になることがある。既存の旧トークンのファイルは、別アカウントの確認を壊さないよう保持したまま新トークンを追加出力する。
- Analytics連携での確認は、トラッキングコードがホームページに見つからないと失敗する。失敗したらHTMLファイル方式に切り替える。
- トップページ正本（`_work/seo/index.md`）を同期対象にする場合は、同期スクリプトのMIRROR_FILES登録とworkflow `paths` への `_work/seo/index.md` 追加をセットにする（pathsにないとトップ単独変更で同期が起動しない）。
- 確認完了後に各プロパティで `sitemap.xml` を送信する。送信直後のステータスが「取得できませんでした」でも、sitemap.xml自体が公開され正常なXMLとして取得できる場合は、Google側の取得・処理待ちの可能性があるため、ファイル公開を実取得で確認したうえで時間をおいて再確認する。ファイル未設置と決めつけない。
- 誤って作られたプロパティ（sitemap URLをプロパティにしたもの、所有できないドメインプロパティ等）は、本人の指示で削除する。削除対象と残す対象を明示してから実行する。
- IP制限がかかっているサイト（cpg-vault.pages.dev等）はGoogleクローラーも確認ファイル・sitemapにアクセスできず所有権確認が通らない。制限解除は本人判断とし、現状維持と決めた場合は再提案しない（cpgは2026-12-26に現状維持を本人が決定）。

### Search Console接続の制約と再提案しない事項（2026-12-26実測・本人決定）

- 公式Search Console APIの直接接続は現行のSecure Vaultでは扱えない。OAuthの認可・トークンエンドポイントが複数ドメインにまたがり、サービスアカウントは署名方式のため接続が拒否される。鍵JSONを通常ファイルに置く方法は採用しない。
- Ryze AIは有料で使いにくいと本人が判断。Rankifyはドメイン直下を読みに行くためGitHub Pagesプロジェクトサイトのサブパス配下と相性が悪く、本人がやめると決定した。いずれも再提案しない。
- 日本語で使えるSEOコネクターは確認できていない。Search Consoleのブラウザ確認か、CSVエクスポートを渡してもらっての分析を正本とする。

### 本人作業との切り分け

- Search Consoleのログイン・2段階認証は本人の操作が要る。プロパティ追加・所有権確認実行・sitemap送信・誤プロパティ削除は、本人の指示があればブラウザで代行できる。
- Bing Webmaster Tools登録、カスタムドメイン設定はvault側作業とは分けて提案する。
- 資料（エビデンス）ページも検索対象になる。専門ノートより上位に出る場合は、資料ページのnoindex化を判断材料として提示する（実施は本人判断）。
