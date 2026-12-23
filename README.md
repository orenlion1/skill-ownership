# Skill Ownership

**Give every agent capability one owning skill, and keep AGENTS.md and CLAUDE.md a short router
— so fixes land where they belong, are tested, and reach other repositories as releases.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/DIAGRAM-skill-ownership-before-after-dark.png">
  <img alt="Before: every session loads AGENTS.md and CLAUDE.md in full, a growing list of notes such as exclude test accounts, validate the XML after every Word edit, and release steps, including an older copy of a rule that has drifted, all tested by nothing. After: every session loads a short router whose rows send data analysis, Word edits and releases to the data-analysis, document-editing and release-it skills, plus policy no skill covers, which limits release-it. Each skill holds its fix and has an eval case in CI." src="diagrams/DIAGRAM-skill-ownership-before-after-light.png">
</picture>

**Figure 1 — Before and after.** The same three fixes, as notes in AGENTS.md and CLAUDE.md
and as owned skills.
([source](diagrams/DIAGRAM-skill-ownership-before-after.dot) ·
[notes](diagrams/DIAGRAM-skill-ownership-before-after.md))

## The problem

Skills improve through use: they are
[extracted from a hands-on task](https://agentskills.io/skill-creation/best-practices#extract-from-a-hands-on-task)
and [refined with real execution](https://agentskills.io/skill-creation/best-practices#refine-with-real-execution).
A BigQuery analysis learns to
[always exclude test accounts](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#develop-skills-iteratively-with-claude);
a Word edit learns to
[validate the XML after every change](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#implement-feedback-loops).
When no skill owns the capability, the fix becomes one more note in AGENTS.md or CLAUDE.md,
which load into every session. Notes pile up, copies of a rule drift, and none of it is tested.

## How it works

Treat a skill like a module: it owns one capability's workflow, guidance and verification. The
test-account filter belongs to the data-analysis skill; the validation loop belongs to the
document-editing skill. The *root files* — AGENTS.md and CLAUDE.md, which every session loads —
only route each request to its owner and keep the policy no skill covers. They open with this
clause:

> This document routes requests to their owners. Each owner holds its workflow, guidance, and
> verification; follow the owner rather than restating or overriding it here. Everything else
> here is policy that no owner covers, and where such a policy limits an owner, the limit holds.

This repository is the upstream: the clause, the checks that enforce it, and the skill that
adopts and audits it. It passes its own checks and ships as a
[Skill Sync](https://github.com/orenlion1/skill-sync) package that other repositories carry and
update. It fits any *skill domain* — a repository of skills for one area of work, such as
[production investigations](https://github.com/orenlion1/investigation-skills).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/DIAGRAM-skill-ownership-life-of-a-fix-dark.png">
  <img alt="A session learns to exclude test accounts. Without an owner, the fix is a one-line addition to AGENTS.md, every session loads it, it is copied by hand to other repositories, and the copies drift while nothing fails. With an owning skill, the same line is added to skills/data-analysis/SKILL.md, an eval case proves it, CI fails any new drift, and a release lets other repositories update." src="diagrams/DIAGRAM-skill-ownership-life-of-a-fix-light.png">
</picture>

**Figure 2 — Life of a fix.** One lesson, without and with an owning skill.
([source](diagrams/DIAGRAM-skill-ownership-life-of-a-fix.dot) ·
[notes](diagrams/DIAGRAM-skill-ownership-life-of-a-fix.md))

## Why use it

| Benefit | Because |
| --- | --- |
| **Fixes land where they belong** | A correction goes into the owning skill, not another note in AGENTS.md or CLAUDE.md. |
| **Lean sessions** | Root files hold routes and limits only, under a line budget, so every session loads less. |
| **Tested like code** | Every skill has an eval case run in CI, and a rewrite keeps every command, flag, path and bound. |
| **Drift fails the build** | One-line checks catch workflow text in root files, duplicated rules and broken links. |
| **Improvements travel** | Other repositories update to a versioned release instead of copying text. |

## Quick start

**You need** a coding agent that reads AGENTS.md or CLAUDE.md (such as Claude Code or Codex);
Python 3.10+, Git and the GitHub CLI signed in (`gh auth status`);
[Skill Sync](https://github.com/orenlion1/skill-sync#quick-start) carried in the target
repository; and a clean working tree.

Paste each request into the agent from the repository root, in order. The agent runs the
commands in the [skill](skills/skill-ownership/SKILL.md); nothing is committed for you.

**1. Adopt or update.** Skill Sync copies `skills/skill-ownership/` from the latest verified
release and locks it in `policy/skill-sync/skill-ownership.json`. A repository still holding
the retired `policy/skill-ownership-pin.json` migrates in the same request.

```text
Use skill-sync to adopt skill-ownership, or update the carried copy to the latest release if it already exists. Migrate a legacy skill-ownership pin if one exists. Do not commit the changes.

skill-sync: https://github.com/orenlion1/skill-sync
skill-ownership: https://github.com/orenlion1/skill-ownership
```

**2. Route.** Adds the skill to the routing table of AGENTS.md and CLAUDE.md, creating them
with the clause if they are missing.

```text
Route skill ownership in AGENTS.md and CLAUDE.md, and keep the two files identical.
```

**3. Audit.** A read-only report that classifies every section of AGENTS.md and CLAUDE.md.
Review its proposals before refactoring.

```text
Audit this repository against skill ownership.
```

**4. Refactor.** Moves workflow text into its owning skill and leaves a route behind.

```text
Refactor the root files into a routing table.
```

**5. Check.** Every check prints one line; all pass after the refactor.

```text
Run the skill ownership checks, then add them to CI.
```

**6. Gate.** CI fails on an audit finding and suggests a correction for each; an optional
agent applies them to the pull request.

```text
Add the skill ownership gate to CI.
```

Rerun step 1 when a release is announced. Details:
[Adopt](skills/skill-ownership/SKILL.md#adopt), [Carry](skills/skill-ownership/SKILL.md#carry),
[Audit](skills/skill-ownership/SKILL.md#audit),
[Refactor](skills/skill-ownership/SKILL.md#refactor),
[Checks](skills/skill-ownership/SKILL.md#checks),
[CI](skills/skill-ownership/SKILL.md#ci).

## Skills as code

| In code | Here | Best practice it enforces |
| --- | --- | --- |
| A module with one responsibility | A skill owns one capability; workflow text in a root file moves to that skill | [Design coherent units](https://agentskills.io/skill-creation/best-practices#design-coherent-units) |
| A dispatch table | Root files hold routes and limits only, under a line budget | [Concise is key](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#concise-is-key) |
| A public interface | A bounded kebab-case name matching its directory, reserved-word checks, naming advisories, and a one-line description that states its trigger | [Writing effective descriptions](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#writing-effective-descriptions), [Naming conventions](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#naming-conventions) |
| Unit tests | An eval case for every skill, run in CI | [Build evaluations first](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#build-evaluations-first) |
| A coverage ratchet | A skill grows only through a recorded size baseline; a rewrite keeps every command, flag, path, and bound | [Token budgets](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#token-budgets) |
| Single source of truth | Detail lives in references; a rule stated in both a skill and its references fails, and every link must resolve | [Progressive disclosure patterns](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#progressive-disclosure-patterns) |
| A linter | One standard-library entry point runs every check, one line each, so the agent fixes and reruns | [Implement feedback loops](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#implement-feedback-loops) |
| A dependency and its lockfile | The carried skill and its Skill Sync lock, kept current by Skill Sync | — |

Names over 64 characters or containing reserved words fail validation; gerunds, noun
phrases, and action names are all valid.
[Naming evaluation](skills/skill-ownership/references/naming.md) separates these required
checks from vague-name advisories and agent review. In an existing catalog, run `check` and
`audit` first; a rename must update its references.

The rest of the
[checklist](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices#checklist-for-effective-skills),
such as consistent terminology and testing with every model you use, needs review by hand.
[The principle](skills/skill-ownership/references/principle.md) defines how root-file
sections are classified.

## Layout

| Path | Purpose |
| --- | --- |
| [skills/skill-ownership/](skills/skill-ownership/) | The skill and everything a downstream repository carries |
| [skill-sync-catalog.json](skill-sync-catalog.json) | The Skill Sync catalog that publishes the package |
| [diagrams/](diagrams/) | README figures: Graphviz sources, light and dark renders, notes |
| [scripts/](scripts/) | Repository-only checks, diagram rendering, release metadata and disclosure scans |
| [skill_evals/](skill_evals/) | Eval cases, one per skill |
| [policy/](policy/) | This repository's own policy files |
| [tests/](tests/) | Fixture tests |
| [security/](security/) | Disclosure policy for the publication gates |

## Contributing and releases

[CLAUDE.md](CLAUDE.md) routes work here. Run `bash scripts/check.sh` and
`bash scripts/check-disclosure.sh` before pushing; the private disclosure scan runs in CI, so no
local fingerprint file is needed ([SECURITY.md](SECURITY.md)). After editing a `.dot` source,
run `bash scripts/render-diagrams.sh`. To release, ask the agent to *"run release-it"*;
[VERSIONING.md](VERSIONING.md) is the release contract.

## License

[MIT](LICENSE).

## Shared workflow skill updates

The shared workflow skills are carried unchanged from the public
[Workflow Skills](https://github.com/orenlion1/workflow-skills) repository. `policy/skill-sync/workflow-skills.json` records
the selected packages, released version, source commit and file checksums. Host workflows,
templates and private settings stay outside those carried folders. Use Skill Sync to preview
and apply released updates; ordinary CI verifies the local locks offline.
