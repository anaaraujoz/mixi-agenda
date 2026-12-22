# requirements <feature-name> [--auto]


<feature_name> [remaining user input] </feature_name>

If no feature name is provided, ask the user to describe the feature they want to build.

# COMMON RULES
- Read SKILL_DIR/instructions/common.md

# INSTRUCTIONS
- Read SKILL_DIR/instructions/requirements.md

# QUESTIONNAIRE
- Read SKILL_DIR/questionnaires/requirements.md

# SPECS
- Read SKILL_DIR/specs/requirements.md

# NEXT STEP
After the user approves the requirements, suggest:
> Start a fresh conversation to free up context.
> If you have an existing codebase, run `sddw code-analysis <feature-name>` to ground design decisions in the actual code.
> Otherwise, go straight to `sddw design_and_taskify <feature-name>` (recommended default).
> 
> *Alternative for design review iteration:* Run `sddw design <feature-name>` to establish architecture, then `sddw taskify <feature-name>` to generate tasks.
