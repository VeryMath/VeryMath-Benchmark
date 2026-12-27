import argparse
from pathlib import Path
import random
from types import SimpleNamespace

from .engines import MLXEngine
from .grading import grade
from .protocol import messages, write_once
from .report import paired, totals
from .runner import timestamp
from .sources import load_guides
from .suite import ROOT, digest, load_json, read_suite, source_lock


def plan(repos):
    questions=load_json(ROOT/"extensions/short.json")
    if digest(questions)!="36c9378d8f48f03172cab96cb5e60bf106c144a19e61cde94b328a230d51adb4":
        raise ValueError("Expected the unchanged 52 short-answer questions")
    rng=random.Random(45343)
    rng.shuffle(questions)
    guides=load_guides(repos,1)
    tracks={c.skill:c.track for c in read_suite().values()}
    requests=[]
    for key,task,fields,expected,_ in questions:
        arms=["none","target"]
        rng.shuffle(arms)
        for arm in arms:
            case=SimpleNamespace(task=task,fields=fields,expected=expected)
            prompt=messages(case,guides[key].text if arm=="target" else "")
            requests.append((key,arm,tracks[key],case,prompt))
    return requests


def plan_id(requests):
    return digest([(k,a,t,digest(p)) for k,a,t,_,p in requests])


def run(requests,model_dir,folder):
    spec=load_json(ROOT/"locks/model.json")
    engine=MLXEngine(model_dir,spec["model"],spec["revision"])
    if engine.identity["model_files"]["model.safetensors"]!=spec["sha256"]:
        raise ValueError("Model changed")
    config={"model":engine.identity,"plan":plan_id(requests),"max_tokens":384,
            "seed":45343,"sources":source_lock()}
    write_once(folder/"run.json",config)
    for idx,(key,arm,_,_,prompt) in enumerate(requests,1):
        path=folder/"responses"/key/(arm+".json")
        binding={"index":idx,"case":key,"arm":arm,"run":digest(config),"prompt":digest(prompt)}
        if path.exists():
            data=load_json(path)
            checksum=data.pop("receipt")
            if digest(data)!=checksum or data["binding"]!=binding:
                raise ValueError("Mismatched response")
            continue
        data={"binding":binding,"started":timestamp(),**engine.complete(prompt,384)}
        write_once(path,{**data,"receipt":digest(data)})
        print(idx,"/ 104",key,arm,data["finish"],flush=True)


def extract(requests,folder):
    config=load_json(folder/"run.json")
    rows=[]
    for idx,(key,arm,track,case,prompt) in enumerate(requests,1):
        path=folder/"responses"/key/(arm+".json")
        data=load_json(path)
        checksum=data.pop("receipt")
        binding={"index":idx,"case":key,"arm":arm,"run":digest(config),"prompt":digest(prompt)}
        if digest(data)!=checksum or data["binding"]!=binding:
            raise ValueError("Mismatched response")
        verdict=grade(data["text"],case)
        rows.append({"case":key,"skill":key,"arm":arm,"track":track,"prompt":digest(prompt),
                     "receipt":checksum,"fields":len(case.expected),
                     **{k:verdict[k] for k in ("field_hits","correct","status")},
                     **{k:data[k] for k in ("input_tokens","output_tokens","elapsed","finish")}})
    return {"configuration":config, "rows":rows}


def analyze(data,requests):
    config=data["configuration"]
    spec=load_json(ROOT/"locks/model.json")
    rows=data["rows"]
    if (config["plan"]!=plan_id(requests) or config["sources"]!=source_lock()
            or config["model"]["model_files"]["model.safetensors"]!=spec["sha256"]
            or config["model"]["temperature"]!=0 or config["seed"]!=45343
            or config["max_tokens"]!=384 or len({r["receipt"] for r in rows})!=104):
        raise ValueError("Inconsistent run")
    for row,(name,arm,track,case,prompt) in zip(rows,requests,strict=True):
        if ((row["case"],row["skill"],row["arm"],row["track"])!=(name,name,arm,track)
                or row["prompt"]!=digest(prompt) or row["fields"]!=len(case.expected)
                or not 0<=row["field_hits"]<=row["fields"] or not 0<row["output_tokens"]<=384
                or row["correct"] is not (row["status"]=="correct")
                or row["correct"] is not (row["fields"]==row["field_hits"])):
            raise ValueError(f"Bad accounting for {name}/{arm}")
    def compare(batch):
        return {"totals":{a:totals([r for r in batch if r["arm"]==a]) for a in ("none","target")},
                "difference":paired(batch,"none","target")}
    return {"all":compare(rows),"tracks":{t:compare([r for r in rows if r["track"]==t])
            for t in ("math","workflow","evidence")}}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Apply the primary answer format to the short question set")
    parser.add_argument("action",choices=("prepare","run","export","verify"))
    parser.add_argument("--repos",type=Path,required=True)
    parser.add_argument("--mlx",type=Path)
    parser.add_argument("--run",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    requests=plan(args.repos)
    if plan_id(requests)!="69274aa465bded43ab0fb65b817013ed074282e14af19015729595d66356aec4":
        raise ValueError("Question set, source file or prompt changed")
    print(len(requests),plan_id(requests),flush=True)
    if args.action=="run":
        if not args.mlx or not args.run:
            parser.error("Provide --run and --mlx")
        run(requests,args.mlx,args.run)
    if args.action in {"export","verify"}:
        if not args.out:
            parser.error("Provide --out")
        if args.action=="export":
            if not args.run:
                parser.error("Provide --run")
            write_once(args.out/"explanation.json",extract(requests,args.run))
        report=analyze(load_json(args.out/"explanation.json"),requests)
        if args.action=="export":
            write_once(args.out/"explanation-summary.json",report)
        if report!=load_json(args.out/"explanation-summary.json"):
            raise ValueError("Summary differs")
        print(report["all"])
