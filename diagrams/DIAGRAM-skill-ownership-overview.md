# Skill ownership overview

Source notes for the README's opening figure. The authoritative Graphviz source is
[DIAGRAM-skill-ownership-overview.dot](DIAGRAM-skill-ownership-overview.dot); regenerate every
rendition with [render-diagrams.sh](../scripts/render-diagrams.sh). The style follows
`investigation-skills/diagrams`.

**Problem:** without an owning skill, each fix becomes another note in AGENTS.md or
CLAUDE.md, which every session loads; copies of a rule drift apart and none of it is tested.
**How it works:** adopt the carried skill, route it in the root files, audit them, refactor
workflow text into owning skills, and run the checks in CI. **Benefit:** fixes land in the
owning skill, every skill has an eval case, CI fails on new drift, and improvements reach
other repositories as releases.

Boxes are conditions or outcomes, ovals are the steps of the README's getting-started flow,
and solid arrows are handoffs.
