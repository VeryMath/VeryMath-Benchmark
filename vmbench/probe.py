import argparse
from pathlib import Path

from .engines import MLXEngine
from .suite import ROOT, load_json


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check the local model on a separate arithmetic example")
    parser.add_argument("--mlx", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    spec = load_json(ROOT / "locks/model.json")
    engine = MLXEngine(args.mlx, spec["model"], spec["revision"])
    if engine.identity["model_files"]["model.safetensors"] != spec["sha256"]:
        raise ValueError("Wrong weights")
    print(engine.identity["device"], engine.identity["runtime"], flush=True)
    prompt = [{"role":"user","content":"Compute 31+26. Reply with only the integer."}]
    result = engine.complete(prompt, 32)
    print(result["text"], result["elapsed"], flush=True)
    if result["text"].strip() != "57":
        raise ValueError("Arithmetic probe failed")
    lengths = [len(engine.encode(load_json(p))) for p in (args.plan / "prompts").glob("*.json")]
    print(len(lengths), "distinct inputs", min(lengths), "to", max(lengths), "tokens")
