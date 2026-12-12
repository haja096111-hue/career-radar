#!/usr/bin/env bash
# Explicit disaster recovery; NEVER overwrite existing canonical files automatically.
set -euo pipefail
store_commit="$1"
identity="$2"
destination="$3"
[[ "$store_commit" =~ ^[0-9a-f]{40}$ && "$identity" =~ ^[0-9a-f]{64}$ ]]
test ! -e "$destination"
git fetch origin refs/heads/snapshot-archive-store:refs/remotes/origin/snapshot-archive-store
git merge-base --is-ancestor "$store_commit" refs/remotes/origin/snapshot-archive-store
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
git archive "$store_commit" "snapshots/$identity" | tar -x -C "$tmp"
mkdir "$tmp/restored"
python3 - "$tmp/snapshots/$identity" "$tmp/restored" "$identity" <<'PY'
import hashlib,json,sys,pathlib
from scripts.snapshot_archive import restore
root,out=map(pathlib.Path,sys.argv[1:3])
manifest=json.loads((root/"snapshot.json").read_bytes())
inputs=manifest["inputs"]
assert manifest["identity"]==sys.argv[3]==hashlib.sha256(json.dumps(inputs,sort_keys=True,separators=(",",":")).encode()).hexdigest()
required={"jobs.json","private-source-inventory.json","private-pay.json","private-finance-history.json","alio-finance-catalog.json"}
assert required<=set(inputs)<=required|{"international-evidence.json"}
for name,expected in inputs.items():
    actual=restore(root/name,out/name)
    assert actual["bytes"]==expected["bytes"] and actual["sha256"]==expected["sha256"]
    assert len(actual["parts"])==expected["parts"] and sum(x["packed_bytes"] for x in actual["parts"])==expected["packed_bytes"]
print("RECOVERY MANIFEST PASS",len(inputs),manifest["identity"])
PY
python3 -m scripts.database --data "$tmp/restored/jobs.json" --validate-only --sqlite "$tmp/recruitment.sqlite"
python3 -m scripts.compensation --data "$tmp/restored/jobs.json" --validate-only --sqlite "$tmp/compensation.sqlite"
python3 -m scripts.growth --data "$tmp/restored/jobs.json" --validate-only --sqlite "$tmp/growth.sqlite"
# Exclusive destination creation; a failed check never touches existing data.
mkdir "$destination"
cp -a "$tmp/restored/." "$destination/"
echo "RECOVERY DIRECTORY PASS $destination"
