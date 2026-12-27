import argparse
from collections import Counter
from pathlib import Path

from .grading import equal
from .programs import cases as tool_cases
from .protocol import write_once
from .report import paired
from .suite import load_json, read_suite


def recovered_only(rows, extra):
    refs=({q["id"]:q["expected"] for q in tool_cases()} if extra else
          {k:c.expected for k,c in read_suite().items()})
    if len(rows)!=4*len(refs):
        raise ValueError("Incomplete primary or program run")
    recovered=[]
    for row in rows:
        if row["status"]!="wrong":
            continue
        expected=refs[row["case"]]
        indices=[]
        for index,(actual,goal) in enumerate(zip(row["answer"],expected,strict=True)):
            if equal(actual,goal):
                continue
            if type(goal) is bool and type(actual) is str and actual==str(goal).lower():
                indices.append(index)
            else:
                break
        else:
            if not indices:
                raise ValueError("Inconsistent original grade")
            recovered.append({"case":row["case"],"arm":row["arm"],"fields":indices,"receipt":row["receipt"]})
    return recovered


def compare(public,recovered):
    incoming={r["receipt"]:r for r in recovered}
    if len(incoming)!=len(recovered):
        raise ValueError("Repeated adjustment")
    answers = ({q["id"]:q["expected"] for q in tool_cases()} if public[0]["track"]=="program"
               else {k:c.expected for k,c in read_suite().items()})
    rows=[]
    for row in public:
        patch=incoming.pop(row["receipt"],None)
        if not patch:
            rows.append(row)
            continue
        indices=patch["fields"]
        if (patch["case"]!=row["case"] or patch["arm"]!=row["arm"] or not indices
                or row["status"]!="wrong" or len(set(indices))!=len(indices)
                or row["fields"]-row["field_hits"]!=len(indices)
                or any(i<0 or type(answers[row["case"]][i]) is not bool for i in indices)):
            raise ValueError("Invalid typed boolean correction")
        rows.append(dict(row,status="correct",correct=True,field_hits=row["fields"]))
    if incoming:
        raise ValueError("Unmatched receipt")
    pairs=[("none","target")]
    if any(r["arm"]=="bundle" for r in rows):
        pairs += [("none","bundle"),("none","tool"),("tool","bundle"),("target","bundle")]
    else:
        pairs += [("none","auto52"),("none","auto45"),("auto45","auto52"),("auto52","target")]
    def subset(d):
        return {"n":len(d)//4, "counts":dict(Counter(r["arm"] for r in d if r["correct"])),
                "paired":{b+"-"+a:paired(d,a,b) for a,b in pairs}}
    summary={"description":"Exploratory, post-hoc. Accept only exact lowercase quoted true/false for a boolean target. No field, numeric or length changes.",
             "recovered":dict(Counter(p["arm"] for p in recovered)), "all":subset(rows),
             "tracks":{t:subset([r for r in rows if r["track"]==t]) for t in sorted({r["track"] for r in rows})}}
    if public[0]["track"]!="program":
        from .publication import table
        summary["per_method"]=list(table(rows))
        for key, condition in {
            "no_boolean_fields":lambda ys: all(type(y) is not bool for y in ys),
            "no_text_identifiers":lambda ys: all(type(y) is not str or y.lstrip("-").replace("/","").isdigit()
                                                 for y in ys)
        }.items():
            summary[key]=subset([r for r in rows if condition(answers[r["case"]])])
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Recompute post-hoc comparisons without modifying frozen scores")
    parser.add_argument("mode",choices=("export","verify"))
    parser.add_argument("--public",type=Path,required=True)
    parser.add_argument("--primary-summary",type=Path)
    parser.add_argument("--program-summary",type=Path)
    args=parser.parse_args()
    for key,folder in (("primary",args.primary_summary),("programs",args.program_summary)):
        public=load_json(args.public/(key+".json"))["rows"]
        edits=args.public/(key+"-quoted-booleans.json")
        dest=args.public/(key+"-sensitivity.json")
        if args.mode=="export":
            if folder is None:
                parser.error("Both original summary directories are required")
            write_once(edits,recovered_only(load_json(folder/"items.json"),key=="programs"))
        result=compare(public,load_json(edits))
        if args.mode=="export":
            write_once(dest,result)
        if result!=load_json(dest):
            raise ValueError("Sensitivity result did not reproduce")
        print(key,result["all"]["counts"])
