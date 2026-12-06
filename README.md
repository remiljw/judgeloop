# judgeloop

One coding agent does the work. Other coding agents judge it. The judges' findings go
back to the worker, the worker fixes them, and the judges look again, until they approve
or the rounds run out.

Any supported agent can be the worker, and any can be a judge. The judges are full agents
too: they read the code, the diff, the worker's session log and the shared memory, then
return a verdict.

```
task ──▶ worker ──▶ commit ──▶ judges (in parallel) ──▶ approved? ──▶ done
            ▲                                              │ no
            └──────────────── findings ◀───────────────────┘
```

## Supported agents

| Agent | CLI | As worker | As judge |
|-------|-----|-----------|----------|
| `claude` | Claude Code (`claude`) | `--permission-mode bypassPermissions` | `--permission-mode plan` |
| `agy` | Antigravity CLI (`agy`) | `--dangerously-skip-permissions` | default mode: reads files and can run commands, such as the tests |
| `grok` | Grok Build (`grok`) | `--always-approve` | `--permission-mode plan` |

Each CLI must be installed and signed in. Workers run with permission prompts off, so
judgeloop always puts the worker in its own git worktree, never in your checkout.

## Install

From a checkout:

```bash
uv tool install .
```

Python 3.11+, no runtime dependencies.

## Use

Run it from inside the git repository the work belongs to:

```bash
judgeloop run "Add a --dry-run flag to the sync command, with tests" --worker claude --judge agy --judge grok --rounds 3
```

What happens:

1. judgeloop creates the branch `judgeloop/<run-id>` and a worktree at
   `.judgeloop/worktrees/<run-id>`, starting from your current `HEAD`.
2. The worker does the task there. judgeloop commits the result as `judgeloop round 1`.
3. Each judge reviews in parallel and ends its reply with a JSON verdict.
4. If the judges approve (see `quorum`), the run ends. If not, every finding goes back to
   the worker, which resumes its own session, fixes the findings and summarizes. Then the
   judges, also resuming their sessions, review again.
5. The run ends at approval or after `max_rounds` reviews. The exit code is 0 when
   approved, 1 when not, and 2 for bad settings.

Merge the branch when you are happy with it, then remove the worktree:

```bash
git merge judgeloop/<run-id>
```

```bash
git worktree remove .judgeloop/worktrees/<run-id>
```

`judgeloop agents` lists the supported agents.

## Settings

Put a `judgeloop.toml` in the repository root. Command-line flags override it.

```toml
max_rounds = 3          # most review rounds; 1 = one review, no fix round
quorum = "all"          # all | any | majority of judges must approve
block_on = "major"      # lowest finding severity that blocks approval: minor | major | critical
criteria = "All tests pass. No new dependencies."
timeout = 1800          # seconds per agent turn
memory = true           # use claude-mem (see below)
memory_wait = 120       # seconds to wait for claude-mem to catch up before judging
project = "myrepo"      # claude-mem project; default: the repository folder name

[worker]
agent = "claude"
model = "opus"
args = ["--effort", "high"]   # passed to the CLI as is

[[judges]]
agent = "agy"

[[judges]]
agent = "grok"
model = "grok-build"
```

On the command line an agent is `name` or `name:model`, for example `--judge claude:haiku`.

A judge approves when its verdict says `"approved": true` **and** it raised no finding at
or above `block_on`. A judge that returns no readable verdict is asked once more; if it
still returns none, it counts as not approved.

When the worker and a judge use the same CLI, judgeloop warns: the same model reviewing
its own work tends to agree with itself.

## Shared memory (claude-mem)

When a [claude-mem](https://github.com/thedotmack/claude-mem) worker is running
(default `http://127.0.0.1:37701`), judgeloop uses it as the memory the agents share:

- claude-mem files each session under a project named after its working directory, so
  the worker's sessions in the run's worktree land in a project such as
  `<repo>/<run-id>`. judgeloop merges every project named after the run into the repo's
  project (the folder name, or `project` in the settings), before judging and at the end,
  so all agents and later runs share one memory.
- Before the judges start, it waits until claude-mem has stored what the worker just
  did, then gives the judges the repo project's memory timeline (what claude-mem shows an
  agent at session start), which includes this run.
- After each review, it saves the verdict and its findings to the project's memory, so
  later rounds and later runs see them.
- Agents that have claude-mem installed can also query it themselves during the review.

If claude-mem is not running, judgeloop warns and continues without it. Use
`--no-memory` to turn it off.

claude-mem stores what an agent did (tool calls, files, its own summaries), not its
hidden reasoning. To show a judge as much as possible, judgeloop also gives it the
worker's raw session log, including any reasoning the worker's CLI exposes.

## Run files

Everything for a run is in `.judgeloop/runs/<run-id>/`, which judgeloop keeps out of
`git status` through `.git/info/exclude`:

```
task.md
report.json                 status, rounds, branch, final verdicts, notes
round-1/
  worker.jsonl              the worker's raw session output
  worker-summary.md         the worker's final message
  diff.patch                all changes since the base commit
  changes.patch             changes in this round only
  memory.md                 claude-mem results given to the judges
  judge-<agent>.jsonl       each judge's raw session output
  verdicts.json             the parsed verdicts
```

## Safety

- The worker runs without permission prompts. It works in a separate worktree, but it
  can still run any command on your machine. Run judgeloop in a container or VM when the
  task or repository is not trusted.
- Claude and Grok judges run in plan mode (read-only). An Antigravity judge runs in its
  default mode, which can run commands, so it can run the tests itself. judgeloop checks
  the worktree after the judges finish and reverts any file a judge changed; side effects
  of commands outside the worktree are not undone.

## Develop

```bash
uv sync
```

```bash
uv run pytest
```

## License

Apache License 2.0. See [LICENSE](LICENSE).
