import argparse
from collections import Counter
import json
from pathlib import Path

from .protocol import read_plan
from .runner import order
from .suite import digest, load_json


def status(folder, run):
    plan=read_plan(folder)
    config=load_json(run/"run.json")
    if config["plan"]!=digest(plan):
        raise ValueError("The run uses a different request plan")
    sequence=list(order(plan,config["arms"],config["order_seed"]))
    if len(sequence)!=config["count"]:
        raise ValueError("Request count changed")
    complete=Counter()
    tally=Counter()
    seconds=0
    tokens=Counter()
    missing=None
    for idx,(case,arm,choice) in enumerate(sequence,1):
        path=run/"responses"/case/(arm+".json")
        if not path.is_file():
            if missing is None:
                missing={"index":idx,"case":case,"arm":arm}
            continue
        row=load_json(path)
        receipt=row.pop("receipt")
        binding={"case":case,"arm":arm,"input":choice["input"],"run":digest(config),"index":idx}
        if digest(row)!=receipt or row["binding"]!=binding:
            raise ValueError(f"Corrupted or stale record {case}/{arm}")
        seconds+=row["elapsed"]
        complete[case]+=1
        tally[row["finish"]]+=1
        tokens["input"]+=row["input_tokens"]
        tokens["output"]+=row["output_tokens"]
    return {"requests":len(sequence),"saved":sum(complete.values()),
            "paired_tasks":sum(v==len(config["arms"]) for v in complete.values()),
            "tasks":len(plan["units"]),"tokens":dict(tokens),"finish":dict(tally),
            "inference_seconds":round(seconds,1),"first_missing":missing}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="Verify saved receipts and report completion without grading")
    cli.add_argument("--plan",type=Path,required=True)
    cli.add_argument("--run",type=Path,required=True)
    args=cli.parse_args()
    print(json.dumps(status(args.plan,args.run),ensure_ascii=False,indent=2))
