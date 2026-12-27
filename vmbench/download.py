import argparse
from pathlib import Path

from huggingface_hub import snapshot_download

from .engines import file_digest
from .suite import ROOT, load_json


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download the public model used in the MLX comparison")
    parser.add_argument("--dir", type=Path, required=True)
    args = parser.parse_args()
    spec = load_json(ROOT / "locks/model.json")
    snapshot_download(spec["model"], revision=spec["revision"], local_dir=args.dir, token=False,
                      allow_patterns=["*.safetensors","*.json","*.txt","*.jinja"], max_workers=2)
    if file_digest(args.dir / "model.safetensors") != spec["sha256"]:
        raise ValueError("Unexpected model checksum")
    print("Verified", spec["model"], spec["revision"])
