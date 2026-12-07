#!/usr/bin/env bash
# Run locally before pushing; CI cannot undo an upload that already happened.
set -euo pipefail
# Git exports GIT_DIR and friends to its hooks, pointing at the main checkout when the hook
# runs from a linked worktree. Those ambient values override the explicit `-C` the scanners
# pass, so the pre-push hook failed in any worktree while the same command passed by hand.
# Scan the repository these scripts were pointed at, never the one Git happened to export.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_COMMON_DIR
repository_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)

# Real institution fingerprints are private and optional here: when a local file outside the
# repository holds them, they add private coverage; otherwise the public policy applies. The
# required CI checks always scan with them from repository secrets before merge and release.
fingerprint_args=()
identifier_file=${DISCLOSURE_IDENTIFIERS_FILE:-$HOME/private/identifiers.txt}
if [[ -n ${DISCLOSURE_IDENTIFIERS_FILE:-} || -f $identifier_file ]]; then
  fingerprint_args+=(--require-private-fingerprints --identifiers-file "$identifier_file")
fi
private_fingerprints=${DISCLOSURE_PRIVATE_FINGERPRINTS_FILE:-$HOME/.config/disclosure/private-fingerprints.json}
if [ -z "${DISCLOSURE_PRIVATE_FINGERPRINTS:-}" ] && [ -f "$private_fingerprints" ]; then
  DISCLOSURE_PRIVATE_FINGERPRINTS=$(cat -- "$private_fingerprints")
fi
if [ -n "${DISCLOSURE_PRIVATE_FINGERPRINTS:-}" ]; then
  export DISCLOSURE_PRIVATE_FINGERPRINTS
  [[ ${#fingerprint_args[@]} -gt 0 ]] || fingerprint_args=(--require-private-fingerprints)
else
  unset DISCLOSURE_PRIVATE_FINGERPRINTS
fi
if [[ ${#fingerprint_args[@]} -eq 0 ]]; then
  echo 'Private fingerprints not configured locally; scanning with the public policy. CI runs the private scan.' >&2
fi
reviews_file=${DISCLOSURE_REVIEWED_OCCURRENCES_FILE:-$HOME/.config/disclosure/reviewed-occurrences.json}
if [[ -f $reviews_file && -z ${DISCLOSURE_REVIEWED_OCCURRENCES:-} ]]; then
  DISCLOSURE_REVIEWED_OCCURRENCES=$(cat -- "$reviews_file")
  export DISCLOSURE_REVIEWED_OCCURRENCES
fi
scan_root=$repository_root
if [[ ${1:-} == --pre-push ]]; then
  temp_dir=$(mktemp -d)
  trap 'rm -rf -- "$temp_dir"' EXIT
  scan_root="$temp_dir/outgoing.git"
  git clone --quiet --mirror --shared -- "$repository_root" "$scan_root"
  head=$(git -C "$repository_root" rev-parse HEAD)
  git -C "$scan_root" update-ref --no-deref HEAD "$head"
  while read -r _ local_oid destination _; do
    git check-ref-format "$destination" >/dev/null || exit 1
    [[ $local_oid =~ ^0+$ ]] && local_oid=$head
    git -C "$scan_root" update-ref "refs/outgoing/$destination" "$local_oid" 2>/dev/null || exit 1
  done
fi
bash "$repository_root/scripts/scan-secrets.sh" "$scan_root"
python3 "$repository_root/scripts/scan-institutional-data.py" ${fingerprint_args[@]+"${fingerprint_args[@]}"} --repository "$scan_root"
if [[ $scan_root != "$repository_root" ]]; then
  python3 "$repository_root/scripts/scan-institutional-data.py" ${fingerprint_args[@]+"${fingerprint_args[@]}"} --staged --repository "$repository_root"
fi
