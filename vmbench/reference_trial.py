import argparse
from pathlib import Path
import random
import sys
from types import SimpleNamespace

from .agent_programs import FORMAT, plan
from .agentic import check_sandbox, checked_record, prepare, save_record
from .opencode_engine import OpenCode, file_hash
from .program_judge import judge
from .protocol import write_once
from .reference_targets import REFERENCE
from .runner import timestamp
from .suite import ROOT, digest, load_json, source_lock


def experiment():
    tasks,_,frozen=plan()
    names=sorted(tasks)
    random.Random(49031).shuffle(names)
    directions={}
    for name in names:
        path,func=REFERENCE[name]
        directions[name]=(FORMAT+f"\n本次额外要求：加载 {name} 之后，在 bench_python 设置 package 为 {name}，"
                          f"先用 runpy.run_path 读取 {path}，用自己选的小例子实际调用其中的 {func} 函数。"
                          "根据程序给出的结果和适用条件，核查自己的实现。题目规定的目标不变。"
                          "最后交付的 solve 仍必须独立运行，不能依赖包内文件。")
    return tasks,names,directions,{"main":frozen,"names":names,"directions":digest(directions),
                                   "functions":digest(REFERENCE),"seed":49031}


def run(args):
    tasks,names,formats,params=experiment()
    lib,_=prepare(args.repos,args.cache)
    work=ROOT/".work/opencode-sessions"
    work.mkdir(exist_ok=True,parents=True,mode=0o700)
    check_sandbox(args.python,work)
    engine=OpenCode(args.config,args.model,args.cache,args.mcp_python,args.python,work,layout=args.layout)
    cfg={"protocol":"opencode-reference-v1","sources":source_lock(),"registry":digest(lib.registry),
         "plan":params,"agent":engine.public,"implementation":file_hash(Path(__file__)),
         "reference":file_hash(Path(__file__).with_name("reference_targets.py")),
         "judge":file_hash(Path(__file__).with_name("program_judge.py"))}
    write_once(args.run/"config.json",cfg)
    for i,name in enumerate(names,1):
        out=args.run/name/"submission.json"
        info={"skill":name,"index":i,"protocol":digest(cfg)}
        if out.exists():
            checked_record(out,info)
            continue
        case=SimpleNamespace(task=tasks[name],skill=name,fields=formats[name])
        when=timestamp()
        response=engine.run(case,"named")
        save_record(out,{"started":when,"binding":info,"result":response})
        print(i,name,response["status"],len(response["observations"]),response["elapsed"],flush=True)


def export(args):
    tasks,names,formats,params=experiment()
    cfg=load_json(args.run/"config.json")
    if cfg["plan"]!=params or cfg["judge"]!=file_hash(Path(__file__).with_name("program_judge.py")):
        raise ValueError("Changed reference protocol")
    scratch=ROOT/".work/program-checks"
    scratch.mkdir(exist_ok=True,parents=True)
    check_sandbox(args.python,scratch)
    rows=[]
    seen=set()
    for i,name in enumerate(names,1):
        info={"skill":name,"index":i,"protocol":digest(cfg)}
        data,receipt=checked_record(args.run/name/"submission.json",info)
        result=data["result"]
        if result["status"]!="time_limit":
            if (result["input_hash"]!=digest({"question":tasks[name],"fields":formats[name]})
                    or result["session_hash"] in seen or result["model"]!=cfg["agent"]["model_id"]):
                raise ValueError("Mismatched reference session")
            seen.add(result["session_hash"])
        observation=result["observations"]
        programs=[e for e in observation if e["action"]=="python"]
        refs=[e for e in programs if e.get("reference_called") and e["package"]==name]
        outcome=judge(name,result["submission"],args.python,scratch)
        rows.append({"skill":name,"receipt":receipt,"seconds":result["elapsed"],
                     "loaded":result.get("loaded",[]),"calls":len(refs),
                     "completed_calls":sum(r["exit"]==0 and not r["limit"] for r in refs),
                     "python":len(programs),"usage":result.get("usage"),"steps":result.get("steps"),
                     "submitted":result["status"]=="submitted",**outcome})
        print(name,"calls",len(refs),"passed",outcome["hits"],flush=True)
    return {"configuration":cfg,"rows":rows}


def counts(data):
    _,names,_,params=experiment()
    rows=data["rows"]
    if (params!=data["configuration"]["plan"] or data["configuration"]["sources"]!=source_lock()
            or [r["skill"] for r in rows]!=names or len({r["receipt"] for r in rows})!=7):
        raise ValueError("Unexpected reference study")
    for r in rows:
        if not (0<=r["completed_calls"]<=r["calls"]<=r["python"]
                and r["hits"]==sum(r.get("match",[])) and (r["hits"]==20)==(r["status"]=="passed")
                and (not r["calls"] or r["skill"] in r["loaded"])):
            raise ValueError("Reference activity or grade mismatch")
    return {"all_pass":sum(row["hits"]==20 for row in rows),"n":7,"checks":140,
            "passed_checks":sum(row["hits"] for row in rows),
            "called":sum(row["calls"]>0 for row in rows),
            "completed":sum(row["completed_calls"]>0 for row in rows),
            "submitted":sum(row["submitted"] for row in rows)}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="Exploratory comparison with explicit reference program use")
    cli.add_argument("action",choices=("prepare","run","export","verify"))
    cli.add_argument("--repos",type=Path)
    cli.add_argument("--cache",type=Path,default=ROOT/".work/native")
    cli.add_argument("--model")
    cli.add_argument("--config",type=Path,default=Path.home()/".config/opencode/opencode.json")
    cli.add_argument("--mcp-python",type=Path)
    cli.add_argument("--python",type=Path,default=Path(sys.executable))
    cli.add_argument("--run",type=Path)
    cli.add_argument("--out",type=Path)
    cli.add_argument("--layout",choices=("catalog","packages"),default="packages")
    args=cli.parse_args()
    if args.action=="prepare":
        print(digest(experiment()[3]))
    if args.action=="run":
        if not all([args.repos,args.run,args.model,args.mcp_python]):
            cli.error("Supply local sources, model, MCP interpreter and run directory")
        run(args)
    if args.action in ("export","verify"):
        if not args.out:
            cli.error("Expected --out")
        if args.action=="export":
            if not args.run:
                cli.error("Expected --run")
            data=export(args)
            write_once(args.out/"reference-records.json",data)
            write_once(args.out/"reference-summary.json",counts(data))
        actual=counts(load_json(args.out/"reference-records.json"))
        if actual!=load_json(args.out/"reference-summary.json"):
            raise ValueError("Summary did not reproduce")
        print(actual)
