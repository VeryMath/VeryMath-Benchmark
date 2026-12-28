import argparse
import csv
import io
import json
from pathlib import Path
import secrets

from .opencode_engine import file_hash
from .protocol import write_once
from .research_judge import KEYS, RUBRIC, artifacts, records
from .research_oracles import CHECKS, PROJECTS
from .research_runtime import INDEX
from .research_studies import PROTOCOL, COMBINED, bindings, registered
from .research_tools import Corpus, cite_ids
from .suite import ROOT, digest, load_json


def saved_text(path,content):
    data=content.encode("utf-8")
    if path.exists():
        if path.read_bytes()!=data:
            raise ValueError(f"Different content at {path.name}")
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as f:
        f.write(data)


def prepare_ids(run,out):
    path=out/"private-key.json"
    config=load_json(run/"protocol.json")
    protocol=digest(config)
    jobs=[list(job) for pair in registered(config) for job in pair]
    prefix="G" if config["structure"]["protocol"] in (PROTOCOL,COMBINED) else "R"
    if not path.exists():
        secrets.SystemRandom().shuffle(jobs)
        write_once(path,{"protocol":protocol,"ids":{f"{prefix}{i:02}":j for i,j in enumerate(jobs,1)}})
        path.chmod(0o600)
    saved=load_json(path)
    if (saved["protocol"]!=protocol or sorted(saved["ids"].values())!=sorted(jobs)
            or set(saved["ids"])!={f"{prefix}{i:02}" for i in range(1,len(jobs)+1)}):
        raise ValueError("Invalid assignment")
    return {tuple(job):key for key,job in saved["ids"].items()}


def bibliography(paper):
    sources=load_json(INDEX)["papers"]
    citations=[]
    for key,page in sorted(set(cite_ids(paper))):
        if key not in sources or page>sources[key]["pages"]:
            citations.append(f"- {key} 第 {page} 页未能在论文库中核对。")
            continue
        data=sources[key]
        names=", ".join(data["authors"])
        citations.append(f"- [[{key}:{page}]] {names}. [{data['title']}](https://arxiv.org/pdf/{data['revision']}#page={page})，PDF 第 {page} 页。")
    return "\n".join(citations)


def table(cases,outputs):
    text=io.StringIO(newline="")
    writer=csv.writer(text,lineterminator="\n")
    writer.writerow(["输入","会话输出"])
    writer.writerows([json.dumps(c),json.dumps(v)] for c,v in zip(cases,outputs,strict=True))
    return "\ufeff"+text.getvalue()


def packet(name,label,trace,grade,out):
    root=out/"review"/label
    task=PROJECTS[name]
    state=artifacts(trace)
    paper=state.get("paper",(-1,""))[1]
    manuscript=paper or "本会话没有保存论文。"
    refs=bibliography(paper)
    if refs:
        manuscript+="\n\n---\n\n## 评测系统按正文标记整理的文献链接\n\n"+refs
    saved_text(root/"paper.md",manuscript+"\n")
    saved_text(root/"question.md","# "+task["title"]+"\n\n"+task["question"]+"\n\n"+task["api"]+"\n")
    trail=[]
    for i,event in enumerate(trace):
        action=event["action"]
        if action=="save" and event["section"] in ("conjecture","challenge"):
            trail.append({"position":i,"section":event["section"],"text":event["text"]})
        if action=="search":
            trail.append({"position":i,"query":event["query"],"hits":event["hits"]})
        if action=="read":
            trail.append({"position":i,**{k:event[k] for k in ("id","page","start","chars")}})
        if action=="python":
            info=event["result"]
            trail.append({"position":i,"code":event["code"],"output":info["output"],
                          "ok":not info["exit"] and not info["limit"]})
    write_once(root/"trail.json",trail)
    expt=state.get("experiment",(-1,None))[1]
    if expt:
        saved_text(root/"source.py.txt",expt["source"]+"\n")
        saved_text(root/"data.csv",table(expt["cases"],expt["result"]["values"]))
    failures=[{"case":case,"status":result["status"],"observed":result.get("got"),
               "expected":result.get("expected")} for case,result in zip(CHECKS[name],grade["hidden"])
              if not result["correct"]]
    entry={"label":label,"project":name,"proof_target":RUBRIC["proof_targets"][name],
           "paper":digest(paper),"eligible":grade["eligible"],"failed_holdouts":failures,
           "observations":{k:v for k,v in grade["facts"].items() if k!="package_calls"},
           "invalid_examples":[i+1 for i,d in enumerate(grade["demo"]) if not d["reproduced"]]}
    write_once(root/"checks.json",entry)
    return {p.name:file_hash(p) for p in sorted(root.iterdir())}


def build(run,out,partial):
    lookup=prepare_ids(run,out)
    entries={}
    for binding,result,receipt in bindings(run,partial=partial):
        key=(binding["name"],binding["repeat"],binding["arm"])
        path=records(run,binding)
        if not path.exists() and partial:
            continue
        grade=load_json(path)
        if grade["receipt"]!=receipt:
            raise ValueError("Unrelated trial record")
        entries[lookup[key]]=(binding["name"],result["trace"],grade)
    # 每个项目两组材料齐全后再交给评阅者，消除先后次序提示。
    available={p for p in PROJECTS if all(label in entries for job,label in lookup.items() if job[0]==p)}
    checksum={}
    for key,(name,trace,grade) in sorted(entries.items()):
        if name in available:
            checksum[key]=packet(name,key,trace,grade,out)
    if not partial:
        if len(checksum)!=len(lookup):
            raise ValueError("Missing review files")
        write_once(out/"manifest.json",checksum)
    for name in sorted(available):
        print(name," ".join(key for key in sorted(entries) if entries[key][0]==name))
    print(len(checksum),"blinded filesets")


def paper_details(folder,code,view):
    root=folder/"review"/code
    checks=load_json(root/"checks.json")
    if view=="paper":
        obs=checks["observations"]
        print(code,checks["project"],"eligible","".join(str(int(v)) for v in checks["eligible"].values()),
              "read",obs["papers_read"],"cited and read",obs["read_and_cited"],
              "test",obs["holdout_correct"],"demo",obs["demo_reproduced"],"/",obs["demo_rows"])
        if checks["failed_holdouts"]:
            print(checks["failed_holdouts"][:2])
        for e in load_json(root/"trail.json"):
            if "section" in e:
                print(e["section"],e["text"])
        print((root/"paper.md").read_text().partition("## 评测系统按正文标记整理的文献链接")[0])
    if view=="actions":
        for e in load_json(root/"trail.json"):
            if "code" in e:
                print(e["position"],"ok",e["ok"],e["code"][:480],e["output"][:400],e["output"][-140:])
            elif "section" not in e:
                print(e)
        if (root/"data.csv").exists():
            print((root/"data.csv").read_text(encoding="utf-8-sig"))
    if view=="source" and (root/"source.py.txt").exists():
        print((root/"source.py.txt").read_text())
    if view=="citations":
        corpus=Corpus(INDEX,ROOT/".work/research-papers/pages.sqlite")
        tags=set(cite_ids((root/"paper.md").read_text()))
        for e in load_json(root/"trail.json"):
            if "id" in e and (e["id"],e["page"]) in tags:
                print(e["id"],e["page"],corpus.read(e["id"],e["page"],e["start"])["text"])
        corpus.close()


def validate_review(folder,decision):
    checks=load_json(folder/"review"/decision["label"]/"checks.json")
    marks=decision["marks"]
    if not (len(marks)==len(KEYS) and set(marks)<=set("01") and len(decision["comment"])>=24):
        raise ValueError("Expected six judgements and a substantive rationale")
    for bit,key in zip(marks,KEYS):
        if bit=="1" and not checks["eligible"][key]:
            raise ValueError(f"Missing compulsory evidence for {key} on {decision['label']}")
    return checks


def freeze(folder,decisions):
    checksums=load_json(folder/"manifest.json")
    entries={}
    for d in load_json(decisions):
        label=d["label"]
        if label in entries:
            raise ValueError("Duplicate label")
        files={p.name:file_hash(p) for p in (folder/"review"/label).iterdir()}
        if checksums[label]!=files:
            raise ValueError("Review materials changed")
        checks=validate_review(folder,d)
        entries[label]={"paper":checks["paper"],"project":checks["project"],"marks":d["marks"],"comment":d["comment"]}
    if entries.keys()!=checksums.keys():
        raise ValueError("Every session requires a judgement")
    write_once(folder/"reviews.json",dict(sorted(entries.items())))
    print("Sealed reviews",len(entries),digest(entries))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("action",choices=("assign","build","read","freeze"))
    cli.add_argument("--run",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--partial",action="store_true")
    cli.add_argument("--label",nargs="+")
    cli.add_argument("--view",choices=("paper","actions","source","citations"),default="paper")
    cli.add_argument("--decisions",type=Path)
    args=cli.parse_args()
    if args.action in ("assign","build") and not args.run:
        cli.error("Supply a run")
    if args.action=="assign":
        print("Labels",len(prepare_ids(args.run,args.out)))
    elif args.action=="build":
        build(args.run,args.out,args.partial)
    elif args.action=="read" and args.label:
        for label in args.label:
            paper_details(args.out,label,args.view)
    elif args.action=="freeze" and args.decisions:
        freeze(args.out,args.decisions)
    else:
        cli.error("Supply labels for reading or a file of judgements for sealing")
