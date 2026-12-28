import argparse
import asyncio
import json
from pathlib import Path
import sqlite3
import sys

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server


HERE=Path(__file__).resolve().parent
ROUTE=json.loads((HERE.parent/"research/sequence.json").read_bytes())


def required(name,arguments):
    if name=="save":
        section=arguments["section"]
        if section=="paper":
            return list(ROUTE.values())
        return [ROUTE["proof" if section=="notes" else section]]
    key={"search":"reading","read":"reading","python":"challenge","experiment":"experiment"}.get(name)
    return [ROUTE[key]] if key else []


def loaded(room):
    url=(room/"data/opencode/opencode.db").as_uri()+"?mode=ro"
    with sqlite3.connect(url,uri=True) as db:
        parts=[json.loads(r[0]) for r in db.execute("SELECT data FROM session_part WHERE type='tool'")]
    db.close()
    return {p["state"]["input"]["id"] for p in parts if p["name"]=="skill" and p["state"]["status"]=="completed"}


async def main():
    parser=argparse.ArgumentParser()
    for key in ("room","library","corpus","index","python"):
        parser.add_argument("--"+key,required=True,type=Path)
    args=parser.parse_args()
    if not set(ROUTE.values())<=json.loads((args.library/"registry.json").read_bytes()).keys():
        raise ValueError("Missing prescribed package")
    server=Server("lab")
    # 原始工具、计时、论文库与计算环境沿用进度提示组。只核对前置的原生加载。
    child=StdioServerParameters(command=sys.executable,args=["-I","-B",str(HERE/"guided_mcp.py"),*sys.argv[1:]])
    async with stdio_client(child) as streams:
        async with ClientSession(*streams) as backend:
            await backend.initialize()
            tools=(await backend.list_tools()).tools
            if {t.name for t in tools}!={"search","read","python","experiment","save","inspect"}:
                raise ValueError("Unexpected notebook tools")

            @server.list_tools()
            async def list_tools():
                return tools

            @server.call_tool()
            async def call_tool(name,arguments):
                choices=required(name,arguments)
                found=loaded(args.room)
                missing=[s for s in choices if s not in found]
                if missing:
                    text="本次操作尚未执行。请用原生 skill 工具按名称加载以下方法后再执行本次操作。所需名称为 "+"、".join(missing)+"。"
                    return types.CallToolResult(content=[types.TextContent(type="text",text=text)],isError=True)
                return await backend.call_tool(name,arguments)

            async with stdio_server() as channels:
                await server.run(*channels,server.create_initialization_options())


if __name__=="__main__":
    asyncio.run(main())
