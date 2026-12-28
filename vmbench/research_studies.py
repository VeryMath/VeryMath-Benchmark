import argparse
from pathlib import Path
import sys

from .agentic import check_sandbox, checked_record
from .guided_runtime import PROTOCOL, VARIANT, design, pairs
from .max_runtime import PROTOCOL as MAX_STUDY, VARIANT as MAX_VARIANT, blocks, verify_config, verify_steps
from .protocol import write_once
from .research_judge import bindings as primary_bindings
from .research_judge import commitment, evaluate, records
from .research_oracles import PROJECTS
from .research_runtime import INDEX, question, schedule, structure, target
from .research_tools import Corpus
from .sequence_runtime import PROTOCOL as COMBINED, SEQUENCE, trials, verify_base
from .suite import ROOT, digest, load_json


def registered(config):
    spec=config["structure"]
    if config["pilot"]:
        raise ValueError("A pilot cannot be scored")
    if spec["protocol"]==MAX_STUDY:
        verify_config(config)
        return blocks()
    if spec["protocol"]==COMBINED:
        verify_base(config)
        return trials()
    if spec["protocol"]==PROTOCOL:
        if spec!=design():
            raise ValueError("Changed guided comparison")
        return list(pairs())
    if spec!=structure():
        raise ValueError("Changed primary comparison")
    return list(schedule(PROJECTS))


def label_prefix(config):
    protocol=config["structure"]["protocol"]
    if protocol==MAX_STUDY:
        return "M"
    return "G" if protocol in (PROTOCOL,COMBINED) else "R"


def bindings(run,*,partial=False):
    config=load_json(run/"protocol.json")
    jobs=registered(config)
    is_max=config["structure"]["protocol"]==MAX_STUDY
    if config["structure"]["protocol"] not in (PROTOCOL,COMBINED,MAX_STUDY):
        yield from primary_bindings(run,partial=partial)
        return
    variant=MAX_VARIANT if is_max else VARIANT
    if config["assessment"]!=commitment() or config["agent"]["variant_request"]!=variant:
        raise ValueError("Invalid guided comparison")
    seen=set()
    expected=set()
    base_key=digest(config["paired"]) if "paired" in config else digest(config)
    for group in jobs:
        for name,repeat,arm in group:
            path=target(run,name,repeat,arm)
            expected.add(path)
            if partial and not path.exists():
                continue
            source=digest(config) if arm=="sequence" else base_key
            binding={"name":name,"repeat":repeat,"arm":arm,"protocol":source}
            item,receipt=checked_record(path,binding)
            r=item["result"]
            if (r["session_hash"] in seen or r["input_sha"]!=digest(question(PROJECTS[name]))
                    or r["model"]!=config["agent"]["model_id"] or r["steps"]>config["structure"]["steps"]
                    or r["status"] not in ("paper","no_paper","time_limit")
                    or (r["status"]!="time_limit" and r["variant"]!=variant)):
                raise ValueError("Invalid guided session")
            if is_max:
                verify_steps(r)
            if (arm=="control" and r["loaded"]) or (arm!="control" and r["trace"] and not r["loaded"]):
                raise ValueError("Unexpected Skill access")
            if arm=="sequence" and not set(SEQUENCE.values())<=set(r["loaded"]):
                if any(e["action"]=="save" and e["section"]=="paper" for e in r["trace"]):
                    raise ValueError("Missing prescribed documents")
            seen.add(r["session_hash"])
            yield binding,r,receipt
    if set((run/"records").glob("*/*.json"))-expected:
        raise ValueError("Unknown submission")


def grade(run,python,db,partial):
    scratch=ROOT/".work/research-evaluation"
    scratch.mkdir(parents=True,exist_ok=True,mode=0o700)
    check_sandbox(python,scratch)
    corpus=Corpus(INDEX,db,check=True)
    count=0
    for binding,result,receipt in bindings(run,partial=partial):
        path=records(run,binding)
        if path.is_file():
            if load_json(path)["receipt"]!=receipt:
                raise ValueError("Wrong submission for grade")
        else:
            result=evaluate(binding["name"],result,receipt,corpus,python,scratch)
            write_once(path,result)
        count+=1
        print("Graded",count,flush=True)
    corpus.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--run",type=Path,required=True)
    parser.add_argument("--python",type=Path,default=Path(sys.executable))
    parser.add_argument("--corpus",type=Path,default=ROOT/".work/research-papers/pages.sqlite")
    parser.add_argument("--partial",action="store_true")
    args=parser.parse_args()
    grade(args.run,args.python,args.corpus,args.partial)
