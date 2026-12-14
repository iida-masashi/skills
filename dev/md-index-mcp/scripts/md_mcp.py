#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=2"]
# ///
"""任意の Markdown フォルダ用の読み取り専用 MCP サーバ（stdio）。md_index.py が作る SQLite 索引を読む。

起動（フォルダは引数か環境変数 MD_INDEX_ROOT で渡す）:
    uv run md_mcp.py --root <MDフォルダ>
登録（Claude Code）:
    claude mcp add <名前> -- uv run <このフォルダ>/md_mcp.py --root <MDフォルダ>
索引が無い・古いときは起動時に全件構築、以降は各ツール呼び出しの前に差分更新する（変更なしなら約 0.2 秒）。
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import md_index as mi  # noqa: E402
from mcp.server import MCPServer  # noqa: E402

_ap = argparse.ArgumentParser()
mi.add_cli_args(_ap)
_ap.add_argument("--name", help="MCP サーバ名（既定: md-index-<フォルダ名>）")
_args = _ap.parse_known_args()[0]
CFG = mi.config_from_args(_args)
NAME = _args.name or f"md-index-{CFG.root.name}"

AUTO_REFRESH = os.environ.get("MD_INDEX_AUTO_REFRESH", "1") != "0"  # 0 で自動更新を止める（計測用）
NOTE_AND = os.environ.get("MD_INDEX_NOTE_AND", "1") != "0"           # 0 でノート単位 AND の補完を止める（計測用）

mcp = MCPServer(
    NAME,
    instructions=(
        f"{CFG.root.name} 配下の Markdown 全体の索引。全文を読む（Read/grep）前に、まず search で候補"
        "（パス・見出し・抜粋）を取り、outline で構成を見て、必要な節だけ get_note(path, heading) で読む。"
        "全文を読むより桁違いに小さい。索引はファイルの更新に合わせて自動で更新される。"
        "反映されていないときだけ reindex を呼ぶ。"
    ),
)


def _con() -> sqlite3.Connection:
    if AUTO_REFRESH:
        mi.ensure_fresh(CFG)
    con = sqlite3.connect(f"file:{CFG.db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _fts_query(q: str) -> str:
    return " AND ".join('"' + t.replace('"', '""') + '"' for t in q.split() if t)


def _tier_sql(scope: str, col: str = "tier") -> str:
    return {"core": f"AND {col}='core'", "sources": f"AND {col}='sources'"}.get(scope, "")


def search_rows(con: sqlite3.Connection, query: str, scope: str = "all", limit: int = 8) -> list[sqlite3.Row]:
    """ノート単位に重複を除いた順位つきの行。3文字以上の語は trigram、2文字語は chunks_bi、1文字語だけ LIKE。"""
    terms = [t for t in query.split() if t]
    long_t = [t for t in terms if len(t) >= 3]
    two_t = [t for t in terms if len(t) == 2]
    one_t = [t for t in terms if len(t) == 1]
    n = limit * 12
    if long_t:  # 長い語で絞り、短い語は候補チャンクにだけ LIKE をかける
        like = "".join(" AND body LIKE ?" for _ in two_t + one_t)
        rows = con.execute(
            f"""SELECT path, tier, heading, snippet(chunks, 3, '[', ']', '…', 14) AS snip, bm25(chunks) AS r
                FROM chunks WHERE chunks MATCH ? {_tier_sql(scope)}{like} ORDER BY r LIMIT ?""",
            (_fts_query(" ".join(long_t)), *[f"%{t}%" for t in two_t + one_t], n),
        ).fetchall()
    elif two_t:
        like = "".join(" AND c.body LIKE ?" for _ in one_t)
        rows = con.execute(
            f"""SELECT c.path, c.tier, c.heading,
                       substr(c.body, max(1, instr(c.body, ?) - 20), 70) AS snip, bm25(chunks_bi) AS r
                FROM chunks_bi JOIN chunks c ON c.rowid = chunks_bi.rowid
                WHERE chunks_bi MATCH ? {_tier_sql(scope, 'c.tier')}{like} ORDER BY r LIMIT ?""",
            (two_t[0], _fts_query(" ".join(two_t)), *[f"%{t}%" for t in one_t], n),
        ).fetchall()
    else:
        cond = " AND ".join("body LIKE ?" for _ in one_t)
        rows = con.execute(
            f"SELECT path, tier, heading, substr(body,1,80) AS snip, 0 AS r FROM chunks WHERE {cond} {_tier_sql(scope)} LIMIT ?",
            (*[f"%{t}%" for t in one_t], n),
        ).fetchall()
    seen: dict[str, sqlite3.Row] = {}
    for r in rows:
        seen.setdefault(r["path"], r)

    # 語が別々の節に書かれている場合: 各語を単独で引き、全語を含むノートを bm25 合計で並べて後ろに足す
    if len(terms) >= 2 and len(seen) < limit and NOTE_AND:
        per = []
        for t in terms:
            d: dict[str, sqlite3.Row] = {}
            for r in search_rows(con, t, scope, 400):
                d.setdefault(r["path"], r)
            per.append(d)
        common = set(per[0]).intersection(*per[1:]) - set(seen)
        for p in sorted(common, key=lambda p: sum(d[p]["r"] for d in per)):
            seen[p] = per[0][p]
            if len(seen) >= limit * 3:
                break

    def _hub(p: str) -> bool:  # 目次系は本文の事実が薄いので後ろへ（順序は安定）
        b = p.rsplit("/", 1)[-1]
        return b.startswith("00_") or "MOC" in b or "INDEX" in b

    return [seen[p] for p in sorted(seen, key=_hub)][:limit]


@mcp.tool()
def search(query: str, limit: int = 8, scope: str = "all") -> str:
    """全文検索。空白区切りは AND（言い換え・表記ゆれには弱い）。パス・見出し・抜粋を返す（本文は返さない）。
    scope: 'all'（既定）/ 'core'（一次資料を除く）/ 'sources'（一次資料のみ。--source-prefix 指定時だけ有効）。"""
    if not query.split():
        return "query が空です"
    con = _con()
    out = []
    for r in search_rows(con, query, scope, limit):
        n = con.execute("SELECT title FROM notes WHERE path=?", (r["path"],)).fetchone()
        snip = re.sub(r"\s+", " ", r["snip"])
        mark = " [sources]" if r["tier"] == "sources" else ""
        out.append(f"{r['path']}\n  # {r['heading'] or '(冒頭)'} | {n['title']}{mark}\n  {snip}")
    return "\n".join(out) or "該当なし"


@mcp.tool()
def outline(path: str) -> str:
    """ノートのタイトル・要約・見出し一覧・発リンク数・被リンク数。全文を読む前の確認用。"""
    con = _con()
    n = con.execute("SELECT * FROM notes WHERE path=?", (path,)).fetchone()
    if not n:
        return f"未登録: {path}"
    o = con.execute("SELECT COUNT(*) FROM links WHERE src=? AND dst IS NOT NULL", (path,)).fetchone()[0]
    i = con.execute("SELECT COUNT(*) FROM links WHERE dst=?", (path,)).fetchone()[0]
    return (f"{n['title']} ({n['size']//1000}KB, {n['tier']})\n要約: {n['summary']}\n"
            f"発リンク {o} / 被リンク {i}\n見出し:\n{n['headings']}")


@mcp.tool()
def get_note(path: str, heading: str = "", max_chars: int = 4000) -> str:
    """ノートの本文を返す。heading を指定するとその節だけ（部分一致）。max_chars で切る。"""
    con = _con()
    rng = con.execute("SELECT chunk_lo, chunk_hi FROM notes WHERE path=?", (path,)).fetchone()
    if not rng:
        return f"未登録: {path}"
    lo, hi = rng
    if heading:
        rows = con.execute(
            "SELECT heading, body FROM chunks WHERE rowid BETWEEN ? AND ? AND heading LIKE ?", (lo, hi, f"%{heading}%")
        ).fetchall()
        text = "\n\n".join(f"## {r['heading']}\n{r['body']}" for r in rows)
        if not text:
            return f"見出し '{heading}' なし。outline で確認してください。"
    else:
        rows = con.execute("SELECT heading, body FROM chunks WHERE rowid BETWEEN ? AND ? ORDER BY rowid", (lo, hi)).fetchall()
        text = "\n\n".join((f"## {r['heading']}\n" if r["heading"] else "") + r["body"] for r in rows)
    return text[:max_chars] + (f"\n…（{len(text)-max_chars}文字省略。heading で節を指定）" if len(text) > max_chars else "")


@mcp.tool()
def neighbors(path: str, depth: int = 1, limit: int = 30) -> str:
    """リンク近傍（発リンク・被リンクの両方向）を depth 階層（最大 3）まで。パスとタイトルのみ。"""
    con = _con()
    seen = {path}
    frontier = {path}
    lines: list[str] = []
    for d in range(1, max(1, min(depth, 3)) + 1):
        nxt: set[str] = set()
        for p in frontier:
            for (x,) in con.execute("SELECT dst FROM links WHERE src=? AND dst IS NOT NULL", (p,)):
                nxt.add(x)
            for (x,) in con.execute("SELECT src FROM links WHERE dst=?", (p,)):
                nxt.add(x)
        nxt -= seen
        seen |= nxt
        frontier = nxt
        for p in sorted(nxt)[:limit]:
            t = con.execute("SELECT title FROM notes WHERE path=?", (p,)).fetchone()
            lines.append(f"[{d}] {p} | {t['title'] if t else ''}")
        if len(nxt) > limit:
            lines.append(f"[{d}] …ほか {len(nxt)-limit} 件")
    return "\n".join(lines) or "近傍なし"


@mcp.tool()
def backlinks(path: str, limit: int = 30) -> str:
    """このノートへリンクしているノート（パス・タイトル）。"""
    rows = _con().execute(
        "SELECT DISTINCT l.src, n.title FROM links l JOIN notes n ON n.path=l.src WHERE l.dst=? LIMIT ?",
        (path, limit),
    ).fetchall()
    return "\n".join(f"{r['src']} | {r['title']}" for r in rows) or "被リンクなし"


@mcp.tool()
def list_folder(folder: str = "", limit: int = 50) -> str:
    """トップフォルダ配下のノート一覧（パス・タイトル・要約）。空なら各トップフォルダの件数。
    ルート直下のノートは folder='(root)'。"""
    con = _con()
    if not folder:
        rows = con.execute("SELECT folder, COUNT(*) c FROM notes GROUP BY folder ORDER BY folder").fetchall()
        return "\n".join(f"{r['folder'] or '(root)'}: {r['c']}" for r in rows)
    rows = con.execute(
        "SELECT path, title, summary FROM notes WHERE folder=? ORDER BY path LIMIT ?",
        ("" if folder == "(root)" else folder, limit),
    ).fetchall()
    return "\n".join(f"{r['path']} | {r['title']} | {r['summary'][:60]}" for r in rows) or "該当なし"


@mcp.tool()
def reindex(full: bool = False) -> str:
    """索引を今すぐ更新する。通常は自動で更新されるので、反映されていないときだけ使う。
    full=True は全件再構築（索引の仕様が変わったときだけ。別プロセスが DB を開いていると失敗する）。"""
    try:
        return mi.summary(mi.refresh(CFG, full))
    except PermissionError:
        return "全件再構築できません（別のプロセスが索引を開いています）。他の MCP 接続を止めてから再実行してください。"


if __name__ == "__main__":
    # 起動時: 索引が無い・仕様が古いときは全件構築、それ以外は差分更新
    mi.refresh(CFG, full=not mi.schema_ok(CFG.db))
    mcp.run("stdio")
