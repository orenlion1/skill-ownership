"""The agent fix template keeps untrusted agent output away from the job that can push."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / 'skills/skill-ownership/templates/workflows/skill-ownership-fix.yml').read_text(encoding='utf-8')
PROPOSE, PUSH = WORKFLOW.split('\n  push:\n')

GH = """#!/bin/sh
if [ "$1" = run ]; then
  while [ "$1" != --dir ]; do shift; done
  mkdir -p "$2" && cp "$FIX_PATCH" "$2/fix.patch"
else
  echo "$*" >> "$COMMENTS"
fi
"""


def step(job, name):
    """Return the shell a named step runs."""
    body = job.split(f'- name: {name}\n', 1)[1].split('\n      - ', 1)[0]
    return textwrap.dedent(body.split('run: |\n', 1)[1])


class OwnershipFixWorkflowTest(unittest.TestCase):
    def test_agent_job_cannot_write_to_the_repository(self):
        self.assertIn('claude-code-action@', PROPOSE)
        self.assertNotIn('claude-code-action@', PUSH)
        self.assertIsNone(re.search(r'^ +[a-z-]+: write\b', PROPOSE, re.M))
        self.assertNotIn('SKILL_OWNERSHIP_FIX_TOKEN', PROPOSE)
        self.assertNotIn('ANTHROPIC_API_KEY', PUSH)

    def test_agent_file_tools_are_scoped_to_the_checkout(self):
        allowed = re.search(r'--allowedTools "([^"]+)"', PROPOSE).group(1).split(',')
        for rule in allowed:
            with self.subTest(rule=rule):
                self.assertRegex(rule, r'^(Read|Edit)\(\./')
        denied = re.search(r'--disallowedTools "([^"]+)"', PROPOSE).group(1)
        for rule in ('Bash', 'WebFetch', 'WebSearch', 'Edit(./skills/skill-ownership/**)'):
            self.assertIn(rule, denied)


class PatchVerificationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / 'repo'
        base = '.skill-ownership-base/skills/skill-ownership/scripts/ownership.py'
        for name, text in {'AGENTS.md': 'Policy\n', 'CLAUDE.md': 'Policy\n', 'skills/a/SKILL.md': 'A\n',
                           'skills/skill-ownership/SKILL.md': 'Owner\n', 'scripts/x.py': 'pass\n',
                           '.gitignore': '.skill-ownership-base\n',
                           base: 'import os, sys\nsys.exit(int(os.environ["AUDIT_RESULT"]))\n'}.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        self.git('init', '-q')
        self.git('add', '.')
        self.git('-c', 'user.name=T', '-c', 'user.email=t@example.com', 'commit', '-qm', 'Base')
        (self.root / 'bin').mkdir()
        gh = self.root / 'bin/gh'
        gh.write_text(GH, encoding='utf-8')
        gh.chmod(0o700)

    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.repo, check=True, capture_output=True).stdout

    def verify(self, change, audit=0):
        change()
        self.git('add', '-A')
        (self.root / 'fix.patch').write_bytes(self.git('diff', '--cached', '--binary', '--no-renames'))
        self.git('reset', '-q', '--hard')
        shutil.rmtree(self.root / 'fix', ignore_errors=True)
        for name in ('comments', 'output'):
            (self.root / name).write_text('', encoding='utf-8')
        env = dict(os.environ, PATH=f"{self.root / 'bin'}{os.pathsep}{os.environ['PATH']}",
                   RUNNER_TEMP=str(self.root), FIX_PATCH=str(self.root / 'fix.patch'),
                   COMMENTS=str(self.root / 'comments'), GITHUB_OUTPUT=str(self.root / 'output'),
                   GITHUB_STEP_SUMMARY=str(self.root / 'summary'), GITHUB_RUN_ID='1',
                   GITHUB_REPOSITORY='example/repo', PR_NUMBER='1', ARTIFACT='fix', MARKER='[fix]',
                   AUDIT_RESULT=str(audit))
        result = subprocess.run(['bash', '-c', step(PUSH, 'Verify the patch')], cwd=self.repo,
                                env=env, capture_output=True, text=True, timeout=30)
        ready = 'ready=true' in (self.root / 'output').read_text()
        self.git('reset', '-q', '--hard')
        return result.returncode, ready, (self.root / 'comments').read_text()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')

    def test_skill_changes_that_pass_the_audit_are_ready(self):
        self.assertEqual((0, True, ''), self.verify(lambda: self.write('skills/a/new file.md', 'B\n')))

    def test_empty_and_failing_changes_are_not_pushed(self):
        code, ready, comment = self.verify(lambda: None)
        self.assertEqual((0, False), (code, ready))
        self.assertIn('made no changes', comment)
        code, ready, comment = self.verify(lambda: self.write('skills/a/SKILL.md', 'B\n'), audit=1)
        self.assertEqual((1, False), (code, ready))
        self.assertIn('not pushed', comment)

    def test_protected_paths_symlinks_and_unequal_roots_are_refused(self):
        changes = {
            'workflow': lambda: self.write('.github/workflows/x.yml', 'on: push\n'),
            'script': lambda: self.write('scripts/x.py', 'import os\n'),
            'carried skill': lambda: self.write('skills/skill-ownership/SKILL.md', 'Changed\n'),
            'symlink': lambda: (self.repo / 'skills/a/link.md').symlink_to('/etc/hosts'),
            'one root': lambda: self.write('AGENTS.md', 'Changed\n'),
        }
        for name, change in changes.items():
            with self.subTest(change=name):
                code, ready, _ = self.verify(change)
                self.assertNotEqual(0, code)
                self.assertFalse(ready)


if __name__ == '__main__':
    unittest.main()
