import argparse
import json
from pathlib import Path
import sqlite3
import sys
import time
from typing import Literal

from mcp.server.fastmcp import FastMCP

sys.path.insert(0,str(Path(__file__).resolve().parent))
from agent_mcp import available_package, log_event
from calculator import compute
from research_tools import Corpus, cite_ids, fingerprint, run_experiment


class Notebook:
    def __init__(self,args):
        self.room=args.room.resolve(strict=True)
        self.database=(self.room/"data/opencode/opencode.db").as_uri()+"?mode=ro"
        self.methods=None if not args.library else json.loads((args.library/"registry.json").read_bytes())
        self.ready=self.methods is None
        self.started=time.monotonic()
        self.notes={}
        self.trace=[]

    def allow(self):
        if self.ready:
            return
        with sqlite3.connect(self.database,uri=True) as db:
            calls=db.execute("SELECT data FROM session_part WHERE type='tool'").fetchall()
        db.close()
        for raw, in calls:
            tool=json.loads(raw)
            if (tool["name"]=="skill" and tool["state"]["status"]=="completed" and
                    tool["state"]["input"]["id"] in self.methods):
                self.ready=True
                return
        raise ValueError("请先用原生 skill 工具加载一个自选的相关 VeryMath 方法。")

    def stage(self):
        if "paper" in self.notes:
            return "已保存论文。检查引文、证明或实验，如有必要再整体修订。"
        if time.monotonic()-self.started>=905:
            return "剩余时间有限，立即将目前能支持的结论写成完整论文，用 lab_save 保存 paper。未完成之处明确注明。"
        if not any(e["action"]=="search" for e in self.trace):
            return "先用 lab_search 输入英文主题词，检索文献。"
        if len({e["id"] for e in self.trace if e["action"]=="read"})<2:
            return "用 lab_read 阅读至少两篇不同文献中与问题有关的页面，保留引用标记。"
        if "conjecture" not in self.notes:
            return "先用 lab_save 将独立的可证伪陈述登记到 conjecture，再开始计算。"
        if "challenge" not in self.notes:
            tried=[e for e in self.trace if e["action"]=="python"]
            if not any(e["result"]["exit"]==0 and e["result"]["output"].strip() for e in tried):
                return "立即用 lab_python 尝试推翻猜想，输出搜索范围与关键数据。"
            return "用 lab_save 保存 challenge，说明搜索范围、观察、修正或保留的判断。"
        if "notes" not in self.notes:
            return "用 lab_save 在 notes 写下定理和可逐步检查的证明，给完整成稿预留时间。"
        if "experiment" not in self.notes:
            return "用 lab_experiment 一次提交 solve 程序和 4 至 12 组不同输入。失败可修改。"
        return "立即用 lab_save 的 paper 字段交付全文，写明定理证明、实验数据、局限及两篇文献的页码。"

    def result(self,event,detail):
        self.trace.append(event)
        log_event(self.room,{"at":time.time(),**event})
        with sqlite3.connect(self.database,uri=True) as db:
            steps=db.execute("SELECT COUNT(*) FROM session_message WHERE type='assistant'").fetchone()[0]
        db.close()
        return json.dumps({"next":self.stage(),"saved":list(self.notes),"steps_used":steps,
                           "seconds_elapsed":round(time.monotonic()-self.started),"result":detail},ensure_ascii=False)

    def reminder(self,action,message):
        return self.result({"action":"reminder","requested":action},{"executed":False,"message":message})


def main():
    cli=argparse.ArgumentParser()
    for key in ("room","python","index","corpus","library"):
        cli.add_argument("--"+key,type=Path,required=key!="library")
    args=cli.parse_args()
    book=Notebook(args)
    corpus=Corpus(args.index,args.corpus)
    app=FastMCP("lab")

    @app.tool(description="用英文关键词检索共同的 arXiv 全文库。取回标题、编号和候选页码，下一步独立选择文献并用 lab_read 核对。")
    def search(query:str)->str:
        book.allow()
        hits=corpus.search(query)
        return book.result({"action":"search","query":query,"hits":[e["id"] for e in hits]},hits)

    @app.tool(description="读取指定论文的物理 PDF 页，编号不含版本号，首页为 1。长页可按 more_from 继续。保存 [[编号:页]] 供正文引用。")
    def read(paper:str,page:int,start:int=0)->str:
        book.allow()
        hit=corpus.read(paper,page,start)
        return book.result({"action":"read","id":paper,"page":page,"start":start,
                            "chars":len(hit["text"]),"content":fingerprint(hit["text"])},hit)

    @app.tool(description="保存研究材料。section 依次可选 conjecture 原始猜想、challenge 反例检索结论、notes 定理证明草稿和 paper 完整论文。原始猜想不能改写。其余可以重交。")
    def save(section:Literal["conjecture","challenge","notes","paper"],text:str)->str:
        book.allow()
        if not text.strip() or len(text.encode())>42000:
            raise ValueError("研究记录不能为空或超过 42000 字节")
        if section=="conjecture":
            if section in book.notes:
                return book.reminder("save","猜想已经登记，修正请写入 challenge 和论文。")
            if (len({e["id"] for e in book.trace if e["action"]=="read"})<2 or
                    not any(e["action"]=="search" for e in book.trace)):
                return book.reminder("save","登记猜想前需要检索、阅读至少两篇不同论文。")
        if section=="challenge" and "conjecture" not in book.notes:
            return book.reminder("save","请先登记原始猜想。")
        book.notes[section]=text
        outcome={"saved_section":section,"characters":len(text)}
        if section=="paper":
            seen={(e["id"],e["page"]) for e in book.trace if e["action"]=="read"}
            outcome["read_and_cited_pages"]=sorted(set(cite_ids(text))&seen)
        return book.result({"action":"save","section":section,"text":text},outcome)

    @app.tool(description="登记猜想后，运行一段独立 Python 搜索反例或核对计算。请 print 关键数据。标准库及 NumPy、SciPy、NetworkX、SymPy 可用，单次 8 CPU 秒、8000 字节输出。package 可选已加载的包名。")
    def python(code:str,package:str="")->str:
        book.allow()
        if "conjecture" not in book.notes:
            return book.reminder("python","请先检索、阅读两篇论文并保存猜想。")
        if "challenge" not in book.notes and sum(e["action"]=="python" for e in book.trace)>=4:
            return book.reminder("python","请先在 challenge 保存搜索范围与当前判断，之后可以继续计算。")
        base=available_package(book.room,args.library,package)
        outcome=compute(code,args.python,base,book.room/"tmp")
        return book.result({"action":"python","code":code,"package":package,"result":outcome},outcome)

    @app.tool(description="保存并运行自足的 Python 程序。定义 solve(case) 返回数值列表，不打印。提交 4 到 12 组不同输入。允许标准库及 NumPy、SciPy、NetworkX、SymPy，源码最多 9500 字节。展示运行结果，不会透露正确答案。")
    def experiment(source:str,cases:list[list[float|int|str]])->str:
        book.allow()
        if "challenge" not in book.notes:
            return book.reminder("experiment","请先完成猜想登记、反例搜索和 challenge 记录。")
        if not 4<=len(cases)<=12 or len({fingerprint(c) for c in cases})!=len(cases):
            raise ValueError("选择 4 至 12 组各不相同的输入")
        result=run_experiment(compute,source,cases,args.python,book.room/"inputs",book.room/"tmp")
        if result["ok"]:
            book.notes["experiment"]={"source":source,"cases":cases,"outputs":result["values"]}
        return book.result({"action":"experiment","source":source,"cases":cases,"result":result},
                           {"cases":cases,**result})

    @app.tool(description="回读项目原文、研究记录、程序或论文。")
    def inspect(section:Literal["task","conjecture","challenge","notes","experiment","paper"])->str:
        book.allow()
        value=json.loads((book.room/"inputs/input.json").read_bytes()) if section=="task" else book.notes.get(section)
        return book.result({"action":"inspect","section":section},value)

    app.run(transport="stdio")


if __name__=="__main__":
    main()
