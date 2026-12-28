from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import os
from pathlib import Path
import random
import tempfile

from .agent_files import build_library
from .calculator import compute
from .opencode_engine import OpenCode, file_hash
from .protocol import write_once
from .suite import ROOT, digest, load_json, read_suite, source_lock, suite_id


ARMS=("none","native","named")
SEED=133983
SUITE="2f68a855e3fdfbf99591ed520d055cb8f027f77668ed3c576fd6fbca1143783a"


def schedule(cases):
    if suite_id(cases)!=SUITE:
        raise ValueError("The 156 questions must match the frozen primary experiment")
    rng=random.Random(SEED)
    keys=sorted(cases)
    rng.shuffle(keys)
    for key in keys:
        modes=list(ARMS)
        rng.shuffle(modes)
        for arm in modes:
            yield key,arm


def checked_record(path,binding):
    value=load_json(path)
    receipt=value.pop("receipt")
    if digest(value)!=receipt or value["binding"]!=binding:
        raise ValueError(f"Stale or partial record {path.name}")
    return value,receipt


def plan_rows(cfg,cases):
    signature=digest(cfg)
    for n,(key,arm) in enumerate(schedule(cases),1):
        yield {"index":n,"key":key,"arm":arm,"protocol":signature}


def save_record(path,value):
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        temp=Path(scratch)/"record.json"
        write_once(temp,dict(value,receipt=digest(value)))
        os.link(temp,path)


def check_sandbox(python,scratch):
    with tempfile.TemporaryDirectory(dir=scratch) as test:
        result=compute("import math, sympy, networkx;print(math.comb(21,8),sympy.partition(8))",
                       python,Path(test),scratch)
        if result["exit"]!=0 or result["output"].strip()!="203490 22":
            raise RuntimeError("Calculator preflight failed")
        for check in [f"open({str(ROOT/'tasks/reading.json')!r}).read(1)",
                      "import socket; socket.socket().bind(('127.0.0.1',0))"]:
            result=compute(check,python,Path(test),scratch)
            if result["exit"]==0 or "PermissionError" not in result["output"]:
                raise RuntimeError("Calculator isolation failed")


def prepare(repos,cache):
    cache.mkdir(exist_ok=True,parents=True)
    lib=build_library(repos,cache)
    write_once(cache/"registry.json",lib.registry)
    cases=read_suite()
    index=list(schedule(cases))
    print("Tasks",len(cases),"Native Skills",len(lib.registry),"Sessions",len(index),
          "Schedule",digest(index),flush=True)
    return lib,cases


def execute(args):
    lib,cases=prepare(args.repos,args.cache)
    if args.action=="prepare":
        return
    scratch=ROOT/".work"/"opencode-sessions"
    scratch.mkdir(exist_ok=True,parents=True,mode=0o700)
    check_sandbox(args.python,scratch)
    backend=OpenCode(args.config,args.model,args.cache,args.mcp_python,args.python,scratch,layout=args.layout)
    settings={"protocol":"opencode-agentic-v1","suite":SUITE,"sources":source_lock(),
              "agent":backend.public,"engine_sha256":file_hash(Path(__file__)),
              "registry_sha256":digest(lib.registry),"schedule_sha256":digest(list(schedule(cases))),
              "arms":list(ARMS),"order_seed":SEED,"workers":args.workers}
    if not args.run:
        raise ValueError("Supply --run")
    write_once(args.run/"config.json",settings)
    jobs=[]
    for binding in plan_rows(settings,cases):
        path=args.run/"sessions"/binding["key"]/(binding["arm"]+".json")
        if path.exists():
            checked_record(path,binding)
        else:
            jobs.append((binding,path))
    print("OpenCode",backend.public["host"],backend.public["model_id"],"remaining",len(jobs),
          "config",digest(settings),flush=True)
    def solve(job):
        binding,path=job
        start=dt.datetime.now(dt.timezone.utc).isoformat()
        answer=backend.run(cases[binding["key"]],binding["arm"])
        data={"binding":binding,"started":start,"result":answer}
        save_record(path,data)
        print(binding["index"],binding["key"],binding["arm"],answer["status"],
              answer.get("steps"),len(answer.get("loaded",[])),answer["elapsed"],flush=True)
    if args.count is not None:
        if args.count<1:
            raise ValueError("Count must be positive")
        jobs=jobs[:args.count]
    # 每次只发出当前一批，遇到基础设施异常不扩大调用范围。
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for begin in range(0,len(jobs),args.workers):
            list(pool.map(solve,jobs[begin:begin+args.workers]))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="Isolated OpenCode agentic comparison on macOS")
    cli.add_argument("action",choices=("prepare","run"))
    cli.add_argument("--repos",type=Path,required=True)
    cli.add_argument("--cache",type=Path,default=ROOT/".work/native")
    cli.add_argument("--model",help="Configured OpenCode provider/model ID")
    cli.add_argument("--config",type=Path,default=Path.home()/".config/opencode/opencode.json")
    cli.add_argument("--mcp-python",type=Path,help="Interpreter with mcp.server.fastmcp")
    cli.add_argument("--python",type=Path,default=Path(os.sys.executable))
    cli.add_argument("--workers",type=int,choices=(1,2),default=1)
    cli.add_argument("--run",type=Path)
    cli.add_argument("--count",type=int,help="Maximum number of pending sessions to start")
    cli.add_argument("--layout",choices=("catalog","packages"),default="catalog")
    args=cli.parse_args()
    if args.action=="run" and not all([args.model,args.run,args.mcp_python]):
        cli.error("run requires --model, --run and --mcp-python")
    execute(args)
