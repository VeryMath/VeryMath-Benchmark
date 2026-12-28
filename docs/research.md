# Paired mathematical research projects

[中文规程](research.zh-CN.md) · [Project briefs](../research/projects.json) · [Assessment criteria](../research/rubric.json) · [Mathematical checks](research-math.zh-CN.md)

Each of eight research questions runs twice per condition, in fresh OpenCode
sessions. One condition has no VeryMath access. The other exposes 52 pinned
packages and requires the agent to select and load at least one before using
the research tools. Both arms can search and read the same 36 papers, record
a conjecture, run Python to challenge it, revisit the notebook, submit a
program and save a final manuscript. The two conditions have the same 40-step
and 1,200-second limits. Loading methods consumes part of that budget.

The primary outcome requires all six criteria in the same session within the
budget. Reviewers check the supporting pages, scope of the first conjecture,
attempts at falsification, correctness of proofs, experiment and manuscript.
Program checks include the agent's examples and 12 separate inputs per project.
Each submitted function runs in a fresh restricted process per input. A correct
program provides evidence for the experiment only. Correctness of the proof
requires separate review. See the [numerical checks](../vmbench/research_oracles.py)
and [cross-checks](../tests/test_research_oracles.py).

### Local preparation

Run from a clean Git checkout with Python 3.11+ and SQLite FTS5. For the
measured setup use macOS, OpenCode 2.5.1 and a locally configured provider
adapter as described in [the OpenCode protocol](opencode.md). The provider
sees the task, selected packages, returned reference material and model work.
Use only authorized sources and a provider with a suitable usage budget.
An API fee cannot be inferred from the local cost field. Downloaded PDFs,
search databases, session logs, complete manuscripts, local configuration
and the identity mapping stay out of version control.

```bash
python -m pip install -e '.[research]'
python -m vmbench fetch --repos .work/repos
python -m vmbench.research_sources
python -m vmbench.research_judge verify-design
python -m unittest discover -s tests -p 'test_research*.py' -v
```

The source loader checks every local file against the
[pinned versions and digests](../research/library.json). It fetches missing
versions serially from arXiv. If a source or extraction differs, inspect the
revision and installed PyMuPDF version before proceeding. Do not silently
replace a source. Full-text queries use a local FTS5 index. Only physical PDF
pages read through the provided tool count toward the citation requirement.
This is a closed library. The results cannot establish exhaustive search or
publication priority. Use the same extraction versions to reconstruct the
original database. The database is unnecessary for public aggregate verification.

### Running the comparison

Set `OPENCODE_MODEL` to the authorized provider/model identifier. Set
`MCP_PYTHON` to an interpreter with the MCP SDK. The numeric interpreter is
the one used to run the CLI. The provider credentials stay with OpenCode.
The optional pilot investigates a different question and has its own folder.

```bash
python -m vmbench.research_runtime --pilot --repos .work/repos \
  --model "$OPENCODE_MODEL" --mcp-python "$MCP_PYTHON" --run local-runs/pilot
run=local-runs/research-v1
review=private/project-review
python -m vmbench.research_runtime --repos .work/repos --model "$OPENCODE_MODEL" \
  --mcp-python "$MCP_PYTHON" --run "$run"
```

The main command can issue up to 32 separate sessions, with one project pair
active at a time. Use `--pairs 1` to start one pending pair. Keep one scheduler
per run directory. A matching resumed run verifies existing records and starts
only missing jobs. Study inputs and the grading design are hashed in the
protocol. The optional `python -m vmbench.research_snapshot --run "$run"`
records current tool activity and reported usage locally without recording
the model's private reasoning. It does not submit an answer.

For this study the first pair both reached the deadline while the final
message still lacked token fields. The original local checkpoints retained
the recorded work up to approximately three seconds before the limit. Both
sessions count as timeouts. They were not repeated. Subsequent timeouts
use the database counters available at termination, with an explicit flag
for incomplete usage. The recorder update has a separate digest. It does
not change the agent prompt, tools, requested budget or evaluator. The
special continuation flag is intended only for the original study folder.
New experiments use the current recorder directly.

### Independent assessment

Run the original evaluator in the same isolated environment. Submitted source
is untrusted. Do not execute programs in the reviewing environment. Use a
separate, access-controlled directory for review. The following commands
produce an identity key and review packets. Keep the key with the organizer.

```bash
python -m vmbench.research_judge grade --run "$run"
python -m vmbench.research_review build --run "$run" --out "$review"
```

The optional flag `--partial` permits evaluation of completed submissions.
Packets for a project are only released together after all four submissions
have grades. Rerun both commands without that flag at the end. A reviewer
should see the files in `review/` and the source library, without the private
key, service metadata or original sessions. Use `research_review read` with
`--out`, `--label` and one of the views `paper`, `actions`, `source`,
`citations` to inspect evidence locally. Some text may indirectly identify
the intervention. Record any such limitations.

Record a JSON list with one object per blind identifier. Each object contains
`label`, a six-character binary string `marks` in the order of the rubric,
and a specific `comment` explaining the decision. A one requires all
mandatory evidence in `checks.json` and substantive review. Do not infer
proof validity from the presence of a theorem heading or numerical agreement.

```bash
python -m vmbench.research_review freeze --out "$review" --decisions private/decisions.json
python -m vmbench.research_report export --run "$run" --review "$review" --out local-runs/summary
python -m vmbench.research_report verify --out local-runs/summary
```

Seal the assessment before revealing the conditions. The aggregate check
rebuilds coverage, per-project differences, tables, block bootstrap intervals
and paired sign-flip statistics from the recorded decisions. It does not
rerun provider calls or independently validate the reviewer. New model runs
may vary with the provider. The eight questions are chosen case studies.
Repeated sessions and inputs within a project are not independent projects.
The published check inputs are suitable for diagnostics and cannot serve
as secret test data for a new public comparison.

### Public aggregate checks

The follow-up uses the same eight projects under three conditions. It
reuses the first two sets of receipts exactly once. The extra condition
requires six native method loads. Inspect the [procedure](research-sequence.zh-CN.md)
for details. The public commands below do not invoke a model or execute
submitted programs. The third command recomputes the supplemental fraction
encoding analysis and checks coverage across both studies.

```bash
python -m vmbench.research_report verify --out results/opencode-research-v1
python -m vmbench.research_report verify --out results/opencode-guided-v1
python -m vmbench.research_comparison verify
```

With authorized original submissions and the sealed reviews, regenerate the
cross-study audit using `python -m vmbench.research_comparison export --primary local-runs/research-v1 --guided local-runs/combined-v1`.
That export checks unique local session identifiers across studies. The public
records only carry receipt digests. The source articles are linked from
the library manifest by their versioned arXiv identifiers.

### Private reading copy

The optional local export below produces a reading folder and a ZIP archive.
It keeps submitted program text inert and links the cited PDF pages. The
manuscripts, hypotheses, challenge notes and programs are private research
outputs. Review them before any sharing. Do not post these files to Git.

```bash
python -m vmbench.research_bundle --run "$run" --review "$review" \
  --public local-runs/summary --out private/reading-copy
```
