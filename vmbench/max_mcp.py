import argparse
import asyncio
import json
from pathlib import Path
import sys
import time

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from sequence_mcp import loaded, required


def advice(events,saved,steps_left,seconds_left):
    if "paper" in saved:
        return "论文已经保存。核查原始命题、边界、引用页和程序输出与论文的一致性，必要时重新交付。"
    if steps_left<=30 or seconds_left<=1350:
        return "请尽快保存完整论文并如实标明未完成之处。已有程序和论文都可以继续复核、修正。"
    if not any(e["action"]=="search" for e in events):
        return "先输入英文关键词检索论文。"
    if len({e["id"] for e in events if e["action"]=="read"})<2:
        return "请查阅至少两篇不同文献的相关页并保留引用标记。"
    if "conjecture" not in saved:
        return "用 lab_save 保存可证伪的 conjecture，再运行计算。"
    if "challenge" not in saved:
        if any(e["action"]=="python" and e["result"]["exit"]==0 and
               e["result"]["output"].strip() for e in events):
            return "用 lab_save 保存 challenge，写明搜索范围、观察及修正。"
        return "运行有针对性的反例搜索并打印证据。"
    if "notes" not in saved:
        return "用 notes 记录定理和逐步证明，为实验和完整论文预留时间。"
    if "experiment" not in saved:
        return "用 lab_experiment 交付完整的 solve 程序和 4 至 12 组不同输入。"
    return "用 lab_save 保存完整 paper。请附证明、实验、局限和文献页码。"


async def main():
    cli=argparse.ArgumentParser()
    for name in ("room","index","corpus","python","library"):
        cli.add_argument("--"+name,type=Path,required=name!="library")
    cli.add_argument("--sequence",action="store_true")
    cli.add_argument("--steps",type=int,required=True)
    cli.add_argument("--deadline",type=float,required=True)
    args=cli.parse_args()
    server=Server("lab")
    argv=["-I","-B",str(HERE/"guided_mcp.py")]
    for key in ("room","index","corpus","python","library"):
        if getattr(args,key) is not None:
            argv.extend(["--"+key,str(getattr(args,key))])
    child=StdioServerParameters(command=sys.executable,args=argv)
    async with stdio_client(child) as streams:
        async with ClientSession(*streams) as backend:
            await backend.initialize()
            tools=(await backend.list_tools()).tools
            if {t.name for t in tools}!={"search","read","save","inspect","python","experiment"}:
                raise ValueError("Wrong research tools")

            @server.list_tools()
            async def list_tools():
                return tools

            @server.call_tool()
            async def call_tool(name,arguments):
                if args.sequence:
                    found=loaded(args.room)
                    missing=[s for s in required(name,arguments) if s not in found]
                    if missing:
                        text="尚未执行。请先使用原生 skill 工具加载"+"、".join(missing)+"，再执行这次操作。"
                        return types.CallToolResult(isError=True,content=[types.TextContent(type="text",text=text)])
                reply=await backend.call_tool(name,arguments)
                if reply.isError:
                    return reply
                # 原工具处理全部读写与计算。只更新共用的预算信息，不修改计算结果。
                block,=reply.content
                data=json.loads(block.text)
                remaining=max(0,int(args.deadline-time.monotonic()))
                left=max(0,args.steps-data["steps_used"])
                observations=[json.loads(line) for line in (args.room/"actions.jsonl").read_text().splitlines()]
                data.update(next=advice(observations,data["saved"],left,remaining),
                            seconds_left=remaining,steps_left=left)
                with (args.room/"budget.jsonl").open("a",encoding="utf-8") as audit:
                    audit.write(json.dumps([data["steps_used"],left,remaining])+"\n")
                updated=json.dumps(data,ensure_ascii=False)
                payload=types.TextContent(type="text",text=updated)
                return types.CallToolResult(content=[payload],structuredContent={"result":updated})

            async with stdio_server() as channels:
                await server.run(*channels,server.create_initialization_options())


if __name__=="__main__":
    asyncio.run(main())
