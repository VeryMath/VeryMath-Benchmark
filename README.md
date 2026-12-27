# VeryMath Benchmark

[52-method inventory](results/routing/methods.csv) · [Per-question recommendations](results/routing/routes.csv)

[中文说明](README.zh-CN.md) · [Evaluation protocol](docs/protocol.zh-CN.md) · [Source revisions](locks/sources.json)

Paired evaluations of **52 mathematical research Skills** across nine VeryMath repositories.
The public suite contains 156 short tasks in mathematics, evidence assessment and workflow decisions.
Every condition uses the same problem statement, output budget and access to external tools.
The first experiment gives the model a pinned entry document or no document, plus two conditions
with automatic method selection. It measures structured answers. Responsible interpretation requires
separate checks of proofs, tools and long-running research.

## Run locally

An additional [21-problem program comparison](docs/programs.zh-CN.md) crosses access to
the guide with one optional call to a bounded mathematical program. Its scores are separate.

Use Python 3.11+ and Git from the root of this checkout. The Apple Silicon runner uses MLX.
The scoring code runs on Linux and macOS. Read the pinned source revisions before running the routers.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[apple]'
python -m vmbench validate
python -m vmbench fetch --repos .work/repos
python -m vmbench prepare --repos .work/repos --plan .work/v1
python -m vmbench.download --dir .work/qwen4b
python -m vmbench.probe --mlx .work/qwen4b --plan .work/v1
python -m vmbench run --plan .work/v1 --run local-runs/qwen4b --mlx .work/qwen4b \
  --model mlx-community/Qwen3-4B-Instruct-2507-4bit --revision 50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b
python -m vmbench score --plan .work/v1 --run local-runs/qwen4b --out local-runs/qwen4b-summary
```

If you have local clones containing the pinned objects, skip fetching and supply their parent to
`prepare --repos`. A public-compatible chat completions endpoint can be used instead of MLX
by installing `pip install -e .` and passing `--url`, `--model` and `--revision` to `run`.
That sends the question and selected document to the endpoint. Keep optional credentials in
`VMBENCH_API_KEY`. Each full run is 624 calls. You can restrict a run to `--arms none target`
for 312 calls. Use separate directories for different configurations.

During a run, `python -m vmbench.progress --plan .work/v1 --run local-runs/qwen4b`
verifies completed receipts and reports progress without grading. After an interruption
confirm that the first worker has stopped, then repeat the original command to resume.

Local response files, private questions, credentials and model weights are excluded from Git.
The [review guide](docs/review.zh-CN.md) explains how to prepare blinded review packets locally.
Record the task and model revisions alongside results. Third-party model and method materials
remain in their original repositories under their respective terms.
