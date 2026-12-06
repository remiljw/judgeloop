# Run a task

Another agent (the worker) does a new task from scratch; the judges review it.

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
