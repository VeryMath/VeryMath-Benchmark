import argparse
import csv
from pathlib import Path
import secrets

from .agent_report import read_sessions
from .protocol import write_once
from .suite import ROOT


def review(run,out):
    if out.exists():
        raise FileExistsError("The blind packet needs a new directory")
    if out.resolve().is_relative_to(ROOT) and not out.resolve().is_relative_to(ROOT/"private"):
        raise ValueError("Place the packet under private/ or outside this repository")
    config,entries=read_sessions(run)
    mapping={}
    panel=[]
    for binding,case,result,receipt in entries:
        key=secrets.token_hex(16)
        mapping[key]={"case":case.key,"arm":binding["arm"],"receipt":receipt}
        panel.append({"id":key,"question":case.task,"fields":case.fields,
                      "submission":result["submission"]})
    secrets.SystemRandom().shuffle(panel)
    out.mkdir(parents=True,mode=0o700)
    write_once(out/"private-key.json",{"configuration":config,"ids":mapping})
    write_once(out/"review/submissions.json",panel)
    with (out/"review/marks.csv").open("x",encoding="utf-8",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["id","math_0_20_40","scope_0_10_20","evidence_0_10_20",
                         "replay_0_5_10","clarity_0_5_10","critical_yes_no","verdict","evidence_locator"])
        writer.writerows([row["id"]]+[""]*8 for row in panel)
    print("Prepared",len(panel),"locally blinded rows for review")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--run",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    review(args.run,args.out)
