# implement <feature-name> [--task <task-number>] [--auto]


<feature_name> [remaining user input] </feature_name>

# COMMON RULES
- Read SKILL_DIR/instructions/common.md

# INSTRUCTIONS
- Read SKILL_DIR/instructions/implement.md

# QUESTIONNAIRE
- Read SKILL_DIR/questionnaires/implement.md

# SPECS
- Read SKILL_DIR/specs/design-task.md
- Read SKILL_DIR/specs/task-completion.md

# NEXT STEP
After completing a task, suggest the next unblocked task:
> `sddw implement <feature-name> --task <next-N>`
When all tasks are complete, suggest verification:
> Start a fresh conversation to free up context, then `sddw verify <feature-name>` to check everything works.
