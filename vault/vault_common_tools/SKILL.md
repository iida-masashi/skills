---
name: vault_common_tools
description: 3Vault共通の反復操作ツール登録簿。CHANGELOG追記（append_changelog.py）、ノート・フォルダの移動／改名（vault_move.py）、統合時のalias保持とリンク付け替え（vault_merge_links.py）、件数再実測（vault_count.py）、Vault MCPの1コマンド入口（vault_mcp_call.py）など、繰り返し使う一時スクリプトを共通ツールとして固定し、新規の一時スクリプトを書く前に同等ツールがないか確認するときに使う。
---
# Vault共通ツール（awa／religion／cpg）

3Vaultで繰り返し使う一時スクリプトを、共通ツールとして固定する場所。
一時スクリプト（例：`/tmp/append_cl.py`）を新規に書く前に、ここに同等ツールがないか確認する。

## append_changelog.py（CHANGELOG_FactCheck.md への追記）

改訂履歴・作業記録は本文に置かず、各Vaultルートの `CHANGELOG_FactCheck.md` に集約する。
その追記は手書きの `open(..., "a")` や一時スクリプトではなく、このツールで行う。

```bash
python3 ~/workspace/skills/vault/vault_common_tools/scripts/append_changelog.py \
  --vault awa \
  --title "作業タイトル" \
  --entry-id "unique-work-id-2026-12-20" \
  --body-file /tmp/entry_body.md
```

- `--vault awa|religion|cpg`（既定パス `~/workspace/<vault>-vault/CHANGELOG_FactCheck.md`。
  環境変数 `AWA_VAULT`／`RELIGION_VAULT`／`CPG_VAULT` または `--vault-root` で上書き可能）
  または `--changelog <path>` で対象を指定する。
- 本文は `--body-file`／`--stdin`／`--body` のいずれか。見出しは
  `### YYYY-MM-DD: <title>` を自動付与する（`--date` 省略時は Asia/Tokyo の当日）。
- `--entry-id` に一意な作業IDを渡すと、再実行しても二重追記されない（冪等）。
  IDがなくても、同一見出し・同一本文は重複として no-op になる。
- まず `--dry-run`（必要なら `--diff`）で確認してから実行する。
- BOMなしUTF-8で書き、既存の改行形式（LF／CRLF）を尊重する。
  書き込みは一時ファイル＋ `os.replace` の原子的な置換で、
  準備中に元ファイルが変わっていたら中止して元を変更しない。
- 新しいエントリを冒頭側（最初の日付見出しの前）に入れたい場合は `--position top`。
  既定は末尾への追記（`--position append`）。

## vault_move.py（移動・改名：計画ファイル方式）

2026-12-29の再編で量産された移動スクリプト（`rename_shosai.py`、各作業の
`moves.json` 生成処理）を一般化したもの。配置の判断は人が計画JSONに書き、
機械的で壊れやすい部分（衝突確認、バックアップ、旧パスalias、参照置換、
フォルダ概要追随）だけをツールが行う。

```bash
# 計画の検証だけ（dry-run既定。何も書かない）
python3 ~/workspace/skills/vault/vault_common_tools/scripts/vault_move.py \
  --vault awa --plan moves.json --json
# 実行（バックアップ先必須）
python3 ~/workspace/skills/vault/vault_common_tools/scripts/vault_move.py \
  --vault awa --plan moves.json --apply \
  --backup-dir ~/workspace/<作業>/backup --also-move-overview --json
# 接尾辞スキャンで計画を提案（rename_shosai方式。提案のみ、適用は--planで）
python3 ~/workspace/skills/vault/vault_common_tools/scripts/vault_move.py \
  --vault awa --scan-suffix _詳細 --fallback-suffix _各論 --write-plan plan.json
```

- 計画は `{"旧パス": "新パス"}`（moves.json互換）か
  `[{"old": ..., "new": ..., "reason": ...}]`。パスはVault相対。
- 検証：送信元実在、宛先の衝突、重複、入れ子・重複移動、Vault外への脱出。
  問題があれば何も書かず終了コード2。
- 移動した全ノートに旧フルパス（`.md`なし）をfrontmatter `aliases` へ追加し
  旧URLリダイレクトを保持する。既存aliasは書き換えない。なお旧パスaliasは
  basenameが現行と同じためQuartz shortest解決を壊し、basename wikilinkが
  公開側でルート404になり得る（2026-12-30確定）。これは同期時sanitizeの
  `expand_ambiguous_basename_links`（vault-publish）がcontent側でフルパス化
  して防ぐので、Vault側のリンクをフルパスへ書き換えて回さない。
- 参照置換はwikilink形式とフルパス言及のみ。frontmatterのalias行（リダイレクト
  そのもの）と `CHANGELOG_FactCheck.md`（履歴）は書き換えない。
  地の文の裸の旧題名置換は誤検出リスクがあるため `--replace-plain` 明示時のみ。
- 接尾辞スキャン：同名の本体ノート（`<base>.md`）が並ぶ場合は接尾辞を外すと
  フォルダページと本体ノートの公開URLが衝突するため `--fallback-suffix`
  （既定 `_各論`）へ置換し、並ばない場合だけ外す。判定理由は計画の `reason` に残る。
- 目次・索引・README件数の追随は自動化しない（どこに何を書くかは判断）。
  移動後に `vault_count.py` で再実測し、`audit_links.py` で検証する。
- 数千件規模の改名でも参照置換が全行×全ペア走査にならないよう、
  `_vault_common.replace_outside_aliases` は候補ペアを事前に絞り込む
  （2026-12-30、資料ファイル名2,107件改名で追加。実Vault不変更テスト付き）。
  旧URL転送設定（alias行）は置換対象外のまま保持される。
- 資料ファイル名の内部用語改名の規則（2026-12-30実績：対象2,108件中
  2,107件改名、主題用法1件保持。表示文の一般化だけではファイル名と
  URLに内部用語が残るため、ファイル名自体を改名し旧URL転送を保持する）:
  - `parallel_`・`firecrawl_` 等の取得経路接頭辞は除去する
    （例：`parallel_awa_evidence_…` → `awa_evidence_…`）。
  - `_convMD_`・`_Firecrawl_` 等の中間要素は `_` へ置き換え、
    末尾の `_convMD`・`_parallel` 等は除去する
    （例：`src_…_convMD_2026-12-29` → `src_…_2026-12-29`）。
  - 意味を保つ必要がある要素は一般表現へ置き換える
    （`_Parallel経由` → `_Web取得経由`、`_convMD未取得` 等 →
    `_保存ツール未取得` 等、`Vault内` → `サイト内`）。
  - 新名が既存の同名ファイルと衝突する場合は `_再確認` を付加して
    同名競合を回避する（2026-12-30 cpgで3件）。上書きや統合で
    衝突を解消しない。
  - 主題用法は保持する。内部用語の文字列を含んでも主題そのもの
    （例：「Unparalleled」を含むファイル名）であれば改名せず、
    保持した件数と理由を報告に残す。
  - 略記形の旧名言及も是正対象とする。専門ノート本文に略記形で
    残った旧ファイル名への言及は、正式な旧題名の付け替えだけでは
    残るため、略記形も含めて残存を走査し是正する
    （2026-12-30 awa専門ノート1ファイルで3件）。
  - 改名した全件に旧パス転送設定（alias）を保持し、その実在を
    件数で確認する。リンク追随は相互リンク・フルパス言及・素の
    旧題名言及まで行い、履歴ファイル（CHANGELOG）は書き換えない。
    適用前にdry-runで問題0件を確認し、適用後にリンク監査で
    本作業起因の新規問題0件と、ファイル名の内部用語残存が
    主題用法のみであることを実測する。

## vault_merge_links.py（統合の機械部分：alias保持とリンク付け替え）

統合で何を残すかは判断であり手作業のまま。機械部分だけを固定する。

```bash
python3 ~/workspace/skills/vault/vault_common_tools/scripts/vault_merge_links.py \
  --vault awa --target "理論・研究/.../統合先.md" \
  --from-file ~/workspace/<作業>/backup/.../統合元.md --json          # dry-run
python3 ~/workspace/skills/vault/vault_common_tools/scripts/vault_merge_links.py \
  --vault awa --target "理論・研究/.../統合先.md" --old-title 旧題名 \
  --apply --backup-dir ~/workspace/<作業>/backup --json
```

- 旧題名・旧パス・統合元の既存aliasを統合先の `aliases` へ追加する
  （既存aliasは保持。`--from-file` はバックアップした統合元から題名とaliasを回収）。
- `[[旧題名]]`／`[[旧題名|表示]]`／`[[旧題名#節]]` を表示・節を保って
  `[[統合先...]]` へ付け替える。alias行とCHANGELOGは書き換えない。
- 統合元のファイル自体は削除しない。dry-run確認後に人が削除／スタブ化を決める。

## vault_count.py（件数再実測：読み取り専用）

並行作業でREADME・ポータル・SEO索引の件数表記はすぐずれる。報告・Push直前に
再実測し、印刷済み件数と突き合わせるための読み取り専用ツール。

```bash
python3 ~/workspace/skills/vault/vault_common_tools/scripts/vault_count.py \
  --vault awa --scope 学術基盤 --scope 式内社 --scope 理論・研究 --scope 資料 \
  --mention-file README.md --json
```

- スコープごとに再帰・直下・子フォルダ別内訳を出し、除外ディレクトリ
  （既定 `.git`・`.obsidian`・`_work`・`templates`）を報告に明記する。
  除外条件が違う数値を比較しない。
- `--mention-file` の「N件」表記を全件列挙する。表記自体の書き換えはしない
  （数字の盲目置換は無関係な数値を壊すため、突き合わせは人が行う）。

## 共通化の原則

- Vault固有のパス・作業ディレクトリ・本文をハードコードしない。引数と環境変数で受ける。
- dry-run既定（変更系は `--apply` 明示時のみ書き込む）、対象範囲明示、機械可読出力
  （`--json`、各項目に `reason`）、重複防止、原子的な書き込み、エラー時に元ファイルを
  変更しないことを必須とする。変更系は `--apply` 時にバックアップ先を必須とし、
  実Vaultを変更しないテスト（一時ミニVault＋dry-run前後ハッシュ照合）を `tests/` に残す。
- テストは実ファイルではなく一時コピーで行い、`tests/` に残す。
- ツールを追加したら、このファイルと README に使い方と移行方法を書く。

## vault_mcp_call.py（Vault MCPの1コマンド入口：読み取り専用）

MCPサーバーはエージェントのツール一覧に登録されていないため、stdioクライアントを自作せずこの入口を使う（2027-01-01追加。使われなかった主因への対策）。

```sh
~/workspace/vault-mcp-venv/bin/python ~/workspace/skills/vault/vault_common_tools/scripts/vault_mcp_call.py awa search "検索語" --scope core --limit 5
~/workspace/vault-mcp-venv/bin/python ~/workspace/skills/vault/vault_common_tools/scripts/vault_mcp_call.py religion neighbors "ノート名" --limit 10
~/workspace/vault-mcp-venv/bin/python ~/workspace/skills/vault/vault_common_tools/scripts/vault_mcp_call.py cpg status --no-refresh
```

- 引数は `<awa|religion|cpg> <search|outline|get_note|neighbors|backlinks|list_folder|facts|status|reindex> [検索語/パス]`、`--scope`・`--limit`・`--metric`・`--heading`・`--depth`・`--no-refresh`・`--full`・任意引数 `--args '<JSON>'`・`--timeout`（既定120秒）。
- venvのpythonで実行する（システムpythonには `mcp` がない）。Vaultルートは環境変数 `AWA_VAULT` 等、なければ `~/workspace/<vault>-vault`。
- 索引はツール呼び出し時に30秒スロットル付きで差分更新される。タイムアウト時は、代替を使ったことと検証範囲の限界を報告に明記する。
