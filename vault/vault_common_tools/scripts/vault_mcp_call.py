#!/usr/bin/env python3
"""Vault MCP を1コマンドで呼ぶための入口（このVM用）。

MCPサーバーはエージェントのツール一覧に登録されていないため、従来は
使うたびにstdioクライアントを書く必要があり、結果としてMCPが使われなかった。
このスクリプトがその手間をなくす。読み取り専用ツールのみを想定する
（reindex は索引DBだけを更新する）。

使い方（venvのpythonで実行すること）:
  ~/workspace/vault-mcp-venv/bin/python \
    ~/workspace/skills/vault/vault_common_tools/scripts/vault_mcp_call.py \
    awa search "天日鷲 命" --scope core --limit 5
  ... awa status --no-refresh
  ... awa neighbors "天日鷲" --limit 10
  ... religion facts "天理教" --metric 信者数
  ... cpg search "SAP" --args '{"scope":"core","limit":3}'   # 任意引数

Vaultルートは環境変数 AWA_VAULT / RELIGION_VAULT / CPG_VAULT、
なければ ~/workspace/<vault>-vault を使う。
"""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

TOOLS = ["search", "outline", "get_note", "neighbors", "backlinks",
         "list_folder", "facts", "status", "reindex"]


def vault_root(name: str) -> Path:
    env = os.environ.get(f"{name.upper()}_VAULT")
    return Path(env).expanduser() if env else Path.home() / "workspace" / f"{name}-vault"


async def call(root: Path, tool: str, args: dict, timeout: float) -> str:
    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError:
        sys.exit("mcp パッケージがありません。venvのpythonで実行してください: "
                 "~/workspace/vault-mcp-venv/bin/python " + __file__ + " ...")
    server = root / "_work" / "vault_mcp.py"
    if not server.exists():
        sys.exit(f"MCPサーバーが見つかりません: {server}")
    params = StdioServerParameters(command=sys.executable, args=[str(server)],
                                   env=dict(os.environ))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await asyncio.wait_for(session.initialize(), timeout)
            result = await asyncio.wait_for(
                session.call_tool(tool, args), timeout)
    texts = [c.text for c in result.content if getattr(c, "type", "") == "text"]
    return "\n".join(texts) if texts else str(result.content)


def main() -> None:
    p = argparse.ArgumentParser(description="Vault MCP 1コマンド入口")
    p.add_argument("vault", choices=["awa", "religion", "cpg"])
    p.add_argument("tool", choices=TOOLS)
    p.add_argument("query", nargs="?", default="",
                   help="search/facts の検索語、outline/get_note/neighbors/backlinks のパス、list_folder のフォルダ")
    p.add_argument("--scope", default=None, choices=["all", "core", "sources"])
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--metric", default=None)
    p.add_argument("--heading", default=None)
    p.add_argument("--depth", type=int, default=None)
    p.add_argument("--no-refresh", action="store_true", help="status: 索引を更新せず鮮度だけ見る")
    p.add_argument("--full", action="store_true", help="reindex: 全件再構築")
    p.add_argument("--args", default=None, help="任意引数のJSON（上記の個別指定より優先）")
    p.add_argument("--timeout", type=float, default=120.0)
    a = p.parse_args()

    if a.args:
        args = json.loads(a.args)
    elif a.tool == "search":
        args = {"query": a.query}
    elif a.tool == "facts":
        args = {"entity": a.query}
        if a.metric:
            args["metric"] = a.metric
    elif a.tool in ("outline", "get_note", "neighbors", "backlinks"):
        args = {"path": a.query}
        if a.heading:
            args["heading"] = a.heading
        if a.depth:
            args["depth"] = a.depth
    elif a.tool == "list_folder":
        args = {"folder": a.query}
    elif a.tool == "status":
        args = {"refresh": not a.no_refresh}
    elif a.tool == "reindex":
        args = {"full": a.full}
    else:
        args = {}
    if a.scope and a.tool in ("search", "facts"):
        args["scope"] = a.scope
    if a.limit and a.tool in ("search", "neighbors", "backlinks", "list_folder", "facts"):
        args["limit"] = a.limit

    try:
        print(asyncio.run(call(vault_root(a.vault), a.tool, args, a.timeout)))
    except asyncio.TimeoutError:
        sys.exit(f"タイムアウト（{a.timeout}秒）。索引負荷・並行作業の可能性。"
                 "代替（ファイル実測・grep）を使う場合は、MCPを使えなかったことと"
                 "検証範囲の限界を報告に明記すること。")


if __name__ == "__main__":
    main()
