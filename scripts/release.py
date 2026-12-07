#!/usr/bin/env python3
"""Validate repository release metadata, or prepare an explicit forward version bump."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/skill-ownership/scripts'))
import versioning  # noqa: E402

SEMVER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
REPOSITORY = 'orenlion1/skill-ownership'
# The one sanctioned bypass: rulesets have no creator allowlist, so the release-tag creation
# restriction admits the maintainer through its bypass list and GitHub records a bypass.
TAG_CREATION_RULESET = 'Restrict release tag creation'
ZERO_SHA = '0' * 40


def version_tuple(value):
    if not isinstance(value, str) or not SEMVER.fullmatch(value):
        raise ValueError(f"Expected stable unprefixed SemVer, got {value!r}")
    return tuple(map(int, value.split('.')))


def validate(root, tag=None):
    raw = (root / 'VERSION').read_text()
    current = raw.strip()
    version_tuple(current)
    if raw != current + '\n':
        raise ValueError('VERSION must contain one version and a trailing newline')
    package = json.loads((root / 'package.json').read_text())
    if package.get('version') != current:
        raise ValueError('package.json version differs from VERSION')
    if package.get('license') != 'MIT' or package.get('private') is not True:
        raise ValueError('Package must declare MIT and remain private')
    license_text = (root / 'LICENSE').read_text()
    if not license_text.startswith('MIT License\n\nCopyright (c) 2026 Oren Lion\n'):
        raise ValueError('Missing MIT license attribution')
    errors, _ = versioning.agreement_errors(root, tag)
    if errors:
        raise ValueError('; '.join(errors))
    validate_catalog(root, license_text)
    return current, package


def validate_catalog(root, license_text):
    """The Skill Sync catalog publishes exactly the carried skill, with its license."""
    catalog = json.loads((root / 'skill-sync-catalog.json').read_text())
    expected = {'schema': 'skill-sync-catalog/v1', 'id': 'skill-ownership',
                'roots': ['skill-ownership'],
                'packages': {'skill-ownership': {'dependencies': [], 'host_files': []}}}
    if catalog != expected:
        raise ValueError('skill-sync-catalog.json must publish only the skill-ownership package')
    if (root / versioning.CARRIED_SKILL / 'LICENSE').read_text() != license_text:
        raise ValueError('skills/skill-ownership/LICENSE must equal the root LICENSE')


def check_tracked_outputs(root):
    paths = subprocess.check_output(
        ['git', 'ls-files', '-z'], cwd=root).decode().split('\0')
    forbidden = [p for p in paths if p.startswith(
        ('docs/tasks/', 'docs/reports/', 'logs/', 'outputs/', 'inputs/', '.codegraph/'))
        or '__pycache__' in p.split('/') or p.endswith(('.pyc', '.pyo'))]
    if forbidden:
        raise ValueError('Local outputs must stay untracked: ' + ', '.join(forbidden))


def gh_json(path):
    return json.loads(subprocess.check_output(
        ['gh', 'api', '--hostname', 'github.com', path], text=True))


def sanctioned(evaluation):
    source = evaluation.get('rule_source') or {}
    return (evaluation.get('rule_type') == 'creation' and evaluation.get('enforcement') == 'active'
            and source.get('type') == 'ruleset' and source.get('name') == TAG_CREATION_RULESET)


def verify_tag_push(tag, tag_object, actor, fetch=gh_json):
    """Require that the release tag's push bypassed nothing but the creation restriction."""
    version_tuple(tag)
    if not re.fullmatch(r'[0-9a-f]{40}', tag_object or ''):
        raise ValueError('Expected the full SHA of the local annotated tag object')
    ref = f'refs/tags/{tag}'
    suites = [suite for suite in fetch(f'repos/{REPOSITORY}/rulesets/rule-suites?ref='
                                       f'{quote(ref, safe="")}&per_page=100')
              if suite.get('result') != 'fail']
    if len(suites) != 1:
        raise ValueError(f'Expected one accepted push of {ref}, found {len(suites)}')
    suite = fetch(f'repos/{REPOSITORY}/rulesets/rule-suites/{int(suites[0]["id"])}')
    if (suite.get('ref') != ref or suite.get('before_sha') != ZERO_SHA
            or suite.get('after_sha') != tag_object):
        raise ValueError(f'The accepted push of {ref} did not create this tag object')
    if suite.get('actor_name') != actor:
        raise ValueError(f'{ref} was pushed by {suite.get("actor_name")!r}, not {actor!r}')
    evaluations = suite.get('rule_evaluations') or []
    if not any(sanctioned(evaluation) for evaluation in evaluations):
        raise ValueError(f'The {TAG_CREATION_RULESET!r} rule was not enforced on {ref}')
    for evaluation in evaluations:
        if evaluation.get('result') != 'pass' and not sanctioned(evaluation):
            source = evaluation.get('rule_source') or {}
            raise ValueError(f'{ref} bypassed an unsanctioned rule: {evaluation.get("rule_type")} '
                             f'from {source.get("name") or source.get("type")}')
    if suite.get('result') not in ('pass', 'bypass'):
        raise ValueError(f'Unexpected rule result for {ref}: {suite.get("result")!r}')
    return suite['result']


def bump(root, target, check=False):
    current, package = validate(root)
    if version_tuple(target) <= version_tuple(current):
        raise ValueError('New version must be greater than VERSION')
    # Validate every input before changing either release-owned file.
    package['version'] = target
    skills = versioning.skill_files(root)
    if not check:
        for skill in skills:
            versioning.set_version(skill, target)
        (root / 'VERSION').write_text(target + '\n')
        (root / 'package.json').write_text(json.dumps(package, indent=2) + '\n')
    return f'{current} -> {target}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag')
    parser.add_argument('--version')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--verify-tag-push', metavar='TAG',
                        help='verify the pushed tag used only the sanctioned creation bypass')
    args = parser.parse_args()
    if sum(map(bool, (args.tag, args.version, args.verify_tag_push))) > 1:
        parser.error('--tag, --version, and --verify-tag-push cannot be combined')
    if args.check and not args.version:
        parser.error('--check requires --version')
    try:
        if args.verify_tag_push:
            tag = args.verify_tag_push
            obj = subprocess.check_output(['git', 'rev-parse', '--verify', f'refs/tags/{tag}'],
                                          cwd=ROOT, text=True).strip()
            if subprocess.check_output(['git', 'cat-file', '-t', obj], cwd=ROOT,
                                       text=True).strip() != 'tag':
                raise ValueError(f'{tag} is not an annotated tag')
            actor = gh_json('user')['login']
            result = verify_tag_push(tag, obj, actor)
            print(f'Verified tag push {tag} by {actor}: {result}, '
                  f'only {TAG_CREATION_RULESET!r} bypassed' if result == 'bypass' else
                  f'Verified tag push {tag} by {actor}: no rule bypassed')
            return
        check_tracked_outputs(ROOT)
        if args.version:
            print(bump(ROOT, args.version, args.check))
        else:
            print('Validated release ' + validate(ROOT, args.tag)[0])
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
