# VeryMath Benchmark

## From literature search to a manuscript

[Comparison report](results/research-comparison/README.zh-CN.md) · [Five conditions](results/research-comparison/overview.zh-CN.csv) · [Supplementary analysis](results/opencode-guided-v1/README.zh-CN.md) · [Independent counterexamples](docs/research-findings.zh-CN.md)

OpenCode 2.5.1 with GLM-5.3-Flash completed 56 independent sessions across
eight projects. The agent submitted 25 manuscripts and 30 executable programs.
Twelve programs passed all their held-out inputs. No session passed all six
quality criteria. These experiments do not establish a reliable overall benefit.

[Research protocol](docs/research.md) · [Eight research questions](research/projects.json) · [Source library](research/library.json) · [Rubric](research/rubric.json) · [Independent mathematical checks](docs/research-math.zh-CN.md)

[Main findings in Chinese](results/opencode-research-v1/README.zh-CN.md) · [Per-project scores](results/opencode-research-v1/projects.zh-CN.csv) · [Blind reviews](results/opencode-research-v1/reviews.zh-CN.csv) · [Program output fields](results/opencode-research-v1/fields.zh-CN.csv)

In 16 matched pairs, control produced 4 manuscripts and the VeryMath condition
produced 6. One control program and three VeryMath programs passed all 12
held-out inputs per project. Neither condition passed all six research criteria
in a session. The difference in mean criteria passed was +0.125 out of six
(project bootstrap 95% interval −0.50 to +0.75). Fifteen of the 16 VeryMath
sessions loaded only the counterexample search method and one loaded only
the example construction method. The study cannot identify the effect of
every package in the library.

Each project gives the same agent a fixed full-text library, a notebook,
an isolated Python interpreter and a manuscript submission tool. The researcher
must search the literature, register a conjecture, seek counterexamples, develop
a proof, run experiments and write a self-contained paper. Each of two repeats
pairs a control with a session that chooses and loads VeryMath methods.
Both receive 40 steps and 20 minutes. All six criteria must pass in one session.
Program verification and manuscript review are recorded separately. The unit
of analysis is a research project.

With [shared progress guidance](docs/research-guided.zh-CN.md), the control and
native-selection groups each averaged 2.50 criteria passed. A later group with
[six prescribed methods](docs/research-sequence.zh-CN.md) averaged 2.625 using the
same eight control projects. Three, three and two programs passed respectively.
One prescribed result lost all tests to its fraction encoding. Interpreting
that encoding in a separate analysis yields three passes in each group.
Guidance and requested reasoning effort both differ from the main study.

[Multi-turn OpenCode protocol](docs/opencode.md) · [Independent program checks](extensions/agent_programs.json)

[Reproduction instructions](docs/reproduce.md) · [Method inventory](results/routing/methods.csv) · [Per-question recommendations](results/routing/routes.csv)

[中文说明](README.zh-CN.md) · [Evaluation protocol](docs/protocol.zh-CN.md) · [Source revisions](locks/sources.json)

## Multi-turn OpenCode with GLM-5.3-Flash

[Results](results/opencode-glm-5.3-flash/README.zh-CN.md) · [52-method table](results/opencode-glm-5.3-flash/skills.csv) · [Combined table in Chinese](results/opencode-glm-5.3-flash/overview.zh-CN.csv) · [Session statistics](results/opencode-glm-5.3-flash/sessions.json)

Each of 156 prompts ran in three fresh OpenCode 2.5.1 sessions with the same
calculator and artifact submission tools. The model passed **127/156 without
VeryMath, 146/156 with autonomous method selection and 149/156 when explicitly
asked to load the relevant Skill**. These differences were +12.18 and +14.10
percentage points, respectively. The native condition loaded a method on only
16 tasks. On the other 140 it still gained nine net passes over control.
The comparison includes catalog exposure, tool availability and model decisions.
The results do not isolate the causal effect of reading a document.

OpenCode recorded 483,087 input tokens in control, 2,299,783 with selection and
3,709,308 with named methods. Native loading is measured using successful
tool events. Answer fields are checked independently. Free-text explanations
still require human review.

On a separate [executable program study](results/opencode-glm-5.3-flash/programs.zh-CN.md),
the control, native and named conditions passed 7, 7 and 5 of 7 programs,
respectively. Each function received 20 inputs outside its session. The two
failures involved unverified observation consistency and summing group means
without averaging them. The small number of programs limits generalization.

Two exploratory repeats of these seven tasks explicitly requested a particular
reference function. With separate document and calculator directories, the agent
called that function on 5 tasks and passed 3. With one shared package directory
it called the function on all 7 and passed 5. Two sessions exhausted their
step budget without submitting. The 468 primary sessions, 21 program sessions
and 14 diagnostic sessions are scored separately.

## Single-turn Qwen3-4B results

[Qwen3-4B score table](results/qwen3-4b-v1/overview.zh-CN.csv)

The first run used **Qwen3-4B-Instruct-2507, 4-bit MLX**, with 156 questions per
condition and one greedy decode per question. Under the original all-fields rule
the model passed **72 without a guide, 61 with the intended guide, 60 with new
automatic selection and 51 with old automatic selection**. For the intended
guide the paired difference was −7.05 percentage points, with a 95% resampling
interval of [−16.03, +1.92] by Skill.

The answer type mattered. A post-hoc check accepting only exact lowercase
quoted booleans for boolean targets gives 82, 91, 86 and 83 in the same order.
The intended-guide difference becomes +5.77 points [−3.21, +15.39]. Both
intervals include zero. Neither result establishes a reliable general gain.

On a separate 21-question test of seven methods, **6 passed unaided, 4 with
the guide alone, 12 with the program alone and 12 with both**. The two
program-enabled groups shared eight passes and each passed four others. The
model could select one bounded operation on the given inputs. This test measures
a limited kind of program use.

One new **answer-only** question per Skill removed all boolean fields. The same
model passed 2/52 without documentation and 11/52 with the intended guide.
Six of the nine net additional passes came from workflow tasks. This is an
exploratory test with a low baseline and a different response format.

Given that low baseline, a further two-condition check used **the same 52 questions**
with the primary explanation format and output cap. The model passed 21 without
documentation and 29 with the intended guide. Seven of the eight net additional
passes came from workflow tasks. The 24 mathematics questions went from 8 to 9
passes, while evidence assessment stayed at 11/17. This is an exploratory paired
observation on repeated questions.

Across all studies there are 229 distinct questions, 1,020 final responses and
42 action-selection calls. The studies use different conditions. Do not pool their
denominators or interpret structured field matches as independent proof review.

[Primary comparison](results/qwen3-4b-v1/main.zh-CN.md) · [Program comparison](results/qwen3-4b-v1/programs.zh-CN.md) · [Per-method scores](results/qwen3-4b-v1/primary-skills.csv) · [Short-answer comparison](results/qwen3-4b-v1/short.zh-CN.md) · [Exploratory analysis](docs/short.zh-CN.md)

## Scope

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
