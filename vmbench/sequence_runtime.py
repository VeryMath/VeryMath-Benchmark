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
from .guided_runtime import GUIDANCE, VARIANT, design, pairs
from .opencode_engine import OpenCode, file_hash, isolation, metadata, read_observations
from .protocol import write_once
from .research_judge import commitment, records
from .research_runtime import (ENTRY, INDEX, INSTRUCTIONS, PILOT, PROJECTS, SECONDS, STEPS, TOOLS,
                               connection, question, target)
from .research_snapshot import collect
from .runner import timestamp
from .suite import ROOT, digest, load_json


PROTOCOL="verymath-guided-sequence-v1"
SEQUENCE=load_json(ROOT/"research/sequence.json")
PROMPT=("本次同时要求使用以下六种原生 Skill，每项都要使用 skill 工具加载，"
        "并结合它指导对应的研究环节。按顺序加载，每项一次即可。"
        "检索文献前先加载 {reading}，登记猜想前加载 {conjecture}，"
        "进行反例试算前加载 {challenge}，写 notes 证明时先加载 {proof}，"
        "交付程序前加载 {experiment}，提交论文前加载 {paper}。"
        "可在开始时一次调用多个工具。必须自行完成数学推导与论文，不在成稿中提及包名。").format(**SEQUENCE)


def sequence_order():
    keys=sorted(load_json(PROJECTS))
    random.Random(37411).shuffle(keys)
    return keys


def combined_design():
    return {**design(),"protocol":PROTOCOL,"arms":["control","skills","sequence"],
            "additional_order":sequence_order(),"sequence":SEQUENCE,
            "sequence_prompt":digest(PROMPT),"sequence_service":file_hash(ROOT/"vmbench/sequence_mcp.py")}


def trials():
    return [group+[(group[0][0],1,"sequence")] for group in pairs()]


def sequence_session(engine,task,config,db):
    with TemporaryDirectory(dir=engine.scratch) as folder:
        room=Path(folder)
        env=isolation(room)
        connection(engine,room,env,True,db)
        app=json.loads(env["OPENCODE_CONFIG_CONTENT"])
        cmd=app["mcp"]["lab"]["command"]
        pos=cmd.index(str(ROOT/"vmbench/research_mcp.py"))
        cmd[pos]=str(ROOT/"vmbench/sequence_mcp.py")
        app["agent"]["vmbench"]["prompt"]=INSTRUCTIONS+GUIDANCE+"\n"+PROMPT
        env["OPENCODE_CONFIG_CONTENT"]=json.dumps(app,ensure_ascii=False)
        message=question(task)
        write_once(room/"inputs/input.json",{"question":message})
        command=["opencode","--standalone","run","--archived","--agent","vmbench","--format","json",
                 "--log-level","none","--title","Independent mathematics project","--model",
                 engine.model+"#"+VARIANT,ENTRY["skills"]+"\n\n"+message]
        started=time.monotonic()
        timeout=False
        with subprocess.Popen(command,cwd=room/"work",env=env,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True) as proc:
            try:
                out,err=proc.communicate(timeout=SECONDS)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGTERM)
                out,err=proc.communicate(timeout=15)
                timeout=True
        trace=read_observations(room)
        result={"elapsed":round(time.monotonic()-started,4),"input_sha":digest(message),"trace":trace}
        if timeout:
            snap=collect(room,config)
            if (snap["arm"]!="skills" or snap["trace"]!=trace or
                    (not config["pilot"] and load_json(PROJECTS)[snap["project"]]!=task)):
                raise ValueError("Wrong project at deadline")
            meta={k:snap[k] for k in ("session_hash","model","steps","usage","tools")}
            meta.update(finish="deadline",accounting={"kind":"database_at_timeout","pending":snap["pending"],
                        "last_observed_seconds":result["elapsed"],"observations":[digest(snap)]})
            status="time_limit"
        else:
            events=[json.loads(line) for line in out.splitlines() if line.strip()]
            errors=[e for e in events if e["type"]=="error"]
            if proc.returncode or errors:
                return {**result,"status":"interrupted","code":proc.returncode,
                        "diagnostic":digest([err.hex(),errors]),
                        "error_types":[e.get("error",{}).get("name") for e in errors]}
            meta=metadata(room,(engine.provider_id,engine.model_id),steps=STEPS,tools=TOOLS)
            if {digest(e["sessionID"]) for e in events}!={meta["session_hash"]} or meta["variant"]!=VARIANT:
                raise ValueError("Unexpected OpenCode model variant or session")
            status="paper" if any(e["action"]=="save" and e["section"]=="paper" for e in trace) else "no_paper"
        used=[t["skill"] for t in meta["tools"] if "skill" in t]
        if ((trace and not used) or any(s not in engine.index for s in used)
                or any(e.get("package") and e["package"] not in used for e in trace)
                or (any(e["action"]=="save" and e["section"]=="paper" for e in trace)
                    and not set(SEQUENCE.values())<=set(used))):
            raise ValueError("Incorrect native Skill exposure")
        return {**result,**meta,"status":status,"loaded":used}


def verify_base(cfg):
    base=cfg["paired"]
    if (cfg["structure"]!=combined_design() or base["structure"]!=design() or base["pilot"]
            or cfg["methods"]!=base["methods"] or cfg["assessment"]!=base["assessment"]
            or cfg["agent"]!=base["agent"]):
        raise ValueError("The supplemental sessions must use the same study design, agent and methods")


def prepare(args):
    from .research_studies import bindings
    from .research_tools import Corpus
    corpus=Corpus(INDEX,args.corpus,check=True)
    corpus.close()
    lib=build_library(args.repos,args.cache)
    write_once(args.cache/"registry.json",lib.registry)
    scratch=ROOT/".work/sequence-sessions"
    scratch.mkdir(mode=0o700,parents=True,exist_ok=True)
    check_sandbox(args.python,scratch)
    backend=OpenCode(args.config,args.model,args.cache,args.mcp_python,args.python,scratch,layout="packages")
    base=load_json(args.paired/"protocol.json")
    agent=base["agent"]
    for k in ("model_id","host","mcp_version","provider_adapter","layout","configured_effort"):
        if agent[k]!=backend.public[k]:
            raise ValueError("Engine changed between comparisons")
    for filename,sha in agent["runner"].items():
        if file_hash(ROOT/"vmbench"/filename)!=sha:
            raise ValueError(f"Source changed after the paired trial: {filename}")
    if backend.provider["models"][backend.model_id]["variants"][VARIANT]["reasoningEffort"]!=VARIANT:
        raise ValueError("Missing GLM variant")
    if not set(SEQUENCE.values())<=set(lib.registry):
        raise ValueError("Missing method")
    config={"agent":agent,"paired":base,"structure":combined_design(),"methods":digest(lib.registry),
            "pilot":args.pilot,"assessment":commitment(),"sequence_driver":file_hash(Path(__file__))}
    verify_base(config)
    if args.pilot:
        config["pilot_task"]=digest(PILOT)
    write_once(args.run/"protocol.json",config)
    if not args.pilot:
        # 以原始摘要引用已取得的配对记录。基线不推理第二次。
        for binding,_,receipt in bindings(args.paired):
            job=(binding["name"],binding["repeat"],binding["arm"])
            source=target(args.paired,*job)
            item=load_json(source)
            if item["receipt"]!=receipt:
                raise ValueError("Original result changed")
            write_once(target(args.run,*job),item)
            grade_path=records(args.paired,binding)
            if grade_path.exists():
                # 复用首次独立判题，不因重复运行的系统负载差异改变单例结果。
                grade=load_json(grade_path)
                if grade["receipt"]!=receipt:
                    raise ValueError("Reference grade refers to a different submission")
                write_once(records(args.run,binding),grade)
    return config,backend


def execute(args):
    cfg,engine=prepare(args)
    print("Protocol",digest(cfg),"baseline",digest(cfg["paired"]),flush=True)
    keys=["pilot"] if args.pilot else sequence_order()
    tasks={"pilot":PILOT} if args.pilot else load_json(PROJECTS)
    def solve(name):
        path=target(args.run,name,1,"sequence")
        binding={"name":name,"repeat":1,"arm":"sequence","protocol":digest(cfg)}
        if path.exists():
            checked_record(path,binding)
            return
        start=timestamp()
        res=sequence_session(engine,tasks[name],cfg,args.corpus)
        item={"binding":binding,"result":res,"started":start}
        if res["status"]=="interrupted":
            save_record(args.run/"interrupted"/name/f"sequence-{time.time_ns()}.json",item)
            raise RuntimeError(f"Provider failed on {name} {res['error_types']}")
        save_record(path,item)
        print(name,res["status"],res["steps"],res["elapsed"],len(set(res["loaded"])),flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(0,len(keys),2):
            list(pool.map(solve,keys[i:i+2]))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--model",required=True)
    cli.add_argument("--repos",type=Path,required=True)
    cli.add_argument("--paired",type=Path,required=True)
    cli.add_argument("--run",type=Path,required=True)
    cli.add_argument("--mcp-python",type=Path,required=True)
    cli.add_argument("--python",type=Path,default=Path(sys.executable))
    cli.add_argument("--config",type=Path,default=Path.home()/".config/opencode/opencode.json")
    cli.add_argument("--cache",type=Path,default=ROOT/".work/native")
    cli.add_argument("--corpus",type=Path,default=ROOT/".work/research-papers/pages.sqlite")
    cli.add_argument("--pilot",action="store_true")
    execute(cli.parse_args())
