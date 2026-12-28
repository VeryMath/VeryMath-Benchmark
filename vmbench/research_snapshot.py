import argparse
import datetime as dt
import json
from pathlib import Path
import sqlite3
import time

from .agentic import save_record
from .opencode_engine import read_observations
from .research_runtime import ENTRY, PROJECTS, TOOLS, question
from .suite import ROOT, digest, load_json


def collect(room,config):
    path=room/"data/opencode/opencode.db"
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
        db.execute("BEGIN")
        session,=db.execute("""SELECT id,time_created,time_updated,tokens_input,tokens_output,
            tokens_reasoning,tokens_cache_read,tokens_cache_write,share_url FROM session_v2""").fetchall()
        user,=db.execute("SELECT data FROM session_message WHERE type='user'").fetchall()
        matches=[(name,arm) for name,data in load_json(PROJECTS).items() for arm,entry in ENTRY.items()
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


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--run",required=True,type=Path)
    cli.add_argument("--watch-limit",action="store_true")
    args=cli.parse_args()
    if args.watch_limit:
        observe_guard(args.run)
    else:
        snapshot(args.run)
