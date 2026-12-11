"""採用台帳で指定した2試行を照合し、当時の原文・数値・判定を表示する。"""

import argparse
import csv
from pathlib import Path
import re

from restore_example import read_successful_trial, restore


ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "experiments/adoptions.tsv"
EXPERIMENTS = {"example-clock-offset", "example-catalog-coverage"}


def check(verify_only, work_dir):
    with LEDGER.open(encoding="utf-8", newline="") as stream:
        entries = list(csv.DictReader(stream, delimiter="\t"))
    if len(entries) != 2 or {row["experiment_id"] for row in entries} != EXPERIMENTS:
        raise ValueError("expected one adoption per example study")

    for row in entries:
        study, run_id = row["experiment_id"], row["run_id"]
        if not re.fullmatch(r"[0-9]{8}T[0-9]{12}Z-[0-9a-f]{32}", run_id):
            raise ValueError(f"invalid run_id in adoption record: {run_id}")
        trial = ROOT / "experiments/evidence" / study / run_id
        digest = row["manifest_sha256"]
        if not re.fullmatch(r"[0-9a-fA-F]{64}", digest or ""):
            raise ValueError(f"expected 64 hex digits in manifest_sha256: {study} {run_id}")
        manifest = read_successful_trial(trial, digest)
        if manifest["experiment_id"] != study or manifest.get("schema_version") != 6:
            raise ValueError(f"adoption record differs from manifest: {study} {run_id}")
        for role, field in (("research_plan", "research_plan_sha256"), ("experiment_plan", "plan_sha256")):
            if manifest.get(field) != {row[role]: row[role + "_sha256"]}:
                raise ValueError(f"adoption record differs from manifest: {study} {role}")
        restore(trial, verify_only=verify_only, manifest_sha256=digest, work_dir=work_dir)

        action = "verified" if verify_only else "reproduced"
        print(f"{study} {run_id}: {action}; within_limit={manifest['within_limit']}")
        for role in ("research_plan", "experiment_plan"):
            print(f"  {role} = {(trial / 'snapshot' / row[role]).relative_to(ROOT).as_posix()}")
        print((trial / "metrics.csv").read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="保存コードを起動せずに照合")
    parser.add_argument("--work-dir", help="再生成用の一時領域を置く既存ディレクトリ")
    args = parser.parse_args()
    try:
        check(args.verify_only, args.work_dir)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"handoff check failed: {exc}\n")
