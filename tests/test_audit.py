"""The audit classifies root-file sections and never writes to the target tree."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/skill-ownership/scripts'))
import audit  # noqa: E402
import ownership  # noqa: E402
import root_contract  # noqa: E402

ROOT_TEXT = """# Repository Policy

Some unrelated opening words.

## Skill routing

| Request | Owning skill |
| --- | --- |
| Alpha work | [Alpha](skills/alpha/SKILL.md) |
| Ghost work | [Ghost](skills/ghost/SKILL.md) |

## Release steps

Releases follow these steps.

- Run the full test suite before tagging.
- Commit the version bump on a release branch.
- Push the branch and open a pull request.
- Verify the merged revision, then tag it.

## Region limits

Regional access is limited to two regions. Work outside them is refused, and that limit
holds for every skill.

## Numbered procedure

1. Open the file.
2. Edit the value.
3. Save and close.
"""
SKILL = ('---\nname: {name}\ndescription: "Does {name} work for a repository. Use when {name} '
         'work is requested."\n---\n\n# {name}\n\n{body}')


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob('*')):
        digest.update(str(path.relative_to(root)).encode())
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


class AuditFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / 'AGENTS.md').write_text(ROOT_TEXT)
        (self.root / 'CLAUDE.md').write_text(ROOT_TEXT + '\nDrift.\n')
        self.add_skill('alpha', '[gone](references/missing.md)\n')
        self.add_skill('beta', 'Nothing routes here.\n')
        self.add_skill('huge', 'x' * (audit.ADVISORY_SKILL_BYTES + 1) + '\n')
        self.report = audit.audit(self.root)

    def add_skill(self, name, body):
        directory = self.root / 'skills' / name
        directory.mkdir(parents=True)
        (directory / 'SKILL.md').write_text(SKILL.format(name=name, body=body))

    def section(self, title):
        return next(s for s in self.report['sections'] if s['title'] == title)

    def test_each_section_gets_exactly_one_class(self):
        self.assertEqual([(s['title'], s['class']) for s in self.report['sections']], [
            ('Skill routing', 'route'),
            ('Release steps', 'workflow'),
            ('Region limits', 'residual-policy'),
            ('Numbered procedure', 'workflow'),
        ])
        self.assertIn('imperative', ' '.join(self.section('Release steps')['signals']))
        self.assertIn('numbered', ' '.join(self.section('Numbered procedure')['signals']))

    def test_routing_gaps_are_listed_in_both_directions(self):
        self.assertEqual(self.report['unrouted_skills'], ['skills/beta', 'skills/huge'])
        self.assertEqual(self.report['routes_without_skill'], ['skills/ghost'])

    def test_clause_identity_oversize_and_links_are_reported(self):
        self.assertFalse(self.report['clause_present'])
        self.assertFalse(self.report['root_files_identical'])
        self.assertEqual([o['skill'] for o in self.report['oversized_skills']], ['skills/huge'])
        self.assertIn('advisory', self.report['oversized_skills'][0]['against'])
        self.assertEqual(len(self.report['broken_links']), 1)
        self.assertIn('references/missing.md', self.report['broken_links'][0])

    def test_recorded_baseline_replaces_the_advisory_threshold(self):
        (self.root / 'policy').mkdir()
        sizes = {f'skills/{n}': (self.root / 'skills' / n / 'SKILL.md').stat().st_size
                 for n in ('alpha', 'beta', 'huge')}
        sizes['skills/alpha'] -= 1
        (self.root / 'policy/skill-size-baseline.json').write_text(
            json.dumps({'schema': 'skill-size-baseline/v1', 'skills': sizes}))
        report = audit.audit(self.root)
        self.assertEqual([o['skill'] for o in report['oversized_skills']], ['skills/alpha'])
        self.assertIn('baseline', report['oversized_skills'][0]['against'])

    def test_audit_never_modifies_the_target_tree(self):
        before = tree_digest(self.root)
        audit.audit(self.root)
        for arguments in (['audit', '--repository', str(self.root)],
                          ['audit', '--repository', str(self.root), '--format', 'json']):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ownership.main(arguments), 0)
        self.assertEqual(tree_digest(self.root), before)

    def test_markdown_report_names_every_finding_and_json_round_trips(self):
        text = audit.render_markdown(self.report)
        for expected in ('Release steps', 'workflow content that belongs in a skill',
                         'residual policy', 'route', 'skills/beta', 'skills/ghost',
                         'skills/huge', 'references/missing.md', 'proposal'):
            self.assertIn(expected, text)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ownership.main(['audit', '--repository', str(self.root), '--format', 'json'])
        self.assertEqual(json.loads(out.getvalue())['unrouted_skills'],
                         ['skills/beta', 'skills/huge'])

    def test_conforming_repository_reports_no_findings(self):
        clause = audit.CLAUSE
        text = ('# Repository Policy\n\n' + clause + '\n\n## Routing\n\n| Request | Owner |\n'
                '| --- | --- |\n| Alpha | [Alpha](skills/alpha/SKILL.md) |\n\n'
                '## Policy Synchronization\n\nKeep both root files identical.\n')
        for name in ('AGENTS.md', 'CLAUDE.md'):
            (self.root / name).write_text(text)
        for name in ('beta', 'huge'):
            (self.root / 'skills' / name / 'SKILL.md').unlink()
            (self.root / 'skills' / name).rmdir()
        (self.root / 'skills/alpha/SKILL.md').write_text(SKILL.format(name='alpha', body='Fine.\n'))
        report = audit.audit(self.root)
        self.assertTrue(report['clause_present'] and report['root_files_identical'])
        self.assertEqual(audit.finding_count(report), 0)
        self.assertIn('No findings', audit.render_markdown(report))

    def test_policy_paths_outside_the_repository_are_refused(self):
        (self.root / 'policy').mkdir()
        for change in ({'files': ['../AGENTS.md', 'CLAUDE.md']}, {'skills_dir': '..'}):
            with self.subTest(change=change):
                (self.root / 'policy/root-contract.json').write_text(
                    json.dumps({'files': ['AGENTS.md', 'CLAUDE.md'], **change}))
                with self.assertRaisesRegex(ValueError, 'inside the repository'):
                    audit.audit(self.root)
        with self.assertRaisesRegex(ValueError, 'inside the repository'):
            ownership.skills_dir_of(self.root)

    def test_policy_paths_use_only_real_checkout_entries(self):
        (self.root / 'alias').symlink_to('skills', target_is_directory=True)
        for path in ('alias/alpha', str(self.root / 'skills'), 'skills/../skills', '.'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                audit._policy_path(self.root, path)
        self.assertEqual(audit._policy_path(self.root, 'skills/alpha'), 'skills/alpha')

    def test_repository_without_root_files_fails_clearly(self):
        (self.root / 'AGENTS.md').unlink()
        (self.root / 'CLAUDE.md').unlink()
        with self.assertRaisesRegex(ValueError, 'root file'):
            audit.audit(self.root)

    def test_naming_findings_use_declared_names_and_preserve_existing_fields(self):
        self.add_skill('helper', '')
        self.add_skill('specific-package', '')
        skill = self.root / 'skills/specific-package/SKILL.md'
        skill.write_text(SKILL.format(name='data', body=''))
        self.add_skill('claude-tools', '')
        before = tree_digest(self.root)
        report = audit.audit(self.root)
        findings = report['naming_findings']
        advisories = [f for f in findings if f['severity'] == 'advisory']
        self.assertEqual([f['path'] for f in advisories],
                         ['skills/helper/SKILL.md', 'skills/specific-package/SKILL.md'])
        for finding in advisories:
            self.assertEqual(finding['rule'], 'NAME101')
            self.assertIn('vague', finding['reason'])
            self.assertTrue(finding['source'].endswith('#naming-conventions'))
        self.assertIn('NAME003', {f['rule'] for f in findings})
        self.assertIn('NAME004', {f['rule'] for f in findings})
        text = audit.render_markdown(report)
        for expected in ('NAME101', 'advisory', 'skills/helper/SKILL.md', '#naming-conventions'):
            self.assertIn(expected, text)
        for key in self.report:
            if key not in ('naming_findings', 'unrouted_skills'):
                self.assertEqual(report[key], self.report[key], key)
        for format_name in ('markdown', 'json'):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(ownership.main(['audit', '--repository', str(self.root),
                                                 '--format', format_name]), 0)
            if format_name == 'json':
                self.assertEqual(json.loads(out.getvalue())['naming_findings'], findings)
        self.assertEqual(tree_digest(self.root), before)

    def test_accepted_name_forms_and_specific_compounds_have_no_advisories(self):
        for name in ('processing-pdfs', 'pdf-processing', 'process-pdfs', 'data-analysis',
                     'claudette-tools', 'anthropical-analysis'):
            self.add_skill(name, '')
        self.assertEqual(audit.audit(self.root)['naming_findings'], [])

    def test_all_vague_examples_are_advisories_and_included_in_the_total(self):
        for name in ('helper', 'utils', 'tools', 'documents', 'data', 'files'):
            self.add_skill(name, '')
        report = audit.audit(self.root)
        self.assertEqual(len(report['naming_findings']), 6)
        self.assertTrue(all(f['severity'] == 'advisory' for f in report['naming_findings']))
        # Each new package adds an unrouted finding and one naming advisory.
        self.assertEqual(audit.finding_count(report), audit.finding_count(self.report) + 12)

    def test_malformed_frontmatter_is_reported_instead_of_skipped(self):
        (self.root / 'skills/alpha/SKILL.md').write_text('# Missing frontmatter\n')
        findings = audit.audit(self.root)['naming_findings']
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]['rule'], 'NAME000')
        self.assertEqual(findings[0]['severity'], 'error')


class AuditGate(AuditFixture):
    """`audit --fail-on-findings` is the CI gate: exit status, corrections, annotations."""

    def gate(self, *extra, env=None):
        out, err = io.StringIO(), io.StringIO()
        values = {'GITHUB_STEP_SUMMARY': '', 'GITHUB_ACTIONS': '', **(env or {})}
        with mock.patch.dict(os.environ, values), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = ownership.main(['audit', '--repository', str(self.root),
                                   '--fail-on-findings', *extra])
        return code, out.getvalue(), err.getvalue()

    def conform(self):
        text = ('# Repository Policy\n\n' + audit.CLAUSE + '\n\n## Routing\n\n'
                '| Request | Owner |\n| --- | --- |\n| Alpha | [Alpha](skills/alpha/SKILL.md) |\n')
        for name in ('AGENTS.md', 'CLAUDE.md'):
            (self.root / name).write_text(text)
        for name in ('beta', 'huge'):
            (self.root / 'skills' / name / 'SKILL.md').unlink()
            (self.root / 'skills' / name).rmdir()
        (self.root / 'skills/alpha/SKILL.md').write_text(SKILL.format(name='alpha', body='Fine.\n'))

    def test_every_kind_of_finding_gets_a_correction_and_fails_the_gate(self):
        before = tree_digest(self.root)
        code, out, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn('blocking finding(s)', err)
        self.assertIn('## Suggested corrections', out)
        for expected in ('Ownership clause missing', 'Root files differ',
                         'Workflow in root section "Release steps"',
                         'Workflow in root section "Numbered procedure"',
                         'Unrouted skill `skills/beta`', 'Route without a skill `skills/ghost`',
                         'Oversized skill `skills/huge`', 'Broken link',
                         '| Does beta work for a repository | [beta](skills/beta/SKILL.md) |',
                         'Refactor step 3', 'Refactor step 4', 'Refactor step 5',
                         audit.CLAUSE, f'"{audit.AGENT_REQUEST}"'):
            self.assertIn(expected, out)
        self.assertEqual(len(audit.corrections(self.report, self.root)),
                         audit.finding_count(self.report))
        self.assertEqual(tree_digest(self.root), before)

    def test_annotations_pin_findings_to_files_and_lines_under_github_actions(self):
        summary = self.root.parent / (self.root.name + '-summary.md')
        self.addCleanup(lambda: summary.unlink(missing_ok=True))
        _, quiet, _ = self.gate()
        self.assertNotIn('::error', quiet)
        _, out, _ = self.gate(env={'GITHUB_ACTIONS': 'true', 'GITHUB_STEP_SUMMARY': str(summary)})
        heading = ROOT_TEXT.splitlines().index('## Release steps') + 1
        ghost = next(i for i, line in enumerate(ROOT_TEXT.splitlines(), 1) if 'skills/ghost/' in line)
        self.assertIn(f'::error file=AGENTS.md,line={heading},title=Skill ownership%3A '
                      'Workflow in root section "Release steps"::', out)
        self.assertIn(f'::error file=AGENTS.md,line={ghost},', out)
        self.assertIn('::error file=CLAUDE.md,line=1,title=Skill ownership%3A Root files differ::',
                      out)
        self.assertIn('::error file=skills/beta/SKILL.md,line=1,', out)
        self.assertIn('## Suggested corrections', summary.read_text())

    def test_json_gate_output_carries_corrections_and_the_blocking_count(self):
        code, out, _ = self.gate('--format', 'json')
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(data['blocking_findings'], audit.finding_count(self.report))
        self.assertEqual({'title', 'file', 'line', 'message', 'blocking', 'block', 'quiet'},
                         set(data['corrections'][0]))

    def test_conforming_repository_passes_without_corrections(self):
        self.conform()
        code, out, err = self.gate(env={'GITHUB_ACTIONS': 'true'})
        self.assertEqual((code, err), (0, ''))
        self.assertIn('No findings', out)
        self.assertNotIn('Suggested corrections', out)
        self.assertNotIn('::', out)

    def test_naming_advisory_is_suggested_as_a_warning_but_does_not_block(self):
        self.conform()
        (self.root / 'skills/alpha/SKILL.md').write_text(SKILL.format(name='alpha', body=''))
        (self.root / 'skills/alpha').rename(self.root / 'skills/utils')
        (self.root / 'skills/utils/SKILL.md').write_text(SKILL.format(name='utils', body=''))
        for name in ('AGENTS.md', 'CLAUDE.md'):
            path = self.root / name
            path.write_text(path.read_text().replace('skills/alpha/', 'skills/utils/'))
        report = audit.audit(self.root)
        self.assertEqual((audit.finding_count(report), audit.blocking_count(report)), (1, 0))
        code, out, _ = self.gate(env={'GITHUB_ACTIONS': 'true'})
        self.assertEqual(code, 0)
        self.assertIn('(advisory, does not block)', out)
        self.assertIn('::warning file=skills/utils/SKILL.md,line=1,', out)
        self.assertNotIn('::error', out)

    def test_reviewed_section_is_an_exception_only_while_the_policy_lists_it(self):
        self.conform()
        for name in ('AGENTS.md', 'CLAUDE.md'):
            with (self.root / name).open('a') as handle:
                handle.write('\n## Limits\n\n1. One region.\n2. Two reviewers.\n3. No bypass.\n')
        self.assertEqual(self.gate()[0], 1)
        policy = {'schema': 'root-contract/v1', 'files': ['AGENTS.md', 'CLAUDE.md'],
                  'max_lines': 80, 'ownership_clause': audit.CLAUSE,
                  'allowed_sections': ['Routing', 'Limits'], 'required_sections': ['Routing'],
                  'routing_section': 'Routing', 'skills_dir': 'skills',
                  'minimum': {'sections': 2, 'skills': 1},
                  'audit_reviewed_sections': ['Limits']}
        path = self.root / 'policy/root-contract.json'
        path.parent.mkdir()
        path.write_text(json.dumps(policy))
        code, out, _ = self.gate()
        self.assertEqual(code, 0)
        self.assertIn('reviewed exception to the workflow heuristic', out)
        self.assertEqual(root_contract.load_policy(path)['audit_reviewed_sections'], ['Limits'])
        policy['audit_reviewed_sections'] = ['Not allowlisted']
        path.write_text(json.dumps(policy))
        with self.assertRaisesRegex(ValueError, 'audit_reviewed_sections'):
            root_contract.load_policy(path)

    def add_diagrams(self):
        directory = self.root / 'docs/diagrams'
        directory.mkdir(parents=True)
        for base in ('DIAGRAM-flow', 'DIAGRAM-flow-detail'):
            for suffix in ('.dot', '.svg', '-dark.png'):
                (directory / f'{base}{suffix}').write_text('x')
        (self.root / 'README.md').write_text(
            '# Project\n\n![flow](docs/diagrams/DIAGRAM-flow.svg)\n'
            '<img src="docs/diagrams/DIAGRAM-flow-detail-dark.png">\n')

    def test_unconfigured_docs_contract_is_advised_with_a_passing_proposal(self):
        self.conform()
        self.assertEqual(audit.audit(self.root)['policy_advisories'], [])
        self.add_diagrams()
        report = audit.audit(self.root)
        (advisory,) = report['policy_advisories']
        self.assertEqual(advisory['check'], 'docs-contract')
        self.assertIn('references 2 diagram file(s) under `docs/diagrams`', advisory['reason'])
        self.assertIn('it passes as proposed', advisory['reason'])
        docs = json.loads(advisory['proposal'])['docs']
        self.assertEqual(docs['diagram_suffixes'], ['.dot', '.svg', '-dark.png'])
        self.assertEqual(docs['minimum'], {'diagram_sets': 2, 'readme_diagram_references': 2})
        self.assertEqual(audit.docs_contract.check(self.root, docs, 'AGENTS.md'), [])
        # Advice, not a finding: it neither counts nor blocks, annotates or fills the summary.
        self.assertEqual((audit.finding_count(report), audit.blocking_count(report)), (0, 0))
        summary = self.root.parent / (self.root.name + '-coverage.md')
        self.addCleanup(lambda: summary.unlink(missing_ok=True))
        code, out, err = self.gate(env={'GITHUB_ACTIONS': 'true',
                                        'GITHUB_STEP_SUMMARY': str(summary)})
        self.assertEqual((code, err), (0, ''))
        for expected in ('## Policy coverage', 'Optional `docs-contract` check is not configured',
                         '(advisory, does not block)', '"diagram_dir": "docs/diagrams"'):
            self.assertIn(expected, out)
        self.assertNotIn('::', out)
        self.assertNotIn(audit.AGENT_REQUEST, out)
        self.assertFalse(summary.exists())

    def test_docs_advice_reports_what_adoption_would_fail_on_and_stops_once_configured(self):
        self.conform()
        self.add_diagrams()
        (self.root / 'docs/diagrams/DIAGRAM-flow-detail.svg').unlink()
        (advisory,) = audit.audit(self.root)['policy_advisories']
        self.assertEqual(json.loads(advisory['proposal'])['docs']['diagram_suffixes'],
                         ['.dot', '-dark.png'])
        with (self.root / 'README.md').open('a') as handle:
            handle.write('![gone](docs/diagrams/DIAGRAM-gone.svg)\n')
        (advisory,) = audit.audit(self.root)['policy_advisories']
        self.assertIn('it would report 1 error(s) to fix first', advisory['reason'])
        policy = self.root / 'policy/root-contract.json'
        policy.parent.mkdir()
        policy.write_text(json.dumps({'schema': 'root-contract/v1',
                                      'files': ['AGENTS.md', 'CLAUDE.md'],
                                      'docs': json.loads(advisory['proposal'])['docs']}))
        self.assertEqual(audit.audit(self.root)['policy_advisories'], [])

    def test_plain_audit_still_exits_zero_and_prints_no_corrections(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(ownership.main(['audit', '--repository', str(self.root)]), 0)
        self.assertNotIn('Suggested corrections', out.getvalue())


if __name__ == '__main__':
    unittest.main()
