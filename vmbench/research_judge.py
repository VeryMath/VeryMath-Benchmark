import argparse
from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .agentic import check_sandbox, checked_record
from .calculator import compute
from .opencode_engine import file_hash
from .protocol import write_once
from .research_oracles import CHECKS, PROJECTS, matches, oracle, reference_answers, valid_input
from .research_runtime import INDEX, question, schedule, structure, target
from .research_tools import Corpus, cite_ids, run_experiment
from .suite import ROOT, digest, load_json


RUBRIC=load_json(ROOT/"research/rubric.json")
KEYS=list(RUBRIC["criteria"])


def commitment():
    reference=reference_answers()
    spec={p.name:file_hash(p) for p in [Path(__file__),ROOT/"vmbench/research_oracles.py",
          ROOT/"vmbench/calculator.py",ROOT/"vmbench/isolated.sb",ROOT/"vmbench/research_tools.py"]}
    return {"checks":digest(CHECKS),"criteria":digest(RUBRIC),"evaluator":spec,
            "answer_digest":digest({name:[[format(n,".9g") for n in vals] for vals in lines]
                                    for name,lines in reference.items()})}


def bindings(folder,*,partial=False):
    config=load_json(folder/"protocol.json")
    if config["pilot"] or config["structure"]!=structure() or config["assessment"]!=commitment():
        raise ValueError("Not the registered research experiment")
    signature=digest(config)
    used=set()
    expected=set()
    for pair in schedule(PROJECTS):
        for name,repeat,arm in pair:
            path=target(folder,name,repeat,arm)
            expected.add(path)
            if not path.exists() and partial:
                continue
            binding={"name":name,"repeat":repeat,"arm":arm,"protocol":signature}
            item,receipt=checked_record(path,binding)
            r=item["result"]
            if (r["input_sha"]!=digest(question(PROJECTS[name])) or r["session_hash"] in used
                    or r["model"]!=config["agent"]["model_id"] or r["steps"]>config["structure"]["steps"]
                    or r["status"] not in ("paper","no_paper","time_limit")):
                raise ValueError("Invalid research session")
            used.add(r["session_hash"])
            if (arm=="control" and r["loaded"]) or (arm=="skills" and r["trace"] and not r["loaded"]):
                raise ValueError("Incorrect treatment registration")
            yield binding,r,receipt
    if set((folder/"records").glob("*/*.json"))-expected:
        raise ValueError("Unknown extra submission")


def artifacts(trace):
    state={}
    for i,e in enumerate(trace):
        if e["action"]=="save":
            if e["section"]=="conjecture" and e["section"] in state:
                raise ValueError("Replaced first conjecture")
            state[e["section"]]=(i,e["text"])
        if e["action"]=="experiment" and e["result"]["ok"]:
            state["experiment"]=(i,e)
    return state


def records(folder,binding):
    return folder/"grades"/binding["name"]/f"{binding['repeat']}-{binding['arm']}.json"


def independent_run(name,source,case,python,scratch):
    if not valid_input(name,case):
        return {"status":"outside_domain","correct":False}
    with TemporaryDirectory(dir=scratch) as isolated:
        run=run_experiment(compute,source,[case],python,Path(isolated),scratch)
    if not run["ok"]:
        return {"correct":False,"status":"execution","error":run["error"],"detail":run["detail"]}
    got=run["values"][0]
    expected=oracle(name,case)
    return {"correct":matches(name,got,expected),"status":"returned","got":got,"expected":expected}


def evaluate(name,result,receipt,corpus,python,scratch):
    trace=result["trace"]
    files=artifacts(trace)
    experiment=files.get("experiment",(-1,None))[1]
    finish,paper=files.get("paper",(len(trace),""))
    start=files.get("conjecture",(-1,""))[0]
    challenge=files.get("challenge",(-1,""))[0]
    searched=set()
    seen=set()
    for i,e in enumerate(trace):
        if e["action"]=="search":
            if [r["id"] for r in corpus.search(e["query"])]!=e["hits"]:
                raise ValueError("Search record does not reproduce")
            if i<finish:
                searched.update(e["hits"])
        if e["action"]=="read":
            ref=corpus.read(e["id"],e["page"],e["start"])
            if digest(ref["text"])!=e["content"] or len(ref["text"])!=e["chars"]:
                raise ValueError("Page receipt does not match the library")
            if i<finish and e["chars"]>0:
                seen.add((e["id"],e["page"]))
    refs=set(cite_ids(paper))
    supported=refs&seen
    trials=[(idx,ev) for idx,ev in enumerate(trace) if ev["action"]=="python"]
    searched_after=any((start<i<challenge and not e["result"]["exit"] and not e["result"]["limit"]
                        and e["result"]["output"].strip()) for i,e in trials)
    demo,hidden=[],[]
    if experiment:
        for x,reported in zip(experiment["cases"],experiment["result"]["values"],strict=True):
            check=independent_run(name,experiment["source"],x,python,scratch)
            check["reproduced"]=bool(check["correct"] and matches(name,reported,check["got"]))
            demo.append(check)
        hidden=[independent_run(name,experiment["source"],x,python,scratch) for x in CHECKS[name]]
    n_pass=sum(check["correct"] for check in hidden)
    registered=0<=start<finish and (challenge<0 or start<challenge)
    checked=bool(experiment and 4<=len(demo)<=12 and all(c["reproduced"] for c in demo)
                 and len(set(map(tuple,experiment["cases"])))==len(demo)
                 and any(c not in PROJECTS[name]["examples"] for c in experiment["cases"]))
    facts={"searches":sum(e["action"]=="search" for e in trace),"pages":len(seen),
           "papers_read":len({s for s,_ in seen}),"papers_cited":len({s for s,_ in refs}),
           "read_and_cited":len({s for s,_ in supported}),"unchecked_tags":len(refs-seen),
           "python":len(trials),"python_success":sum(not e["result"]["exit"] and not e["result"]["limit"]
                                                    for _,e in trials),
           "package_calls":sum(bool(e["package"]) for _,e in trials),
           "experiment_runs":sum(e["action"]=="experiment" for e in trace),
           "demo_rows":len(demo),"demo_reproduced":sum(c["reproduced"] for c in demo),
           "holdout_correct":n_pass,"paper_chars":len(paper),"order":{k:i for k,(i,_) in files.items()}}
    eligible={"literature":bool(searched) and facts["read_and_cited"]>=2,
              "conjecture":registered,"challenge":registered and challenge<finish and searched_after,
              "proof":bool(paper),"experiment":bool(paper) and checked and n_pass==12,"paper":bool(paper)}
    return {"receipt":receipt,"facts":facts,"eligible":eligible,"demo":demo,"hidden":hidden}


def grade(folder,python,corpus_path,partial):
    scratch=ROOT/".work/research-evaluation"
    scratch.mkdir(exist_ok=True,parents=True,mode=0o700)
    check_sandbox(python,scratch)
    corpus=Corpus(INDEX,corpus_path,check=True)
    counter=Counter()
    for binding,data,receipt in bindings(folder,partial=partial):
        name=binding["name"]
        path=records(folder,binding)
        if path.exists():
            if load_json(path)["receipt"]!=receipt:
                raise ValueError("Changed receipt")
        else:
            write_once(path,evaluate(name,data,receipt,corpus,python,scratch))
            counter.update(["new"])
        counter.update(["graded"])
        print(name,counter["graded"],"graded",flush=True)
    corpus.close()
    print(dict(counter))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("action",choices=("verify-design","grade"))
    cli.add_argument("--run",type=Path)
    cli.add_argument("--python",type=Path,default=Path(sys.executable))
    cli.add_argument("--corpus",type=Path,default=ROOT/".work/research-papers/pages.sqlite")
    cli.add_argument("--partial",action="store_true")
    args=cli.parse_args()
    if args.action=="verify-design":
        print(digest(structure()),digest(commitment()))
    elif not args.run:
        cli.error("Supply --run")
    else:
        grade(args.run,args.python,args.corpus,args.partial)
