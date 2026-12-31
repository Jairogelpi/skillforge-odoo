"""Extract only scenario and reference data for the optional Odoo integration tests."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

REVISION = "6d0d19392bb72cc1637fd676cafed267ab268c52"
ARCHIVE = f"https://codeload.github.com/abhijayrana/erp-bench/zip/{REVISION}"
DIGEST = "32b46bf5ab831993c08a38f261f35701e1b7220d5222606e6e9a261c53a5c458"


def prepare(archive, output):
    with archive.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != DIGEST:
            raise ValueError(f"Expected the pinned archive from {ARCHIVE}")
    with ZipFile(archive) as dataset:
        paths = sorted(p for p in dataset.namelist()
                       if "/tasks/" in p and p.endswith("/solution/optimal_plan.json"))
        data = [
            (json.loads(dataset.read(p.replace("solution/optimal_plan.json", "environment/scenario_data.json"))),
             json.loads(dataset.read(p)))
            for p in paths
        ]
    if {s["scenario_number"] for s, _ in data} != set(range(2000, 2300)) or len(data) != 300:
        raise ValueError("Incomplete ERP-Bench corpus")
    output.mkdir(parents=True, exist_ok=True)
    (output / "all.json").write_text(json.dumps(data), encoding="utf-8")
    (output / "scenario_data.json").write_text(json.dumps(data[0][0]), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help=ARCHIVE)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.archive, args.output)
