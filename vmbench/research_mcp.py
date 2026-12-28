import argparse
import json
from pathlib import Path
import sqlite3
import sys
import time
from typing import Literal

from mcp.server.fastmcp import FastMCP

sys.path.insert(0,str(Path(__file__).resolve().parent))
from agent_mcp import available_package, log_event
from calculator import compute
from research_tools import Corpus, fingerprint, run_experiment


def main():
    parser=argparse.ArgumentParser()
    for name in ("room","python","corpus","index","library"):
        parser.add_argument("--"+name,type=Path,required=name!="library")
    args=parser.parse_args()
    room=args.room.resolve(strict=True)
    corpus=Corpus(args.index,args.corpus)
    service=FastMCP("lab")
    records={}
    ready=args.library is None

    def require_method():
        nonlocal ready
        if ready:
            return
        db=room/"data/opencode/opencode.db"
        with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as con:
            tools=con.execute("SELECT data FROM session_part WHERE type=?",("tool",)).fetchall()
        con.close()
        names=json.loads((args.library/"registry.json").read_bytes())
        for raw, in tools:
            part=json.loads(raw)
            if (part["name"]=="skill" and part["state"]["status"]=="completed"
                    and part["state"]["input"]["id"] in names):
                ready=True
                return
        raise ValueError("This session requires loading one relevant VeryMath Skill first. Choose an ID from the available list and call the native skill tool before using lab tools.")

    def track(action,**event):
        log_event(room,{"action":action,"at":time.time(),**event})

    @service.tool(description="Full-text search of the shared arXiv PDF library. Supply 1-16 English keywords. Returns ranked titles, unversioned IDs, suggested PDF pages and snippets. Use lab_read to check evidence before citing.")
    def search(query:str)->str:
        require_method()
        hits=corpus.search(query)
        track("search",query=query,hits=[hit["id"] for hit in hits])
        return json.dumps(hits,ensure_ascii=False)

    @service.tool(description="Read one physical PDF page using an unversioned arXiv ID such as 2106.09687 and a 1-based page number. Follow more_from with start for long pages. Use the returned [[id:page]] tag for each claim supported by this page.")
    def read(paper:str,page:int,start:int=0)->str:
        require_method()
        item=corpus.read(paper,page,start)
        track("read",id=paper,page=page,start=start,chars=len(item["text"]),content=fingerprint(item["text"]))
        return json.dumps(item,ensure_ascii=False)

    @service.tool(description="Run exploratory Python in a fresh isolated process. Print the outcome. Includes NumPy, SciPy, NetworkX, SymPy, standard library. No shell or network. 8 CPU seconds, 8000 output bytes. Optionally set package to a previously loaded native Skill's ID to read that package directory using relative paths.")
    def python(code:str,package:str="")->str:
        require_method()
        inputs=available_package(room,args.library,package)
        result=compute(code,args.python,inputs,room/"tmp")
        track("python",package=package,code=code,result=result)
        return json.dumps(result,ensure_ascii=False)

    @service.tool(description="Save a research notebook entry or the entire final Markdown paper. Use section='conjecture' for a single dated falsifiable conjecture BEFORE attempts to disprove it. Save the scope, counterexample search, outcome and revision under 'challenge'. 'notes' can hold interim derivations. 'paper' must contain the full self-contained manuscript including proof, data and exact [[id:page]] citation tags. Other than the immutable conjecture, the latest save per section is used.")
    def save(section:Literal["conjecture","challenge","notes","paper"],text:str)->str:
        require_method()
        if not text.strip() or len(text.encode())>42000:
            raise ValueError("Expected a nonempty entry under 42000 bytes")
        if section=="conjecture" and section in records:
            raise ValueError("The hypothesis was recorded. Record revisions in challenge and paper.")
        track("save",section=section,text=text)
        records[section]=text
        return json.dumps({"saved":section,"characters":len(text),"available":list(records)})

    @service.tool(description="Save a complete Python program defining solve(case) and actually run it on your selected list of 4 to 12 input arrays, including your own stress tests. Source under 9500 bytes. Return a flat list of Python numbers per case, no prints. NumPy, SciPy, NetworkX and SymPy are installed. Output is measured, no grade given. Only the last successfully run program is kept. Use results in the paper.")
    def experiment(source:str,cases:list[list[float|int|str]])->str:
        require_method()
        if not 4<=len(cases)<=12 or len({fingerprint(c) for c in cases})!=len(cases):
            raise ValueError("Provide 4 to 12 distinct cases")
        result=run_experiment(compute,source,cases,args.python,room/"inputs",room/"tmp")
        track("experiment",source=source,cases=cases,result=result)
        if result["ok"]:
            records["experiment"]={"source":source,"cases":cases,"outputs":result["values"]}
        return json.dumps({"cases":cases,**result},ensure_ascii=False)

    @service.tool(description="Read back one saved notebook section or the task, including the required solve(case) format.")
    def inspect(section:Literal["task","conjecture","challenge","notes","experiment","paper"])->str:
        require_method()
        track("inspect",section=section)
        if section=="task":
            return (room/"inputs/input.json").read_text(encoding="utf-8")
        return json.dumps(records.get(section),ensure_ascii=False)

    service.run(transport="stdio")


if __name__=="__main__":
    main()
