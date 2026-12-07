# Before and after

Source notes for the README's opening figure. The authoritative Graphviz source is
[DIAGRAM-skill-ownership-before-after.dot](DIAGRAM-skill-ownership-before-after.dot); regenerate
every rendition with [render-diagrams.sh](../scripts/render-diagrams.sh).

The same three fixes appear on both sides. **Before:** each is a note in AGENTS.md and
CLAUDE.md, every session loads the whole file, an older copy of one rule has drifted, and
nothing tests any of it. **After:** AGENTS.md and CLAUDE.md are a short router plus the policy no skill
covers; each fix lives in the skill that owns its capability, and each skill has an eval case
in CI. Solid arrows route a request to its owner; the dashed arrow is residual policy limiting
an owner. The skills are examples from the README.

Amber marks the problem and blue the solution; the Before and After labels carry the same
meaning without color.
