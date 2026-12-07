# Router and owners

Source notes for the README's second figure. The authoritative Graphviz source is
[DIAGRAM-skill-ownership-routing.dot](DIAGRAM-skill-ownership-routing.dot); regenerate every
rendition with [render-diagrams.sh](../scripts/render-diagrams.sh).

An agent request matches one row of the routing table in AGENTS.md and CLAUDE.md. Dashed
arrows show routing to the owning skill, which holds that capability's workflow, guidance and
verification, and the residual policy that limits a skill where no skill covers the rule.
Solid arrows show each skill tested by its eval case in CI. The three skills are examples from
the README: a data-analysis skill that excludes test accounts, a document-editing skill that
validates XML after edits, and a release skill bound by its release contract.
