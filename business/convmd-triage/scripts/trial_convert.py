"""フォルダ内のファイルを1件ずつconvMDで試験変換する（標準ライブラリのみ）。

使い方:
    python -X utf8 trial_convert.py --convmd <convMDのフォルダ> --src <対象フォルダ> --work <作業フォルダ>
        [--timeout 420] [--max-mb 0] [--only "a.pptx" "b.xlsx"]

- 各ファイルを  <作業フォルダ>/NN/  に変換する（--no-cache --no-cost 付き）。
- 結果は <作業フォルダ>/_trial.json に保存する（終了コード・秒数・出力サイズなど）。
- 元ファイルには一切書き込まない。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SKIP_PREFIXES = ("~$", ".")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--convmd", required=True, help="convMDリポジトリのフォルダ（pyproject.tomlがある場所）")
    ap.add_argument("--src", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--timeout", type=int, default=420, help="1ファイルあたりの上限秒数")
    ap.add_argument("--max-mb", type=float, default=0, help="これより大きいファイルは変換しない（0=制限なし）")
    ap.add_argument("--only", nargs="*", help="指定したファイル名だけ変換する")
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

    files = [p for p in sorted(src.iterdir()) if p.is_file() and not p.name.startswith(SKIP_PREFIXES)]
    if a.only:
        files = [p for p in files if p.name in set(a.only)]

    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    results = []
    for i, f in enumerate(files, 1):
        fid = f"{i:02d}"
        od = work / fid
        od.mkdir(exist_ok=True)
        size_mb = f.stat().st_size / 1e6
        rec = {"id": fid, "file": f.name, "size_mb": round(size_mb, 2), "out_dir": str(od)}
        if a.max_mb and size_mb > a.max_mb:
            rec.update(status="skipped_too_large")
            results.append(rec)
            print(f"{fid} SKIP（{size_mb:.0f}MB）{f.name}", flush=True)
            continue
        cmd = [uv, "run", "python", "-m", "convmd.cli", str(f), "--output-dir", str(od), "--no-cost", "--no-cache"]
        t0 = time.time()
        try:
            cp = subprocess.run(cmd, cwd=convmd, env=env, capture_output=True, timeout=a.timeout)
            rc, timed_out = cp.returncode, False
            log = cp.stdout + cp.stderr
        except subprocess.TimeoutExpired as e:
            rc, timed_out = None, True
            log = (e.stdout or b"") + (e.stderr or b"")
        (od / "_log.txt").write_bytes(log)
        mds = [m for m in od.glob("*.md")]
        rec.update(
            status="timeout" if timed_out else ("ok" if rc == 0 and mds else "failed"),
            returncode=rc,
            seconds=round(time.time() - t0, 1),
            md_files=[m.name for m in mds],
            md_bytes=sum(m.stat().st_size for m in mds),
        )
        results.append(rec)
        print(f"{fid} {rec['status']:8s} {rec['seconds']:6.1f}s md={rec['md_bytes']/1e3:.0f}KB  {f.name}", flush=True)
        (work / "_trial.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf8")

    (work / "_trial.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
