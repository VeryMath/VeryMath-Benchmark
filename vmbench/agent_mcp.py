from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import sys
import time

from mcp.server.fastmcp import FastMCP

sys.path.insert(0,str(Path(__file__).resolve().parent))
from calculator import compute
from reference_targets import REFERENCE


def cli():
    parser=argparse.ArgumentParser()
    parser.add_argument("--room",type=Path,required=True)
    parser.add_argument("--python",type=Path,required=True)
    parser.add_argument("--library",type=Path)
    return parser.parse_args()


def log_event(room, event):
    with (room/"actions.jsonl").open("a",encoding="utf-8") as stream:
        stream.write(json.dumps(event,ensure_ascii=False,allow_nan=False)+"\n")


def available_package(room,library,name):
    if not name:
        return room/"inputs"
    if library is None:
        raise ValueError("Only the task's supplied inputs are available here")
    packages=json.loads((library/"registry.json").read_bytes())
    if name not in packages:
        raise ValueError("Package outside the fixed catalog")
    db=(room/"data/opencode/opencode.db").resolve()
    with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as connection:
        records=connection.execute("SELECT data FROM session_part WHERE type=?",("tool",)).fetchall()
    loaded={part["state"]["input"].get("id") for raw, in records for part in [json.loads(raw)]
            if part["name"]=="skill" and part["state"]["status"]=="completed"}
    if name not in loaded:
        raise ValueError("Use the native skill tool to load this package before reading its material")
    entry=packages[name]
    directory=library/"packages"/entry["repo"]/Path(entry["path"]).parent
    if hashlib.sha256((directory/"SKILL.md").read_bytes()).hexdigest()!=entry["sha256"]:
        raise RuntimeError("Changed Skill content")
    return directory


def main():
    args=cli()
    room=args.room.resolve(strict=True)
    service=FastMCP("bench")

    @service.tool(description="Read the full task input and the requested fields from this session's input.json.")
    def material()->str:
        log_event(room,{"action":"material","at":time.time()})
        return (room/"inputs/input.json").read_text(encoding="utf-8")

    @service.tool(description="Run your own Python for up to 8 CPU seconds in an isolated calculator. Available libraries include fractions, itertools, math, NumPy, NetworkX, SymPy and SciPy. Print the result. Default working directory contains input.json. To read examples or run a script from a previously loaded Skill, set package to its exact ID. Only the chosen input directory is readable. No network or shell. Variables do not persist.")
    def python(code:str,package:str="")->str:
        root=available_package(room,args.library,package)
        watch=None
        if package in REFERENCE:
            name,fn=REFERENCE[package]
            watch=(str((root/name).resolve(strict=True)),fn)
        trial=compute(code,args.python,root,room/"tmp",watch=watch)
        log_event(room,{"action":"python","package":package,"exit":trial["exit"],"limit":trial["limit"],
                        "reference_called":trial.get("reference_called",False),
                        "code_sha256":hashlib.sha256(code.encode()).hexdigest(),"at":time.time()})
        return json.dumps(trial,ensure_ascii=False)

    @service.tool(description="Save a proposed solution as a file for this task. Pass answer as a flat JSON array with exact field order and reason as a short checkable justification. This checks format only. You may revise the file by calling again. Only the latest successfully saved file is scored.")
    def submit(answer:list[bool | int | float | str],reason:str)->str:
        if (not answer or len(answer)>32 or not reason.strip() or len(reason)>4000 or
                any((type(v) is float and not math.isfinite(v)) or
                    (type(v) is str and not 0<len(v)<=400) for v in answer)):
            raise ValueError("Expected a short reason and nonempty flat answer with finite fields")
        encoded=json.dumps({"answer":answer,"reason":reason},ensure_ascii=False,allow_nan=False)
        scratch=room/"submission.new"
        scratch.write_text(encoded,encoding="utf-8")
        scratch.replace(room/"submission.json")
        types=[type(v).__name__ for v in answer]
        receipt={"action":"submit","fields":len(answer),"types":types,
                 "digest":hashlib.sha256(encoded.encode()).hexdigest(),"at":time.time()}
        log_event(room,receipt)
        return json.dumps({"saved":True,"fields":len(answer),"types":types,
                           "note":"No grading feedback. Use real booleans, not quoted truth values."})

    @service.tool(description="Read back your submitted answer and justification before deciding whether to revise it.")
    def inspect()->str:
        log_event(room,{"action":"inspect","at":time.time()})
        path=room/"submission.json"
        return path.read_text(encoding="utf-8") if path.exists() else "No submission yet"

    service.run(transport="stdio")


if __name__=="__main__":
    main()
