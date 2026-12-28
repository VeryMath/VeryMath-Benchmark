from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import permutations
import json
import os
from pathlib import Path
import random
import signal
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from .agent_files import build_library
from .agentic import check_sandbox, checked_record, save_record
from .guided_runtime import GUIDANCE
from .opencode_engine import OpenCode, file_hash, isolation
from .protocol import write_once
from .research_judge import commitment
from .research_runtime import ENTRY, INDEX, INSTRUCTIONS, PILOT, PROJECTS, connection, question, structure, target
from .research_snapshot import collect
from .research_tools import Corpus
from .runner import timestamp
from .sequence_runtime import PROMPT, SEQUENCE
from .suite import ROOT, digest, load_json


PROTOCOL="verymath-max-v1"
MODEL="glm-5.3-flash"
VARIANT="max"
ARMS=("control","skills","sequence")
SEED=20261229
STEPS=120
SECONDS=5400
OUTPUT=32000
PREVIOUS="总预算 40 个模型步骤，20 分钟，单次回复上限 8192 token。"
BUDGET=f"总预算 {STEPS} 个模型步骤，{SECONDS//60} 分钟，单次回复请求上限 {OUTPUT} token。"
if INSTRUCTIONS.count(PREVIOUS)!=1:
    raise ValueError("Review the base prompt before changing its budget")
COMMON=INSTRUCTIONS.replace(PREVIOUS,BUDGET)+GUIDANCE
SCRIPTS=("max_runtime","max_mcp","guided_mcp","sequence_mcp","research_runtime","research_snapshot",
         "research_tools","opencode_engine","agent_mcp","calculator")


def prompts(arm):
    if arm not in ARMS:
        raise ValueError("Unknown research condition")
    return COMMON+("\n"+PROMPT if arm=="sequence" else "")


def blocks():
    rng=random.Random(SEED)
    names=sorted(load_json(PROJECTS))
    rng.shuffle(names)
    ordering=list(permutations(ARMS))+[ARMS,ARMS[1:]+ARMS[:1]]
    rng.shuffle(ordering)
    return [[(name,1,arm) for arm in order] for name,order in zip(names,ordering,strict=True)]


def design():
    return {**structure(),"protocol":PROTOCOL,"arms":list(ARMS),"repeats":1,"seed":SEED,
            "variant_request":VARIANT,"steps":STEPS,"seconds":SECONDS,"max_step_output":OUTPUT,
            "sequence":SEQUENCE,"schedule":digest(blocks()),"prompt":digest(COMMON),
            "prompts":{arm:digest(prompts(arm)) for arm in ARMS},
            "notebook":file_hash(ROOT/"vmbench/max_mcp.py"),"workers":2}


def verify_config(config):
    agent=config["agent"]
    if (config["structure"]!=design() or agent["model_id"]!=MODEL or
            agent["steps"]!=STEPS or agent["timeout_seconds"]!=SECONDS or
            agent["settings_sha"]!=digest(COMMON) or agent["output_request_per_step"]!=OUTPUT or
            agent["variant_request"]!=VARIANT or agent["requested_effort"]!=VARIANT or
            agent["layout"]!="packages" or agent["temperature_requested"]!=0.25):
        raise ValueError("Changed MAX research design")


def configure(engine,env,room,corpus,arm,deadline):
    connection(engine,room,env,arm!="control",corpus)
    conf=json.loads(env["OPENCODE_CONFIG_CONTENT"])
    mcp=conf["mcp"]["lab"]["command"]
    mcp[mcp.index(str(ROOT/"vmbench/research_mcp.py"))]=str(ROOT/"vmbench/max_mcp.py")
    mcp.extend(["--steps",str(STEPS),"--deadline",str(deadline)])
    if arm=="sequence":
        mcp.append("--sequence")
    conf["agent"]["vmbench"].update(prompt=prompts(arm),steps=STEPS)
    options=conf["provider"][engine.provider_id]["models"][MODEL]["options"]
    # 只改隔离进程内的副本，同时指定模型变体与请求档位。
    options["reasoningEffort"]=VARIANT
    env["OPENCODE_CONFIG_CONTENT"]=json.dumps(conf,ensure_ascii=False)
    env["OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX"]=str(OUTPUT)


def read_effort(room,provider):
    dbpath=room/"data/opencode/opencode.db"
    with sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True) as db:
        # 逐步检查模型与档位，不导出私人思考内容。
        steps=db.execute("""SELECT json_extract(data,'$.model.id'),json_extract(data,'$.model.variant'),
                    json_extract(data,'$.model.providerID'),json_extract(data,'$.tokens.input'),
                    json_extract(data,'$.tokens.output'),json_extract(data,'$.finish')
                    FROM session_message WHERE type='assistant' ORDER BY seq""").fetchall()
    db.close()
    if not 0<len(steps)<=STEPS or any(s[:3]!=(MODEL,VARIANT,provider) for s in steps):
        raise ValueError("Missing or changed MAX variant in OpenCode messages")
    return [{"variant":v,"input":n,"output":m,"finish":finish} for _,v,_,n,m,finish in steps]


def check_exposure(r,arm,registry):
    loaded=[e["skill"] for e in r["tools"] if "skill" in e]
    if (r["loaded"]!=loaded or any(k not in registry for k in loaded)
            or (arm=="control" and loaded) or (arm!="control" and r["trace"] and not loaded)
            or any(e.get("package") and e["package"] not in loaded for e in r["trace"])):
        raise ValueError("Invalid method exposure")
    if (arm=="sequence" and any(e["action"]=="save" and e["section"]=="paper" for e in r["trace"])
            and not set(SEQUENCE.values())<=set(loaded)):
        raise ValueError("Expected the six specified methods before saving a paper")


def verify_steps(r):
    timeline=r["step_ledger"]
    if (r["variant"]!=VARIANT or len(timeline)!=r["steps"] or not 0<len(timeline)<=STEPS
            or any(s["variant"]!=VARIANT for s in timeline)
            or (r["status"]!="time_limit" and any(s["input"] is None or s["output"] is None for s in timeline))):
        raise ValueError("Unverified effort settings or missing usage")
    for field in ("input","output"):
        if sum(s[field] for s in timeline if s[field] is not None)!=r["usage"][field]:
            raise ValueError("Per-step OpenCode usage does not sum to session usage")
    if any(used+left!=STEPS or not 0<=remaining<=SECONDS for used,left,remaining in r["budget"]):
        raise ValueError("Inconsistent notebook budget")
    if len(r["budget"])!=len(r["trace"]) and r["status"]!="time_limit":
        raise ValueError("Unaccounted notebook calls")


def session(engine,config,name,arm,corpus):
    task=PILOT if config["pilot"] else load_json(PROJECTS)[name]
    message=question(task)
    entry="control" if arm=="control" else "skills"
    with TemporaryDirectory(dir=engine.scratch) as folder:
        room=Path(folder)
        env=isolation(room)
        write_once(room/"inputs/input.json",{"question":message})
        command=["opencode","--standalone","run","--archived","--agent","vmbench","--format","json",
                 "--log-level","none","--title","Independent mathematics project","--model",
                 engine.model+"#"+VARIANT,ENTRY[entry]+"\n\n"+message]
        start=time.monotonic()
        configure(engine,env,room,corpus,arm,start+SECONDS)
        timeout=False
        with subprocess.Popen(command,cwd=room/"work",env=env,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True) as proc:
            try:
                out,err=proc.communicate(timeout=SECONDS)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGTERM)
                out,err=proc.communicate(timeout=15)
                timeout=True
        duration=round(time.monotonic()-start,4)
        raw=[] if timeout else [json.loads(line) for line in out.splitlines() if line.strip()]
        failures=[e for e in raw if e["type"]=="error"]
        if not timeout and (failures or proc.returncode):
            return {"status":"interrupted","code":proc.returncode,"elapsed":duration,
                    "error_types":[e.get("error",{}).get("name") for e in failures],
                    "diagnostic":digest([err.hex(),failures])}
        observed=collect(room,config)
        if observed["project"]!=name or observed["arm"]!=entry:
            raise ValueError("Session question or group changed")
        if not timeout and {digest(e["sessionID"]) for e in raw}!={observed["session_hash"]}:
            raise ValueError("Session identity changed")
        ledger=read_effort(room,engine.provider_id)
        trail=observed["trace"]
        clock=room/"budget.jsonl"
        timing=[json.loads(line) for line in clock.read_text().splitlines()] if clock.is_file() else []
        saved=any(e["action"]=="save" and e["section"]=="paper" for e in trail)
        result={k:observed[k] for k in ("session_hash","model","steps","usage","tools","trace")}
        result.update(input_sha=digest(message),elapsed=duration,variant=VARIANT,step_ledger=ledger,
                      budget=timing,loaded=[t["skill"] for t in observed["tools"] if "skill" in t],
                      status="time_limit" if timeout else "paper" if saved else "no_paper",
                      finish="deadline" if timeout else ledger[-1]["finish"])
        if timeout:
            result["accounting"]={"kind":"database_at_timeout","pending":observed["pending"],
                                  "last_observed_seconds":duration,"observations":[digest(observed)]}
        return result


def prepare(args):
    library=Corpus(INDEX,args.corpus,check=True)
    library.close()
    args.cache.mkdir(parents=True,exist_ok=True)
    lib=build_library(args.repos,args.cache)
    write_once(args.cache/"registry.json",lib.registry)
    if not set(SEQUENCE.values())<=lib.registry.keys():
        raise ValueError("Missing required research methods")
    scratch=ROOT/".work/max-sessions"
    scratch.mkdir(parents=True,exist_ok=True,mode=0o700)
    check_sandbox(args.python,scratch)
    engine=OpenCode(args.config,args.model,args.cache,args.mcp_python,args.python,scratch,layout="packages")
    if (engine.model_id!=MODEL or engine.provider["models"][MODEL]["variants"][VARIANT]["reasoningEffort"]!=VARIANT):
        raise ValueError("GLM-5.3-Flash with max reasoning is required")
    agent=deepcopy(engine.public)
    agent.update(steps=STEPS,timeout_seconds=SECONDS,temperature_requested=.25,settings_sha=digest(COMMON),
                 variant_request=VARIANT,requested_effort=VARIANT,output_request_per_step=OUTPUT)
    for module in SCRIPTS:
        file=ROOT/"vmbench"/(module+".py")
        agent["runner"][file.name]=file_hash(file)
    cfg={"structure":design(),"agent":agent,"methods":digest(lib.registry),"assessment":commitment(),
         "pilot":args.pilot}
    if args.pilot:
        cfg["pilot_task"]=digest(PILOT)
    verify_config(cfg)
    write_once(args.run/"protocol.json",cfg)
    return engine,cfg


def run(args):
    engine,cfg=prepare(args)
    jobs=[("pilot",1,"sequence")] if args.pilot else [job for group in blocks() for job in group]
    print("Verified design",digest(cfg),MODEL,VARIANT,STEPS,SECONDS,"sessions",len(jobs),flush=True)
    def worker(job):
        name,repeat,arm=job
        path=target(args.run,*job)
        binding={"name":name,"repeat":repeat,"arm":arm,"protocol":digest(cfg)}
        if path.exists():
            record,_=checked_record(path,binding)
            result=record["result"]
        else:
            started=timestamp()
            result=session(engine,cfg,name,arm,args.corpus)
            record={"started":started,"binding":binding,"result":result}
            if result["status"]=="interrupted":
                save_record(args.run/"interrupted"/name/f"{time.time_ns()}.json",record)
                raise RuntimeError(f"OpenCode interruption on {name}: {result['error_types']}")
            # 先保留原始结果，核验失败时不得重新抽取会话。
            save_record(path,record)
        verify_steps(result)
        check_exposure(result,arm,engine.index)
        print(name,result["status"],result["variant"],result["steps"],result["elapsed"],flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(0,len(jobs),2):
            list(pool.map(worker,jobs[i:i+2]))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--run",type=Path,required=True)
    cli.add_argument("--repos",type=Path,required=True)
    cli.add_argument("--model",required=True)
    cli.add_argument("--mcp-python",type=Path,required=True)
    cli.add_argument("--config",type=Path,default=Path.home()/".config/opencode/opencode.json")
    cli.add_argument("--cache",type=Path,default=ROOT/".work/native")
    cli.add_argument("--python",type=Path,default=Path(sys.executable))
    cli.add_argument("--corpus",type=Path,default=ROOT/".work/research-papers/pages.sqlite")
    cli.add_argument("--pilot",action="store_true")
    run(cli.parse_args())
