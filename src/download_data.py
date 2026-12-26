"""Fetch and verify UCI 252 (Climate Model Simulation Crashes), using the standard library."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import urllib.request
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://archive.ics.uci.edu/static/public/252/climate%2Bmodel%2Bsimulation%2Bcrashes.zip"
PAGE = "https://archive.ics.uci.edu/dataset/252/climate+model+simulation+crashes"
DATA = ROOT / "data" / "pop_failures.dat"

def inspect(raw):
    lines = [line.split() for line in raw.decode("ascii").splitlines() if line.strip()]
    names, rows = lines[0], lines[1:]
    if len(names) != 21 or names[:2] != ["Study", "Run"] or names[-1] != "outcome":
        raise ValueError(f"Unexpected columns: {names}")
    if len(set(names)) != 21 or len(rows) != 540 or any(len(row) != 21 for row in rows):
        raise ValueError("Unexpected data shape or duplicate columns")
    if len({(int(row[0]), int(row[1])) for row in rows}) != len(rows):
        raise ValueError("Study,Run key is not unique")
    if any(not (math.isfinite(float(x)) and 0 <= float(x) <= 1) for row in rows for x in row[2:-1]):
        raise ValueError("Invalid scaled input")
    counts = Counter(int(row[-1]) for row in rows)
    if counts != {0:46, 1:494}:
        raise ValueError(f"Outcome counts differ: {counts}")
    return names, rows, counts

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variant', default='V10', choices=['V10'], help='Laboratory variant (default: V10)')
    parser.parse_args()
    if DATA.exists():
        raw, origin = DATA.read_bytes(), "verified local cache"
    else:
        req = urllib.request.Request(URL, headers={"User-Agent":"UCI-252-coursework/1.0"})
        with urllib.request.urlopen(req, timeout=60) as response:
            archive = response.read(2_000_001)
        if len(archive) > 2_000_000:
            raise ValueError("Archive larger than expected")
        with zipfile.ZipFile(io.BytesIO(archive)) as f:
            members = [item for item in f.infolist() if item.filename.rsplit("/", 1)[-1]=="pop_failures.dat"]
            if len(members)!=1 or members[0].file_size>1_000_000:
                raise ValueError("Expected data member missing or unexpected size")
            raw = f.read(members[0])
        origin = "downloaded from UCI"
    names, rows, counts = inspect(raw)
    if hashlib.sha256(raw).hexdigest() != '8a892cbb056072e84749aed7409d6f17c7b4a1c899fc98ce52dc2af8b727ff9c':
        raise ValueError('The source has changed from the verified original UCI file; review before reuse.')
    DATA.parent.mkdir(parents=True, exist_ok=True)
    if not DATA.exists():
        DATA.write_bytes(raw)
    manifest = {"dataset":"Climate Model Simulation Crashes", "uci_id":252, "doi":"10.24432/C5HG71",
                "source":PAGE, "archive":URL, "license":"CC BY 4.0", "file":"data/pop_failures.dat",
                "format":"ASCII whitespace-separated table with header; pd.read_csv(path, sep=r'\\s+')",
                "bytes":len(raw), "sha256":hashlib.sha256(raw).hexdigest(),
                "rows":len(rows), "columns":names, "outcome_counts":dict(sorted(counts.items())),
                "positive_label":"1 = failure (outcome == 0)"}
    (DATA.parent/"source_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    (ROOT/"logs").mkdir(exist_ok=True)
    with (ROOT/"logs"/"0A_download.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps({"utc":datetime.now(timezone.utc).isoformat(),"status":origin,"data":manifest["file"],
                              "sha256":manifest["sha256"],"shape":[len(rows), len(names)],"counts":manifest["outcome_counts"]})+"\n")
    print(json.dumps(manifest, indent=2))
    print("OK:", origin)

if __name__ == "__main__":
    main()
