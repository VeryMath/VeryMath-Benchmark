import argparse
import datetime as dt
import json
from pathlib import Path
import sqlite3
import time

from .agentic import save_record
from .opencode_engine import read_observations
from .research_runtime import ENTRY, PILOT, PROJECTS, TOOLS, question, schedule, target
from .suite import ROOT, digest, load_json


def collect(room,config):
    path=room/"data/opencode/opencode.db"
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
        db.execute("BEGIN")
        session,=db.execute("""SELECT id,time_created,time_updated,tokens_input,tokens_output,
            tokens_reasoning,tokens_cache_read,tokens_cache_write,share_url FROM session_v2""").fetchall()
        user,=db.execute("SELECT data FROM session_message WHERE type='user'").fetchall()
        projects={"pilot":PILOT} if config["pilot"] else load_json(PROJECTS)
        matches=[(name,arm) for name,data in projects.items() for arm,entry in ENTRY.items()
                 if json.loads(user[0])["text"]==entry+"\n\n"+question(data)]
        if len(matches)!=1 or session[-1]:
            raise ValueError("Not a registered independent research session")
        utterances=[json.loads(row[0]) for row in db.execute(
            "SELECT data FROM session_message WHERE type='assistant' ORDER BY seq")]
        if any(r["agent"]!="vmbench" or r["model"]["id"]!=config["agent"]["model_id"] for r in utterances):
            raise ValueError("Unexpected assistant")
        actions=[]
        for raw, in db.execute("SELECT data FROM session_part WHERE type='tool' ORDER BY time_created,ordinal"):
            s=json.loads(raw)
            item={"action":s["name"],"status":s["state"]["status"]}
            if item["status"]=="completed":
                if item["action"] not in TOOLS:
                    raise ValueError("Unexpected action")
                if item["action"]=="skill":
                    item["skill"]=s["state"]["input"]["id"]
            actions.append(item)
        trace=read_observations(room)
    db.close()
    now=dt.datetime.now(dt.timezone.utc)
    return {"protocol":digest(config),"project":matches[0][0],"arm":matches[0][1],
            "observed":now.isoformat(),"created":session[1],"updated":session[2],
            "session_hash":digest(session[0]),"model":config["agent"]["model_id"],"steps":len(utterances),
            "pending":sum("tokens" not in r for r in utterances),"trace":trace,"tools":actions,
            "usage":dict(zip(("input","output","reasoning","cache_read","cache_write"),session[3:8],strict=True))}


def snapshot(run,*,older_than=0):
    config=load_json(run/"protocol.json")
    selected=[]
    for db in (ROOT/".work/project-sessions").glob("*/data/opencode/opencode.db"):
        room=db.parents[2]
        if older_than and time.time()-room.stat().st_birthtime<older_than:
            continue
        try:
            data=collect(room,config)
        except (FileNotFoundError,sqlite3.OperationalError):
            if room.exists() and db.exists():
                raise
            continue
        name=data["session_hash"]
        path=run/"observation-checks"/name/(digest(data)+".json")
        save_record(path,data)
        selected.append((data["steps"],data["pending"],len(data["trace"])))
    if selected:
        print("Observed steps, pending replies and saved actions",sorted(selected),flush=True)


def observe_guard(run):
    # 仅在当前试验接近限时时取证。不控制推理进程，也不提交或更改答案。
    end=time.monotonic()+16*1250
    last_seen=time.monotonic()
    scratch=ROOT/".work/project-sessions"
    while time.monotonic()<end and time.monotonic()-last_seen<60:
        if any(scratch.iterdir()):
            last_seen=time.monotonic()
            snapshot(run,older_than=1140)
        time.sleep(6)


def stalled_submissions(run):
    config=load_json(run/"protocol.json")
    signature=digest(config)
    seconds=config["structure"]["seconds"]
    tasks=load_json(PROJECTS)
    allocated={load_json(f)["result"]["session_hash"] for f in (run/"records").glob("*/*.json")}
    for loc in (run/"observation-checks").iterdir():
        if loc.name in allocated:
            continue
        snapshots=[]
        for path in loc.glob("*.json"):
            data=load_json(path)
            receipt=data.pop("receipt")
            if (digest(data)!=path.stem or receipt!=path.stem or data["session_hash"]!=loc.name
                    or data["protocol"]!=signature):
                raise ValueError("Invalid observation record")
            snapshots.append(data)
        snapshots.sort(key=lambda x:x["observed"])
        last=snapshots[-1]
        elapsed=dt.datetime.fromisoformat(last["observed"]).timestamp()-last["created"]/1000
        if not seconds-12<=elapsed<=seconds+1 or not last["pending"]:
            continue
        if any(db.parents[2].exists() for db in (ROOT/".work/project-sessions").glob("*/data/opencode/opencode.db")):
            raise ValueError("Finish and inspect the failed scheduler before recovery")
        if len(snapshots)<2 or snapshots[-2]["trace"]!=last["trace"]:
            raise ValueError("Cannot certify last saved work at the deadline")
        name,arm=last["project"],last["arm"]
        job=next(j for pair in schedule(tasks) for j in pair
                 if j[0]==name and j[2]==arm and not target(run,*j).exists())
        trace=last["trace"]
        loads=[tool["skill"] for tool in last["tools"] if "skill" in tool]
        if (arm=="control" and loads) or (arm=="skills" and trace and not loads):
            raise ValueError("Inconsistent method access")
        binding={"name":name,"repeat":job[1],"arm":arm,"protocol":signature}
        stamp=dt.datetime.fromtimestamp(last["created"]/1000,dt.timezone.utc).isoformat()
        evidence={"kind":"deadline_pending_usage","last_observed_seconds":round(elapsed,3),
                  "observations":[digest(s) for s in snapshots[-2:]],"pending":last["pending"]}
        result={k:last[k] for k in ("session_hash","model","steps","trace","tools","usage")}
        result.update(status="time_limit",finish="deadline",elapsed=seconds,loaded=loads,
                      input_sha=digest(question(tasks[name])),accounting=evidence)
        yield target(run,*job),{"binding":binding,"started":stamp,"result":result}


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--run",required=True,type=Path)
    cli.add_argument("--watch-limit",action="store_true")
    cli.add_argument("--record-confirmed-timeout",action="store_true",
                     help="Only after a confirmed deadline with missing final token metadata. Preserve reported usage, including no estimate for pending calls.")
    args=cli.parse_args()
    if args.record_confirmed_timeout:
        results=list(stalled_submissions(args.run))
        if not results:
            raise ValueError("No stalled deadline with matching evidence")
        for path,item in results:
            save_record(path,item)
        print("Confirmed timeouts preserved",len(results))
    elif args.watch_limit:
        observe_guard(args.run)
    else:
        snapshot(args.run)
