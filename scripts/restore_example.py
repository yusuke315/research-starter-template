"""保存試行を照合し、再実行時は結果表と研究記録を比較する。"""

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


SCRIPT = "scripts/run_example.py"
CLOCK_FILES = {
    "code_sha256": (SCRIPT,),
    "inputs_sha256": ("tests/fixtures/clock_pairs.csv",),
    "plan_sha256": ("experiments/plans/example-clock-offset-v1.md",),
}
CATALOG_FILES = {
    "code_sha256": (SCRIPT, "scripts/describe_example.py"),
    "inputs_sha256": ("tests/fixtures/catalog_years.csv",),
    "plan_sha256": ("experiments/plans/example-catalog-coverage-v1.md",),
}
RESEARCH_PLAN = "docs/plans/synthetic-studies-v1.md"

# 試行日時・実行環境・Git情報は再実行先で変わる。以下は同じ試行の再現で一致する項目。
COMMON_FIELDS = {
    "experiment_id": str,
    "command": str,
    "input_version": str,
    "plan_version": str,
}
CLOCK_FIELDS = {
    "calibration_events": int,
    "evaluation_events": int,
    "sensor_minus_reference_offset_ms": float,
    "expected_metrics_verified": bool,
}
CATALOG_FIELDS = {"catalog_records": int, "missing_years": int, "missing_percent": float}


def read_record(trial, filename, expected_sha256=None):
    data = (trial / filename).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256.lower():
        raise ValueError(f"SHA-256 mismatch: {filename}")
    try:
        record = json.loads(data.decode("utf-8"))
    except ValueError as error:
        raise ValueError(f"{filename}: invalid JSON") from error
    if not isinstance(record, dict) or record.get("run_id") != trial.name:
        raise ValueError(f"{filename}: run_id does not match {trial.name}")
    return record, digest


def read_successful_trial(trial, manifest_sha256=None):
    status, status_digest = read_record(trial, "status.json")
    if status.get("status") != "succeeded":
        raise ValueError(f"{trial.name}: expected succeeded status")
    manifest, _ = read_record(trial, "manifest.json", manifest_sha256)
    if "schema_version" in status or "schema_version" in manifest or "status_sha256" in manifest:
        for filename, record in (("status.json", status), ("manifest.json", manifest)):
            if type(record.get("schema_version")) is not int or record["schema_version"] not in (5, 6):
                raise ValueError(f"{filename}: missing or unsupported schema_version")
        if status["schema_version"] != manifest["schema_version"]:
            raise ValueError("manifest.json: schema_version differs from status.json")
        if manifest.get("status_sha256") != status_digest:
            raise ValueError("SHA-256 mismatch: status.json")
        if not isinstance(status.get("host"), str) or type(status.get("pid")) is not int or status["pid"] <= 0:
            raise ValueError("status.json: missing or invalid host/pid")
        if manifest["schema_version"] == 6:
            for field in ("experiment_id", "plan_version", "research_plan_version"):
                if status.get(field) != manifest.get(field):
                    raise ValueError(f"status.json differs from manifest.json: {field}")

    for field in ("started_at", "finished_at"):
        value = status.get(field)
        try:
            timestamp = datetime.fromisoformat(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"status.json: missing or invalid {field}") from error
        if timestamp.utcoffset() is None:
            raise ValueError(f"status.json: {field} has no UTC offset")
    return manifest


def verified_files(directory, manifest, field, paths):
    hashes = manifest.get(field)
    if not isinstance(hashes, dict) or set(hashes) != set(paths):
        raise ValueError(f"manifest.json: expected {field} for {', '.join(paths)}")
    files = {}
    for relative in paths:
        data = (directory / relative).read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes[relative]:
            raise ValueError(f"SHA-256 mismatch: {relative}")
        files[relative] = data
    return files


def restore(trial, *, verify_only=False, manifest_sha256=None, work_dir=None):
    trial = trial.resolve(strict=True)
    manifest = read_successful_trial(trial, manifest_sha256)
    current = manifest.get("schema_version") == 6
    if manifest.get("snapshot_root") != "snapshot":
        raise ValueError("manifest.json: unexpected experiment or snapshot format")
    # コピー先・起動引数は受取側で定義する。保存コードは全原文の照合後にだけ起動する。
    if manifest.get("experiment_id") == "example-clock-offset":
        study, options, snapshot_files, findings = "example", [], dict(CLOCK_FILES), CLOCK_FIELDS
    elif current and manifest.get("experiment_id") == "example-catalog-coverage":
        study, options, snapshot_files, findings = "descriptive", ["--study", "descriptive"], dict(CATALOG_FILES), CATALOG_FIELDS
    else:
        raise ValueError("manifest.json: unexpected experiment or snapshot format")
    fields = {**COMMON_FIELDS, **findings}
    if current:
        fields.update(research_plan_version=str, within_limit=bool)
        snapshot_files["research_plan_sha256"] = (RESEARCH_PLAN,)
    else:
        print("Legacy trial. Only the experiment plan was recorded; the research plan requires separate evidence.",
              file=sys.stderr)
    expected = verified_files(trial, manifest, "outputs_sha256", ("metrics.csv",))["metrics.csv"]
    for field, kind in fields.items():
        if type(manifest.get(field)) is not kind:
            raise ValueError(f"manifest.json: missing or invalid {field}")
    files = {}
    for field, paths in snapshot_files.items():
        files.update(verified_files(trial / "snapshot", manifest, field, paths))
    if "schema_version" not in manifest:
        print("Legacy trial. Status timestamps checked. The original manifest has no status.json digest.",
              file=sys.stderr)
    if verify_only:
        return trial.name

    # 指定された保存先が使えない場合は、別の装置に入力をコピーする前に停止する。
    if work_dir is None:
        work_dir = next((os.environ[key] for key in ("TMPDIR", "TEMP", "TMP") if os.environ.get(key)), None)
    if work_dir == "":
        raise ValueError("work directory must not be empty")
    parent = Path(work_dir).resolve(strict=True) if work_dir is not None else None
    with tempfile.TemporaryDirectory(prefix="restore-study-", dir=parent) as temporary:
        root = Path(temporary).resolve()
        for relative, data in files.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        replay_env = dict(os.environ, TMPDIR=str(root), TEMP=str(root), TMP=str(root))
        replay = subprocess.run([sys.executable, "-I", str(root / SCRIPT), *options],
                                cwd=root, env=replay_env, capture_output=True)
        if replay.returncode:
            reason = replay.stderr.decode("utf-8", errors="replace").strip()
            raise ValueError(f"replay failed (exit {replay.returncode}): {reason}")
        runs = list((root / "results" / study / "runs").glob("*"))
        if len(runs) != 1:
            raise ValueError("replay did not produce one successful run")
        reproduced = read_successful_trial(runs[0])
        if reproduced.get("schema_version") != manifest.get("schema_version"):
            raise ValueError("reproduced manifest.json differs: schema_version")
        if (runs[0] / "metrics.csv").read_bytes() != expected:
            raise ValueError("reproduced metrics.csv differs from the verified original")
        for field, kind in fields.items():
            if type(reproduced.get(field)) is not kind or reproduced[field] != manifest[field]:
                raise ValueError(f"reproduced manifest.json differs: {field}")
        for field in (*snapshot_files, "outputs_sha256", "snapshot_root"):
            if reproduced.get(field) != manifest[field]:
                raise ValueError(f"reproduced manifest.json differs: {field}")
    return trial.name


def help_text(japanese, english):
    text = japanese or english
    try:
        text.encode(getattr(sys.stdout, "encoding", None) or "utf-8")
    except UnicodeEncodeError:
        return english
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=help_text(__doc__, "Verify a saved trial and reproduce its results."))
    parser.add_argument("trial_dir", type=Path, help=help_text(
        "復元する試行IDのフォルダ", "Directory named after the trial ID"))
    parser.add_argument("--verify-only", action="store_true", help=help_text(
        "保存コードを実行せず、記録とファイルを照合する", "Verify the saved files without running archived code"))
    parser.add_argument("--manifest-sha256", metavar="SHA256", help=help_text(
        "採用時に別途保管した manifest.json のSHA-256", "SHA-256 of manifest.json recorded when the trial was selected"))
    parser.add_argument("--work-dir", metavar="DIR", help=help_text(
        "再生成用の私有フォルダを作成する既存ディレクトリ", "Existing directory for the private replay workspace"))
    args = parser.parse_args()
    try:
        run_id = restore(args.trial_dir, verify_only=args.verify_only, manifest_sha256=args.manifest_sha256,
                         work_dir=args.work_dir)
    except (ValueError, OSError) as error:
        sys.exit(f"restore failed: {error}")
    if args.verify_only:
        print(f"{run_id}: verified saved files (no archived code executed)")
    else:
        print(f"{run_id}: verified snapshot and reproduced metrics.csv and manifest results")
