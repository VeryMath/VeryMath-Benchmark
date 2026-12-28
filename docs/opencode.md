# Multi-turn OpenCode evaluation

[中文规程](opencode.zh-CN.md)

The OpenCode study keeps the original 156 questions under three paired conditions.
The control has no VeryMath methods. The native condition registers the 52 public
entry documents without naming a target in the question. The named condition
adds an explicit request to load the intended method from that same catalog.
An installation is counted as use only after a successful native tool event.

Each call starts a fresh, archived OpenCode session with a private workspace.
All conditions can read the task, run Python in a constrained process, submit
an artifact and inspect or revise it. The calculator has access to the current
input directory or one previously loaded package. It does not receive model
credentials. Tool responses report the status of the operation. They do not
disclose the expected result or a grade. The last successfully saved file is
graded by a separate process. Time limits and missed submissions remain in the denominator.

## Setup

The measured host uses macOS, OpenCode 2.5.1, a local file-based OpenCode provider
adapter and a configured GLM-5.3-Flash service. The vendor instance, provider
credentials and custom configuration are not distributed. Check the cost, model
availability and data permissions of your provider first. The run sends public
questions and the selected reference material to that service. The calculator
requires macOS sandbox support and stops if the required checks fail. Review
the sources before running any model-selected code.

Use a checkout with Git and Python 3.11+. Set `OPENCODE_MODEL` to your provider/model
and `MCP_PYTHON` to a Python executable containing the MCP SDK. The default
configuration path is the OpenCode JSON file under your home directory.

```bash
python -m pip install -e '.[agent]'
python -m vmbench fetch --repos .work/repos
python -m vmbench.agentic prepare --repos .work/repos
python -m vmbench.agentic run --repos .work/repos --model "$OPENCODE_MODEL" \
  --mcp-python "$MCP_PYTHON" --workers 2 --run local-runs/glm-agent --count 3
python -m vmbench.agent_report progress --run local-runs/glm-agent
```

Remove `--count 3` to run all remaining sessions with the same options. Keep only
one scheduler active per run folder. An individual session has an eight-step
budget and a 240-second wall limit. The input token totals reflect both catalog
context and repeated calls. End-to-end durations include server startup, the
model service and tools. Use the reported token counts for budgeting. An
unpriced model in an OpenCode configuration can still incur provider charges.

## Scoring and review

```bash
python -m vmbench.agent_report export --run local-runs/glm-agent --out local-runs/glm-results
python -m vmbench.agent_report verify --out local-runs/glm-results
python -m vmbench.agent_review --run local-runs/glm-agent --out private/glm-review
```

The scores are for the exact requested fields in the final saved artifact. The
submitted explanation is required but still needs independent mathematical review.
The optional local review packet hides model and condition labels. Keep the
separate ID mapping private. Quoted-boolean sensitivity results are reported
alongside the original strict scores. Differences after conditioning on what
the agent actually selected are descriptive, since the agent may select a
method precisely when it finds the problem harder.

## Executable submissions

A separate seven-task extension asks for a reusable Python function. The
three conditions share the task text and differ in method access or naming.
The agent can try its own
examples before submitting. Twenty additional mathematical inputs per task
stay outside the model session and are evaluated afterwards. All twenty must
pass to accept a function. The test inputs and checker are public after
development and should only be used as diagnostic cases.

```bash
python -m vmbench.agent_programs prepare
python -m vmbench.agent_programs run --repos .work/repos --model "$OPENCODE_MODEL" \
  --mcp-python "$MCP_PYTHON" --run local-runs/glm-programs
python -m vmbench.agent_programs export --run local-runs/glm-programs --out local-runs/glm-results
python -m vmbench.agent_programs verify --out local-runs/glm-results
```

## Reference program follow-up

After observing no package-directory accesses in the first code study, the
seven prompts were repeated with an explicit instruction to test an example
using a specified reference function. The original `catalog` layout kept
entry documents separate from the calculation directory. Some sessions tried
using the document location to find a script. A further set of fresh sessions
used `packages`, where the native Skill and the calculator point to the
same directory. The layouts use the same pinned documents, tasks and checks.
This follow-up is exploratory. Do not combine it with the original sessions.

```bash
python -m vmbench.reference_trial prepare
python -m vmbench.reference_trial run --repos .work/repos --model "$OPENCODE_MODEL" \
  --mcp-python "$MCP_PYTHON" --layout packages --run local-runs/glm-reference-packages
python -m vmbench.reference_trial export --run local-runs/glm-reference-packages \
  --out local-runs/glm-results/packages
```

Use `--layout catalog` and separate directories to inspect the earlier
arrangement. Full directory mode passes the 52 entry directories to OpenCode
and keeps the set of allowed names fixed. The primary study retains the original
catalog layout. All reported use of a reference function requires a call event
for the pinned script and function. Completion means that at least one process
containing that call exited cleanly. The checker grades the submitted function
separately. See the [per-task comparison](../results/opencode-glm-5.3-flash/programs.zh-CN.md).

When all four sets of local exports are available under `local-runs/glm-results`
with the two follow-ups in `catalog/` and `packages/`, generate the combined
Chinese CSV with `python -m vmbench.agent_tables --out local-runs/glm-results`.

## Public verification

The following checks use the published task counts, action counts and paired
receipts without invoking a provider or executing model-generated code. To
verify the underlying mathematical answers, use authorized local submissions
and an independent reviewer. To re-execute generated functions use only the
isolated export command with the trusted original configuration.

```bash
public=results/opencode-glm-5.3-flash
python -m vmbench.agent_report verify --out "$public"
python -m vmbench.agent_programs verify --out "$public"
python -m vmbench.reference_trial verify --out "$public/catalog"
python -m vmbench.reference_trial verify --out "$public/packages"
python -m vmbench.agent_tables --verify --out "$public"
```
