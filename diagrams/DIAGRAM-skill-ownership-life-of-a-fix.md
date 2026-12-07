# Life of a fix

Source notes for the README's second figure. The authoritative Graphviz source is
[DIAGRAM-skill-ownership-life-of-a-fix.dot](DIAGRAM-skill-ownership-life-of-a-fix.dot);
regenerate every rendition with [render-diagrams.sh](../scripts/render-diagrams.sh).

One lesson — exclude test accounts — takes two paths. **Without an owner** it is a one-line
addition to AGENTS.md that every session loads, is copied by hand to other repositories, and
drifts with nothing to catch it. **With an owning skill** the same line lands in
`skills/data-analysis/SKILL.md`, an eval case proves it, CI fails any new drift, and a release
carries it to the repositories that use the skill.

The first box of each lane is a diff: the file that changed and the line added to it.

Amber marks the problem and blue the solution; the lane labels carry the same meaning without
color.
