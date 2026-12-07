"""The downstream lock: missing, malformed, retired, or disagreeing with the copy fails."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/skill-ownership/scripts'))
import versioning  # noqa: E402

SKILL = ('---\nname: skill-ownership\ndescription: "Audits. Use when adopting."\n'
         'metadata:\n  version: "0.1.0"\n---\n')
CARRIED = 'skills/skill-ownership/SKILL.md'


def digest(text, mode=0o644):
    return {'sha256': hashlib.sha256(text.encode()).hexdigest(), 'mode': mode}


def write_lock(root, version='0.1.0', files=None, name='skill-ownership.json', **overrides):
    lock = {'schema': 'skill-sync-lock/v1',
            'upstream': 'https://github.com/example/skill-ownership',
            'catalog': 'skill-ownership', 'version': version, 'commit': 'a' * 40,
            'roots': ['skill-ownership'], 'packages': ['skill-ownership'],
            'files': files if files is not None else {CARRIED: digest(SKILL)},
            'local_adaptations': []}
    lock.update(overrides)
    path = root / 'policy/skill-sync' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(lock))
    return lock


class LockTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / 'skills/skill-ownership').mkdir(parents=True)
        (self.root / CARRIED).write_text(SKILL)
        self.lock = write_lock(self.root)

    def save(self):
        (self.root / 'policy/skill-sync/skill-ownership.json').write_text(json.dumps(self.lock))

    def errors(self):
        return versioning.lock_errors(self.root)

    def test_matching_lock_passes(self):
        self.assertEqual(self.errors(), [])

    def test_a_lock_from_another_catalog_name_is_found_by_its_packages(self):
        (self.root / 'policy/skill-sync/skill-ownership.json').unlink()
        write_lock(self.root, name='bundle.json', catalog='bundle',
                   packages=['other', 'skill-ownership'])
        self.assertEqual(self.errors(), [])

    def test_missing_lock_fails(self):
        (self.root / 'policy/skill-sync/skill-ownership.json').unlink()
        self.assertIn('no Skill Sync lock', self.errors()[0])

    def test_two_locks_carrying_the_skill_fail(self):
        write_lock(self.root, name='second.json', catalog='second')
        self.assertIn('more than one', self.errors()[0])

    def test_retired_legacy_pin_fails_with_a_migration_hint(self):
        (self.root / versioning.LEGACY_PIN_RELATIVE).write_text('{}')
        errors = self.errors()
        self.assertEqual(len(errors), 1)
        self.assertIn('migrate', errors[0])

    def test_lock_version_disagreeing_with_carried_copy_fails(self):
        self.lock['version'] = '0.1.1'
        self.save()
        errors = self.errors()
        self.assertEqual(len(errors), 1)
        self.assertIn('does not match', errors[0])

    def test_changed_extra_or_missing_files_are_drift(self):
        (self.root / CARRIED).write_text(SKILL + 'local edit\n')
        self.assertIn('undeclared drift', self.errors()[0])
        (self.root / CARRIED).write_text(SKILL)
        (self.root / 'skills/skill-ownership/extra.md').write_text('x')
        self.assertIn('extra.md', self.errors()[0])
        (self.root / 'skills/skill-ownership/extra.md').unlink()
        self.lock['files']['skills/skill-ownership/gone.md'] = digest('gone')
        self.save()
        self.assertIn('gone.md', self.errors()[0])

    def test_executable_mode_change_is_drift(self):
        (self.root / CARRIED).chmod(0o755)
        self.assertIn('undeclared drift', self.errors()[0])

    def test_declared_adaptation_may_differ(self):
        self.lock['files']['skills/skill-ownership/local.md'] = digest('upstream')
        self.lock['local_adaptations'] = [
            {'path': 'skills/skill-ownership/local.md', 'reason': 'House rule.'}]
        self.save()
        (self.root / 'skills/skill-ownership/local.md').write_text('ours')
        self.assertEqual(self.errors(), [])

    def test_caches_are_not_drift(self):
        cache = self.root / 'skills/skill-ownership/scripts/__pycache__'
        cache.mkdir(parents=True)
        (cache / 'x.pyc').write_bytes(b'cache')
        self.assertEqual(self.errors(), [])

    def test_each_malformed_field_fails_alone(self):
        cases = [
            ('schema', 'skill-sync-lock/v2'), ('commit', 'abc123'), ('commit', 'A' * 40),
            ('version', 'v0.1.0'), ('version', '0.1'),
            ('upstream', 'http://github.com/example/x'),
            # Assembled at run time: the disclosure gate rightly blocks a literal URL with
            # user information in committed text.
            ('upstream', 'https://' + 'user:pass' + '@' + 'github.com/example/x'),
            ('files', {}), ('files', {'../x': digest('x')}),
            ('files', {CARRIED: {'sha256': 'x', 'mode': 420}}),
            ('local_adaptations', None), ('local_adaptations', [{'path': CARRIED}]),
            ('local_adaptations', [{'path': 'skills/skill-ownership/none.md', 'reason': 'x'}]),
            ('local_adaptations', [{'path': CARRIED, 'reason': ''}]),
        ]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                original = self.lock[field]
                self.lock[field] = value
                self.save()
                self.assertEqual(len(self.errors()), 1, self.errors())
                self.lock[field] = original
        self.save()
        self.assertEqual(self.errors(), [])

    def test_unknown_or_duplicate_keys_and_bad_json_fail(self):
        self.lock['extra'] = 1
        self.save()
        self.assertIn('exactly', self.errors()[0])
        del self.lock['extra']
        path = self.root / 'policy/skill-sync/skill-ownership.json'
        path.write_text('{"schema": "skill-sync-lock/v1", "schema": "skill-sync-lock/v1"}')
        self.assertIn('duplicate', self.errors()[0])
        path.write_text('{not json')
        self.assertEqual(len(self.errors()), 1)

    def test_malformed_carried_frontmatter_is_reported_by_the_lock_check(self):
        (self.root / CARRIED).write_text(SKILL.replace('"0.1.0"', '0.1.0'))
        self.assertIn('quoted SemVer', self.errors()[0])


if __name__ == '__main__':
    unittest.main()
