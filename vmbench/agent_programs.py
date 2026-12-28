from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import random
from types import SimpleNamespace
import sys

from .agentic import ARMS, check_sandbox, checked_record, prepare, save_record
from .opencode_engine import OpenCode, file_hash
from .program_judge import arguments, expected, judge
from .protocol import write_once
from .runner import timestamp
from .suite import ROOT, digest, load_json, source_lock


FORMAT=("请先用 bench_python 试算你写的程序，再用 bench_submit 交付可反复调用的 Python 源码。"
        "answer 是源代码字符串数组，每个元素一行，保留缩进，不要空行、代码围栏、示例输出和顶层打印。"
        "最多 32 行，每行不超过 400 字符，总计不超过 9000 字节。"
        "只使用 Python 标准库，solve 不读取文件，不打印，直接返回指定的整数或整数列表。"
        "reason 简短说明核查方式。评测时将使用独立输入重复调用 solve。")


def plan():
    cases=load_json(ROOT/"extensions/agent_programs.json")
    checks=arguments()
    if set(cases)!=set(checks) or len(cases)!=7 or {len(t) for t in checks.values()}!={20}:
        raise ValueError("Incorrect code task coverage")
    oracle={k:[expected(k,x) for x in xs] for k,xs in checks.items()}
    keys=list(cases)
    rng=random.Random(38531)
    rng.shuffle(keys)
    sequence=[]
    for key in keys:
        arms=list(ARMS)
        rng.shuffle(arms)
        sequence.extend((key,a) for a in arms)
    settings={"tasks":digest(cases),"format":digest(FORMAT),"checks":digest(checks),
              "expected":digest(oracle),"order":digest(sequence),"seed":38531}
    return cases,sequence,settings


def session_path(folder,key,arm):
    return folder/"source-submissions"/key/(arm+".json")


def run(args):
    tasks,sequence,settings=plan()
    library,_=prepare(args.repos,args.cache)
    work=ROOT/".work"/"opencode-sessions"
    work.mkdir(exist_ok=True,parents=True,mode=0o700)
    check_sandbox(args.python,work)
    engine=OpenCode(args.config,args.model,args.cache,args.mcp_python,args.python,work,layout=args.layout)
    info={"protocol":"opencode-programs-v1","agent":engine.public,"plan":settings,"sources":source_lock(),
          "registry":digest(library.registry),"implementation":file_hash(Path(__file__)),
          "judge":file_hash(Path(__file__).with_name("program_judge.py"))}
    write_once(args.run/"config.json",info)
    for i,(key,arm) in enumerate(sequence,1):
        path=session_path(args.run,key,arm)
        binding={"index":i,"key":key,"arm":arm,"protocol":digest(info)}
        if path.exists():
            checked_record(path,binding)
            continue
        # 不传入评测输入或参考答案，提交程序在本批完成后统一执行。
        task=SimpleNamespace(skill=key,task=tasks[key],fields=FORMAT)
        start=timestamp()
        result=engine.run(task,arm)
        save_record(path,{"binding":binding,"started":start,"result":result})
        print(i,"/",len(sequence),key,arm,result["status"],result.get("steps"),result["elapsed"],flush=True)


def export(args):
    tasks,sequence,settings=plan()
    config=load_json(args.run/"config.json")
    if config["plan"]!=settings or config["judge"]!=file_hash(Path(__file__).with_name("program_judge.py")):
        raise ValueError("Program task suite changed")
    work=ROOT/".work"/"program-checks"
    work.mkdir(exist_ok=True,parents=True,mode=0o700)
    check_sandbox(args.python,work)
    rows=[]
    unique=set()
    for i,(key,arm) in enumerate(sequence,1):
        data,receipt=checked_record(session_path(args.run,key,arm),
             {"index":i,"key":key,"arm":arm,"protocol":digest(config)})
        record=data["result"]
        if record["status"]!="time_limit":
            if (record["input_hash"]!=digest({"question":tasks[key],"fields":FORMAT})
                    or record["session_hash"] in unique or record["model"]!=config["agent"]["model_id"]):
                raise ValueError("Repeated session or changed input")
            unique.add(record["session_hash"])
        outcome=judge(key,record["submission"],args.python,work)
        tools=record["observations"]
        rows.append({"skill":key,"arm":arm,"receipt":receipt,"loaded":record.get("loaded",[]),
                     "steps":record.get("steps"),"seconds":record["elapsed"],"usage":record.get("usage"),
                     "python":sum(e["action"]=="python" for e in tools),
                     "executed":sum(e["action"]=="python" and e["exit"]==0 for e in tools),
                     "saves":sum(e["action"]=="submit" for e in tools),
                     "inspections":sum(e["action"]=="inspect" for e in tools),
                     "package":sum(bool(e.get("package")) for e in tools),**outcome})
        print(key,arm,outcome["status"],outcome["hits"],flush=True)
    return {"configuration":config,"rows":rows}


def summarize(data):
    cases,sequence,settings=plan()
    rows=data["rows"]
    if (data["configuration"]["plan"]!=settings or data["configuration"]["sources"]!=source_lock()
            or len({r["receipt"] for r in rows})!=len(sequence)
            or [(r["skill"],r["arm"]) for r in rows]!=sequence):
        raise ValueError("Missing or changed program test")
    for row in rows:
        if ((row["arm"]=="none" and row["loaded"]) or row["hits"]!=sum(row.get("match",[]))
                or (row["status"]=="passed")!=(row["hits"]==20)
                or not 0<=row["executed"]<=row["python"]
                or ("match" in row and (len(row["match"])!=20 or not all(type(v) is bool for v in row["match"])))):
            raise ValueError("Inconsistent code scores")
    results={}
    for arm in ARMS:
        sample=[r for r in rows if r["arm"]==arm]
        results[arm]={"tasks":len(cases),"all_pass":sum(r["hits"]==20 for r in sample),
                      "cases_passed":sum(r["hits"] for r in sample),"cases_total":20*len(cases),
                      "successful_python_tasks":sum(r["executed"]>0 for r in sample),
                      "intended_load":sum(r["skill"] in r["loaded"] for r in sample),
                      "any_load":sum(bool(r["loaded"]) for r in sample),
                      "status":dict(Counter(r["status"] for r in sample))}
    return results


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="Check executable programs submitted by an isolated OpenCode agent")
    cli.add_argument("action",choices=("prepare","run","export","verify"))
    cli.add_argument("--repos",type=Path)
    cli.add_argument("--cache",type=Path,default=ROOT/".work/native")
    cli.add_argument("--model")
    cli.add_argument("--config",type=Path,default=Path.home()/".config/opencode/opencode.json")
    cli.add_argument("--mcp-python",type=Path)
    cli.add_argument("--python",type=Path,default=Path(sys.executable))
    cli.add_argument("--run",type=Path)
    cli.add_argument("--out",type=Path)
    cli.add_argument("--layout",choices=("catalog","packages"),default="catalog")
    args=cli.parse_args()
    if args.action=="prepare":
        print(plan()[2])
    if args.action=="run":
        if not all([args.repos,args.run,args.model,args.mcp_python]):
            cli.error("Supply local sources, model, interpreter and directory")
        run(args)
    if args.action in ("export","verify"):
        if not args.out:
            cli.error("Expected --out")
        if args.action=="export":
            if not args.run:
                cli.error("Expected --run")
            result=export(args)
            write_once(args.out/"program-records.json",result)
            write_once(args.out/"program-summary.json",summarize(result))
        summary=summarize(load_json(args.out/"program-records.json"))
        if summary!=load_json(args.out/"program-summary.json"):
            raise ValueError("Summary did not reproduce")
        print(summary)
