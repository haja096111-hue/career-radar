#!/usr/bin/env bash
# Only successful runs from this repository whose tested commit is already in main are eligible.
set -euo pipefail
repo="$GITHUB_REPOSITORY"
rm -rf /tmp/alio-handoff
mkdir -p /tmp/alio-handoff
while IFS=$'\t' read -r run sha; do
  [[ "$run" =~ ^[0-9]+$ && "$sha" =~ ^[0-9a-f]{40}$ ]] || continue
  git merge-base --is-ancestor "$sha" HEAD || continue
  if gh run download "$run" --repo "$repo" --name alio-verified-handoff --dir /tmp/alio-handoff; then
    if python3 -m scripts.import_alio_handoff --handoff /tmp/alio-handoff --run-id "$run"; then
      echo "ALIO HANDOFF CHECKED $run $sha"
      exit 0
    fi
  fi
  rm -rf /tmp/alio-handoff; mkdir -p /tmp/alio-handoff
done < <(gh api "repos/$repo/actions/workflows/growth-preflight.yml/runs?status=success&per_page=30" --jq '.workflow_runs[] | [.id,.head_sha] | @tsv')
echo "ALIO HANDOFF UNAVAILABLE: no eligible successful artifact; continue live collection"
