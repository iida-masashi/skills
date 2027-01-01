---
name: vault-publish
description: Vault公開の現行手順、sync-onlyプレビュー、公開サイトのSEO（description・トップページ正本・sitemap・Search Console・canonical・資料noindex）、サイト内検索高速化（資料のcontentIndex除外）、フォルダ概要ページ（案D）、旧URLリダイレクト、カスタムドメインとDNS変更（Value Domain）、被リンク紹介投稿。awa・religion・cpgをprivate *-vaultへPRし、Actions同期・デプロイ・公開URL確認まで行うとき、pushせず同期・ビルド確認だけ行うとき、公開サイトが検索エンジンに検索されやすくするとき、サブドメインやDNSレコードを変更するときに使う。gardenへの直接pushはしない。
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
| canonical／構造化データ | Quartz標準では付かない。garden側 `quartz/components/Head.tsx` の改修で出力する（2026-12-27にreligion-garden・awa-gardenへ実施済み）。canonicalは各ページの正規URL（トップ・フォルダページは末尾スラッシュ形、404は除外、URLエンコード済み）。JSON-LDはトップ=WebSite、フォルダ／タグ=CollectionPage、その他=Articleとし、タイトル・description・URL・更新日時等の実データのみを使う（著者・日付を捏造しない）。content/配下は触らない例外作業として本人指示を受けて行い、PR→マージ→デプロイ→公開URL実物確認まで行う |
| robots.txt | GitHub Pagesのプロジェクトサイト（`/<repo>/` 配下）のrobots.txtは検索エンジンに読まれず、効くのはドメイン直下のみ。cpg（Cloudflare Pages）はこの制約がなく、ドメイン直下に置ける |
| カスタムドメイン | 保有ドメインのサブドメインを使う（2026-12-27にreligion.neetbsd.org／awa.neetbsd.org／cpg.neetbsd.orgへ実施）。着手前にDNS現状を確認する（NS・MX等の既存レコード、候補サブドメインが未使用か。公開DNSのDoH等で実測し、推測で空きとしない）。順序は、GitHub Pages・Cloudflare Pages側へ先にカスタムドメインを登録し、次にDNSへCNAMEを追加し（DNS先行はCloudflareで522、Pages先行のみは到達不能の恐れがあるため同一セッションで続けて行う）、証明書発行後にEnforce HTTPSを有効化し、最後に `quartz.config.ts` のbaseUrlを新ドメインへ変更してPR→マージ→デプロイする。GitHub Pagesがworkflow方式（Actionsデプロイ）の場合はCNAMEファイルは不要で、リポジトリのPages設定へ登録する。baseUrlだけ先に変えるとsitemap・canonicalが未解決ドメインを指す。旧URLは新ドメインへリダイレクトされる。既存MX等のDNSレコードは変更しない。Search Consoleは新プロパティ追加・所有権確認・sitemap再送信が別途必要。DNS操作の詳細は下記「DNS変更」参照 |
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

### DNS変更（Value Domain）

- neetbsd.orgのDNS管理はValue Domain。変更前に現状を実測し、追加するレコードだけを足す。既存MX（Google Workspace向け）・NS・SOAは変更しない。
- Value Domain APIは無料で、Bearerトークン認証、エンドポイントは `https://api.value-domain.com/v1`。カスタム接続コネクター構築済みで、操作手順と制約の正本は `~/workspace/custom-connectors/custom.value-domain/CONNECTOR.md`。
- DNS更新（PUT）は差分ではなく全レコード上書きのため、必ず現行レコードを取得してからマージして書き戻す。1行落とすとMX等も消える。
- このVMからのAPI呼び出しはImunify360のbot保護で403遮断される場合がある（2026-12-27実測。APIキーの問題ではなく送信元IPのグレーリスト）。遮断時はリトライせず、ブラウザでコントロールパネルから手動追加するか、プロバイダへIPホワイトリスト登録を依頼する。手動追加はドメイン管理→DNS設定→レコード編集で対象行だけを追加して保存する。
- 追加後は公開DNS（DoH等）でCNAME解決と既存MXの残存を実測確認する。

### 被リンク紹介の投稿

- 文案は先に作成し、リンク先URL・数値の実測時点・留保表現（awaは少数説・直接証明なし・査読付き支持未確認）を確認してから投稿する。投稿時に留保を落としたり誇張したりしない。
- note.comは非公式note-mcp経由で投稿できる（書き込みは都度本人確認）。Xは接続済みコネクターがなく、ブラウザでログインして投稿する経路になる。旧URLで投稿してもカスタムドメインへリダイレクトされる。
- 投稿後は投稿URLと日時を記録する。

### Search Console接続の制約と再提案しない事項（2026-12-26実測・本人決定）

- 公式Search Console APIの直接接続は現行のSecure Vaultでは扱えない。OAuthの認可・トークンエンドポイントが複数ドメインにまたがり、サービスアカウントは署名方式のため接続が拒否される。鍵JSONを通常ファイルに置く方法は採用しない。
- Ryze AIは有料で使いにくいと本人が判断。Rankifyはドメイン直下を読みに行くためGitHub Pagesプロジェクトサイトのサブパス配下と相性が悪く、本人がやめると決定し、2026-12-27に接続解除完了を確認済み。いずれも再提案しない。
- Bing Webmaster Toolsは本人が2026-12-27に使うのをやめると決定。再提案しない。
- 日本語で使えるSEOコネクターは確認できていない。Search Consoleのブラウザ確認か、CSVエクスポートを渡してもらっての分析を正本とする。

### 本人作業との切り分け

- Search Consoleのログイン・2段階認証は本人の操作が要る。プロパティ追加・所有権確認実行・sitemap送信・誤プロパティ削除は、本人の指示があればブラウザで代行できる。
- カスタムドメイン設定はvault側作業とは分けて提案する。Bing Webmaster Toolsは中止決定済みのため提案しない。
- 資料（エビデンス）ページのnoindex化は2026-12-27に本人指示で3サイト共通実施済み。実装はgarden／cpg側Quartzコードのパス判定で行う（frontmatter一括付与はしない）：`quartz/components/Head.tsx` でslugが資料プレフィックス（religion・awaは `資料/`、cpgは `sources/`）で始まるページに `<meta name="robots" content="noindex, follow">` を出力し、`quartz/plugins/emitters/contentIndex.tsx` のsitemap・RSS生成から同プレフィックスを除外する。contentIndex.json（サイト内検索・Explorer・Graph）からは資料エントリ自体を除外する（下記「検索高速化」案B、2026-12-27本人判断「資料はみなくてよい」）。資料ページ自体は公開されたまま直リンクと専門ノートのリンクから読める。専門ノート・トップ・ハブ・索引にnoindexが付かないことを公開URLで実物確認する。cpgはIP制限のため実装とデプロイsuccessまでの確認とし、実物確認できない旨を明記する。

## Deploy高速化（2026-12-27本人指示）

Quartzビルドの高速化は、cpgで実績のあるparseキャッシュ方式に揃える。独自方式にしない。

| 項目 | 方式（cpg正本） |
|---|---|
| parseキャッシュ | 自作 `--parse-cache`（コンテンツハッシュで変換済みASTを復元。変更のないファイルは再変換しない）。actions/cacheのrestore／saveで引き継ぎ、キーはコード／設定ハッシュ＋commit SHA、restore-keys前方一致 |
| concurrency | 1（parseキャッシュ対応経路） |
| npmキャッシュ | setup-nodeに `cache: npm` |
| 古いラン取消 | concurrency `cancel-in-progress: true`（最新mainだけをビルドする） |

- 実測（2026-12-27）: cpgは入力約7,800件でデプロイ約2分。キャッシュなしのreligion／awa gardenは約5〜8分。差の主因は全件再変換である。
- garden側Quartzコードへの移植は、content/配下を触らない例外作業として本人指示を受けて行う。1回目はキャッシュなしで遅く、2回目以降が本番のため、成否と所要時間は2回目で測る。
- 資料ページを原典のまま配る方式（cpg `sources/` 型）はURL・検索・被リンクの仕様変更を伴うため、高速化とは分けて本人判断を仰ぐ。
- 並行化はジョブ分割ではなく同一ジョブ内の並行ステップで行い、checkoutは浅い取得にする（2026-12-31に3Vaultで採用）。cpgのcontentIndexには `sources/` 除外を入れる。単回実測では短縮効果が小さくBuild変動が支配的なため、効果は複数runの中央値・範囲で判定し、単回で高速化したと断定しない。
- emit側の高速化は段階を分ける：Phase 0（emitterごとの所要時間計測ログ）、Phase 1（逆引きMap化・上位N件の1回化・非破壊ソート・決定的id等のメモ化）、Phase 2（emitキャッシュ設計）。差分emitは不採用、描画並列化には触れない、資料raw配信は現状維持（2026-12-31本人決定）。Phase 2はPhase 0計測の蓄積後に判断する。
- Quartzコード自体を変更した直後のBuildは、parseキャッシュ無効化で全件再parseとなり過去範囲を大きく超えることがある（religion 772秒→次回131秒）。初回Buildの遅さを恒常的な遅化と判定せず、次回以降のrunで測る。等価性テスト（出力一致）と構文検査を通してから適用し、適用主体・適用済みファイルは実測で確認する（並行作業が先に適用していることがある）。

## 検索高速化：資料をcontentIndexから外す（2026-12-27案B、religion・awa実施済み）

サイト内検索が遅いときは、まず公開 `static/contentIndex.json` の件数・展開後／gzip容量と、資料エントリの件数・文字数シェアを実測する。sitemap・RSS・noindexの除外はサイト内検索には効かない（2026-12-27実測：religion資料4,270件・約7,070万字で全体の86.6%、awa資料4,551件・約7,650万字で86.1%）。

- 対処は案B：`quartz/plugins/emitters/contentIndex.tsx` で資料プレフィックス（religion・awaは `資料/`）のエントリ自体をcontentIndex.jsonから除外する。本文だけ空にする方式は、エントリ数とExplorer／Graphの資料ノードが残る。
- 副作用を本人判断として明記する：Explorerの資料ツリーとGraphの資料ノードも消える。資料ページ自体は公開のままで、到達経路は専門ノートのリンクと直リンクになる。
- cpgは `sources/` 本文を捨てる既存方式があり、religion・awaへ移植されていなかったことが原因だった。3サイトで方式が揃っているかを確認する。
- 検証は公開URL実測で行う：contentIndexの総件数、資料エントリ0件、展開後／gzip容量、資料ページ直リンク200、専門ノート検索。実測例（2026-12-27）：religion 5,004件・gzip31.6MB→851件・gzip4.1MB、awa 1,456件・gzip6.4MB。ブラウザでの検索体感は別途確認する。

## フォルダ概要ページ（案D、2026-12-27にreligion・cpg・awa実施済み）

フォルダURLで一覧だけが表示される問題は、Vault内に `index.md` を量産せず案Dで解く。概要文の正本をVault側 `_work/folder_overviews/<フォルダパス>.md` に置き、同期スクリプトがfrontmatterから一覧表を自動生成してgarden側 `content/<フォルダ>/index.md` を書き出す。garden側は `quartz/components/pages/FolderContent.tsx` でfrontmatter `folderTable: true` のとき標準PageListを止める（content/配下を触らない例外作業として本人指示を受けて行う）。

- **作成対象は、専門ノートが配下合計（再帰）で5件以上あるフォルダすべて（2026-12-27本人指示）。** 直下件数ではなく配下合計で判定する（生成処理の `{{count}}` も配下合計であり、直下0件でも配下に集まる中間フォルダを含む）。専門ノートの範囲はVaultごとに定める（religionは `01_宗教・宗派研究/` 配下、cpgは同期対象トップフォルダ配下、awaは `学術基盤/`・`式内社/`・`理論・研究/` 配下。いずれも `index.md` を除き、資料・`sources/`・`templates/`・`_work/` は数えない）。新規フォルダ作成・分類分け・ノート追加で5件以上になったフォルダは、その作業の中で概要文を作成する。5件未満で既に概要があるフォルダは削除しない。判定・作成漏れは、専門ノート範囲の全フォルダを配下合計で数え、既存概要文と突き合わせて実測する。
- 全フォルダに直接 `index.md` を置く案は、専門ノート件数・カタログ・ポータル・README・Vault MCP索引に波及するため採らない。案Dは `_work/` 配下が正本のため件数に波及しないことを実測確認する。
- 概要文は収録範囲・系統分け・件数・入口リンクのみとし、判定は既存総覧へリンクして重複させない。評価留保（awaの少数説等）は概要文にも明記する。
- 一覧表の列はフォルダ種別とfrontmatter充足率を実測して選ぶ（例：religionは名称・分類・confidence・検証日・要旨、cpgは名称・分類・最終検証日、awaは名称・分類・confidence・要旨）。充足率の低い列を並べない。
- 120件超の上位フォルダはサブフォルダ別件数表のみとし、一覧表を出さない。
- 生成indexは検索・Explorer・Graph・sitemapに入る（対象フォルダ数分の増加）。旧フォルダURLリダイレクト対応表への影響がないことを確認する。
- 概要文だけの変更は同期workflowの `paths`（`_work/**` 除外）で起動しない。CHANGELOG追記とセットで変更する運用を同期スクリプト内コメントに明記する。
- **概要文正本の冒頭記録は一括用語置換の対象から構造部分を保護する（2026-12-30事故）。** 内部用語是正で構造キー `folderTable: true` が裸の日本語行に置換されYAMLが壊れ（awa 182件・religion 92件・cpg 89件、計363件）、awa公開側デプロイが初回失敗した。一括置換では構造キー・キー名、リンク先、URL、コードフェンス内を機械的に除外して値だけを置換し、置換後に全対象の冒頭記録をYAMLとしてパースする機械走査で失敗0件を確認する（正本は `vault_operations` 絶対ルール節）。是正が概要文だけに及ぶ場合は同期workflowが起動しないため、是正PRのマージ後に手動dispatchで同期し、デプロイ成功と公開URLの実物確認まで行う（2026-12-30は是正PR #53→手動同期→デプロイ成功で復旧）。
- 実績（2026-12-27）：religion25フォルダ（vault PR #75、garden PR #22）、cpgトップ19フォルダ（PR #201、IP制限で表示実物確認は未確認）、awa50フォルダ（vault PR #35、garden PR #30、テキスト取得403で表示実物確認は未確認）。表示確認ができない場合はデプロイsuccessとgarden content実測で代替し、未確認と明記する。同日に5件以上ルールを適用し、配下合計5件以上で概要がなかったreligion73件・cpg68件・awa79件へ概要文を追加した（ローカル変更。Push・公開確認は別状態として報告する）。

## フォルダ改名・移動時の旧URL対策（2026-12-27 religion実施済み）

- ファイル単位は旧パスaliasをfrontmatterへ付けてリダイレクトする（religion実績967件）。フォルダ単位は同期スクリプト内の旧フォルダ対応表（religion実績108件）へ追記し、emitterがmeta refreshページを生成する。
- 今後フォルダ改名・移動した場合は、旧パスaliasと旧フォルダ対応表の両方への追記を完了条件に含める。公開後に旧URLを抽出して200・新パス遷移を実物確認する。
- 同期スクリプトには孤児content削除（Vault側に対応ファイルがないcontent/配下の削除）を入れ、改名で旧ツリーが公開サイトに残留しないようにする（3Vault実施済み）。
- **旧パスaliasはQuartz shortest解決を壊す（2026-12-30根本原因確定）。** CrawlLinksの `markdownLinkResolution: "shortest"` は、basenameが一致するslugが `ctx.allSlugs` にちょうど1件のときだけ解決し、2件以上ではルート絶対パス（`/basename`）へフォールバックして404になる。FrontMatterプラグインはalias slugも `allSlugs` へ入れるため、旧フルパスalias（basenameが現行と同じ。`vault_move.py` が付与）があるノートはbasename slugが2件になる。alias追加はparse中に行われるため、リンク元とリンク先のparse順で壊れたり壊れなかったりする（awa都市伝説・偽書で43箇所404、Vault内リンク切れ0件）。再発防止は同期時sanitizeの `expand_ambiguous_basename_links`（`sanitize_quartz_content.py`、3Vault共通）で、該当basename wikilinkだけをcontent側でフルパス化する。Vault側はbasename原則のまま変えない。残存規模は `audit_links.py` の `quartz_shortest_risk` で実測する。garden側で直す場合はFrontMatterのalias slug登録かtransformLinkの同名時優先順位の変更が候補だが、同期時展開で足りるため未実施。

## 絶対ルール：公開ページに内部用語・システム処理を書かない（2026-12-30本人指示）

公開サイトの読者向けページ（専門ノート・フォルダ概要・トップページ・README・CHANGELOG・資料冒頭注記）に、Obsidian、Quartz、Vault、wikilink、frontmatter、alias、MCP、convMD、同期スクリプト、デプロイ、Push等の内部用語・システム処理を記載しない。出典の原典URL・取得日・取得経路・水準は一般表現で残す。詳細な言い換えの型と例外（主題が技術そのものの場合、表示されない構造部分）は `vault_operations` の絶対ルール節を正本とする。公開前監査では公開範囲を対象語で走査する。

## 2027-01-01追加（画像表示・クレジット・連絡先）

- **画像埋め込みの公開表示を実物確認する。** 変換処理が画像埋め込み記法を壊れたリンクとして平文化すると、公開ページに画像ではなく文字列が表示される（2027-01-01天書紀対照36件）。変換処理は画像埋め込みを平文化の対象外とし、テストで保持を確認する。同種の埋め込みが他ファイルにもある場合は件数とファイルを列挙し、公開反映後に表示を実物確認する。画像は提供元への外部参照を基本とし、各画像の説明文に所蔵・提供元・改変の有無を明記する。
- **クレジット指定がある画像は提示どおり掲載する。** 所蔵者・提供元が指定するクレジット（書名・所蔵・出典・DOI等）を入れれば利用できる画像は、クレジットを一字も変えずに全件へ入れ、冒頭表にも明記する（2027-01-01神別本紀56コマ）。利用条件が未確認の画像は掲載せず、未掲載の理由を明記する。
- **awa・religionのトップページ下部に連絡先を表示する（2027-01-01本人指示）。** 連絡先は kurt@neetbsd.org。トップページ正本の末尾に節を置き、公開後に下部の表示を実物確認する。
