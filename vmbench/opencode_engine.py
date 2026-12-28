from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.parse import unquote, urlsplit

from .suite import ROOT, digest, load_json


INSTRUCTIONS = """You are solving a self-contained mathematical research task in an isolated workspace.
Read the actual question and required fields. Check which research Skills are available. If there is a relevant VeryMath Skill, first load the most relevant one using the native skill tool. Otherwise proceed without one. Never use OpenCode's own help or reporting Skills.
You can inspect the task using bench_material and write your own runnable Python with bench_python to check calculations. A loaded Skill may have references and scripts. The exact source commits have already been checked and pinned. Do not install, update, contact external systems, delegate, or claim to have used unavailable software. No user follow-up is possible.
Check key facts or computations before submission. You must call bench_submit to save the requested answer and a concise, verifiable justification. Supply the exact field order as a JSON array of numbers, fractions as strings, identifiers or actual JSON booleans. No units or labels in values. No credit for a conversational answer without a saved file. The submission tool does not reveal correctness. If necessary, inspect the submission and revise it. Finish briefly after saving."""
STEPS=8
SECONDS=240
TOOL_NAMES={"skill","bench_material","bench_python","bench_submit","bench_inspect"}


def commands(root):
    return [str(root/"agent_mcp.py"), str(root/"calculator.py"), str(root/"isolated.sb")]


def file_hash(p):
    with Path(p).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def isolation(room:Path):
    room.mkdir(parents=True,exist_ok=True)
    paths={name:room/name for name in ("home","config","work","cache","state","data","tmp","inputs")}
    for path in paths.values():
        path.mkdir(exist_ok=True)
    subprocess.run(["git","init","-q","--template=","-b","task",str(paths["work"])],check=True)
    env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","SHELL","TERM","USER") if k in os.environ}
    env.update(HOME=str(paths["home"]),TMPDIR=str(paths["tmp"]),XDG_CACHE_HOME=str(paths["cache"]),
               XDG_DATA_HOME=str(paths["data"]),XDG_CONFIG_HOME=str(paths["config"]),XDG_STATE_HOME=str(paths["state"]))
    for setting in ("AUTOUPDATE","EXTERNAL_SKILLS","CLAUDE_CODE","DEFAULT_PLUGINS","MODELS_FETCH",
                    "AUTO_TITLE","AUTOCOMPACT","LSP_DOWNLOAD","LSP","SHARE","GIT_SNAPSHOT",
                    "CLAUDE_CODE_SKILLS","FILE_WATCHER"):
        env["OPENCODE_DISABLE_"+setting]="1"
    env.update(OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX="4096",NO_COLOR="1",DO_NOT_TRACK="1",
               PYTHONDONTWRITEBYTECODE="1")
    return env


def read_observations(room):
    path=room/"actions.jsonl"
    return [json.loads(row) for row in path.read_text().splitlines()] if path.exists() else []


def metadata(room, expected, *, steps=STEPS, tools=TOOL_NAMES):
    path=room/"data/opencode/opencode.db"
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
        sessions=db.execute("SELECT id,share_url FROM session_v2").fetchall()
        if len(sessions)!=1 or sessions[0][1]:
            raise ValueError("Expected one unshared OpenCode session")
        events=db.execute("SELECT type,data FROM session_message ORDER BY seq").fetchall()
        if sum(kind=="user" for kind,_ in events)!=1:
            raise ValueError("The run must have one user input")
        replies=[json.loads(raw) for kind,raw in events if kind=="assistant"]
        if not replies or any(r["agent"]!="vmbench" or r["model"]["id"]!=expected[1] or
                              r["model"]["providerID"]!=expected[0] for r in replies):
            raise ValueError("Unexpected model or agent reported by OpenCode")
        if len(replies)>steps:
            raise ValueError("OpenCode exceeded turn budget")
        parts=[json.loads(raw) for raw, in db.execute(
            "SELECT data FROM session_part WHERE type=? ORDER BY time_created,ordinal",("tool",))]
    traces=[]
    for part in parts:
        state=part["state"]
        name=part["name"]
        if name not in tools and state["status"]=="completed":
            raise ValueError("Unexpected tool completed in the run")
        entry={"action":name, "status":state["status"]}
        if name=="skill" and state["status"]=="completed":
            entry["skill"]=state["input"]["id"]
        traces.append(entry)
    usage={name:sum(r["tokens"][name] for r in replies) for name in ("input","output","reasoning")}
    usage.update({f"cache_{k}":sum(r["tokens"]["cache"][k] for r in replies) for k in ("read","write")})
    return {"session_hash":digest(sessions[0][0]),"model":expected[1],"steps":len(replies),
            "variant":replies[-1]["model"].get("variant"),"finish":replies[-1]["finish"],
            "usage":usage,"tools":traces}


def native_paths(library, registry, layout):
    if layout=="catalog":
        return [str(library/"catalog")]
    if layout!="packages":
        raise ValueError("Choose catalog or packages for native discovery")
    locations=[]
    for name,info in registry.items():
        entry=library/"packages"/info["repo"]/info["path"]
        if (not entry.is_file() or entry.parent.name!=name
                or file_hash(entry)!=info["sha256"] or entry.resolve()!=entry):
            raise ValueError(f"Incorrect package mount for {name}")
        locations.append(str(entry.parent))
    return locations


class OpenCode:
    def __init__(self,config:Path,model:str,library:Path,mcp_python:Path,math_python:Path,scratch:Path,
                 *,layout="catalog"):
        self.model=model
        self.provider_id,self.model_id=model.split("/",1)
        self.provider=load_json(config)["provider"][self.provider_id]
        self.library=library.resolve(strict=True)
        self.index=load_json(library/"registry.json")
        self.native_dirs=native_paths(self.library,self.index,layout)
        self.mcp=str(mcp_python.absolute())
        self.math=str(math_python.absolute())
        self.scratch=scratch.resolve(strict=True)
        options=self.provider["models"][self.model_id]
        plugin=urlsplit(self.provider["npm"])
        if plugin.scheme!="file":
            raise ValueError("Use an installed local provider adapter")
        package=Path(unquote(plugin.path))
        with TemporaryDirectory(dir=self.scratch) as workspace:
            env=isolation(Path(workspace))
            version=subprocess.check_output(["opencode","--version"],cwd=workspace,env=env,text=True).strip()
        mcp_version=subprocess.check_output([self.mcp,"-I","-B","-c",
            "from importlib.metadata import version;print(version('mcp'))"],text=True).strip()
        self.public={"host":version,"model_id":self.model_id,"provider_adapter":file_hash(package),
                     "layout":layout,
                     "configured_effort":options.get("options",{}).get("reasoningEffort","default"),
                     "mcp_version":mcp_version,"settings_sha":digest(INSTRUCTIONS),
                     "temperature_requested":0,"steps":STEPS,"timeout_seconds":SECONDS,
                     "output_request_per_step":4096,"runner":{Path(f).name:file_hash(f)
                       for f in commands(ROOT/"vmbench")+[__file__]}}

    def run(self,case,arm):
        if arm not in ("none","native","named"):
            raise ValueError("Unknown condition")
        enabled=arm!="none"
        with TemporaryDirectory(dir=self.scratch) as workspace:
            room=Path(workspace)
            env=isolation(room)
            root=room/"work"
            payload={"question":case.task,"fields":case.fields}
            (room/"inputs/input.json").write_text(json.dumps(payload,ensure_ascii=False),encoding="utf-8")
            mcp=[self.mcp,"-I","-B",str(ROOT/"vmbench/agent_mcp.py"),"--room",str(room),"--python",self.math]
            if enabled:
                mcp+=["--library",str(self.library)]
            skill_policy={"*":"deny",**{key:"allow" for key in self.index}} if enabled else "deny"
            policy={"*":"deny","skill":skill_policy,"bench_*":"allow"}
            config={"model":self.model,"small_model":self.model,
                    "provider":{self.provider_id:self.provider},"enabled_providers":[self.provider_id],
                    "share":"disabled","snapshot":False,"autoupdate":False,"plugin":[],"permission":policy,
                    "mcp":{"bench":{"type":"local","command":mcp,"enabled":True,"timeout":30000}},
                    "agent":{"vmbench":{"mode":"primary","description":"Self-contained mathematical research",
                                         "prompt":INSTRUCTIONS,"temperature":0,"permission":policy,"steps":STEPS}}}
            if enabled:
                config["skills"]={"paths":self.native_dirs}
            env["OPENCODE_CONFIG_CONTENT"]=json.dumps(config,ensure_ascii=False)
            message="Question\n"+case.task+"\n\nRequested answer fields\n"+case.fields
            if arm=="named":
                if case.skill not in self.index:
                    raise ValueError("Unknown method")
                message+="\n\nPlease load the "+case.skill+" Skill with the native skill tool before solving."
            command=["opencode","--standalone","run","--archived","--agent","vmbench","--format","json",
                     "--log-level","none","--title","Paired research task","--model",self.model,message]
            start=time.monotonic()
            with subprocess.Popen(command,cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE,start_new_session=True) as proc:
                try:
                    output,diagnostics=proc.communicate(timeout=SECONDS)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGTERM)
                    proc.wait(timeout=10)
                    return {"status":"time_limit","elapsed":round(time.monotonic()-start,4),"submission":None,
                            "observations":read_observations(room)}
            elapsed=round(time.monotonic()-start,4)
            if proc.returncode:
                raise RuntimeError(f"OpenCode exited {proc.returncode}. Diagnostic fingerprint {digest(diagnostics.hex())}")
            rows=[json.loads(v) for v in output.splitlines() if v.strip()]
            if any(v["type"]=="error" for v in rows):
                raise RuntimeError("OpenCode reported a provider or session error")
            if len({v["sessionID"] for v in rows})!=1:
                raise ValueError("Cross-session events")
            meta=metadata(room,(self.provider_id,self.model_id))
            if meta["session_hash"]!=digest(rows[0]["sessionID"]):
                raise ValueError("CLI event session differs from database")
            used=[v["skill"] for v in meta["tools"] if v.get("skill") in self.index]
            if any("skill" in t and (not enabled or t["skill"] not in self.index) for t in meta["tools"]):
                raise ValueError("Loaded a Skill outside this condition")
            observations=read_observations(room)
            if any(event.get("package") and event["package"] not in used for event in observations):
                raise ValueError("Package exposure without a native Skill call")
            saved=[row for row in observations if row["action"]=="submit"]
            artifact=room/"submission.json"
            if artifact.exists()!=bool(saved) or (saved and file_hash(artifact)!=saved[-1]["digest"]):
                raise ValueError("Inconsistent submitted artifact")
            return {"status":"submitted" if saved else "no_submission", "elapsed":elapsed, **meta,
                    "observations":observations,"loaded":used,"input_hash":digest(payload),
                    "submission":load_json(artifact) if saved else None}
