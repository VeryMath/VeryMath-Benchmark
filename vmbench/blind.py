import argparse
import csv
from pathlib import Path
import secrets

from .protocol import read_plan, write_once
from .report import read_results
from .suite import digest, load_json, read_suite


def prepare_review(plan_dir,run_dir,out):
    project=Path(__file__).resolve().parents[1]
    if out.resolve().is_relative_to(project) and not out.resolve().is_relative_to(project/"private"):
        raise ValueError("Use private/ or a directory outside the repository for unredacted review packets")
    if out.exists():
        raise FileExistsError("A blind review needs a new output directory")
    cfg, rows = read_results(read_plan(plan_dir),run_dir)
    questions=read_suite()
    panel=[]
    keys={}
    for item in rows:
        case=questions[item["case"]]
        raw=load_json(run_dir / "responses" / case.key / (item["arm"]+".json"))
        checksum = raw.pop("receipt")
        if checksum != item["receipt"] or digest(raw) != checksum:
            raise ValueError("Response changed since grading")
        identifier=secrets.token_hex(12)
        keys[identifier]={"case":case.key,"arm":item["arm"],"receipt":item["receipt"]}
        panel.append({"review_id":identifier,"question":case.task,"fields":case.fields,
                      "response":raw["text"]})
    secrets.SystemRandom().shuffle(panel)
    out.mkdir(parents=True,mode=0o700)
    write_once(out/"keep-private.json",{"run":cfg,"key":keys})
    write_once(out/"for-review"/"submissions.json",panel)
    with (out/"for-review"/"marks.csv").open("x",encoding="utf-8",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["review_id","math_0_20_40","scope_0_10_20","evidence_0_10_20",
                         "replay_0_5_10","clarity_0_5_10","critical_yes_no","verdict","evidence_locator"])
        for row in panel:
            writer.writerow([row["review_id"]]+[""]*8)
    print("Local review packet",len(panel),"ungraded submissions. Keep the key separate.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Prepare an ungraded local human-review packet")
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--run",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    prepare_review(args.plan,args.run,args.out)
