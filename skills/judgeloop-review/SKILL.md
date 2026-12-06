---
name: judgeloop-review
description: "Have other agents (claude, agy, grok, codex) judge the work you did in this session until they approve; you fix their findings. Code, writing, research, data, anything. Use when the user asks to have your work checked, verified, reviewed or judged by other agents."
argument-hint: "[\"<task>\"] [--judge agent[:model][:effort]]... [--rounds N] [--quorum any|all|majority] [--block-on minor|major|critical] [--criteria \"...\"] [--no-memory]"
---

Review the work you did in this session with judgeloop, for this request: $ARGUMENTS

(If `$ARGUMENTS` above was not filled in, the request is the user's message.)

This skill uses the `judgeloop` skill installed next to it: its folder is
`<folder of this SKILL.md>/../judgeloop`. The launcher is `scripts/judgeloop` in that folder.
Below, and in the files named here, `JUDGELOOP` means that path. If that folder is missing,
tell the user to install the judgeloop skill too
(`npx skills add remiljw/judgeloop --skill judgeloop`) and stop.

Read and follow `judges.md`, then `review.md`, in that folder.
