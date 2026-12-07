# Repository Policy

This document routes requests to their owners. Each owner holds its workflow, guidance,
and verification; follow the owner rather than restating or overriding it here. Everything
else here is policy that no owner covers, and where such a policy limits an owner, the limit
holds.

## Routing

| Request or situation | Owning skill |
| --- | --- |
| Auditing a repository against the skill ownership principle, refactoring it toward a routing table with one skill per capability, or checking the contract and its carried lock | [Skill Ownership](skills/skill-ownership/SKILL.md) |
| `run release-it`, repository releases | [Release It](skills/release-it/SKILL.md) with [VERSIONING.md](VERSIONING.md) |

## Required Dependencies

Checks and audits use the Python 3 standard library only. Tools a workflow here
requires are setup work, not a reason to stop: reuse a working version, otherwise install at
user scope from the documented source and report what changed.

## Publication Security

Nothing reaches the remote before `bash scripts/check-disclosure.sh` passes locally. It needs
no private fingerprint file: the required CI checks scan with the private fingerprints from
repository secrets before anything merges or is released.
[SECURITY.md](SECURITY.md) holds the gates; never relax a rule to publish a finding.

## Policy Synchronization

Keep this repository policy identical in `AGENTS.md` and `CLAUDE.md` when changing it.
