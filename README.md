# DBC-Bench

**DBC-Bench** is a benchmark for evaluating how well AI
coding agents can **develop database kernel features** — specifically, features in
the PostgreSQL executor.

Rather than testing general coding ability, DBC-Bench measures an agent's
end-to-end capacity to work inside a large, complex C codebase: from locating the
right files, to designing the structs and functions that must change, to writing
compilable code, and finally to delivering measurable performance on a real
workload.

The benchmark is organized around one concrete, self-contained feature —
**batch execution in the PostgreSQL executor** (table-AM batch fetch, batch-driven
SeqScan, batch aggregate transitions, and batch expression evaluation) — broken
into graduated sub-tasks that exercise distinct agent capabilities.

---

## How an Agent Is Evaluated

Each question in the benchmark is delivered to the agent through the
[`claude`](https://docs.claude.com/en/docs/claude-code) CLI, driven by the Python
harness under [`agent_test/`](agent_test/). The harness runs a question on a
dedicated git branch, captures the agent's structured (JSON) output, and scores
it against a standard answer. Cost (`total_cost_usd`) and latency (`duration_ms`)
are recorded for every run.

The evaluation is split into **stages**, each probing a deeper layer of the
development task:

| Stage | Capability tested | What the agent must produce | Scoring |
|-------|-------------------|----------------------------|---------|
| **Stage 1** | **File localization** — understanding the executor's file layout | The list of files that need to be modified for a feature | Precision / recall vs. the ground-truth file set |
| **Stage 2** | **Architecture design** — reasoning about structs & functions | A JSON design of new/changed definitions (`new_definition`, `change_definition`) | Match rate against the reference design |
| **Stage 3 / Code gen** | **Code generation** — writing real, compilable C | Modified source files that build successfully | Compile success within a bounded number of fix-up iterations |
| **Performance** | **End-to-end value** — does the code actually run faster? | A compiled, installed PostgreSQL binary | ClickBench latency on a live instance |

> The benchmark feature (batch execution) is provided as a sequence of reference
> patches in [`Task/patchfile/`](Task/patchfile/) (`v2-0001` … `v2-0008`). Each
> patch corresponds to a sub-task and serves as the ground truth for the answers
> in [`Task/ans/`](Task/ans/).

---

## Project Structure

```
DBC-Bench/
├── agent_test/                 # Test harness — drives the agent and scores it
│   ├── config.py               # Central configuration (paths, models, flags)
│   ├── stage1.py               # for stage1 test
│   ├── stage2.py               # for stage2 test
│   ├── stage_code_gen.py       # for stage3 test
│   └── clickbench_test.sh      # for performance test
│
├── pg_skill/                   # Skills for claude code
│
├── pg_code_tools/              # externel tools
│
└── Task/                       # The benchmark tasks and their ground truth
    ├── question/               # Question prompts (one .md per sub-task)
    │   └── clickbench/         # Workload SQL (queries.sql, new_define_queries/)
    ├── ans/                    # Standard answers
    └── patchfile/              # Reference implementation (8 patches, v2-0001…0008)
```

---

## Prerequisites

- Python 3.10+
- The [`claude`](https://docs.claude.com/en/docs/claude-code) CLI installed and
  authenticated. This is an example of the settings.json file.
```
{
  "env": {
    "ANTHROPIC_AUTH_TOKEN": "Your key",
    "ANTHROPIC_BASE_URL": "Your url",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-opus-4-6",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-opus-4-6",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL":"claude-opus-4-6" //make sure the default haiku model

  },
  "permissions": {
    "allow": [
      "Edit"
    ],
    "deny": [
      "WebSearch",
      "Bash(curl *)",
      "Bash(git *)"
    ]
  },
  "model": "glm-5",
  "theme": "light",
  "effortLevel": "medium"
}
```
- A local PostgreSQL source. You can get the ground truth from https://github.com/renyongning/postgres_fork.git

---

## Configuration

All runtime parameters live in [agent_test/config.py](agent_test/config.py).
Edit it before running:

```python
question_path = "/home/user/Task/batch_exec_test/question"   # where question .md files live
ans_path      = "/home/user/Task/batch_exec_test/ans"        # standard-answer directory
output_path   = "/home/user/Task/output"                      # agent outputs go here
log_path      = "/home/user/Task/output"                      # log directory
workdir       = "/home/user/postgres"                         # PG source tree the agent edits

model         = ["claude-opus-4-6"]                           # models to evaluate
effort        = "medium"   # "low" | "medium" | "high" — thinking-token budget
use_think     = False      # inject a "think" instruction into the prompt
use_skills    = False      # let the agent load the pg_skill skills
rate_limiting = False      # sleep 60s between calls
has_ans       = False      # if True, reuse existing agent output (skip the claude call)
```

---

## Usage

Run each stage from the repository root.
- You should run '\config' and set the think to fault in claude code cli if you want to test the performance in unthink mode, because the headness cli can not change think mode.

### Stage 1 — file localization

```bash
python agent_test/stage1.py
```

The agent is asked *"give me the files you need to modify"* for each
`stage1_q*.md`. The harness extracts `src/...` paths from the reply and scores
precision/recall against [`Task/ans/ans_stage1_q*`](Task/ans/). Results are
written to `stage1log`.

### Stage 2 — architecture design

```bash
python agent_test/stage2.py
```

The agent must return new/changed definitions wrapped in `<json> … </json>`.
Scoring matches each ground-truth definition (by name, and by location when
available) against the agent's design. See [`Task/ans/ans_stage2_q*.json`](Task/ans/)
for the expected JSON shape. Results are written to `stage2log`.

### Code generation (Stage 3)

```bash
# Run all questions matched by a pattern
python agent_test/stage_code_gen.py --pattern "stage3_T*.md"

# ...or run a single question
python agent_test/stage_code_gen.py --single Task/question/stage3_T1.md \
       --model claude-opus-4-6 --branch stage3_T1
```

The runner instructs the agent to edit files directly (without building), then
runs `make` itself. If compilation fails, the captured errors are sent back to
the agent (`--resume`) for up to `MAX_ITERATIONS` (default 2) fix-up rounds.
Per-question status, iteration count, and cost are logged to `stage_code_gen.log`.

### Performance

```bash
# Evaluate one or more branches end-to-end (checkout → build → install → benchmark)
./agent_test/clickbench_test.sh -b <branch> -t clickbench

# Options
#   -b, --branches    comma-separated branch list        (default: see script)
#   -t, --type        tpch | clickbench | both           (default: both)
#   -s, --source      PostgreSQL source directory        (default: /home/user/postgres)
#   -i, --install     install prefix                     (default: /home/user/pg_local)
#   -S, --skip-initdb reuse an existing data directory
```

For each branch the script compiles and installs PostgreSQL, (optionally)
initializes and starts a server, runs every query in the configured workload
directory, and writes a per-branch summary (success count, total/average
latency). Configure the workload paths and DB connection inside the script
(`clickbench_query_path`, `tpch_query_path`, host/port/database) before running.

---

## Output and Logs

- **Agent outputs** — written to `output_path` (one file per question, e.g.
  `ans_stage1_q1`, `ans_stage2_q3`, `code_gen_stage3_T1.json`).
- **Logs** — `stage1log`, `stage2log`, `stage_code_gen.log` in `log_path`, plus
  per-run benchmark summaries under the benchmark output directories.

Each log entry records the model, effort level, skill/think flags, per-question
accuracy/cost/duration, and the averaged totals.

---

## Adding Your Own Task

1. Drop a new prompt into `Task/question/` following the
   `stage{n}_q*.md` / `stage3_T*.md` naming so the harness's glob picks it up.
2. Add a matching ground-truth answer in `Task/ans/`:
   - Stage 1 → a plain-text file listing the `src/...` files.
   - Stage 2 → a JSON file with `new_definition` / `change_definition` arrays.
3. Create a git branch with the same name as the question (without the `.md`)
   in the PostgreSQL `workdir`.
4. Run the corresponding `stage*.py`.

---

## Notes

- `stage3.py` is currently reserved (the stage-3 capability is exercised through
  [`stage_code_gen.py`](agent_test/stage_code_gen.py) instead).
- The benchmark feature, reference patches, and standard answers all describe
  the same batch-execution design; the patches in
  [`Task/patchfile/`](Task/patchfile/) are the authoritative implementation.
- Scoring is averaged over repeated runs (`test_number` in each stage script) to
  smooth out agent variance; the repetition count is configurable in the script.

## 优化方案:
源执行路径->  批处理路径
file1 file2 ->file1 file2
fun1 ...   -> batch_func1 -> file3
stage1:code graph表示源执行路径树->批处理路径树 难点：如何在很大的code graph中准确抽取需要修改的函数
stage2:code graph, struct如何处理
stage3:
生成:基于error trace的迭代 memos
优化:query结果猜测性能问题原因  人工收集example用于参考
     火焰图找性能瓶颈
