---
name: context-compression-skill
description: Use before builds, test suites, installs, long logs, files over ~300 lines/20KB, notebooks, SQL/DataFrame/MCP output or wide searches, to filter output before it enters context without losing exit codes or failure evidence. 大量出力の圧縮。
---

# Context Compression Skill

ツール出力をコンテキストに入れる**前**に絞るリファレンス（常時適用の要約は `~/.claude/CLAUDE.md` / `~/.gemini/GEMINI.md`）。
**大原則**: 圧縮は成功パスの最適化。終了コード・失敗の証拠・判断に必要な文脈は削らない（§5）。

> ロックファイル・`.ipynb`・Minified の直接 Read、`limit` なしの巨大ファイル Read、除外なし再帰検索は Claude Code では `hook-guard.ps1` が機械的にブロックする。ここでは「ブロックされない範囲で何を絞るか」と代替手段を扱う。

## 1. コマンド出力

*   **静音化**: `npm install --quiet --no-progress`, `uv pip install -q`。`pip list` / `npm ls` は全件を避けパッケージ名で絞る。
*   **ロックファイルの版**: `uv tree --depth 1` / `npm ls <pkg>` / `grep -A3 '^name = "pkg"' uv.lock`。
*   **Git**: `git status -s`, `git log --oneline -n 5`, `git diff --stat` で全体像を掴んでからファイル単位で見る。
*   **テスト・リンター**: `pytest -q --tb=short --maxfail=3`（失敗一覧は `-rf`）。`ruff` / `eslint` / `tsc` は `--statistics` / `--quiet` を先行。

## 2. ログの蒸留（終了コードを保つ正規形）

長いコマンドはファイルへリダイレクトし、終了コードと末尾だけ取る。`cmd | tail` は tail の終了コードを返して失敗が exit 0 に見えるので使わない（使うなら `set -o pipefail;`）。
```bash
LOG=<scratchpad>/build.log; npm run build > "$LOG" 2>&1; ec=$?; tail -30 "$LOG"; echo "exit=$ec"
```
```powershell
npm run build *> $LOG; "exit=$LASTEXITCODE"; Get-Content $LOG -Tail 30
```
失敗時は `Error` / `Exception` / `FAILED` 周辺を context 付きで検索する。root cause は**最初の**エラーにあることが多いので、ログ先頭側も見る。

## 3. 大きいファイル・特殊ファイル

*   300行・20KB 以下は一括で読む（細切れ往復の方が高コスト）。
*   超える場合は、見出し・`def` / `class` / `function` を検索 → 対象を**関数・クラス単位で丸ごと**部分読み込み。数行の断片で止めない。
*   `.ipynb` はコードセルのみ（`jq '.cells[] | select(.cell_type=="code") | .source' nb.ipynb`）。Minified / `.map` は読まない。
*   3ファイル超の調査メモ（パス・行番号）は `<scratchpad>/notes.md` に退避する。

## 4. 構造化データ・外部ソース

*   **CLI / SQL**: `SELECT *` と罫線表を避け、必要列＋`LIMIT`（`jq -c`、`--json` + `--jq`）。大量なら先に `COUNT(*)`。
*   **`gh`**: 明示指示がない限り `--state open` のみ。一覧で `body` / `comments` 全文を出さず、`--jq` で1件1行に射影する。必要な案件だけ `gh issue view <num> --json comments --jq '.comments[-1]'`。
    ```powershell
    gh issue list --repo <owner/repo> --state open --json number,title,labels,comments,updatedAt --jq '.[] | "#\(.number) [\([.labels[].name] | join(","))] (comments:\(.comments | length), last:\(.comments[-1].author.login // "none")@\(.updatedAt[0:10])) \(.title)"'
    ```
*   **DataFrame**: `print(df)` 禁止。Polars は `schema` / `head(3)` / `tail(3)`、pandas は `dtypes` / `head(3)`。多列は `select` で絞ってから。
*   **MCP / API**: 初回は `limit` / `per_page` を 5〜10 件に絞る。

## 5. 委譲・Web・圧縮しない場面

*   **広域探索の委譲**: 1サブエージェント1タスク、出力形式と長さを指定して結論だけ受け取る。返ってきたパス・行番号・ID・関数名は Edit 前に実在確認する。レビュー・監査の**判定**は委譲せず自分で通読する。
*   **Web 調査**: 事実の確定は WebFetch で出典を直接読む（`web-search` スキル参照）。`gemini_parallel.py` は使わない。
*   **圧縮しない（丸ごと読む）**: ①コードレビュー・監査・バグ原因特定、②Edit の置換文字列作成、③事実・仕様の検証。
*   **安全弁**: 失敗時の次の1回はフィルタを緩めて再観測してよい。同一エラーの無思考リトライは2回で止め、原因分析に切り替える。
