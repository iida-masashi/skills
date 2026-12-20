"""convmd-triage の4スクリプトが共有するヘルパ（標準ライブラリのみ）。

このスキルは単体で配布されるため、共通処理は同じフォルダのこのファイルに置き、
各スクリプトは `from _common import ...` で読む（スクリプトのフォルダが sys.path に入る）。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

# 一時ファイル（~$...）と隠しファイルは対象外
SKIP_PREFIXES: tuple[str, ...] = ("~$", ".")

TRIAL_JSON = "_trial.json"
VERDICTS: list[str] = ["MD化してよい", "条件付き", "対象外"]

_XML_ENTITIES = (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&"))


def list_source_files(src: Path) -> list[Path]:
    """対象フォルダ直下のファイルを名前順で返す（サブフォルダ・一時ファイル・隠しファイルは除く）。"""
    return [p for p in sorted(src.iterdir()) if p.is_file() and not p.name.startswith(SKIP_PREFIXES)]


def read_json(path: Path) -> Any:
    """UTF-8のJSONファイルを読む。"""
    return json.loads(path.read_text(encoding="utf8"))


def write_json(path: Path, data: Any) -> None:
    """日本語をそのまま残してJSONを書く。"""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")


def xml_unescape(text: str) -> str:
    """XMLの文字参照（&amp; など5種）を戻す。&amp; は最後に処理する。"""
    for ent, ch in _XML_ENTITIES:
        text = text.replace(ent, ch)
    return text


def norm(text: str) -> str:
    """空白をすべて除く（本文の照合用）。"""
    return re.sub(r"\s+", "", text)


def safe_name(stem: str) -> str:
    """保存用のファイル名（拡張子なし）。記号（&、括弧など）を除く。"""
    s = stem.replace("&", "")
    s = re.sub(r"[^\w .\-]", "", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip(" .") or "converted"


def md_outputs(out_dir: str | Path) -> list[Path]:
    """出力フォルダ直下のMDをサイズの大きい順に返す（先頭が本体）。"""
    return sorted(Path(out_dir).glob("*.md"), key=lambda m: m.stat().st_size, reverse=True)
