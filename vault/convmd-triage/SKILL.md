---
name: convmd-triage
description: フォルダ内のOffice・Visio・PDFなどをconvMDでMarkdown化するとき、MD化すべきファイルかを峻別し、承認後に変換・絞り込み・保存・対応表作成まで行う。PC上でuvとconvMDを実行できる環境向け。
---

# convMDによるMD化の峻別と変換

フォルダ内の資料を [convMD](https://github.com/iida-masashi/convMD) でMarkdown化する前に、ファイルごとに「MD化してよい／条件付き／対象外」を判定する。ユーザーの承認を得てから変換し、指定のサブフォルダに保存して、対象外も含めた対応表を残す。

## 前提

- **PC上でコマンドを実行できること**（Claude Code など。WindowsならPowerShell）。PCのシェルが使えない環境では、このSkillは使えないことを伝えて止まる。
- PCに `uv` と、GitHubから取得した convMD があること。convMD自体の使い方（URL取り込み・各種オプション・診断）は `convmd` スキルが正本で、このSkillは「フォルダ内のファイルをMD化すべきか峻別して一括変換する」部分だけを扱う。
- 付属スクリプト（`scripts/`）は標準ライブラリだけで動く。Pythonは convMD の仮想環境のものを `uv run` で使う。スクリプトは同じフォルダの `_common.py` を読むので、`scripts/` は丸ごと置く。
- convMD側の動作確認は 2026-12 時点の実装（`python -m convmd.cli <file> --output-dir <dir> --no-cost --no-cache`）に合わせている。

## 手順

### 0. 準備

1. ユーザーに次を確認する（会話で分かっていれば聞かない）。
   - 対象フォルダ（直下のファイルが対象。サブフォルダは対象外）
   - convMD のフォルダ（例: `$HOME\convMD`。分からなければ探して確認する）
   - 保存先。指定がなければ `<対象フォルダ>\md出力`
2. 作業フォルダは対象フォルダの外に置く（例: `$env:TEMP\convmd-triage\<対象フォルダ名>`）。試験変換の出力でユーザーのフォルダを散らかさないため。
3. convMD が動くか確認する。

```powershell
$CONVMD = "$HOME\convMD"                       # convMDのフォルダ
$SKILL  = "<このSkillのフォルダ>"               # SKILL.md があるフォルダ
$SRC    = "D:\path\to\対象フォルダ"
$WORK   = "$env:TEMP\convmd-triage\$(Split-Path $SRC -Leaf)"
$DEST   = "$SRC\md出力"

cd $CONVMD
uv sync                                        # 初回のみ
uv run python -m convmd.cli doctor
```

`doctor` で Python が [OK] なら進める。APIキー・pandoc・ffmpeg などの [MISSING] は、このSkillの標準手順では使わないので問題ない（`--ocr` を使うときだけ Gemini APIキーが要る）。`doctor` の終了コードは常に0なので、成否は出力の `[OK]` / `[MISSING]` で見る。

convMD のフォルダに `.convmd.yaml` があり `obsidian_vault` が設定されていると、`doctor` が警告を出す。このSkillの試験変換は常に `--output-dir` を明示して実行するので、Vaultには書かれない（CLI指定が優先される）。

### 1. 構造調査

```powershell
uv run --project $CONVMD python -X utf8 "$SKILL\scripts\inspect_sources.py" $SRC --json "$WORK\_inspect.json"
```

シートの行数・非表示シート、スライドごとの画像・表・コネクタ数（スライド番号は convMD の「スライド N」と同じ並び）、Visioのページ数などが分かる。巨大ファイル（数百MB）も、中身を展開せずに構造だけ読める。

### 2. 試験変換

```powershell
uv run --project $CONVMD python -X utf8 "$SKILL\scripts\trial_convert.py" --convmd $CONVMD --src $SRC --work $WORK
```

- 1ファイルずつ convMD を実行し（`--no-cache --no-cost`）、結果を `$WORK\_trial.json` に記録する。元ファイルには書き込まない。
- テキスト層のないスキャンPDFだけは、`trial_convert.py` に `--ocr` を付けると convMD が AI OCR で文字起こしする（Gemini APIキーが必要。出力に「要検証」の注記が付く）。使うときは `--only` でそのPDFに絞り、ユーザーに確認する。
- 1ファイルの上限は既定で420秒（`--timeout`）。
- 構造調査で明らかに巨大なデータファイル（例: 数百MBの実績Excel）は、`--max-mb 200` などで変換を飛ばし、構造だけで判定してよい。対応表には「未変換・構造から判定」と書く。
- PowerShellのコマンドに時間制限がある環境では、`--only "ファイル名"` で分けて実行する。ファイルの番号（`NN`）は対象フォルダ全体の名前順で振られ、`_trial.json` には追記マージされる。

### 3. 判定材料の作成と確認

```powershell
uv run --project $CONVMD python -X utf8 "$SKILL\scripts\evaluate_outputs.py" --src $SRC --work $WORK
```

`$WORK\_triage_report.md` を読む。ファイルごとに、品質スコアとフラグ（convMDが frontmatter に書く `quality_score` / `quality_flags`）、Mermaidの接続線数と元のコネクタ数、本文の再現率（pptx）、シート一覧、MDの見出し一覧が出る。

[references/judgement-guide.md](references/judgement-guide.md) を読み、3つの観点で判定する。

1. データのファイル・シートは対象外
2. フローチャートがMermaidで流れとして再現できるか
3. MD化したときに元ファイルの文脈と乖離しやすいか

判定は定性的に行い、数値は根拠として添える。迷うファイルは、試験変換のMDと元ファイルを実際に見比べる（主要な図を1〜2枚、画像が多いスライドを数枚）。

### 4. 判定表を提示し、承認を得る（必ず止まる）

変換・保存の前に、次の形でユーザーに判定表を示し、承認を得る。承認なしに保存へ進まない。

| 判定 | ファイル | 根拠（条件付きは、何を除くか） |
| --- | --- | --- |

- 「条件付き」には、除外するシート・スライドを具体的に書く（例:「スライド8枚目以降の雛形を除く」「説明シート『OVERVIEW』だけ残す」）
- 確認できなかったこと（未変換のファイル、目視していない図など）も書く
- 最後に、対象を「MD化してよい」だけにするか、「条件付き」も含めるかを聞く

### 5. 変換結果の絞り込みと保存

承認された内容で `$WORK\plan.json` を書く。対象外も含め、対象フォルダの全ファイルを入れる。形式は `scripts/finalize.py` 冒頭のコメントを参照する。条件付きの `trim` は、判定ガイドの「条件付きファイルの自動絞り込みルール」で決め、見出しは `_triage_report.md` に出ている文字列をそのまま使う。convMDは図形・グラフ・コメント・SmartArt を、本文の後ろに「図形（フローチャート）: X」「グラフ: X（n）」「コメント: X」「SmartArt: X（n）」の節として、シートの注記（非表示シート・結合セル）を `> [!note] シート「X」: …` として末尾にまとめて出す。シートの絞り込みでは、これらも自動で一緒に残る／除かれる。pptx は付随節が「スライド N」ラベルになるので、除いたスライドの付随節は `extra_drop` で指定する。

```powershell
uv run --project $CONVMD python -X utf8 "$SKILL\scripts\finalize.py" --plan "$WORK\plan.json" --work $WORK --dest $DEST
```

- 保存先に同名ファイルがあると止まる。ユーザーが上書きを了承した場合だけ `--overwrite` を付ける
- ファイル名は記号（`&`、括弧など）を除いた名前になる。元ファイル名との対応は `_対応表.md` に残る
- 各MDの `source:` は元ファイル名に直し、絞り込んだファイルの冒頭には除外内容のメモを入れる
- 見出しが見つからないと、エラーで止まる（黙って削らない）。見出しを直して再実行する

### 6. 検証と報告

- 保存先のファイル一覧とサイズを確認する（対象件数＋`_対応表.md`）
- 絞り込んだファイルは見出し一覧を見て、残すべき節が残り、除くべき節が消えていることを確認する
- Mermaidのブロック数が、試験変換の時点から減っていないことを確認する（絞り込みで除いた分は除く）

報告では、保存先、件数（MD化してよい／条件付き／対象外）、絞り込みの内容、確認できなかった点を簡潔に伝える。作業フォルダ（`$WORK`）は一時ファイルなので、不要ならユーザーの了承を得て削除する。

## 注意

- convMD の使い方全般（URL取り込み、`doctor` の見方、出力先の決め方など）は `convmd` スキルを参照する。このSkillの試験変換の出力は、あくまで判定用の一時ファイルである
- 画像内の情報（貼り付けられた表・グラフ・画面キャプチャ）は本文に含まれない。convMDの `--ocr` が効くのはテキスト層のないスキャンPDFだけで、pptx/xlsx/docx に貼られた画像は文字起こしされない。このSkillの標準手順では `--ocr` を使わず、画像主体の資料は判定ガイドの観点3で扱う
- Excelの割合・書式付きセルは、表示形式ではなく生の数値で出力される
- Mermaidは描画できても、接続先の取り違えが起こることがある。重要な図は元ファイルと見比べる
- macOS / Linux では、PowerShellの変数を `SRC=...` などに置き換え、パス区切りを `/` にすれば同じ手順で動く
