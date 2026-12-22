---
name: sddw
description: Run the SDDW spec-driven development workflow. Use when the user requests SDDW, wants a feature developed through staged requirements, design and task specs, or asks to resume or verify an existing .sddw feature.
---

# SDDW for Codex and Antigravity

Treat `$sddw requirements calendar-sync` and “Use sddw requirements calendar-sync” as equivalent chat requests. Never execute these prompts in a shell.

1. Identify one stage from the request. For an overview use help. For a new feature start with requirements. For an unclear resume request use help status with the feature name first and suggest the next incomplete stage.
2. Select only a listed stage. Read `commands/<stage>.md` relative to this file and load every listed resource before acting. SKILL_DIR means the folder containing this file. Bind remaining user input to the indicated argument, separating flags from the feature name. Use a safe feature slug, never a path.
3. Follow the common rules, stage instructions, questionnaire and output formats. Use the opened project root as the working directory for all stages. Read current .sddw artifacts from disk every time, including after switching agents. Keep project artifacts separate from skill templates.
4. Use the host's available tools. A user prompt means a native question or a chat question. Respect host permissions even in --auto mode. Report missing evidence and checks you could not perform.
5. Report saved paths, outstanding decisions and the next suggested chat request. Stop after the requested stage unless the user requested more.

## Stages

- requirements defines the feature and acceptance criteria.
- code-analysis studies existing code.
- design_and_taskify produces design and tasks together.
- design and taskify run those steps separately.
- implement executes a task, optionally selected with --task N.
- verify checks implementation against specs.
- chat discusses or revises a feature.
- self-improve reviews workflow issues. Obtain approval before editing skill resources.
- help accepts list or status <feature-name>.

Adapted from https://github.com/sermakarevich/sddw at c31d2837f8de7f33a9163d4b1091b0ccbff9db1c under the included MIT license.
