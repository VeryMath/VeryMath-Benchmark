from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from .agent_files import build_library
from .agentic import check_sandbox, checked_record, save_record
from .opencode_engine import OpenCode, file_hash, isolation, metadata, read_observations
from .protocol import write_once
from .research_judge import commitment
from .research_runtime import (ARMS, ENTRY, INDEX, INSTRUCTIONS, LIMIT, PILOT, PROJECTS, SECONDS,
                              STEPS, TOOLS, connection, question, structure, target)
from .research_snapshot import collect
from .research_tools import Corpus
from .runner import timestamp
from .suite import ROOT, digest, load_json


PROTOCOL="verymath-guided-v1"
SEED=380711
VARIANT="low"
GUIDANCE="""
进度要求：请优先完成一次完整交付。先行动，每次只推进当前环节。工具返回的 next 是进度提示，seconds_elapsed 为用时参考。你负责所有数学内容。
先用英文检索并逐页阅读至少两篇论文，尽快登记猜想。登记前无法试算。用一至四次小范围试算检验猜想，将结果保存到 challenge，之后仍可计算。用 notes 记录准备写入论文的定理和证明。用 experiment 交出完成的程序并查看实际输出。尽早将完整论文交到 paper，交付后仍可补正。若进展受阻，清楚陈述未解决问题。只调用工具或只在聊天中回复都不能代替论文。"""


def pairs():
    rng=random.Random(SEED)
    tasks=sorted(load_json(PROJECTS))
    rng.shuffle(tasks)
    directions=[False,True]*(len(tasks)//2)
    rng.shuffle(directions)
    for name,reverse in zip(tasks,directions,strict=True):
        arms=ARMS[::-1] if reverse else ARMS
        yield [(name,1,arm) for arm in arms]


def design():
    return {**structure(),"protocol":PROTOCOL,"prompt":digest(INSTRUCTIONS+GUIDANCE),
            "schedule":digest(list(pairs())),"repeats":1,"seed":SEED,"variant_request":VARIANT,
            "notebook":file_hash(ROOT/"vmbench/guided_mcp.py")}


def run_one(backend,task,arm,corpus,config):
    with TemporaryDirectory(dir=backend.scratch) as folder:
        room=Path(folder)
        env=isolation(room)
        connection(backend,room,env,arm=="skills",corpus)
        settings=json.loads(env["OPENCODE_CONFIG_CONTENT"])
        cmd=settings["mcp"]["lab"]["command"]
        old=str(ROOT/"vmbench/research_mcp.py")
        if cmd.count(old)!=1:
            raise ValueError("Expected a single research tool service")
        cmd[cmd.index(old)]=str(ROOT/"vmbench/guided_mcp.py")
        settings["agent"]["vmbench"]["prompt"]=INSTRUCTIONS+GUIDANCE
        env["OPENCODE_CONFIG_CONTENT"]=json.dumps(settings,ensure_ascii=False)
        message=question(task)
        write_once(room/"inputs/input.json",{"question":message})
        command=["opencode","--standalone","run","--archived","--agent","vmbench","--format","json",
                 "--log-level","none","--title","Independent mathematics project","--model",
                 backend.model+"#"+VARIANT,ENTRY[arm]+"\n\n"+message]
        begin=time.monotonic()
        timeout=False
        with subprocess.Popen(command,cwd=room/"work",env=env,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True) as proc:
            try:
                out,err=proc.communicate(timeout=SECONDS)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGTERM)
                out,err=proc.communicate(timeout=15)
                timeout=True
        elapsed=round(time.monotonic()-begin,4)
        trace=read_observations(room)
        result={"input_sha":digest(message),"trace":trace,"elapsed":elapsed}
        if timeout:
            snap=collect(room,config)
            if snap["arm"]!=arm or snap["trace"]!=trace or (
                    not config["pilot"] and load_json(PROJECTS)[snap["project"]]!=task):
                raise ValueError("Unexpected timed-out project")
            meta={k:snap[k] for k in ("session_hash","model","steps","usage","tools")}
            meta.update(finish="deadline",accounting={"kind":"database_at_timeout","pending":snap["pending"],
                    "last_observed_seconds":elapsed,"observations":[digest(snap)]})
            status="time_limit"
        else:
            events=[json.loads(line) for line in out.splitlines() if line.strip()]
            errors=[e for e in events if e["type"]=="error"]
            if proc.returncode or errors:
                return {**result,"status":"interrupted","code":proc.returncode,
                        "diagnostic":digest([err.hex(),errors]),
                        "error_types":[e.get("error",{}).get("name") for e in errors]}
            meta=metadata(room,(backend.provider_id,backend.model_id),steps=STEPS,tools=TOOLS)
            sessions={digest(e["sessionID"]) for e in events}
            if sessions!={meta["session_hash"]} or meta["variant"]!=VARIANT:
                raise ValueError("OpenCode session or variant mismatch")
            status="paper" if any(e["action"]=="save" and e["section"]=="paper" for e in trace) else "no_paper"
        used=[e["skill"] for e in meta["tools"] if "skill" in e]
        if ((arm=="control" and used) or (arm=="skills" and trace and not used)
                or any(s not in backend.index for s in used)
                or any(e.get("package") and e["package"] not in used for e in trace)):
            raise ValueError("Invalid method use")
        return {**result,**meta,"status":status,"loaded":used}


def execute(args):
    corpus=Corpus(INDEX,args.corpus,check=True)
    corpus.close()
    args.cache.mkdir(parents=True,exist_ok=True)
    lib=build_library(args.repos,args.cache)
    write_once(args.cache/"registry.json",lib.registry)
    scratch=ROOT/".work/guided-sessions"
    scratch.mkdir(mode=0o700,exist_ok=True,parents=True)
    check_sandbox(args.python,scratch)
    engine=OpenCode(args.config,args.model,args.cache,args.mcp_python,args.python,scratch,layout="packages")
    variants=engine.provider["models"][engine.model_id]["variants"]
    if variants[VARIANT].get("reasoningEffort")!=VARIANT:
        raise ValueError("This provider has no registered low reasoning variant")
    agent={**engine.public,"steps":STEPS,"timeout_seconds":SECONDS,"temperature_requested":0.25,
           "output_request_per_step":LIMIT,"settings_sha":digest(INSTRUCTIONS+GUIDANCE),
           "variant_request":VARIANT}
    for name in ("guided_mcp","guided_runtime","research_runtime","research_tools","research_snapshot"):
        path=ROOT/"vmbench"/(name+".py")
        agent["runner"][path.name]=file_hash(path)
    cfg={"structure":design(),"agent":agent,"methods":digest(lib.registry),"pilot":args.pilot,
         "assessment":commitment()}
    projects=load_json(PROJECTS)
    groups=list(pairs())
    if args.pilot:
        projects={"pilot":PILOT}
        cfg["pilot_task"]=digest(PILOT)
        groups=[[("pilot",1,"skills")]]
    write_once(args.run/"protocol.json",cfg)
    print("Design",digest(cfg),engine.model_id,VARIANT,"groups",len(groups),flush=True)

    def solve(job):
        name,repeat,arm=job
        path=target(args.run,*job)
        record={"name":name,"repeat":repeat,"arm":arm,"protocol":digest(cfg)}
        if path.exists():
            checked_record(path,record)
            return
        start=timestamp()
        res=run_one(engine,projects[name],arm,args.corpus,cfg)
        item={"binding":record,"started":start,"result":res}
        if res["status"]=="interrupted":
            save_record(args.run/"interrupted"/name/f"{repeat}-{arm}-{time.time_ns()}.json",item)
            raise RuntimeError(f"Interrupted research call, preserved {name} {res['error_types']}")
        save_record(path,item)
        print(name,res["status"],res["steps"],res["elapsed"],flush=True)

    count=0
    with ThreadPoolExecutor(max_workers=2) as pool:
        for group in groups:
            todo=any(not target(args.run,*job).exists() for job in group)
            list(pool.map(solve,group))
            count+=int(todo)
            if args.pairs and count>=args.pairs:
                break


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--model",required=True)
    cli.add_argument("--repos",type=Path,required=True)
    cli.add_argument("--run",type=Path,required=True)
    cli.add_argument("--mcp-python",type=Path,required=True)
    cli.add_argument("--python",type=Path,default=Path(sys.executable))
    cli.add_argument("--config",type=Path,default=Path.home()/".config/opencode/opencode.json")
    cli.add_argument("--cache",type=Path,default=ROOT/".work/native")
    cli.add_argument("--corpus",type=Path,default=ROOT/".work/research-papers/pages.sqlite")
    cli.add_argument("--pilot",action="store_true")
    cli.add_argument("--pairs",type=int)
    execute(cli.parse_args())
