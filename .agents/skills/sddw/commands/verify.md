# verify <feature-name> [--auto]


<feature_name> [remaining user input] </feature_name>

# COMMON RULES
- Read SKILL_DIR/instructions/common.md

# INSTRUCTIONS
- Read SKILL_DIR/instructions/verify.md

# QUESTIONNAIRE
- Read SKILL_DIR/questionnaires/verify.md

# SPECS
- Read SKILL_DIR/specs/design-task.md
- Read SKILL_DIR/specs/verification-report.md

# NEXT STEP
After verification:
- If all checks pass, suggest:
  > Feature verified. Start a fresh conversation to free up context, then `sddw self-improve <feature-name>` to analyse the execution and improve the workflow.
- If remediation tasks were created, suggest:
  > Start a fresh conversation to free up context, then `sddw implement <feature-name> --task <N>` for each remediation task. After remediation, re-run `sddw verify <feature-name>`.
