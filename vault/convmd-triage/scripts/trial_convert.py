"""フォルダ内のファイルを1件ずつconvMDで試験変換する（標準ライブラリのみ）。

使い方:
    python -X utf8 trial_convert.py --convmd <convMDのフォルダ> --src <対象フォルダ> --work <作業フォルダ>
        [--timeout 420] [--max-mb 0] [--only "a.pptx" "b.xlsx"] [--ocr]

- 各ファイルを  <作業フォルダ>/NN/  に変換する（--no-cache --no-cost 付き）。
  NN は対象フォルダ内の全ファイルの名前順の通し番号。--only で絞っても番号は変わらない。
- 結果は <作業フォルダ>/_trial.json に保存する（終了コード・秒数・出力サイズなど）。
  --only で分けて実行した場合は、既存の記録に追記・上書きマージする。
- 元ファイルには一切書き込まない。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from _common import TRIAL_JSON, list_source_files, read_json, write_json


def convert_one(uv: str, convmd: Path, f: Path, out_dir: Path, timeout: int, ocr: bool) -> dict:
    """1ファイルを convMD で変換し、結果（status・秒数・MDファイル名とサイズ）の辞書を返す。"""
    cmd = [uv, "run", "python", "-m", "convmd.cli", str(f), "--output-dir", str(out_dir), "--no-cost", "--no-cache"]
    if ocr:
        cmd.append("--ocr")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    for old in out_dir.glob("*.md"):  # 再実行時に前回の出力が混ざらないよう、作業フォルダ内のMDだけ消す
        old.unlink()
    t0 = time.time()
    try:
        cp = subprocess.run(cmd, cwd=convmd, env=env, capture_output=True, timeout=timeout)
        rc: int | None = cp.returncode
        timed_out = False
        log = cp.stdout + cp.stderr
    except subprocess.TimeoutExpired as e:
        rc, timed_out = None, True
        log = (e.stdout or b"") + (e.stderr or b"")
    (out_dir / "_log.txt").write_bytes(log)
    mds = list(out_dir.glob("*.md"))
    return {
        "status": "timeout" if timed_out else ("ok" if rc == 0 and mds else "failed"),
        "returncode": rc,
        "seconds": round(time.time() - t0, 1),
        "md_files": [m.name for m in mds],
        "md_bytes": sum(m.stat().st_size for m in mds),
    }


def main() -> int:
    """コマンドライン入口。"""
    ap = argparse.ArgumentParser(description="convMDで1ファイルずつ試験変換する")
    ap.add_argument("--convmd", required=True, help="convMDリポジトリのフォルダ（pyproject.tomlがある場所）")
    ap.add_argument("--src", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--timeout", type=int, default=420, help="1ファイルあたりの上限秒数")
    ap.add_argument("--max-mb", type=float, default=0, help="これより大きいファイルは変換しない（0=制限なし）")
    ap.add_argument("--only", nargs="*", help="指定したファイル名だけ変換する")
    ap.add_argument("--ocr", action="store_true",
                    help="convMDに --ocr を渡す（テキスト層のないスキャンPDF用。Gemini APIキーが必要）")
    a = ap.parse_args()

    uv = shutil.which("uv")
    if not uv:
        print("uv が見つかりません。PATHを確認してください。", file=sys.stderr)
        return 2
    convmd = Path(a.convmd).resolve()
    if not (convmd / "pyproject.toml").exists():
        print(f"convMDのフォルダではありません: {convmd}", file=sys.stderr)
        return 2
    src = Path(a.src).resolve()
    work = Path(a.work).resolve()
    work.mkdir(parents=True, exist_ok=True)

    all_files = list_source_files(src)
    only = set(a.only) if a.only else None
    if only:
        unknown = sorted(only - {p.name for p in all_files})
        if unknown:
            print(f"--only に指定したファイルが対象フォルダにありません: {unknown}", file=sys.stderr)
            return 2

    trial_path = work / TRIAL_JSON
    records: dict[str, dict] = {}
    if only and trial_path.exists():
        records = {r["file"]: r for r in read_json(trial_path)}

    for i, f in enumerate(all_files, 1):
        if only and f.name not in only:
            continue
        fid = f"{i:02d}"
        od = work / fid
        od.mkdir(exist_ok=True)
        size_mb = f.stat().st_size / 1e6
        rec: dict = {"id": fid, "file": f.name, "size_mb": round(size_mb, 2), "out_dir": str(od)}
        if a.max_mb and size_mb > a.max_mb:
            rec.update(status="skipped_too_large")
            print(f"{fid} SKIP（{size_mb:.0f}MB）{f.name}", flush=True)
        else:
            rec.update(convert_one(uv, convmd, f, od, a.timeout, a.ocr))
            print(f"{fid} {rec['status']:8s} {rec['seconds']:6.1f}s md={rec['md_bytes']/1e3:.0f}KB  {f.name}", flush=True)
        records[f.name] = rec
        write_json(trial_path, sorted(records.values(), key=lambda r: r["id"]))

    write_json(trial_path, sorted(records.values(), key=lambda r: r["id"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
