# Reproducing the public scores

Use Python 3.11+ from the repository root. Reading the public tables requires no
model. Verifying the inputs uses the exact VeryMath Git commits and executes the
two pinned Co-Math retrieval modules locally. Review these sources first. A
compatible checkout of each source can replace the network fetch.

```bash
python -m pip install -e .
python -m vmbench fetch --repos .work/repos
python -m vmbench prepare --repos .work/repos --plan .work/v1
python -m vmbench.inventory --plan .work/v1 --repos .work/repos --out results/routing --verify
VERYMATH_REPOS=.work/repos python -m unittest discover -s tests -v
python -m vmbench.publication verify --plan .work/v1 --out results/qwen3-4b-v1
python -m vmbench.boolean_check verify --public results/qwen3-4b-v1
python -m vmbench.short verify --repos .work/repos --out results/qwen3-4b-v1
python -m vmbench.explanation verify --repos .work/repos --out results/qwen3-4b-v1
python -m vmbench.overview --verify --out results/qwen3-4b-v1
```

The public files include one row per task and condition with method identifiers,
content digests, field counts, correctness, stop status, token usage and elapsed
time. The supplementary program study also records the selected operation. Public
verification reconstructs the comparison plan and aggregate arithmetic. It cannot
independently establish the content of private model responses, rerun inference
or certify the free-text explanation. Original responses and model weights stay
out of Git. To regrade a private run, use the `score` commands on its original directory.

## Inference

For the measured setup, see [the key Apple dependencies](../locks/apple-v1.txt),
[model and sampling settings](../locks/model.json) and [pinned source pairs](../locks/sources.json).
The first SHA of each pair identifies the earlier public version, the second
identifies the evaluated candidate. These describe a frozen comparison even
when upstream branches subsequently change. A local run may require a different
runtime on other hardware.

After [running the primary comparison](../README.md#run-locally), use the following
commands for the additional experiments. The program track invokes the
listed mathematical tools on predetermined public inputs, with no arbitrary commands
or filenames accepted from the model. The short track uses only document context.

```bash
python -m vmbench.programs check --repos .work/repos
python -m vmbench.programs run --repos .work/repos --mlx .work/qwen4b --run local-runs/programs
python -m vmbench.programs score --repos .work/repos --run local-runs/programs --out local-runs/programs-summary
python -m vmbench.short run --repos .work/repos --mlx .work/qwen4b --run local-runs/short
python -m vmbench.short export --repos .work/repos --run local-runs/short --out local-runs/new-summary
python -m vmbench.explanation run --repos .work/repos --mlx .work/qwen4b --run local-runs/explanation
python -m vmbench.explanation export --repos .work/repos --run local-runs/explanation --out local-runs/new-summary
python -m vmbench.publication export --plan .work/v1 --run local-runs/qwen4b \
  --program-summary local-runs/programs-summary --out local-runs/new-summary
python -m vmbench.boolean_check export --public local-runs/new-summary \
  --primary-summary local-runs/qwen4b-summary --program-summary local-runs/programs-summary
python -m vmbench.overview --out local-runs/new-summary
```

The no-Skill group receives the same problem text, fields, model and output limit.
The paired treatment adds the complete designated document. Automatic selection can
return another method or no match. The post-hoc boolean analysis accepts only
lowercase quoted boolean literals in boolean positions. Short tasks have no
boolean answers. The same 52 method names are used, with one new Chinese
question per method and a 128-token reply cap. A fourth short-task condition
removes the version-check section only from an in-memory prompt after validating
the exact source revision.

After seeing the low answer-only baseline, an additional matched sensitivity check
used the same 52 questions and same reference fields. The two groups, with and
without the intended guide, reverted to the primary JSON object with an explanation
and a 384-token cap. These are repeat observations on the same questions.

## Comparisons and scope

The main estimator is the change in the all-fields-correct rate over paired tasks.
Each row is counted once regardless of outcome. Whole Skills are resampled as
clusters, with 20,000 bootstrap draws. Precision estimates are descriptive for
the chosen questions. The English prompts coincide with the boundary tasks, so
language and task category are confounded. Several operational tasks ask for
identifiers that can be looked up in the document. Treat these separately from
mathematics and evidence assessment. Reproduction may differ across backends.
These open diagnostic tasks are not an unseen test set or an independent expert review.
