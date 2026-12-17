#!/usr/bin/env bash
# Archive only the five already-public or repository-tracked canonical data inputs.
# Never delete, overwrite or force-push an existing archive revision.
set -euo pipefail
root="$(git rev-parse --show-toplevel)"
revision="$(git -C "$root" rev-parse HEAD)"
store=snapshot-archive-store
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
cd "$root"
# A clean shard-only checkout materializes a working copy; never overwrite drift.
python3 -m scripts.canonical_jobs hydrate
python3 -m unittest discover -s tests -p 'test_snapshot_archive.py' -v
files=(jobs.json private-source-inventory.json private-pay.json private-finance-history.json alio-finance-catalog.json)
if git ls-files --error-unmatch data/international-evidence.json >/dev/null 2>&1; then files+=(international-evidence.json); fi
mkdir -p "$tmp/pack" "$tmp/replayed"
for f in "${files[@]}"; do
  test -f "data/$f"
  python3 -m scripts.snapshot_archive pack "data/$f" "$tmp/pack/$f"
  python3 -m scripts.snapshot_archive restore "$tmp/pack/$f" "$tmp/replayed/$f"
  cmp "data/$f" "$tmp/replayed/$f"
done
python3 - "$tmp/pack" "$revision" <<'PY'
import json,sys,pathlib,hashlib
p=pathlib.Path(sys.argv[1]); inputs={}
for f in sorted(p.iterdir()):
 m=json.loads((f/'manifest.json').read_text())
 assert max(i['packed_bytes'] for i in m['parts']) < 50*1024*1024
 inputs[f.name]={'sha256':m['sha256'],'bytes':m['bytes'],'parts':len(m['parts']),'packed_bytes':sum(i['packed_bytes'] for i in m['parts'])}
identity=hashlib.sha256(json.dumps(inputs,sort_keys=True,separators=(',',':')).encode()).hexdigest()
(p/'snapshot.json').write_text(json.dumps({'format':1,'identity':identity,'source_commit':sys.argv[2],'inputs':inputs},indent=2)+'\n')
print('ARCHIVE PLAN',json.dumps({'identity':identity,'inputs':inputs}))
PY
identity="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["identity"])' "$tmp/pack/snapshot.json")"
test "${#identity}" = 64
# Use the existing checkout's authenticated git remote via a worktree, without changing main.
git fetch origin "+refs/heads/$store:refs/remotes/origin/$store" || {
  # Distinguish a missing branch from transport/auth failures.
  if git ls-remote --exit-code --heads origin "$store" >/dev/null; then exit 1; else test "$?" = 2; fi
}
if git show-ref --verify --quiet "refs/remotes/origin/$store"; then
  git worktree add --detach "$tmp/store" "refs/remotes/origin/$store"
else
  git worktree add --detach --no-checkout "$tmp/store" HEAD
  git -C "$tmp/store" switch --orphan "$store-initial-${GITHUB_RUN_ID:-local}"
fi
cleanup(){ git worktree remove --force "$tmp/store" >/dev/null 2>&1 || true; rm -rf -- "$tmp"; }
trap cleanup EXIT
dest="$tmp/store/snapshots/$identity"
if [ ! -d "$dest" ]; then
  mkdir -p "$dest"
  cp -a "$tmp/pack/." "$dest/"
  git -C "$tmp/store" add "snapshots/$identity"
  git -C "$tmp/store" -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -m "archive: public snapshot $identity"
  git -C "$tmp/store" push origin "HEAD:refs/heads/$store"
fi
# Independent remote readback: use the fetched remote tree rather than the just-written files.
git fetch origin "+refs/heads/$store:refs/remotes/origin/$store"
stored="$(git rev-parse "refs/remotes/origin/$store")"
mkdir -p "$tmp/remote"
git archive "$stored" "snapshots/$identity" | tar -x -C "$tmp/remote"
for f in "${files[@]}"; do
  python3 -m scripts.snapshot_archive restore "$tmp/remote/snapshots/$identity/$f" "$tmp/replayed/$f"
  cmp "data/$f" "$tmp/replayed/$f"
done
python3 -m scripts.database --data "$tmp/replayed/jobs.json" --validate-only --sqlite "$tmp/replayed/recruitment.sqlite"
python3 -m scripts.compensation --data "$tmp/replayed/jobs.json" --validate-only --sqlite "$tmp/replayed/compensation.sqlite"
python3 -m scripts.growth --data "$tmp/replayed/jobs.json" --validate-only --sqlite "$tmp/replayed/growth.sqlite"
echo "PERSISTED ARCHIVE PASS identity=$identity store_commit=$stored source_commit=$revision"
git diff --exit-code
