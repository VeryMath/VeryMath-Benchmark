import argparse
import json
from pathlib import Path
import random

from markdown_it import MarkdownIt

from .engines import MLXEngine
from .grading import equal
from .protocol import write_once
from .report import paired, totals
from .runner import timestamp
from .sources import load_guides, route
from .suite import ROOT, digest, load_json, read_suite, source_lock


ARMS=("none","target","auto52","without_version_section")
INSTRUCTION=("Answer this bounded question using exactly one flat JSON array in the specified order. "
             "For numbers use JSON numbers or fractions written as strings. Keep identifiers exact. "
             "No units, field names, explanation, markdown, or extra keys. No external tools are available. "
             "Use supplied documentation only as a reference. Its exact revision is already verified.")


def remove_version_section(text):
    # 在已核对源码的前提下，只修改本次模型所见的内存副本。
    tokens=MarkdownIt().parse(text)
    headings=[(t.map[0],tokens[i+1].content) for i,t in enumerate(tokens)
              if t.type=="heading_open" and t.tag in {"h1","h2"} and t.level==0]
    position,=[i for i,(_,heading) in enumerate(headings) if heading=="Skill Version Check"]
    start=headings[position][0]
    stop=headings[position+1][0]
    lines=text.splitlines(keepends=True)
    if "check_skill_version.py" not in "".join(lines[start:stop]):
        raise ValueError("Unexpected version paragraph")
    return "".join(lines[:start]+lines[stop:])


def inputs(repos):
    cases=load_json(ROOT/"extensions/short.json")
    guides=load_guides(repos,1)
    tracks={case.skill:case.track for case in read_suite().values()}
    if len(cases)!=52 or {q[0] for q in cases}!=guides.keys():
        raise ValueError("All 52 methods must occur once")
    if any(type(v) is bool for row in cases for v in row[3]):
        raise ValueError("No boolean fields allowed")
    rankings=route(repos,1,guides,{str(i):v[1] for i,v in enumerate(cases)})
    rng=random.Random(20261229)
    order=list(enumerate(cases))
    rng.shuffle(order)
    requests=[]
    for index,(name,problem,fields,expected,_) in order:
        ranked=rankings[str(index)]
        arms=list(ARMS)
        rng.shuffle(arms)
        for arm in arms:
            if arm=="none":
                chosen=None
            elif arm=="auto52":
                chosen=ranked[0] if ranked else None
            else:
                chosen=name
            reference=guides[chosen].text if chosen else ""
            if arm=="without_version_section":
                reference=remove_version_section(reference)
            user=("<reference>\n"+reference+"\n</reference>\n\n") if reference else ""
            user+="Question\n"+problem+"\n\nRequested answer fields\n"+fields
            prompt=[{"role":"system","content":INSTRUCTION},{"role":"user","content":user}]
            requests.append((name,arm,chosen,tracks[name],prompt,expected))
    return requests


def config(requests, model):
    return {"study":"short-52-v1","question_digest":digest(load_json(ROOT/"extensions/short.json")),
            "plan":digest([(k,a,c,digest(msg)) for k,a,c,_,msg,_ in requests]),
            "order_seed":20261229,"max_tokens":128,"arms":list(ARMS),"engine":model,
            "sources":source_lock()}


def run(requests,folder,engine):
    rule=config(requests,engine.identity)
    write_once(folder/"short.json",rule)
    for idx,(key,arm,selected,track,prompt,_) in enumerate(requests,1):
        path=folder/"responses"/key/(arm+".json")
        info={"index":idx,"skill":key,"arm":arm,"selected":selected,"track":track,
              "input":digest(prompt),"run":digest(rule)}
        if path.exists():
            item=load_json(path)
            checksum=item.pop("receipt")
            if digest(item)!=checksum or item["binding"]!=info:
                raise ValueError("Changed binding")
            continue
        result={"binding":info,"started":timestamp(), **engine.complete(prompt,rule["max_tokens"])}
        result["receipt"]=digest(result)
        write_once(path,result)
        print(idx,"/",len(requests),key,arm,result["finish"],flush=True)


def mark(text,expected):
    try:
        values=json.loads(text.strip())
    except (ValueError, RecursionError):
        return "invalid_format",0
    if (not isinstance(values,list)
            or any(type(v) not in (str,float,int) for v in values)):
        return "invalid_format",0
    if len(values)!=len(expected):
        return "wrong_length",0
    count=sum(equal(x,y) for x,y in zip(values,expected,strict=True))
    return ("correct" if count==len(expected) else "wrong"),count


def gather(folder,requests):
    rule=load_json(folder/"short.json")
    if rule!=config(requests,rule["engine"]):
        raise ValueError("The short benchmark has changed")
    rows=[]
    for idx,(name,arm,selected,track,prompt,expected) in enumerate(requests,1):
        data=load_json(folder/"responses"/name/(arm+".json"))
        receipt=data.pop("receipt")
        target={"index":idx,"skill":name,"arm":arm,"selected":selected,"track":track,
                "input":digest(prompt),"run":digest(rule)}
        if digest(data)!=receipt or data["binding"]!=target:
            raise ValueError("Response changed")
        status,hits=mark(data["text"],expected)
        rows.append({"case":name,"arm":arm,"skill":name,"selected":selected,"track":track,
                     "prompt":digest(prompt),"status":status,"correct":status=="correct",
                     "field_hits":hits,"fields":len(expected),"receipt":receipt,
                     **{k:data[k] for k in ("elapsed","input_tokens","output_tokens","finish")}})
    return {"configuration":rule,"rows":rows}


def summarize_short(data,requests):
    rows=data["rows"]
    rule=data["configuration"]
    model=load_json(ROOT/"locks/model.json")
    if (rule!=config(requests,rule["engine"]) or rule["engine"]["revision"]!=model["revision"]
            or rule["engine"]["model_files"]["model.safetensors"]!=model["sha256"]
            or rule["engine"]["temperature"]!=0 or len({v["receipt"] for v in rows})!=208):
        raise ValueError("Unexpected configuration")
    for actual,(name,arm,selected,track,prompt,expected) in zip(rows,requests,strict=True):
        if ((actual["case"],actual["skill"],actual["arm"],actual["track"],actual["selected"])
                !=(name,name,arm,track,selected) or actual["prompt"]!=digest(prompt)
                or actual["fields"]!=len(expected) or not 0<=actual["field_hits"]<=len(expected)
                or actual["correct"] is not (actual["field_hits"]==len(expected))
                or actual["correct"] is not (actual["status"]=="correct")
                or actual["output_tokens"]>rule["max_tokens"]):
            raise ValueError(f"Inconsistent result for {name} and {arm}")
    def summary(subset):
        return {"arms":{a:totals([r for r in subset if r["arm"]==a]) for a in ARMS},
                "comparisons":{b+"-"+a:paired(subset,a,b) for a,b in [
                    ("none","target"),("none","auto52"),("none","without_version_section"),
                    ("target","without_version_section")]}}
    report=summary(rows)
    report["tracks"]={label:summary([r for r in rows if r["track"]==label])
                      for label in ("math","workflow","evidence")}
    report["auto52_hits"]=sum(r["selected"]==r["skill"] for r in rows if r["arm"]=="auto52")
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Separate 52-question short answer replication")
    parser.add_argument("action",choices=["prepare","run","export","verify"])
    parser.add_argument("--repos",type=Path,required=True)
    parser.add_argument("--mlx",type=Path)
    parser.add_argument("--run",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    requests=inputs(args.repos)
    print("tasks",len(requests)//4,"inputs",len(requests),"plan",config(requests,{})["plan"],flush=True)
    if args.action=="run":
        if not args.mlx or not args.run:
            parser.error("Supply --mlx and --run")
        spec=load_json(ROOT/"locks/model.json")
        engine=MLXEngine(args.mlx,spec["model"],spec["revision"])
        if engine.identity["model_files"]["model.safetensors"]!=spec["sha256"]:
            raise ValueError("Unexpected weights")
        run(requests,args.run,engine)
    if args.action in ("verify","export"):
        if not args.out:
            parser.error("Supply output directory")
        if args.action=="export":
            if not args.run:
                parser.error("Supply local run")
            write_once(args.out/"short.json",gather(args.run,requests))
        raw=load_json(args.out/"short.json")
        outcome=summarize_short(raw,requests)
        if args.action=="export":
            write_once(args.out/"short-summary.json",outcome)
        if outcome!=load_json(args.out/"short-summary.json"):
            raise ValueError("Invalid short answers summary")
        print(outcome["arms"])
