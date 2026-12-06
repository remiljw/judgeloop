---
name: run
description: Run a judgeloop review loop - one agent does a task (code, writing, research, data, anything), other agents (claude, agy, grok, codex) judge the work until they approve. Use when the user asks to run judgeloop, or to have other agents verify, review or judge a piece of work in a loop.
argument-hint: "\"<task>\" [--worker agent[:model]] [--judge agent[:model]]... [--rounds N] [--quorum any|all|majority] [--block-on minor|major|critical] [--criteria \"...\"] [--no-memory]"
---

Run judgeloop on this request: $ARGUMENTS

(If `$ARGUMENTS` above was not filled in, the request is the user's message.)

The launcher is `scripts/judgeloop` at this plugin's root: `${CLAUDE_PLUGIN_ROOT}/scripts/judgeloop`
when that variable is filled in above, otherwise two folders up from this file
(`<folder of this SKILL.md>/../../scripts/judgeloop`). Below, `JUDGELOOP` means that path.

1. Build the command `"JUDGELOOP" run <task> <flags>` from the request. If the request has no
   flags, the whole request is the task. Quote the task as one shell argument. Use only the
   flags listed in `argument-hint` above; if the request names no judge, use `--judge agy`, and if it
   names no worker, judgeloop's default (`claude`) applies.
2. Run it from the current git repository with your shell tool, in the background if your
   tools allow it: a run takes minutes. Tell the user it started, with the worker and
   judges.
3. When it finishes, read its output and report:
   - the status (approved, rejected or worker_failed) and the number of rounds
   - each judge's verdict and any open findings
   - the branch and worktree it printed, and the commands to merge and clean up:
     `git merge <branch>`, then `git worktree remove <worktree>`; or, when it printed
     `folder:` instead (a folder that is not a git repository), say whether the work was
     copied into the folder (approved) or left in the run's `result/` folder (not approved)
   - any `note:` or `warning:` lines

Do not merge the branch yourself. If judgeloop exits with code 2, show its error message.
