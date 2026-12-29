"""A copied agent fix workflow must catch up with the template each release carries."""
import contextlib
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/skill-ownership/scripts'))
import ownership  # noqa: E402
import workflow_copies  # noqa: E402

CHECKOUT = 'a' * 40
UPLOAD = 'b' * 40
# The shape of the single-job template that earlier releases shipped.
OLD = f"""# Reworded by the host.
name: Skill Ownership Fix
jobs:
  fix:
    runs-on: [self-hosted, linux]
    env:
      MARKER: '[skill-ownership-fix]'
    steps:
      - uses: actions/checkout@{CHECKOUT} # v7.0.1
      - uses: actions/setup-python@v7
        with:
          python-version: '3.14'
"""


class WorkflowCopiesTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.template = self.root / workflow_copies.TEMPLATE
        self.template.parent.mkdir(parents=True)
        shutil.copy(ROOT / workflow_copies.TEMPLATE, self.template)
        self.workflows = self.root / '.github/workflows'
        self.workflows.mkdir(parents=True)
        self.copy = self.workflows / 'skill-ownership-fix.yml'

    def run_command(self, *arguments):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ownership.main(['workflows', '--repository', str(self.root), *arguments])
        return code, out.getvalue(), err.getvalue()

    def test_repository_without_a_copy_is_not_configured(self):
        (self.workflows / 'ci.yml').write_text('name: CI\n# mentions [skill-ownership-fix]\n')
        self.assertEqual(ownership.check_workflow_copies(self.root), ([], ownership.NOT_CONFIGURED))
        shutil.rmtree(self.root / '.github')
        self.assertEqual(ownership.check_workflow_copies(self.root), ([], ownership.NOT_CONFIGURED))

    def test_check_runs_downstream_and_names_the_fix(self):
        self.assertIn('workflow-copies', dict(ownership.DOWNSTREAM_CHECKS))
        self.copy.write_text(OLD)
        errors, _ = ownership.check_workflow_copies(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn('workflows --repository . --update', errors[0])

    def test_renamed_copy_is_still_checked(self):
        (self.workflows / 'agent.yaml').write_text(OLD)
        self.assertIn('agent.yaml', ownership.check_workflow_copies(self.root)[0][0])

    def test_update_keeps_host_choices_and_reports_unpinned_actions(self):
        self.copy.write_text(OLD)
        (self.workflows / 'ci.yml').write_text(
            f'steps:\n  - uses: actions/upload-artifact@{UPLOAD} # v4\n')
        code, out, _ = self.run_command('--update')
        self.assertEqual(code, 0)
        text = self.copy.read_text()
        self.assertIn(f'actions/checkout@{CHECKOUT} # v7.0.1', text)
        self.assertIn(f'actions/upload-artifact@{UPLOAD} # v4', text)
        self.assertEqual(text.count('runs-on: [self-hosted, linux]'), 2)
        self.assertNotIn("'3.x'", text)
        self.assertIn('  propose:', text)
        self.assertIn('pin anthropics/claude-code-action', out)
        self.assertNotIn('pin actions/checkout', out)
        self.assertEqual(self.run_command('--update')[0], 0)
        self.assertEqual(self.copy.read_text(), text)

    def test_only_host_choices_may_differ(self):
        template = self.template.read_text()
        self.copy.write_text(template.replace('ubuntu-latest', 'ubuntu-24.04').replace("'3.x'", "'3.14'"))
        self.assertEqual(ownership.check_workflow_copies(self.root)[0], [])
        for before, after in (('contents: read', 'contents: write'),
                              ('Read(./**)', 'Read'),
                              ('anthropics/claude-code-action@', 'someone/claude-code-action@')):
            with self.subTest(change=after):
                self.assertIn(before, template)
                self.copy.write_text(template.replace(before, after, 1))
                self.assertEqual(len(ownership.check_workflow_copies(self.root)[0]), 1)

    def test_a_later_template_change_fails_until_updated(self):
        self.copy.write_text(self.template.read_text())
        self.assertEqual(self.run_command()[0], 0)
        self.template.write_text(self.template.read_text().replace('timeout-minutes: 20', 'timeout-minutes: 15'))
        self.assertEqual(self.run_command()[0], 1)
        self.assertEqual(self.run_command('--update')[0], 0)
        self.assertIn('timeout-minutes: 15', self.copy.read_text())

    def test_symlinks_and_a_missing_template_fail_closed(self):
        self.copy.write_text(OLD)
        self.template.unlink()
        self.assertEqual(self.run_command()[0], 1)
        self.copy.unlink()
        outside = self.root / 'outside.yml'
        outside.write_text(OLD)
        self.copy.symlink_to(outside)
        self.assertEqual(self.run_command('--update')[0], 1)
        self.assertEqual(outside.read_text(), OLD)


if __name__ == '__main__':
    unittest.main()
