# judgeloop

One agent does a task. Other agents judge the work. The judges' findings go back to the
worker, the worker fixes them, and the judges look again, until they approve or the
rounds run out.

There are two ways to use it:

- **Review your own work** (`judgeloop review`): the agent you are already working with
  is the worker. Ask it, at any point, to have other agents check what it did: "have grok
  and codex check this". It sends its work to the judges, fixes what they find, and sends
  it again, until they approve. This is what the skill does by default.
- **Hand over a task** (`judgeloop run`): judgeloop starts a worker agent of your choice
  on a new task, in its own git branch, and loops it with the judges.

The task can be anything an agent can do: code, a report, research with sources, a data
analysis, a plan, an answer to a question. Any supported agent can be the worker, and any
can be a judge. The judges are full agents too: they read the files the worker produced,
its final answer, its session log and the shared memory, check the work the way it calls
for (run the tests, verify facts, recompute numbers), then return a verdict.

judgeloop uses git to isolate and record the work. Your folder does not need to be a
git repository: for a plain folder, judgeloop works on a temporary git copy and copies
the result back only when the judges approve (see [Folders without git](#folders-without-git-judgeloop-run)).

## Install

### Requirements

- Python 3.11 or later
- git 2.5 or later, installed and on your `PATH`. judgeloop uses it to isolate the work
  and track every change: a branch and worktree per run, one commit per round, the diffs
  the judges review, and reverting anything a judge changes. Your folder does not need to
  be a git repository (see [Folders without git](#folders-without-git-judgeloop-run)).
  Without git, judgeloop stops with exit code 2 and tells you to install it.
- [Node.js](https://nodejs.org/) 22.20 or later, only to install with `npx skills`
- [uv](https://docs.astral.sh/uv/), only to install the command-line tool

### judgeloop

judgeloop installs as three skills for Claude Code, Codex, Grok and Antigravity:
`judgeloop`, which picks the mode from your request, and `judgeloop-review` and
`judgeloop-run`, which go straight to one mode. The `judgeloop` skill folder carries judgeloop itself and runs it with any Python 3.11+ on your
`PATH` (or the one in `JUDGELOOP_PYTHON`), so there is nothing else to install.

**For all your agents at once**, with [skills](https://github.com/vercel-labs/skills):

```bash
npx skills add remiljw/judgeloop -g
```

It finds the agents installed on your machine and installs the skills for each. To pick
them yourself, add `-a claude-code -a codex -a grok -a antigravity` (any of them). Without
`-g`, the skills are installed for the current project only.

**Or as a plugin, one agent at a time.**

Claude Code:

```
/plugin marketplace add remiljw/judgeloop
```

```
/plugin install judgeloop@judgeloop
```

To try it from a checkout without installing it:

```bash
claude --plugin-dir /path/to/judgeloop
```

Codex:

```bash
codex plugin marketplace add remiljw/judgeloop
```

```bash
codex plugin add judgeloop@judgeloop
```

Grok (Grok also loads plugins you installed in Claude Code):

```bash
grok plugin install remiljw/judgeloop
```

Antigravity, from a clone of this repository:

```bash
agy plugin install /path/to/judgeloop
```

### Sign in to the agent CLIs

Install only the agents you will use. Each must work headless on its own before
judgeloop can drive it.

**Claude Code**

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

```bash
claude auth login
```

Check: `claude -p "say hi"` prints a reply.

**Antigravity CLI** (`agy`): install it as its documentation describes, then run `agy`
once to sign in.

Check: `agy models` lists models, and `agy -p "say hi"` prints a reply.

**Grok Build**

```bash
curl -fsSL https://x.ai/cli/install.sh | bash
```

```bash
grok login
```

On a machine without a browser, use `grok login --device-code`.

Check: `grok -p "say hi"` prints a reply.

**Codex CLI**: install it as its documentation describes, then sign in:

```bash
codex login
```

Check: `codex exec "say hi"` prints a reply.

### Shared memory (optional): claude-mem

Recommended. With claude-mem, the judges see what the worker actually did, not only what
it says it did, and every agent remembers earlier rounds and runs. See
[Shared memory](#shared-memory-claude-mem) for what it adds.

```bash
npx claude-mem install
```

The installer sets up the local worker and lets you pick which agents to connect. To
connect one agent directly:

```bash
npx claude-mem install --ide antigravity
```

Check that the worker is running:

```bash
curl -s http://127.0.0.1:37701/api/health
```

An agent that claude-mem does not capture still gets the shared memory: judgeloop writes
it to `memory.md` for every judge. Without claude-mem, judgeloop warns
and runs without memory; `--no-memory` turns it off.

## Use with your agent

Once judgeloop is installed and the agents you want are signed in, talk to your agent
(Claude Code, Codex, Grok or Antigravity) in your own words, at any point in a session.
No command is needed. In Claude Code you can also type `/judgeloop ...`,
`/judgeloop-review ...` or `/judgeloop-run ...` (with a `judgeloop:` prefix when installed
as a plugin).

**Review your agent's work.** Ask it to have its work checked:

> have grok and codex check what you just did

> get the report reviewed by agy, at most 2 rounds, and block on minor findings

Your agent is the worker. It sends the task and a summary of its work to the judges
(`judgeloop review`), fixes the findings that come back, and sends it again, until they
approve or the rounds run out. It tells you what the judges found and what it changed
after each round. Nothing is committed or merged for you.

**Hand a task to another agent.** Name a worker, or ask for another agent to do it:

> have codex write a slugify function with tests, and let claude and grok judge it

Your agent starts `judgeloop run` in the background: the worker you named does the task
in its own git branch, and the judges loop with it. When it ends, your agent reports the
verdicts and the branch, with the commands to merge it. It does not merge for you.

**Pick the mode yourself** with `/judgeloop-review ...` or `/judgeloop-run ...`, or by
starting with it: `/judgeloop review ...`, `/judgeloop run ...`. Otherwise `/judgeloop`
chooses and tells you which one it picked.

**Choosing the judges, their models and how hard they think.** Name them in your own
words: "have grok and claude opus 5.5 on medium check it". The skill writes each judge as
`agent:model:effort` (here `claude:claude-opus-5-5:medium`). The model is that agent's
own model name (`opus` alone means the latest Opus). The effort is `low`, `medium`,
`high`, `xhigh` or `max`, the same for every agent. Leave the model out for the agent's
default model; leave the effort out for `medium`.
If you name none, the skill uses your saved default judges, and if you have none, it
asks you, offering the agents installed on your machine except the one you are talking
to. It can save your answer as your default: in `~/.config/judgeloop/judgeloop.toml`
(see [Settings](#settings)).

The judges, and the worker in `run`, start as their own CLI processes, each with its own
sign-in, whichever agent runs the skill.

## How it works

### Review your own work (`judgeloop review`)

```mermaid
sequenceDiagram
    autonumber
    actor U as You
    participant A as Your agent (the worker)
    participant J as judgeloop review
    participant R as Judge agents

    U->>A: "do the task", later "have grok check it"
    A->>A: do the work in your folder
    A->>J: task + summary of what it did
    par each judge
        J->>R: review prompt: task, summary, how to see the changes, memory
        R->>R: read the files, run the tests, check facts
        R-->>J: JSON verdict
    end
    alt approved, or out of rounds
        J-->>A: status and verdicts
        A-->>U: result
    else changes requested
        J-->>A: findings and a review id
        A->>A: fix the must-fix findings
        A->>J: --review id + summary of the fixes (judges resume their sessions)
    end
```

Each call to `judgeloop review` is one round. The judges review your folder as it is: in a
git repository they run `git diff <base>` (the commit before the work); in a plain folder
they get the list of files changed since their last review.

### Hand over a task (`judgeloop run`)

```mermaid
flowchart TD
    start([judgeloop run]) --> wt[Create branch judgeloop/RUN-ID<br/>and its worktree from HEAD]
    wt --> work[Worker works on the task<br/>or on the open findings]
    work --> ok{Worker turn<br/>succeeded?}
    ok -- no --> failed([worker_failed, exit 1])
    ok -- yes --> commit[Commit the round<br/>write diff.patch and changes.patch]
    commit --> mem[Wait for claude-mem to store the round<br/>merge run projects into the repo project<br/>write memory.md]
    mem --> judges[Judges review in parallel<br/>each returns a JSON verdict]
    judges --> revert[Revert any file a judge changed<br/>save verdicts to claude-mem]
    revert --> quorum{Quorum<br/>approves?}
    quorum -- yes --> approved([approved, exit 0])
    quorum -- no --> more{Rounds<br/>left?}
    more -- yes --> work
    more -- no --> rejected([rejected, exit 1])
```

One round in detail:

```mermaid
sequenceDiagram
    autonumber
    participant J as judgeloop
    participant W as Worker agent
    participant G as git worktree
    participant M as claude-mem
    participant R as Judge agents

    J->>W: task (round 1) or findings (later rounds), resuming its session
    W->>G: edit files, run tests
    W-->>J: summary
    J->>G: commit "judgeloop round N", write the diffs
    J->>M: wait until processed, merge run projects, read the timeline
    par each judge
        J->>R: review prompt with paths to diff, worker log, summary, memory
        R->>G: read the code, maybe run the tests
        R->>M: query memory (when the judge has claude-mem tools)
        R-->>J: reply ending in a JSON verdict
        opt no readable verdict
            J->>R: ask once more for the JSON only
        end
    end
    J->>G: revert anything a judge changed
    J->>M: save each verdict
    J->>J: quorum and block_on decide: approved, or the findings go back to the worker
```

## Use from the command line

The command line is what the skill runs underneath. Use it directly in scripts, CI, or
when you want full control over the flags.

### Install the command-line tool

From a checkout:

```bash
uv tool install .
```

Check it: `judgeloop agents` lists the supported agents and which are installed, and
`judgeloop config` shows your settings files and the judges they set.

```bash
judgeloop agents
```

### `judgeloop review`: judge work that is already done

Use it to have work you (or an agent) did checked. It is what the skill runs. The first
call names the task and summarizes the work:

```bash
judgeloop review "Write summary.md: three bullets from facts.txt" --summary "Wrote summary.md" --judge codex
```

It prints the status (`approved`, `changes_requested` or `rejected`), the verdicts and a
review id. With `changes_requested` it ends with the findings: fix them, then call again
with the id and what you changed:

```bash
judgeloop review --review <id> --summary "Fixed the country, added the third bullet" --judge codex
```

Each judge resumes its own session, so it remembers its earlier findings. The review ends
when the judges approve (exit 0) or after `--rounds` rounds (`rejected`, exit 1).
Reviews are kept in `.judgeloop/reviews/<id>/`. In a git repository the judges diff
against `HEAD` at the first call; if the work is already committed, pass
`--base <the commit before it>`. Review mode does not change your files: if a judge
edits one anyway, the output says which.

### `judgeloop run`: a worker agent does a new task

Run it from inside the folder the work belongs to:

```bash
judgeloop run "Add a --dry-run flag to the sync command, with tests" --worker claude --judge agy --judge grok --rounds 3
```

Tasks that are not code work the same way:

```bash
judgeloop run "Write brief.md: Postgres vs SQLite for a 3-person team, one page" --worker claude --judge grok --criteria "Every factual claim links a source"
```

```bash
judgeloop run "How many people live in Lisbon's city proper? Give the figure, the year and the source." --worker codex --judge claude
```

When the result is an answer rather than files, the judges read the worker's final
message.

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

### Folders without git (`judgeloop run`)

`--repo` can point at any folder. When it is not a git repository, judgeloop:

1. Copies the folder to a temporary directory (leaving out `.judgeloop/`), runs `git init`
   there and commits the copy as the base.
2. Runs the loop on that copy, exactly as above. The agents never work in your folder.
3. If the judges approve, copies the new and changed files back into your folder and
   deletes the files the worker deleted. A file you changed yourself during the run is
   not overwritten: it stays as you left it, and the run's notes say so.
4. If the judges do not approve, leaves your folder unchanged.
5. Deletes the temporary copy, with its `.git`, whether the run succeeded, failed or
   crashed. No `.git` is ever created in your folder.

Either way, the files the worker added or changed are kept in
`.judgeloop/runs/<run-id>/result/`, and the summary shows `folder:` instead of a branch.

## Settings

Settings come from up to two TOML files, then the command-line flags, each overriding
the one before:

1. Your user settings, for every folder: `~/.config/judgeloop/judgeloop.toml`
   (`$XDG_CONFIG_HOME/judgeloop/judgeloop.toml` when that is set). Put your usual judges
   and models here:

   ```toml
   judges = ["agy:<model>", "claude:opus"]
   ```

2. The folder's own `judgeloop.toml` (or the file `--config` names).

`judgeloop config` shows which files exist and the judges they set. A full example:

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

On the command line an agent is `agent[:model][:effort]`, for example
`--judge claude:claude-opus-5-5:medium`, `--judge claude:haiku`, `--judge codex::high`
(default model, high effort). In a settings table, use `effort = "high"`. Without an
effort, every agent thinks at `medium`, whatever its own default is. The effort
is written the same way for every agent; judgeloop passes it on as that CLI's own flag
(`--effort` for claude and agy, `--reasoning-effort` for grok,
`-c model_reasoning_effort=...` for codex).

A judge approves when its verdict says `"approved": true` **and** it raised no finding at
or above `block_on`. A judge that returns no readable verdict is asked once more; if it
still returns none, it counts as not approved.

When the worker and a judge use the same CLI, judgeloop warns: the same model reviewing
its own work tends to agree with itself.

## Shared memory (claude-mem)

judgeloop works without memory, but judges then see only the files, the diffs and the
worker's own account. [claude-mem](https://github.com/thedotmack/claude-mem) adds:

- **Evidence, not claims.** claude-mem records what each agent did: the files it read
  and changed, the commands it ran and their results. The judges compare the worker's
  summary with that record instead of taking its word. This matters most for
  `judgeloop review`, where the worker is your own agent and judgeloop has no session
  log of it: claude-mem is the only record of how the work was done.
- **One memory across vendors.** A Grok judge can see what a Claude worker did, and the
  other way round, although the agents come from different companies and keep no shared
  history otherwise.
- **Memory across rounds and runs.** Verdicts and findings are saved, so judges do not
  raise settled points again and do catch a mistake the worker repeats, and the next run
  on the same project starts with the earlier decisions and findings instead of from
  scratch.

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
result/                     folders without git only: the files the worker added or changed
```

The judges read these files from a copy inside the run's worktree,
`.judgeloop/run/`, because some agent CLIs (Grok) only read inside their working
directory. git ignores that copy, so it never ends up in a commit.

### Progress while it runs

While an agent works, judgeloop prints a line for each thing it starts, such as
`agy: running pytest -q` or `claude: reading src/app.py`. If an agent prints nothing
for a minute, judgeloop prints `agy: still working (4m 10s)`. The `.jsonl` files are
written as the output arrives, so you can follow one with `tail -f`.

## Safety

- The worker runs without permission prompts. It works in a separate worktree, but it
  can still run any command on your machine. Run judgeloop in a container or VM when the
  task or repository is not trusted.
- Claude judges run in plan mode (read-only) and Codex judges in a read-only sandbox.
  Antigravity and Grok judges can run commands, so they can run the tests themselves
  (Grok's headless plan mode refuses every command). judgeloop checks
  the worktree after the judges finish and reverts any file a judge changed; side effects
  of commands outside the worktree are not undone.

## Supported agents

| Agent | CLI | As worker | As judge |
|-------|-----|-----------|----------|
| `claude` | Claude Code (`claude`) | `--permission-mode bypassPermissions` | `--permission-mode plan` |
| `agy` | Antigravity CLI (`agy`) | `--dangerously-skip-permissions` | default mode: reads files and can run commands, such as the tests |
| `grok` | Grok Build (`grok`) | `--always-approve` | `--always-approve` |
| `codex` | Codex CLI (`codex exec`) | `--dangerously-bypass-approvals-and-sandbox` | read-only sandbox, approvals off: reads files and can run read-only commands, such as the tests |

Workers run with permission prompts off, so judgeloop always puts the worker in its own
git worktree, never in your checkout.

## Architecture

```mermaid
flowchart LR
    user([you or your agent]) --> cli[cli.py<br/>judgeloop review / run / agents]
    cli --> config[config.py<br/>judgeloop.toml + flags]
    cli --> review[review.py<br/>one judging round per call]
    cli --> folder[folder.py<br/>plain folders: temporary git copy]
    folder --> loop
    review --> loop
    cli --> loop[loop.py<br/>rounds, judges, report]
    loop --> prompts[prompts.py<br/>worker and judge prompts]
    loop --> verdict[verdict.py<br/>parse verdicts, quorum]
    loop --> agents[agents.py<br/>one adapter per CLI]
    loop --> gitops[gitops.py<br/>worktree, commits, diffs, revert]
    loop --> memory[memory.py<br/>claude-mem HTTP client]
    loop --> runs[(.judgeloop/runs/RUN-ID<br/>logs, diffs, verdicts, report)]
    agents --> claude[[claude]]
    agents --> agy[[agy]]
    agents --> grok[[grok]]
    agents --> codex[[codex]]
    gitops --> repo[(your repo<br/>branch + worktree)]
    memory --> cm[(claude-mem worker<br/>127.0.0.1:37701)]
    claude -. own hooks .-> cm
    agy -. own hooks .-> cm
    codex -. own hooks .-> cm
```

| Module | Owns |
|--------|------|
| `cli.py` | Command line, exit codes, printing the outcome |
| `config.py` | Reading and checking settings once; agent names, rounds, quorum, severity |
| `review.py` | `judgeloop review`: one round of judging per call, the review's state between calls |
| `folder.py` | `judgeloop run` on a folder that is not a git repository: temporary copy, copy back on approval |
| `loop.py` | The rounds: worker turn, commit, memory, parallel judges, revert, decision, `report.json` |
| `agents.py` | Each CLI's worker and judge flags, session resume, parsing its streamed JSON |
| `verdict.py` | The verdict shape, pulling it out of a judge's reply, approval and quorum rules |
| `prompts.py` | What the worker and the judges are told |
| `gitops.py` | Worktree and branch per run, one commit per round, diffs, reverting judge edits |
| `memory.py` | claude-mem: wait for processing, merge run projects, read the timeline, save verdicts |

judgeloop never calls a model API itself. Every model call goes through an agent CLI, so
each agent uses its own sign-in, tools, settings and plugins.

## Develop

The code lives in `skills/judgeloop/`: the skill folder holds the `judgeloop` package and
its launcher, `scripts/judgeloop`, so the skill works wherever it is installed. The steps
the skills follow are in the same folder (`judges.md`, `review.md`, `run.md`);
`skills/judgeloop-review/` and `skills/judgeloop-run/` use them and the launcher from the
`judgeloop` folder next to them.

```bash
uv sync
```

```bash
uv run pytest
```

## License

Apache License 2.0. See [LICENSE](LICENSE).
