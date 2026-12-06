---
name: judgeloop-run
description: "Hand a new task to another agent (claude, agy, grok, codex) and have other agents judge its work until they approve. Code, writing, research, data, anything. Use when the user wants another agent to do a task from scratch, checked by judges."
argument-hint: "\"<task>\" [--worker agent[:model][:effort]] [--judge agent[:model][:effort]]... [--rounds N] [--quorum any|all|majority] [--block-on minor|major|critical] [--criteria \"...\"] [--no-memory]"
---

Hand this task to a worker with judgeloop: $ARGUMENTS

(If `$ARGUMENTS` above was not filled in, the request is the user's message.)

This skill uses the `judgeloop` skill installed next to it: its folder is
`<folder of this SKILL.md>/../judgeloop`. The launcher is `scripts/judgeloop` in that folder.
Below, and in the files named here, `JUDGELOOP` means that path. If that folder is missing,
tell the user to install the judgeloop skill too
(`npx skills add remiljw/judgeloop --skill judgeloop`) and stop.

Read and follow `judges.md`, then `run.md`, in that folder.
