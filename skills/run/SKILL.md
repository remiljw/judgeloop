---
name: run
description: Have other agents (claude, agy, grok, codex) judge work until they approve - code, writing, research, data, anything. Use when the user asks to run judgeloop, or to have other agents check, verify, review or judge work: the work you just did in this session (you fix their findings), or a new task another agent should do.
argument-hint: "[\"<task>\"] [--judge agent[:model]]... [--worker agent[:model]] [--rounds N] [--quorum any|all|majority] [--block-on minor|major|critical] [--criteria \"...\"] [--no-memory]"
---

Use judgeloop for this request: $ARGUMENTS

(If `$ARGUMENTS` above was not filled in, the request is the user's message.)

The launcher is `scripts/judgeloop` at this plugin's root: `${CLAUDE_PLUGIN_ROOT}/scripts/judgeloop`
when that variable is filled in above, otherwise two folders up from this file
(`<folder of this SKILL.md>/../../scripts/judgeloop`). Below, `JUDGELOOP` means that path.

Use only the flags listed in `argument-hint` above. If the request names no judge, use
`--judge agy`. Run judgeloop from the folder the work is in. Exit code 2 means an error:
show its message.

## Pick the mode

- **Review your own work** (the usual case): the user wants your work in this session
  checked - "have grok check this", "get it reviewed", "judge what you did" - or the work
  is already done. You are the worker: the judges review, you fix.
- **Hand a new task to a worker**: the user wants another agent to do a task from
  scratch, or names a `--worker`. Go to "Run a task" below.

## Review your own work

1. Run, in the foreground (you need the result):
   `"JUDGELOOP" review "<the task the work is for>" --summary "<what you did and how you checked it>" <flags>`
   If you already committed the work, add `--base <the commit before your work>`.
2. Read the output. `status: approved` (exit 0): tell the user, with each judge's verdict.
   `status: rejected` (exit 1, out of rounds): tell the user the open findings.
3. `status: changes_requested` (exit 1): the output ends with the findings. Fix every
   "must fix" finding yourself, or decide it is wrong and say why. Then run again with the
   review id it printed, the same flags, and no task:
   `"JUDGELOOP" review --review <id> --summary "<what you changed, how you checked it, and any finding you rejected and why>" <flags>`
4. Repeat until approved or rejected. Tell the user briefly after each round what the
   judges found and what you changed. Any `note:` lines go to the user too.

## Run a task

1. Run `"JUDGELOOP" run "<task>" <flags>`, in the background if your tools allow it: a run
   takes minutes. Tell the user it started, with the worker and judges.
2. When it finishes, report:
   - the status (approved, rejected or worker_failed) and the number of rounds
   - each judge's verdict and any open findings
   - the branch and worktree it printed, and the commands to merge and clean up:
     `git merge <branch>`, then `git worktree remove <worktree>`; or, when it printed
     `folder:` instead (a folder that is not a git repository), whether the work was
     copied into the folder (approved) or left in the run's `result/` folder (not approved)
   - any `note:` or `warning:` lines

Do not merge the branch yourself.
