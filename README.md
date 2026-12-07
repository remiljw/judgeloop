# judgeloop

Get a second opinion on your agent's work, from other agents.

Your agent says it's done. judgeloop sends the work to Claude Code, Codex, Grok or
Antigravity to check. Your agent fixes what they find, and they look again until they
approve.

## Install

```bash
npx skills add remiljw/judgeloop -g
```

You need Python 3.11+, git, and the agents you want as judges, installed and signed in.
There are no API keys to set: judgeloop runs the agents you already have.

Prefer a plugin? See [plugin installs](docs/reference.md#plugin-installs).

### Add shared memory (recommended)

```bash
npx claude-mem install
```

[claude-mem](https://github.com/thedotmack/claude-mem) records what your agents do. With it:

- Judges check what your agent did, not only what it says it did.
- All your agents share one memory, even though they come from different companies.
- The next review remembers the last one, so settled points don't come back.

judgeloop works without it too.

## Use

When your agent finishes something, ask:

> have grok and codex check what you just did

Or type `/judgeloop-review`. It works for anything your agent made: code, a report,
research, a plan.

Pick a model and how hard it thinks in plain words:

> have claude opus 5.5 on high review this

If you don't name a judge, your agent asks, and can save your answer for next time.

## Example

Claude Code wrote a report on moving an API from Azure Functions to Kubernetes, from real
load tests. Its numbers were right. Three judges still sent it back:

- **codex:** the overall median counted only successful requests, and the success rate had
  dropped from 97% to 83%.
- **codex:** the 4,195 ms worst case came from the first seconds of the test. After that it
  was 245 ms, close to 217 ms on Kubernetes.
- **agy:** the old API was tested over HTTPS, the new one over plain HTTP.

Claude fixed the report, and all three approved it in round 3.

## Supported agents

| Agent | Name to use |
|-------|-------------|
| Claude Code | `claude` |
| Codex | `codex` |
| Grok Build | `grok` |
| Antigravity | `agy` |

Any of them can do the work, and any of them can judge it.

You can add other agents. If an agent runs from the command line and can print its output
as JSON, write an adapter for it: see [add an agent](docs/reference.md#add-an-agent).

## Skills

| Skill | What it does |
|-------|--------------|
| `/judgeloop-review` | Other agents check the work your agent just did |
| `/judgeloop-run` | Another agent does a new task on its own git branch, and the judges check it |
| `/judgeloop` | Picks one of the two from your request |

## Good to know

- A review stops after 3 rounds if the judges still don't approve. Nothing is committed
  or merged for you.
- Each judge uses your own plan or credits with that agent.
- Antigravity and Grok judges can run commands on your machine, and so can the worker in
  `/judgeloop-run`. Use a container for code you don't trust.

Settings, the command line and how it works are in the [reference](docs/reference.md).

## License

[Apache 2.0](LICENSE)
