"""合成データで時計補正の比較または目録の空欄率の調査を行い、両計画と再実行用の資材を試行ごとに保存する。"""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import runpy
import signal
import statistics
import subprocess
import sys
from typing import NamedTuple, Optional
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path("scripts/run_example.py")
PLAN = Path("experiments/plans/example-clock-offset-v1.md")
INPUT = Path("tests/fixtures/clock_pairs.csv")
PLAN_SHA256 = "18ea2fb606366e803b56e4990e10a2c04df0ed85137f921d7fd24b71b8ad5f06"
INPUT_SHA256 = "960b99557a0505323d31e776dcf58cbcc48150740bc6ff3c7bd7daf7a973c082"
RUNS = Path("results/example/runs")
RESEARCH_PLAN = Path("docs/plans/synthetic-studies-v1.md")
RESEARCH_VERSION = "synthetic-studies v1"
RESEARCH_SHA256 = "77483d33d04d50541dfc9b61058f5bd4b85d54ab09728961b743e8117aa347d6"


class Study(NamedTuple):
    experiment_id: str
    plan_version: str
    plan: Path
    plan_sha256: str
    input: Path
    input_version: str
    input_sha256: str
    analysis: Optional[Path] = None

    @property
    def code(self):
        return (SCRIPT, self.analysis) if self.analysis else (SCRIPT,)

    @property
    def sources(self):
        return (*self.code, RESEARCH_PLAN, self.plan, self.input)


STUDIES = {
    "example": Study("example-clock-offset", "example-clock-offset v1", PLAN, PLAN_SHA256,
                     INPUT, "clock-pairs-example v1", INPUT_SHA256),
    "descriptive": Study("example-catalog-coverage", "example-catalog-coverage v1",
                         Path("experiments/plans/example-catalog-coverage-v1.md"),
                         "3f6011eda7f2db14ec659b6786bbabbf32d0237abb3068511216e765d4dc1b89",
                         Path("tests/fixtures/catalog_years.csv"), "catalog-years-example v1",
                         "c607acae4952a962835787fa1e28f8781393b45d8cb79937585e1580bcea4417",
                         Path("scripts/describe_example.py")),
}


def read_errors(data):
    """イベントごとのセンサー時計と基準時計の差を、指定の分割ごとに返す。"""
    reader = csv.DictReader(io.StringIO(data.decode("utf-8")))
    if reader.fieldnames != ["split", "event_id", "reference_ms", "sensor_ms"]:
        raise ValueError("unexpected clock_pairs.csv header")
    groups = {"calibration": [], "evaluation": []}
    seen = set()
    for row in reader:
        split = row["split"]
        event = row["event_id"]
        if split not in groups or not event or event in seen:
            raise ValueError(f"invalid split or duplicate event at row {reader.line_num}")
        seen.add(event)
        groups[split].append(int(row["sensor_ms"]) - int(row["reference_ms"]))
    return groups


def compare(calibration, evaluation):
    offset = statistics.median(calibration)
    baseline = statistics.mean(abs(error) for error in evaluation)
    corrected = statistics.mean(abs(error - offset) for error in evaluation)
    return offset, baseline, corrected


def git_info(root, snapshot, sources):
    """採取済みの実体を同じコミットのblobと比較する。改行もバイト単位で照合する。"""
    head = None
    try:
        git_env = os.environ.copy()

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=root, env=git_env, stderr=subprocess.DEVNULL)

        # フックなどの呼び出し元が指定したリポジトリ・インデックス・オブジェクトの参照先を外す。
        for name in git("rev-parse", "--local-env-vars").decode("ascii").splitlines():
            git_env.pop(name, None)
        head = git("rev-parse", "--verify", "HEAD").decode("ascii").strip()
        paths = [p.as_posix() for p in sources]
        tracked = git("ls-tree", "--name-only", "-z", head, "--", *paths).split(b"\0")
        if not any(tracked) and not (root / ".git").exists():
            # 他のリポジトリ内に展開した未追跡のテンプレートには、上位のHEADを付けない。
            return None, None
        for relative in paths:
            if relative.encode("utf-8") not in tracked:
                return head, True
            if (snapshot / relative).read_bytes() != git("cat-file", "blob", f"{head}:./{relative}"):
                return head, True
    except (OSError, subprocess.CalledProcessError):
        return head, None
    return head, False


def json_bytes(record):
    return (json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def save_record(path, data):
    """照合に使うバイト列を、そのまま同じディレクトリで置換する。"""
    try:
        mode = path.stat().st_mode & 0o666
    except FileNotFoundError:
        mode = 0o666
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    # 通常の結果ファイルと同じumask・継承ACLを適用し、既存の非公開モードも尊重する。
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def snapshot_sources(root, snapshot, sources):
    # 元データと保存先ではグループ・ACLの構成が異なり得る。明示的に共有するまで私有にする。
    snapshot.mkdir(mode=0o700)
    for relative in sources:
        target = snapshot / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".part")
        try:
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write((root / relative).read_bytes())
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def evaluate_clock(data):
    errors = read_errors(data)
    if len(errors["calibration"]) != 4 or len(errors["evaluation"]) != 4:
        raise ValueError("synthetic fixture requires four events per split")
    offset, baseline, corrected = compare(errors["calibration"], errors["evaluation"])
    if (offset, baseline, corrected) != (40.0, 41.0, 2.0):
        raise ValueError(
            f"synthetic fixture mismatch: offset={offset}, baseline={baseline}, "
            f"corrected={corrected}; expected 40, 41, 2 ms"
        )

    sample_count = len(errors["evaluation"])
    table = io.StringIO()
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(["method", "evaluation_events", "mae_ms"])
    writer.writerow(["baseline", sample_count, f"{baseline:.1f}"])
    writer.writerow(["corrected", sample_count, f"{corrected:.1f}"])
    return table.getvalue(), {
        "calibration_events": len(errors["calibration"]),
        "evaluation_events": sample_count,
        "sensor_minus_reference_offset_ms": offset,
        "expected_metrics_verified": True,
        "within_limit": corrected < baseline and corrected <= 2,
    }


def checked_source(snapshot, relative, expected, label):
    data = (snapshot / relative).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected:
        raise ValueError(f"{label} SHA-256 mismatch: {relative} ({digest})")
    return data


def evaluate(snapshot, run_dir, head, dirty, study_name):
    study = STUDIES[study_name]
    checked_source(snapshot, RESEARCH_PLAN, RESEARCH_SHA256, "research plan")
    checked_source(snapshot, study.plan, study.plan_sha256, "experiment plan")
    data = checked_source(snapshot, study.input, study.input_sha256, study.input_version + " input")
    if study.analysis:
        analyze = runpy.run_path(str(snapshot / study.analysis))["evaluate"]
    else:
        analyze = evaluate_clock
    table, findings = analyze(data)
    metrics = table.encode("utf-8")
    (run_dir / "metrics.csv").write_bytes(metrics)
    options = "" if study_name == "example" else f" --study {study_name}"
    manifest = {
        "experiment_id": study.experiment_id,
        "run_id": run_dir.name,
        "command": "python3 scripts/run_example.py" + options,
        "python_version": platform.python_version(),
        "git_head": head,
        "git_source_dirty": dirty,
        "input_version": study.input_version,
        "plan_version": study.plan_version,
        "plan_sha256": {study.plan.as_posix(): study.plan_sha256},
        "research_plan_version": RESEARCH_VERSION,
        "research_plan_sha256": {RESEARCH_PLAN.as_posix(): RESEARCH_SHA256},
        "snapshot_root": "snapshot",
        "inputs_sha256": {study.input.as_posix(): study.input_sha256},
        "code_sha256": {path.as_posix(): hashlib.sha256((snapshot / path).read_bytes()).hexdigest()
                        for path in study.code},
        "outputs_sha256": {"metrics.csv": hashlib.sha256(metrics).hexdigest()},
        **findings,
    }
    return table, manifest


def run(root, output=None, study_name="example"):
    study = STUDIES[study_name]
    started = datetime.now(timezone.utc)
    run_id = started.strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid4().hex
    run_dir = root / "results" / study_name / "runs" / run_id
    run_dir.mkdir(parents=True)
    status_path = run_dir / "status.json"
    status = {"schema_version": 6, "run_id": run_id, "started_at": started.isoformat(), "status": "running",
              "experiment_id": study.experiment_id, "plan_version": study.plan_version,
              "research_plan_version": RESEARCH_VERSION,
              "host": "redacted", "pid": os.getpid()}
    snapshot = run_dir / "snapshot"
    stage = "start"
    finished = None
    try:
        save_record(status_path, json_bytes(status))
        print(f"run_dir={run_dir.resolve()}\nrun_dir_relative={run_dir.relative_to(root).as_posix()}",
              file=sys.stderr, flush=True)
        stage = "snapshot"
        snapshot_sources(root, snapshot, study.sources)
        stage = "provenance"
        head, dirty = git_info(root, snapshot, study.sources)
        # 計算とmanifest生成を保存済みソースから行い、作業中の編集から切り離す。
        stage = "evaluate"
        frozen = runpy.run_path(str(snapshot / SCRIPT))
        table, manifest = frozen["evaluate"](snapshot, run_dir, head, dirty, study_name)
        stage = "finalize"
        status.update(status="succeeded", finished_at=datetime.now(timezone.utc).isoformat())
        finished = json_bytes(status)
        manifest.update(schema_version=6, status_sha256=hashlib.sha256(finished).hexdigest())
        save_record(run_dir / "manifest.json", json_bytes(manifest))
        save_record(status_path, finished)
        stage = "output"
        if output is not None:
            output.write(table)
            output.flush()
        return table
    except (Exception, KeyboardInterrupt) as exc:
        # シグナルは成功状態の置換直後、stageを変更する直前にも届く。
        if stage == "output" or (isinstance(exc, KeyboardInterrupt) and
                                 finished is not None and status_path.read_bytes() == finished):
            raise OutputDeliveryError(run_dir / "metrics.csv", root, exc) from exc
        hashes = {}
        for relative in study.sources:
            try:
                captured = (snapshot / relative).read_bytes()
            except OSError:
                continue
            hashes[relative.as_posix()] = hashlib.sha256(captured).hexdigest()
        status.update(status="interrupted" if isinstance(exc, KeyboardInterrupt) else "failed",
                      stage=stage, finished_at=datetime.now(timezone.utc).isoformat(),
                      error=f"{type(exc).__name__}: {exc}", snapshot_root="snapshot",
                      captured_sha256=hashes)
        save_record(status_path, json_bytes(status))
        for name in ("metrics.csv", "manifest.json"):
            (run_dir / name).unlink(missing_ok=True)
        raise


class OutputDeliveryError(Exception):
    """保存した結果の表示に失敗したか、表示中にシグナルを受けた。"""

    def __init__(self, metrics, root, cause):
        if isinstance(cause, KeyboardInterrupt):
            signum = getattr(cause, "signum", signal.SIGINT)
            self.exit_code = 128 + signum
            reason = f"interrupted: {signal.Signals(signum).name}"
        else:
            self.exit_code = 3
            reason = f"failed: {cause}"
        relative_metrics = metrics.relative_to(root)
        super().__init__(f"run succeeded; stdout delivery {reason}; saved metrics: {metrics.resolve()}\n"
                         f"metrics_relative={relative_metrics.as_posix()}")


class RunInterrupted(KeyboardInterrupt):
    def __init__(self, signum):
        self.signum = signum
        super().__init__(signal.Signals(signum).name)


def interrupt_run(signum, frame):
    raise RunInterrupted(signum)


if __name__ == "__main__":
    english_description = "Compare clock corrections or measure missing catalog years using synthetic data and save this trial."
    description = __doc__ or english_description
    try:
        description.encode(getattr(sys.stdout, "encoding", None) or "utf-8")
    except UnicodeEncodeError:
        description = english_description
    parser = argparse.ArgumentParser(description=description, allow_abbrev=False)
    parser.add_argument("--study", choices=STUDIES, default="example", help="example (clock) or descriptive (catalog)")
    args = parser.parse_args()
    signal.signal(signal.SIGINT, interrupt_run)
    signal.signal(signal.SIGTERM, interrupt_run)
    try:
        run(ROOT, output=sys.stdout, study_name=args.study)
    except OutputDeliveryError as exc:
        # 終了処理で、詰まったパイプや書込みに失敗した出力先へ再送しない。
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        print(exc, file=sys.stderr)
        sys.exit(exc.exit_code)
    except RunInterrupted as exc:
        print(f"example interrupted: {exc}", file=sys.stderr)
        sys.exit(128 + exc.signum)
    except (OSError, ValueError) as exc:
        sys.exit(f"example failed: {exc}")
