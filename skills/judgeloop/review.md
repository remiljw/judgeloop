# Review your own work

You are the worker: the judges review the work you did in this session, you fix their
findings.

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
