---
name: vault-publish
description: Vault公開の現行手順とsync-onlyプレビュー。awa・religion・cpgをprivate *-vaultへPRし、Actions同期・デプロイ・公開URL確認まで行うとき、またはpushせず同期・ビルド確認だけ行うときに使う。gardenへの直接pushはしない。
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
