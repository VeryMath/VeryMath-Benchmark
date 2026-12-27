import argparse
import csv
from pathlib import Path
from urllib.parse import quote

from .protocol import read_plan
from .sources import load_guides
from .suite import digest, read_suite


def inventories(plan, repos):
    latest=load_guides(repos,1)
    previous=load_guides(repos,0)
    questions=read_suite()
    by_id={unit["case"]:unit for unit in plan["units"]}
    methods, routes=[],[]
    for name, guide in sorted(latest.items()):
        subset=[key for key, item in questions.items() if item.skill==name]
        link=f"https://github.com/VeryMath/{guide.repo}/blob/{guide.ref}/{quote(guide.path)}"
        method={"skill":name, "中文名称":guide.catalog["zh"], "repository":guide.repo,
                "version":guide.version, "track":questions[subset[0]].track, "source":link,
                "source_sha256":guide.sha256,"in_45":name in previous,"tasks":len(subset)}
        for key in subset:
            unit=by_id[key]
            if unit["choices"]["target"]["reference"]!=guide.reference():
                raise ValueError(f"Source mismatch for {key}")
            row={"case":key,"track":questions[key].track,"language":questions[key].language}
            for arm in ("auto45","auto52"):
                ranked=unit["rankings"][arm]
                row[arm+"_top3"]=" ".join(ranked)
                row[arm+"_rank"]=ranked.index(name)+1 if name in ranked else ""
            routes.append(row)
        for arm in ("auto45","auto52"):
            for k in [1,3]:
                method[f"{arm}_top{k}"]=sum(name in by_id[key]["rankings"][arm][:k] for key in subset)
        methods.append(method)
    return {"methods":methods,"routes":routes}


def write_or_compare(tables, output, verify):
    if not verify:
        output.mkdir(parents=True,exist_ok=True)
    for name,rows in tables.items():
        path=output/(name+".csv")
        if verify or path.exists():
            with path.open(encoding="utf-8",newline="") as stream:
                got=list(csv.DictReader(stream))
            if got!=[{k:str(v) for k,v in row.items()} for row in rows]:
                raise ValueError(f"Unexpected {name} data")
        else:
            with path.open("x",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        print(name,len(rows),digest(rows))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="Verify bilingual inventory and routing results")
    cli.add_argument("--plan",type=Path,required=True)
    cli.add_argument("--repos",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--verify",action="store_true")
    args=cli.parse_args()
    write_or_compare(inventories(read_plan(args.plan),args.repos),args.out,args.verify)
