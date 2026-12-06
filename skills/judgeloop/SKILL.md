---
name: judgeloop
description: "Have other agents (claude, agy, grok, codex) judge work until they approve - code, writing, research, data, anything. Use when the user asks to run judgeloop, or to have other agents check, verify, review or judge work: the work you just did in this session (you fix their findings), or a new task another agent should do. Picks review or run from the request; judgeloop-review and judgeloop-run go straight to one."
argument-hint: "[review|run] [\"<task>\"] [--judge agent[:model][:effort]]... [--worker agent[:model][:effort]] [--rounds N] [--quorum any|all|majority] [--block-on minor|major|critical] [--criteria \"...\"] [--no-memory]"
---

Use judgeloop for this request: $ARGUMENTS

(If `$ARGUMENTS` above was not filled in, the request is the user's message.)

The launcher is `scripts/judgeloop` in the folder of this SKILL.md
(`<folder of this SKILL.md>/scripts/judgeloop`). Below, and in the files named here,
`JUDGELOOP` means that path.

## 1. Pick the mode

If the request starts with `review` or `run`, use that mode (and leave that word out of
the task). Otherwise choose, and say in one line which mode you chose and why:

- **review** - review your own work (the usual case): the user wants your work in this
  session checked - "have grok check this", "get it reviewed", "judge what you did" - or
  the work is already done.
- **run** - hand a new task to a worker: the user wants another agent to do a task from
  scratch, or names a `--worker`.

## 2. Follow the steps

Read and follow `judges.md` in this folder, then `review.md` (review) or `run.md` (run).
