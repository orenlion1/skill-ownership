"""Release metadata and local-output exclusion regressions."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('release', ROOT / 'scripts/release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        for name in ('VERSION', 'package.json', 'LICENSE', 'skill-sync-catalog.json',
                     'skills/skill-ownership/LICENSE', 'policy/skill-sync/workflow-skills.json'):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes((ROOT / name).read_bytes())
        for skill in sorted((ROOT / 'skills').glob('*/SKILL.md')):
            target = self.root / 'skills' / skill.parent.name
            target.mkdir(parents=True, exist_ok=True)
            (target / 'SKILL.md').write_bytes(skill.read_bytes())
        self.current, self.package = release.validate(self.root)
        major, minor, patch = release.version_tuple(self.current)
        self.target = f'{major}.{minor}.{patch + 1}'

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes()
                for p in sorted(self.root.rglob('*')) if p.is_file()}

    def test_bump_rewrites_every_skill_version_and_only_that_value(self):
        before = self.snapshot()
        release.bump(self.root, self.target)
        after = self.snapshot()
        skills = [str(p.relative_to(self.root)) for p in release.versioning.skill_files(self.root)]
        self.assertTrue(skills)
        for name in skills:
            self.assertEqual(after[name], before[name].replace(
                f'version: "{self.current}"'.encode(), f'version: "{self.target}"'.encode()))
            self.assertNotEqual(after[name], before[name])
        self.assertEqual(after['skills/release-it/SKILL.md'], before['skills/release-it/SKILL.md'])
        self.assertEqual(after['policy/skill-sync/workflow-skills.json'], before['policy/skill-sync/workflow-skills.json'])

    def test_catalog_must_publish_only_the_carried_skill_with_its_license(self):
        catalog = self.root / 'skill-sync-catalog.json'
        saved = catalog.read_text()
        catalog.write_text(saved.replace('"skill-ownership"\n  ]', '"skill-ownership",\n    "release-it"\n  ]'))
        with self.assertRaisesRegex(ValueError, 'only the skill-ownership package'):
            release.validate(self.root)
        catalog.write_text(saved)
        (self.root / 'skills/skill-ownership/LICENSE').write_text('other\n')
        with self.assertRaisesRegex(ValueError, 'must equal the root LICENSE'):
            release.validate(self.root)

    def test_skill_version_drift_fails_validation(self):
        skill = self.root / 'skills/skill-ownership/SKILL.md'
        skill.write_text(skill.read_text().replace(f'"{self.current}"', f'"{self.target}"'))
        with self.assertRaisesRegex(ValueError, 'differs from VERSION'):
            release.validate(self.root)

    def test_repository_metadata_and_license(self):
        release.validate(ROOT)
        text = (ROOT / 'LICENSE').read_text()
        self.assertIn('Permission is hereby granted, free of charge', text)
        self.assertIn('THE SOFTWARE IS PROVIDED "AS IS"', text)

    def test_bump_check_preserves_bytes_then_bump_synchronizes(self):
        before = self.snapshot()
        release.bump(self.root, self.target, check=True)
        self.assertEqual(before, self.snapshot())
        release.bump(self.root, self.target)
        self.assertEqual(self.target, release.validate(self.root, self.target)[0])

    def test_drift_rejects_bump_without_partial_changes(self):
        self.package['version'] = '999.0.0'
        (self.root / 'package.json').write_text(json.dumps(self.package))
        before = self.snapshot()
        with self.assertRaises(ValueError):
            release.bump(self.root, self.target)
        self.assertEqual(before, self.snapshot())

    def test_invalid_versions_and_non_forward_bumps(self):
        for value in ('v1.0.0', '01.0.0', '1.0', '1.0.0-rc.1', '', '1.0.0\n'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                release.bump(self.root, value)
        with self.assertRaises(ValueError):
            release.bump(self.root, self.current)

    def test_tag_must_equal_version(self):
        with self.assertRaises(ValueError):
            release.validate(self.root, self.target)

    def test_tracked_private_outputs_rejected_ignored_files_preserved(self):
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        path = self.root / 'logs/private.txt'
        path.parent.mkdir()
        path.write_text('local evidence')
        release.check_tracked_outputs(self.root)
        subprocess.run(['git', 'add', 'logs/private.txt'], cwd=self.root, check=True)
        with self.assertRaises(ValueError):
            release.check_tracked_outputs(self.root)
        self.assertEqual('local evidence', path.read_text())

    def test_retired_input_documents_cannot_be_reintroduced(self):
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        path = self.root / 'inputs/private-inquiry.md'
        path.parent.mkdir()
        path.write_text('private investigation inquiry')
        release.check_tracked_outputs(self.root)
        subprocess.run(['git', 'add', 'inputs/private-inquiry.md'], cwd=self.root, check=True)
        with self.assertRaises(ValueError):
            release.check_tracked_outputs(self.root)
        self.assertEqual('private investigation inquiry', path.read_text())


class TagPushVerificationTest(unittest.TestCase):
    """The tag push must pass the release commit checks and bypass nothing."""
    TAG = '0.1.9'
    OBJECT = '4' * 40

    def evaluation(self, rule_type, name, result='pass'):
        source = ({'type': 'secret_scanning'} if name is None
                  else {'id': 1, 'name': name, 'type': 'ruleset'})
        return {'enforcement': 'active', 'result': result, 'rule_source': source,
                'rule_type': rule_type}

    def suite(self, **changes):
        suite = {'id': 7, 'ref': 'refs/tags/0.1.9', 'before_sha': '0' * 40,
                 'after_sha': self.OBJECT, 'actor_name': 'maintainer', 'result': 'pass',
                 'rule_evaluations': [
                     self.evaluation('secret_scanning', None),
                     self.evaluation('update', 'Immutable release tags'),
                     self.evaluation('deletion', 'Immutable release tags'),
                     self.evaluation('required_status_checks', release.TAG_CHECKS_RULESET)]}
        suite.update(changes)
        return suite

    def verify(self, suite, listing=None, actor='maintainer'):
        listing = listing if listing is not None else [{'id': 7, 'result': suite['result']}]
        responses = {}

        def fetch(path):
            self.assertTrue(path.startswith(f'repos/{release.REPOSITORY}/rulesets/rule-suites'))
            if '?ref=refs%2Ftags%2F0.1.9' in path:
                return listing
            responses[path] = True
            return suite
        return release.verify_tag_push(self.TAG, self.OBJECT, actor, fetch=fetch)

    def test_push_without_bypass_is_accepted(self):
        self.verify(self.suite())
        # An earlier rejected attempt does not count as a second accepted push.
        self.verify(self.suite(), [{'id': 3, 'result': 'fail'}, {'id': 7, 'result': 'pass'}])

    def test_any_bypassed_rule_stops_the_release(self):
        for rule_type, name in (('update', 'Immutable release tags'),
                                ('deletion', 'Immutable release tags'),
                                ('secret_scanning', None),
                                ('required_status_checks', release.TAG_CHECKS_RULESET),
                                ('creation', 'Restrict release tag creation')):
            with self.subTest(rule=rule_type, source=name):
                suite = self.suite(result='bypass')
                suite['rule_evaluations'].append(self.evaluation(rule_type, name, 'fail'))
                with self.assertRaisesRegex(ValueError, 'bypassed a rule'):
                    self.verify(suite)

    def test_bypass_result_stops_the_release(self):
        with self.assertRaisesRegex(ValueError, 'Unexpected rule result'):
            self.verify(self.suite(result='bypass'))

    def test_missing_or_disabled_commit_checks_stop_the_release(self):
        evaluations = self.suite()['rule_evaluations'][:3]
        disabled = dict(self.evaluation('required_status_checks', release.TAG_CHECKS_RULESET),
                        enforcement='evaluate')
        other = self.evaluation('required_status_checks', 'Some other ruleset')
        for extra in ([], [disabled], [other]):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, 'was not enforced'):
                self.verify(self.suite(rule_evaluations=evaluations + extra))

    def test_push_must_create_this_tag_object_by_the_expected_actor(self):
        for changes, message in (({'after_sha': '5' * 40}, 'did not create this tag object'),
                                 ({'before_sha': '6' * 40}, 'did not create this tag object'),
                                 ({'ref': 'refs/tags/0.1.8'}, 'did not create this tag object'),
                                 ({'actor_name': 'someone-else'}, 'pushed by')):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, message):
                self.verify(self.suite(**changes))

    def test_listing_needs_exactly_one_accepted_push(self):
        for listing in ([], [{'id': 7, 'result': 'pass'}, {'id': 8, 'result': 'pass'}]):
            with self.subTest(count=len(listing)), \
                    self.assertRaisesRegex(ValueError, 'one accepted push'):
                self.verify(self.suite(), listing)

    def test_invalid_inputs_are_rejected_before_any_request(self):
        def fetch(path):
            raise AssertionError('no request expected')
        for tag, obj in (('v0.1.9', self.OBJECT), ('0.1.9', 'abc')):
            with self.subTest(tag=tag, obj=obj), self.assertRaises(ValueError):
                release.verify_tag_push(tag, obj, 'maintainer', fetch=fetch)
