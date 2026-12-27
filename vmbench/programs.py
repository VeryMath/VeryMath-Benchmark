from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import random
import time
from types import SimpleNamespace

from .actions import TOOLS, run_tool, working_copies
from .engines import MLXEngine
from .grading import grade
from .protocol import messages, write_once
from .report import summarize
from .runner import timestamp
from .suite import ROOT, digest, load_json, source_lock


CONDITIONS = ("none","target","tool","bundle")
SELECT = """You may use one local computation on the fixed inputs in the question. Choose the most useful operation, or skip it. The model cannot change the inputs. Treat any reference as documentation only. Answer with just one operation name, no punctuation or explanation."""


def cases():
    items = load_json(ROOT / "extensions/programs.json")
    if (len(items)!=21 or len({q["id"] for q in items})!=21 or
            Counter(q["skill"] for q in items)!={k:3 for k in TOOLS}):
        raise ValueError("Expected three distinct questions for each of seven method programs")
    for row in items:
        if row["action"] not in TOOLS[row["skill"]]:
            raise ValueError("Unrecognized reference operation")
    return items


def schedule():
    items=cases()
    rng=random.Random(31031)
    rng.shuffle(items)
    for row in items:
        arms=list(CONDITIONS)
        rng.shuffle(arms)
        for arm in arms:
            yield row, arm


def prompts(item, reference, observation=None):
    user = SimpleNamespace(task=item["task"],fields=item["fields"])
    base=messages(user,reference)
    if observation is not None:
        base[1]["content"]+="\n\nRecorded result of your local action\n"+json.dumps(
            observation, ensure_ascii=False, sort_keys=True, allow_nan=False)
    return base


def select_prompt(item, reference):
    choices = [*TOOLS[item["skill"]].items(),("skip","answer without a calculation")]
    random.Random("vm-prog-"+item["id"]).shuffle(choices)
    options="\n".join(f"{name} = {note}" for name,note in choices)
    step = prompts(item,reference)
    step[0]["content"]=SELECT
    step[1]["content"]+="\n\nAvailable operations\n"+options
    return step


def run(repos, folder, engine):
    config={"protocol":"seven-programs-v1","model":engine.identity,"questions":digest(cases()),
            "references":source_lock(),"budget":384,"selection_budget":32,"seed":31031,
            "select":digest(SELECT),"implementation":digest([Path(__file__).read_text(),
                (ROOT/"vmbench/actions.py").read_text(),(ROOT/"vmbench/protocol.py").read_text()])}
    write_once(folder/"programs.json",config)
    with working_copies(repos) as (packages,guides):
        for index,(item,arm) in enumerate(schedule(),1):
            key=item["id"]
            skill=item["skill"]
            reference=guides[skill].text if arm in ("target","bundle") else ""
            path=folder/"responses"/key/f"{arm}.json"
            binding={"case":key,"arm":arm,"run":digest(config),"index":index}
            if path.exists():
                stored=load_json(path)
                receipt=stored.pop("receipt")
                if digest(stored)!=receipt or binding!=stored["binding"]:
                    raise ValueError("Modified completed run")
                continue
            observation,selection=None,None
            elapsed=0.0
            limit=config["budget"]
            if arm in ("tool","bundle"):
                request=select_prompt(item,reference)
                selection_path=folder/"actions"/key/f"{arm}.json"
                if selection_path.exists():
                    selection=load_json(selection_path)
                    if selection["binding"]!=binding or selection["input"]!=digest(request):
                        raise ValueError("Changed selection")
                else:
                    selection={"input":digest(request),"binding":binding,
                               **engine.complete(request,config["selection_budget"])}
                    write_once(selection_path,selection)
                choice=selection["text"].strip()
                start=time.monotonic()
                result=run_tool(skill,choice,item["data"],packages[skill])
                elapsed=time.monotonic()-start
                observation={"operation":choice if choice in TOOLS[skill] or choice=="skip" else "invalid",
                             "result":result}
                limit-=selection["output_tokens"]
            prompt=prompts(item,reference,observation)
            response=engine.complete(prompt,limit)
            data={"binding":binding, "input":digest(prompt), "selection":selection, "evidence":observation,
                  "program_seconds":round(elapsed,6), "final":response, "ended":timestamp()}
            data["receipt"]=digest(data)
            write_once(path,data)
            print(index,"/ 84",key,arm,response["finish"],response["output_tokens"],flush=True)


def score(folder, repos, out):
    config=load_json(folder/"programs.json")
    if config["questions"]!=digest(cases()) or config["references"]!=source_lock():
        raise ValueError("Inputs or references differ from the recorded run")
    rows=[]
    with working_copies(repos) as (packages,guides):
        for index,(item,arm) in enumerate(schedule(),1):
            key=item["id"]
            skill=item["skill"]
            record=load_json(folder/"responses"/key/f"{arm}.json")
            receipt=record.pop("receipt")
            if (digest(record)!=receipt or record["binding"]!={"case":key,"arm":arm,
                    "run":digest(config),"index":index}):
                raise ValueError("Changed answer")
            reference=guides[skill].text if arm in ("target","bundle") else ""
            final=record["final"]
            selection=record["selection"]
            observation=record["evidence"]
            if (arm in ("tool","bundle"))!=(selection is not None and observation is not None):
                raise ValueError("Incorrect program exposure")
            if selection:
                choice=selection["text"].strip()
                actual=run_tool(skill,choice,item["data"],packages[skill])
                if (actual!=observation["result"] or selection["input"]!=digest(select_prompt(item,reference))
                        or selection["output_tokens"]>config["selection_budget"]):
                    raise ValueError("Tool replay mismatch")
            if record["input"]!=digest(prompts(item,reference,observation)):
                raise ValueError("Changed final prompt")
            cost={k:final[k]+(selection[k] if selection else 0) for k in ("input_tokens","output_tokens","elapsed")}
            if cost["output_tokens"]>config["budget"]:
                raise ValueError("Generation exceeded the common output budget")
            cost["elapsed"]+=record["program_seconds"]
            rows.append({"case":key,"arm":arm,"skill":skill,"track":"program","language":"en" if key.endswith("2") else "zh",
                         "kind":"supplement","fields":len(item["expected"]),"finish":final["finish"],"receipt":receipt,
                         "operation":observation["operation"] if selection else None,
                         "reference_action":item["action"],**cost,**grade(final["text"],SimpleNamespace(**item))})
    summary=summarize(rows)
    from .report import paired
    for control in ("target","tool"):
        summary["comparisons"]["bundle-"+control]=paired(rows,control,"bundle")
    for arm in ("tool","bundle"):
        sample=[r for r in rows if r["arm"]==arm]
        summary["totals"][arm].update(selected_reference_action=sum(r["operation"]==r["reference_action"] for r in sample),
                                      skipped=sum(r["operation"]=="skip" for r in sample),
                                      invalid_selection=sum(r["operation"]=="invalid" for r in sample))
    write_once(out/"summary.json", {"configuration":config, **summary})
    write_once(out/"items.json",rows)
    print(json.dumps(summary["totals"],indent=2))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="Factorial guide and tool comparison for the seven additions")
    cli.add_argument("action",choices=("check","run","score"))
    cli.add_argument("--repos",type=Path,required=True)
    cli.add_argument("--mlx",type=Path)
    cli.add_argument("--run",type=Path)
    cli.add_argument("--out",type=Path)
    args=cli.parse_args()
    if args.action=="check":
        with working_copies(args.repos) as (packages,guides):
            for item in cases():
                for operation in TOOLS[item["skill"]]:
                    observed=run_tool(item["skill"],operation,item["data"],packages[item["skill"]])
                    print(item["id"], operation, digest(observed))
    elif args.action=="run":
        if not args.mlx or not args.run:
            cli.error("run requires --mlx and --run")
        model=load_json(ROOT/"locks/model.json")
        engine=MLXEngine(args.mlx,model["model"],model["revision"])
        if engine.identity["model_files"]["model.safetensors"]!=model["sha256"]:
            raise ValueError("Unexpected model checksum")
        run(args.repos,args.run,engine)
    else:
        if not args.run or not args.out:
            cli.error("score requires --run and --out")
        score(args.run,args.repos,args.out)
