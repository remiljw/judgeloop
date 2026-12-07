# Using judgeloop

`JUDGELOOP` below is the launcher path the skill gave you. Use only the flags listed in
the skill's `argument-hint`. Run judgeloop from the folder the work is in. Exit code 2
means an error: show its message.

If you run commands in a sandbox (Codex does by default), run judgeloop outside it from the
first try: ask for escalated permissions on that one command. The judges are agent CLIs that
need the network and their own session folders, and fail inside the sandbox.

## Pick the judges

1. If the request names judges, use them: one `--judge` per judge. Write each judge as
   `agent[:model][:effort]` (see "Writing an agent" below). The user may name them as
   flags or in plain words, such as "have grok and claude opus 5.5 on medium check it".
2. Otherwise run `"JUDGELOOP" config`. If it prints judges, use them (pass no `--judge`;
   judgeloop reads them itself) and tell the user which judges, and that they come from
   the settings file it names.
3. Otherwise ask the user which agents should judge, with which models and effort,
   before you run anything. Offer the agents that `"JUDGELOOP" agents` shows as installed,
   except the agent you are running in, so the work is not judged by the agent that did
   it (unless the user asks for that). They can answer in their own words; write the
   answer as below. Mention that you can save
   their answer as their default judges: if they want that, write it to the user settings
   file that `"JUDGELOOP" config` names, as `judges = ["agent:model:effort", ...]`.

Never pick a judge the user did not name or set.

## Writing an agent

A judge (or a worker, with `--worker`) is written `agent[:model][:effort]`:

- **agent**: `claude`, `agy`, `grok` or `codex`.
- **model**: the agent's own model name. A family name such as `opus`, `sonnet` or
  `haiku` (claude) means its latest version. When the user names a version ("opus 5.5"),
  use the agent's full model ID for it (claude: `claude-opus-5-5`; agy: `agy models`
  lists them). If you are not sure of the ID, ask.
- **effort**: how hard the agent thinks: `low`, `medium`, `high`, `xhigh` or `max`. Map
  the user's words onto these ("medium thinking" is `medium`, "think hard" is `high`,
  "maximum" is `max`). judgeloop passes it to each agent in that agent's own way.

Leave out the model to use the agent's default model, and the effort for `medium`; keep
the colons in between only when a later part follows. Examples: `claude:claude-opus-5-5:medium`, `claude:opus`,
`claude:high` (default model, high effort), `codex::xhigh`, `grok`.
