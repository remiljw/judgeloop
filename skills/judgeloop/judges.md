# Using judgeloop

`JUDGELOOP` below is the launcher path the skill gave you. Use only the flags listed in
the skill's `argument-hint`. Run judgeloop from the folder the work is in. Exit code 2
means an error: show its message.

## Pick the judges

1. If the request names judges (`--judge agent[:model]`, or in words such as "have grok
   and claude opus check it"), use them: one `--judge` per judge, `agent:model` when a
   model is named.
2. Otherwise run `"JUDGELOOP" config`. If it prints judges, use them (pass no `--judge`;
   judgeloop reads them itself) and tell the user which judges, and that they come from
   the settings file it names.
3. Otherwise ask the user which agents should judge, and with which models, before you
   run anything. Offer the agents that `"JUDGELOOP" agents` shows as installed, except the
   agent you are running in, so the work is not judged by the agent that did it (unless
   the user asks for that). A model is each agent's own model name, such as `opus` or
   `haiku` for claude; leave it out to use the agent's default. Mention that you can save
   their answer as their default judges: if they want that, write it to the user settings
   file that `"JUDGELOOP" config` names, as `judges = ["agent:model", ...]`.

Never pick a judge the user did not name or set.
