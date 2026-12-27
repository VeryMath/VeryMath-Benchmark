from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
import random
import tempfile
import time

from .protocol import read_plan, write_once
from .suite import digest, load_json


def timestamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def order(plan, arms, seed):
    rng = random.Random(seed)
    for unit in plan["units"]:
        shuffled = list(arms)
        rng.shuffle(shuffled)
        for arm in shuffled:
            choice = unit["choices"][arm]
            yield unit["case"], arm, choice


def run(folder, out, engine, arms, max_tokens, seed):
    plan = read_plan(folder)
    sequence = list(order(plan, arms, seed))
    if len(arms) != len(set(arms)) or not arms or max_tokens < 1:
        raise ValueError("Choose distinct conditions and a positive output budget")
    configuration = {"plan":digest(plan), "arms":arms, "max_tokens":max_tokens, "order_seed":seed,
                     "engine":engine.identity, "count":len(sequence)}
    write_once(out / "run.json", configuration)
    start = time.monotonic()
    print("run", digest(configuration), "conditions", len(sequence), flush=True)
    for index, (case, arm, choice) in enumerate(sequence, 1):
        path = out / "responses" / case / (arm + ".json")
        binding = {"case":case, "arm":arm, "input":choice["input"],
                   "index":index, "run":digest(configuration)}
        prompt = load_json(folder / "prompts" / (choice["input"]+".json"))
        if digest(prompt) != choice["input"]:
            raise ValueError(f"Changed prompt for {case}/{arm}")
        if path.exists():
            current = load_json(path)
            checksum = current.pop("receipt")
            if digest(current) != checksum or current["binding"] != binding:
                raise ValueError(f"Conflicting response for {case}/{arm}")
            continue
        when = timestamp()
        result = engine.complete(prompt, max_tokens)
        row = {"binding":binding,"started":when, "ended":timestamp(), **result}
        row["receipt"] = digest(row)
        path.parent.mkdir(parents=True, exist_ok=True)
        # 一个请求对应一份记录。只链接完整写入的文件，重启时保留已有回答。
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            record = Path(temp) / "response.json"
            write_once(record, row)
            os.link(record, path)
        print(index, "/", len(sequence), case, arm, result["input_tokens"], result["output_tokens"],
              result["finish"], f"{result['elapsed']:.2f}s", flush=True)
    print(f"Complete in {time.monotonic()-start:.1f}s", flush=True)
