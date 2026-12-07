# Publication security

This repository contains reusable skills, checks, and synthetic fixtures. Task documents,
logs, telemetry, personal or customer data, credentials, and institutional identifiers
must stay outside published Git objects. A clean scan is evidence for the configured rules,
not proof that arbitrary prose or encoded data contains no confidential information.

## Before the first push

CI runs after GitHub receives content. Scan locally before uploading any commit, branch, or
tag. After initializing the fresh repository, enable the checked-in pre-push hook:

```sh
git config --local core.hooksPath .githooks
bash scripts/check-disclosure.sh
```

Gitleaks **8.30.1**, Git, Bash, and Python 3.10+ must be available. The hook fails when a
scanner or policy is missing; it never installs tools during a push. Do not use `--no-verify`
or relax a rule to publish a finding. The hook is supplied but is not enabled in this
directory while it has no Git metadata. The scanners read Git objects and the index, so
stage intended files again after editing; unstaged and ignored local files are not audited.
Before the initial commit, the institutional preflight can run with
`python3 scripts/scan-institutional-data.py --staged`.

## Agents without private fingerprints

A cloud agent cannot hold the private fingerprints, so it cannot pass the local gate. It
pushes to [publication-staging](https://github.com/orenlion1/publication-staging) instead, a
private repository, and dispatches its **Promote** workflow. That workflow runs this
repository's protected `main` scanner with the private fingerprints over the candidate's Git
objects, and only on success pushes the same commit to a `claude/*` branch here. It never
forces and never writes `main` or tags. Before pushing to staging, the agent runs every local
scan that needs no private file. The pull request gates below still apply.

## GitHub gates

[Security](.github/workflows/security.yml) runs on pull requests, merge queues, all branch
and tag pushes, and manual dispatch. It has read-only permissions, a private fingerprint input for trusted scans, disabled checkout credential persistence, full-depth fetches, SHA-pinned actions,
and a checksum-pinned standalone Gitleaks release. It tests contributed code on `pull_request` and uploads no scanner output or sensitive findings as artifacts.

- **Secret scan** first runs `python3 scripts/test_secret_scan.py`, then
  `bash scripts/scan-secrets.sh .`. The real-scanner tests exercise deleted credentials,
  detached heads, merge-only content, deleted paths, blob-only tags, ref names,
  commit messages, direct and nested tag annotations, missing tools,
  shallow clones, and suppression attempts. The scan uses a
  temporary bare mirror, every fetched ref, and the exact detached checkout head; repository
  ignore files, inline allow comments, and custom Gitleaks configuration cannot suppress it.
  Gitleaks scans both historical patches and private temporary exports of every reachable
  blob, commit, and tag object, including intermediate annotations without their own refs.
  Every reachable tree's unquoted paths and all ref names are scanned as text too.
  Exports use object IDs as filenames and never materialize repository paths or symlinks.
- **Institutional data** tests the disclosure controls, then scans the index, all reachable
  commit trees, branch/ref names, and commit and annotated-tag metadata, including every
  annotation in a nested tag chain even when only its outer ref remains. It blocks private
  artifact paths even if force-added, non-public email addresses, unreviewed URL hosts,
  account and ticket identifiers, and configured institution-name fingerprints. Identifier
  checks also inspect URL paths, queries, and fragments after one URL-decoding pass;
  an approved URL host does not exempt its embedded identifiers. Symlinks,
  submodules, oversize objects, and unreviewed binary content fail closed. Binary exceptions
  require an exact path and SHA-256 digest in the reviewed policy. Scanner failures omit
  matched content and paths, including filenames that could contain workflow commands.

After choosing the new GitHub destination, require **Secret scan**, **Institutional data**,
**Tests**, and **Skill Quality Gate** in its branch rules. Require code-owner review for
workflow, scanner, hook, and policy changes, disallow direct pushes and protection bypasses,
and restrict release tags. Review the destination's native secret protection and push
protection options separately. Local YAML and CODEOWNERS cannot activate hosted protections.
Do not publish a release until both security checks pass on its exact tag SHA.

## Disclosure policy

[security/disclosure-policy.json](security/disclosure-policy.json) stores the reviewed public
URL hosts, public email domains, and institution fingerprints. Reserved example domains are
allowed; add a real public host only after review. Corporate domains are not approved merely
because their website is public. Keep integration endpoints generic and examples synthetic.
The exact GitHub merge-bot email and Dependabot's sign-off address (`support@github.com`)
are approved for generated commit metadata; this does not approve other addresses at their
domain.

Institution fingerprints use SHA-256 of NFKC-normalized, case-folded ASCII letters/digits,
plus the normalized length. The scanner hashes sliding windows, detecting names embedded in
domains, longer identifiers, or punctuation-separated text. Identifiers of four or fewer
normalized characters match only as whole words or as dotted or hyphenated letters
(`A.B.C`); a short window would otherwise match inside ordinary words. Fingerprints avoid committing the
literal names; they do not hide easily guessed names from dictionary attacks, so real
fingerprints are never committed. The public policy holds only a placeholder. The scanner adds
a JSON list of `{"length", "sha256"}` entries from `DISCLOSURE_PRIVATE_FINGERPRINTS`: CI
uses the protected base's scanner on the candidate merge commit in a separate
`pull_request_target` workflow. It fetches candidate Git objects into a bare repository.
Require the GitHub Actions **scan** check from **Trusted private disclosure** on main.
Its job checks the candidate and records a separate status on the merge commit. Same-repository
pull requests use the `private-disclosure-internal` environment; fork pull requests use
`private-disclosure-fork`, which requires maintainer approval before the job can read the
secrets. Without that gate, anyone could submit guessed names and learn from public logs
which ones match. Trusted CI scans run with `--summary-only`, which reports only pass or fail
with no rules, counts, or locations; reproduce a failure locally for its details. The
trusted pull request scan also runs with `--skip-allowlist-rules`: it applies the base
branch's policy, which cannot know approvals a candidate adds, so it omits the email,
URL-host, and binary-approval rules. Those rules are enforced by **Institutional data**
against the candidate's own policy, whose changes require code-owner review. Every other
rule, including institution fingerprints, still runs against the base policy.
Main and release-tag pushes also run the private scan; `scripts/check-disclosure.sh`
uses the private one-identifier-per-line file at `~/private/identifiers.txt` or
`DISCLOSURE_IDENTIFIERS_FILE`. With no identifier file it reads digests from
`~/.config/disclosure/private-fingerprints.json` (or
`DISCLOSURE_PRIVATE_FINGERPRINTS_FILE`) and blocks publication when it is absent. Do not submit the original values to a
public issue, PR discussion, workflow variable, test fixture, or scan log.

Privately adjudicate fingerprint matches using the exact unmodified input, normalized
match offset, and matched fingerprint. A reviewed collision is scoped to that occurrence.
The scanner derives its key as SHA-256 of the UTF-8 string formed by joining the input
SHA-256, decimal offset, and fingerprint SHA-256 with colons. Store reviewed keys as a
JSON array outside the repository in `~/.config/disclosure/reviewed-occurrences.json`
and in the trusted scanner secret `DISCLOSURE_REVIEWED_OCCURRENCES`. Changed input and
additional occurrences require a fresh review. URL component checks always run in full.

Private paths (`docs`, `logs`, `outputs`, `inputs`, tool caches, real environment files, key
material, and history bundles) are blocked independently of `.gitignore`. Use generic source
assets under a skill's established directories. Ordinary public text is scanned, including
tests; test fixtures assemble prohibited examples only in disposable repositories.

## Coverage and response

The gates inspect only available local/fetched refs and staged Git objects. They cannot
inspect deleted server-retained objects, other clones, GitHub PR retention, issues, wikis,
releases, Actions logs/artifacts, or ignored local evidence. Do not infer hosted cleanup
from a passing local scan. Unknown institutional names, semantic disclosures, novel secret
formats, and encoded/steganographic content still require human review. Reviewed binary
approvals are not OCR or content analysis.

If a credential reaches a remote, revoke or rotate it before history cleanup. Remove
institutional data from every affected ref and address hosted copies separately. Avoid
echoing the finding into CI logs or a public issue; report it privately as described below.

## Reporting a vulnerability

Report vulnerabilities and disclosure findings privately through
[GitHub private vulnerability reporting](https://github.com/orenlion1/skill-ownership/security/advisories/new),
never in a public issue, pull request, or discussion. Include the affected file or ref and
how to reproduce the finding, without repeating any secret or institutional value.
