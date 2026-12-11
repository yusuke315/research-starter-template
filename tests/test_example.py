import csv
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

runner_path = Path(__file__).resolve().parents[1] / "scripts" / "run_example.py"
runner_spec = importlib.util.spec_from_file_location("template_run_example", runner_path)
example = importlib.util.module_from_spec(runner_spec)
runner_spec.loader.exec_module(example)


def run_python(*args, **options):
    # 子Pythonは PYTHONIOENCODING の encoding[:errors] で標準ストリームを設定する。
    env = options.get("env", os.environ)
    encoding = env.get("PYTHONIOENCODING", "").partition(":")[0] or None
    return subprocess.run([sys.executable, *args], text=True, encoding=encoding, **options)


class ClockExampleTests(unittest.TestCase):
    def test_offset_is_calibration_median(self):
        # 校正の平均は25、中央値は3。評価イベントを混ぜても期待値に一致しない。
        offset, baseline, corrected = example.compare([0, 2, 4, 94], [20, -2])
        self.assertEqual((offset, baseline, corrected), (3, 11, 11))

    def test_mae_uses_arithmetic_mean_of_absolute_errors(self):
        # 絶対誤差の中央値なら 0 と 3、算術平均なら 10 と 11。
        self.assertEqual(example.compare([0, 2, 4, 94], [0, 0, 30]), (3, 10, 11))

    def test_same_event_cannot_appear_in_both_splits(self):
        data = b"split,event_id,reference_ms,sensor_ms\ncalibration,a,0,4\nevaluation,a,0,4\n"
        with self.assertRaisesRegex(ValueError, "duplicate event"):
            example.read_errors(data)


class RunRecordTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.root = self.workspace / "project"
        # Gitフックから実行しても、子プロセスは親のindex・作業ツリー・オブジェクトを使わない。
        test_env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        test_env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        isolated_env = mock.patch.dict(os.environ, test_env, clear=True)
        isolated_env.start()
        self.addCleanup(isolated_env.stop)
        for relative in example.STUDIES["example"].sources:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(example.ROOT / relative, path)

    def reported_trial(self, root, stderr):
        paths = [line.partition("=")[2] for line in stderr.splitlines() if line.startswith("run_dir_relative=")]
        self.assertEqual(len(paths), 1, stderr)
        self.assertTrue(paths[0].isascii(), paths[0])
        relative = Path(paths[0])
        self.assertEqual(relative.parent, example.RUNS)
        return root / relative

    def invoke(self, expected_status="succeeded", root=None):
        root = root or self.root
        process = run_python(str(root / example.SCRIPT), cwd=self.workspace, capture_output=True)
        self.assertEqual(process.returncode, 0 if expected_status == "succeeded" else 1, process.stderr)
        run_dir = self.reported_trial(root, process.stderr)
        state = json.loads((run_dir / "status.json").read_text())
        self.assertEqual((state["status"], state["run_id"]), (expected_status, run_dir.name))
        return run_dir, process

    def restore(self, run_dir, *options):
        script = example.ROOT / "scripts/restore_example.py"
        return run_python(str(script), str(run_dir), *options, cwd=self.workspace, capture_output=True)

    def test_host_is_never_collected_in_trials_or_snapshot_replays(self):
        fictional_host = "fictional-test-host"
        for study_name, study in example.STUDIES.items():
            for relative in study.sources:
                path = self.root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(example.ROOT / relative, path)
            fixture = self.root / study.input
            original = fixture.read_bytes()
            for outcome in ("succeeded", "failed", "interrupted"):
                with self.subTest(study=study_name, outcome=outcome), mock.patch.object(
                        example.platform, "node", return_value=fictional_host) as node, mock.patch.object(
                        example, "git_info", wraps=example.git_info) as provenance:
                    fixture.write_bytes(original + b"\n" if outcome == "failed" else original)
                    if outcome == "interrupted":
                        provenance.side_effect = KeyboardInterrupt("synthetic interruption")
                    runs = self.root / "results" / study_name / "runs"
                    previous = set(runs.iterdir()) if runs.exists() else set()
                    if outcome == "succeeded":
                        example.run(self.root, study_name=study_name)
                    else:
                        error = KeyboardInterrupt if outcome == "interrupted" else ValueError
                        with self.assertRaises(error):
                            example.run(self.root, study_name=study_name)
                    trial, = set(runs.iterdir()) - previous
                    state = json.loads((trial / "status.json").read_bytes())
                    self.assertEqual((state["status"], state["host"]), (outcome, "redacted"))
                    self.assertNotIn(fictional_host, json.dumps(state))
                    if outcome == "succeeded":
                        manifest = json.loads((trial / "manifest.json").read_bytes())
                        self.assertEqual(manifest["python_version"], example.platform.python_version())
                        snapshot = trial / "snapshot"
                        frozen = example.runpy.run_path(str(snapshot / example.SCRIPT))
                        frozen["run"](snapshot, study_name=study_name)
                        replay, = (snapshot / "results" / study_name / "runs").iterdir()
                        replay_state = json.loads((replay / "status.json").read_bytes())
                        self.assertEqual(replay_state["host"], "redacted")
                        self.assertNotIn(fictional_host, json.dumps(manifest) + json.dumps(replay_state))
                    node.assert_not_called()
            fixture.write_bytes(original)

    def test_cli_help_uses_readable_text_for_output_encoding(self):
        scripts = ((self.root / example.SCRIPT, "合成", "clock"),
                   (example.ROOT / "scripts/restore_example.py", "照合", "verify"))
        for script, japanese, english in scripts:
            for encoding, word in (("utf-8", japanese), ("ascii", english)):
                with self.subTest(script=script.name, encoding=encoding):
                    result = subprocess.run([sys.executable, str(script), "--help"], cwd=self.workspace,
                                            env=dict(os.environ, PYTHONIOENCODING=encoding), capture_output=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    help_text = result.stdout.decode(encoding)
                    self.assertIn("--help", help_text)
                    self.assertIn(word, help_text.lower())
                    self.assertNotIn("\\u", help_text)
                    self.assertFalse((self.root / example.RUNS).exists())

    def test_unknown_options_do_not_start_a_trial(self):
        script = self.root / example.SCRIPT
        other = self.workspace / "other"
        invalid = run_python(str(script), "--output-dir", str(other), cwd=self.workspace, capture_output=True)
        self.assertEqual(invalid.returncode, 2, invalid.stderr)
        self.assertIn("--output-dir", invalid.stderr)
        self.assertFalse(other.exists())
        self.assertFalse((self.root / example.RUNS).exists())

    def test_trial_paths_with_japanese_temp_directory(self):
        temporary = self.workspace / "共同研究 一時領域"
        temporary.mkdir()
        project = self.root.rename(temporary / "project")
        for encoding in ("utf-8", "ascii", "cp932"):
            with self.subTest(encoding=encoding), mock.patch.dict(
                    os.environ, {"TMPDIR": str(temporary), "PYTHONIOENCODING": encoding}):
                trial, proc = self.invoke(root=project)
                if encoding == "utf-8":
                    self.assertIn(f"run_dir={trial.resolve()}", proc.stderr.splitlines())
                self.assertEqual((trial / "metrics.csv").read_text(encoding="ascii"), proc.stdout)
                pinned = hashlib.sha256((trial / "manifest.json").read_bytes()).hexdigest()
                restored = self.restore(trial, "--manifest-sha256", pinned)
                self.assertEqual(restored.returncode, 0, restored.stderr)

    def test_archived_inputs_reproduce_result(self):
        run_dir, process = self.invoke()
        table = (run_dir / "metrics.csv").read_bytes()
        self.assertEqual(table.decode(), process.stdout)
        rows = list(csv.DictReader(io.StringIO(process.stdout)))
        self.assertEqual(
            [(r["method"], int(r["evaluation_events"]), float(r["mae_ms"])) for r in rows],
            [("baseline", 4, 41.0), ("corrected", 4, 2.0)],
        )
        manifest = json.loads((run_dir / "manifest.json").read_text())
        self.assertEqual(manifest["run_id"], run_dir.name)
        self.assertEqual(manifest["schema_version"], 6)
        self.assertEqual(manifest["status_sha256"], hashlib.sha256((run_dir / "status.json").read_bytes()).hexdigest())
        self.assertEqual(manifest["plan_version"], "example-clock-offset v1")
        self.assertEqual(manifest["outputs_sha256"]["metrics.csv"], hashlib.sha256(table).hexdigest())
        self.assertIsNone(manifest["git_head"])
        restored = self.workspace / "restored"
        shutil.copytree(run_dir / manifest["snapshot_root"], restored)
        for key, relative in (("inputs_sha256", example.INPUT), ("code_sha256", example.SCRIPT),
                              ("plan_sha256", example.PLAN), ("research_plan_sha256", example.RESEARCH_PLAN)):
            data = (restored / relative).read_bytes()
            self.assertEqual(manifest[key][relative.as_posix()], hashlib.sha256(data).hexdigest())
        shutil.rmtree(self.root)
        reproduced, _ = self.invoke(root=restored)
        self.assertEqual((reproduced / "metrics.csv").read_bytes(), table)

    def test_runs_captured_code_while_live_file_changes(self):
        # 計算したソースの場所を記録し、キャプチャ直後に元ファイルを差し替える。
        live = self.root / example.SCRIPT
        witness = self.workspace / "calculation-source.txt"
        original = live.read_text(encoding="utf-8")
        signature = "def compare(calibration, evaluation):"
        traced = original.replace(
            signature,
            signature + f"\n    Path({str(witness)!r}).write_text(str(Path(__file__).resolve()))",
        )
        self.assertNotEqual(traced, original)
        live.write_text(traced, encoding="utf-8")
        captured = live.read_bytes()
        snapshot_sources = example.snapshot_sources

        def edit_after_capture(root, snapshot, sources):
            returned = snapshot_sources(root, snapshot, sources)
            live.write_text("raise RuntimeError('post-capture revision')\n", encoding="utf-8")
            return returned

        with mock.patch.object(example, "snapshot_sources", side_effect=edit_after_capture):
            example.run(self.root)
        run_dir, = (self.root / example.RUNS).iterdir()
        frozen = run_dir / "snapshot" / example.SCRIPT
        self.assertEqual(frozen.read_bytes(), captured)
        self.assertEqual(Path(witness.read_text()), frozen.resolve())
        self.assertNotEqual(live.read_bytes(), captured)
        self.assertEqual(json.loads((run_dir / "status.json").read_text())["status"], "succeeded")

    def test_restore_checks_entire_trial_before_running_archived_code(self):
        marker = self.workspace / "restore-started"
        live = self.root / example.SCRIPT
        # 復元先のコードを読み込んだ時点で、検証に先行する実行も検出する。
        probe = f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
        live.write_text(probe + live.read_text(encoding="utf-8"), encoding="utf-8")
        run_dir, _ = self.invoke()
        marker.unlink()
        manifest_path = run_dir / "manifest.json"
        pinned = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        checked = self.restore(run_dir, "--verify-only", "--manifest-sha256", pinned)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertFalse(marker.exists())

        # 保存データの意味が同じでも、採用時に固定したmanifestのバイトが変われば停止する。
        original_manifest = manifest_path.read_bytes()
        manifest_path.write_bytes(original_manifest + b"\n")
        for options in ([], ["--verify-only"]):
            with self.subTest(options=options):
                self.assertNotEqual(self.restore(run_dir, "--manifest-sha256", pinned, *options).returncode, 0)
                self.assertFalse(marker.exists())
        manifest_path.write_bytes(original_manifest)
        result = self.restore(run_dir, "--manifest-sha256", pinned)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(marker.exists())
        marker.unlink()

        # 採用時に固定したmanifestが、最終状態ファイルの欠落・書き換えも検出する。
        status_path = run_dir / "status.json"
        original_status = status_path.read_bytes()
        status = json.loads(original_status)
        for field, value in (("finished_at", None), ("host", status["host"] + "-changed")):
            with self.subTest(history_field=field):
                changed = dict(status)
                if value is None:
                    del changed[field]
                else:
                    changed[field] = value
                status_path.write_text(json.dumps(changed), encoding="utf-8")
                for mode in ([], ["--verify-only"]):
                    self.assertNotEqual(self.restore(run_dir, *mode, "--manifest-sha256", pinned).returncode, 0)
                    self.assertFalse(marker.exists())
        status_path.write_bytes(original_status)

        for filename, key, value in (
            ("status.json", "status", "failed"),
            ("status.json", "run_id", "other-trial"),
            ("manifest.json", "run_id", "other-trial"),
        ):
            with self.subTest(file=filename, field=key):
                path = run_dir / filename
                original = path.read_bytes()
                modified = json.loads(original)
                modified[key] = value
                path.write_text(json.dumps(modified), encoding="utf-8")
                self.assertNotEqual(self.restore(run_dir).returncode, 0)
                self.assertFalse(marker.exists())
                path.write_bytes(original)
        for relative in (Path("metrics.csv"), Path("snapshot") / example.INPUT,
                         Path("snapshot") / example.PLAN, Path("snapshot") / example.RESEARCH_PLAN,
                         Path("snapshot") / example.SCRIPT):
            with self.subTest(file=relative):
                path = run_dir / relative
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                for options in ([], ["--verify-only", "--manifest-sha256", pinned]):
                    result = self.restore(run_dir, *options)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("SHA-256 mismatch", result.stderr)
                    self.assertFalse(marker.exists())
                path.write_bytes(original)

    def test_replay_checks_scientific_manifest_fields(self):
        run_dir, _ = self.invoke()
        path = run_dir / "manifest.json"
        original = json.loads(path.read_bytes())
        # CSVが同じでも、研究上の判定とその前提の記録は一致する必要がある。
        for field, value in (("sensor_minus_reference_offset_ms", 400.0), ("evaluation_events", 99),
                             ("calibration_events", 4.0), ("expected_metrics_verified", 1),
                             ("input_version", "unregistered"), ("plan_version", "revised")):
            with self.subTest(field=field):
                path.write_text(json.dumps({**original, field: value}), encoding="utf-8")
                result = self.restore(run_dir)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(field, result.stderr)
        del original["expected_metrics_verified"]
        path.write_text(json.dumps(original), encoding="utf-8")
        self.assertNotEqual(self.restore(run_dir).returncode, 0)

    def test_replay_uses_requested_parent_and_child_temp_directory(self):
        script = self.root / example.SCRIPT
        witness = self.workspace / "replay-paths.json"
        # 計算したプロセスから、実際の作業先と標準ライブラリの一時保存先を観測する。
        with script.open("a", encoding="utf-8") as stream:
            stream.write("\nif __name__ == '__main__':\n"
                         "    import tempfile\n"
                         f"    Path({str(witness)!r}).write_text(json.dumps("
                         "[str(Path.cwd()), tempfile.gettempdir()]), encoding='utf-8')\n")
        trial, _ = self.invoke()
        witness.unlink()
        parent = self.workspace / "指定した 作業領域"
        parent.mkdir()
        missing = self.workspace / "missing"
        with mock.patch.dict(os.environ, {"TMPDIR": str(missing)}):
            self.assertEqual(self.restore(trial, "--verify-only", "--work-dir", missing).returncode, 0)
            for options in ([], ["--work-dir", missing]):
                with self.subTest(options=options):
                    self.assertNotEqual(self.restore(trial, *options).returncode, 0)
                    self.assertFalse(missing.exists())
                    self.assertFalse(witness.exists())
            result = self.restore(trial, "--work-dir", parent.name)
        self.assertEqual(result.returncode, 0, result.stderr)
        cwd, child_temp = map(Path, json.loads(witness.read_bytes()))
        self.assertEqual(cwd.parent, parent)
        self.assertEqual(child_temp, cwd)
        self.assertEqual(list(parent.iterdir()), [])

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_run_records_follow_shared_and_private_creation_permissions(self):
        for mask in (0o002, 0o077):
            with self.subTest(umask=oct(mask)):
                previous = os.umask(mask)
                try:
                    run_dir, _ = self.invoke()
                    ordinary = run_dir / "ordinary.txt"
                    ordinary.touch(mode=0o666)
                finally:
                    os.umask(previous)
                expected = stat.S_IMODE(ordinary.stat().st_mode)
                for filename in ("metrics.csv", "manifest.json", "status.json"):
                    self.assertEqual(stat.S_IMODE((run_dir / filename).stat().st_mode), expected)

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_snapshot_access_is_private_even_when_a_trial_fails(self):
        fixture = self.root / example.INPUT
        fixture.chmod(0o600)
        previous = os.umask(0o022)
        self.addCleanup(os.umask, previous)
        for outcome in ("succeeded", "failed"):
            with self.subTest(outcome=outcome):
                if outcome == "failed":
                    fixture.write_bytes(b"unregistered test input\n")
                run_dir, _ = self.invoke(expected_status=outcome)
                snapshot = run_dir / "snapshot"
                self.assertEqual(stat.S_IMODE(snapshot.stat().st_mode) & 0o077, 0)
                for relative in example.STUDIES["example"].sources:
                    asset = snapshot / relative
                    self.assertEqual(stat.S_IMODE(asset.stat().st_mode) & 0o077, 0)
                    self.assertEqual(asset.read_bytes(), (self.root / relative).read_bytes())

    def check_saved_result(self, stderr):
        trial = self.reported_trial(self.root, stderr)
        metrics = trial / "metrics.csv"
        self.assertTrue(metrics.is_file())
        relative = metrics.relative_to(self.root).as_posix()
        self.assertIn(f"metrics_relative={relative}", stderr.splitlines())
        self.assertEqual(json.loads((trial / "status.json").read_bytes())["status"], "succeeded")
        # 絶対パスの表示も保つ。端末の文字コードによって日本語部分がエスケープされる。
        first = stderr.splitlines()[0]
        self.assertTrue(first.startswith("run_dir="), stderr)
        displayed_dir = first.partition("=")[2]
        self.assertIn(f"saved metrics: {displayed_dir}{os.sep}metrics.csv", stderr)
        return trial

    @unittest.skipUnless(Path("/dev/full").is_char_device(), "requires /dev/full")
    def test_stdout_failure_reports_saved_success_with_and_without_buffering(self):
        for options in ([], ["-u"]):
            with self.subTest(options=options), open("/dev/full", "wb") as output:
                process = run_python(*options, str(self.root / example.SCRIPT), stdout=output, stderr=subprocess.PIPE)
                self.assertEqual(process.returncode, 3, process.stderr)
                self.assertIn("stdout delivery failed", process.stderr)
                trial = self.check_saved_result(process.stderr)
                replay = self.restore(trial)
                self.assertEqual(replay.returncode, 0, replay.stderr)

    @unittest.skipUnless(os.name == "posix", "POSIX pipe and signals")
    def test_signal_during_stdout_exits_with_saved_result_and_without_flushing_again(self):
        # 送信タイミングを計算完了後の実際の標準出力に合わせる。
        probe = """\
import os, runpy, sys
script, method_name, signum = sys.argv[1:]
sys.argv = [script]
def at_output(frame, event, method):
    if event == 'c_call' and getattr(method, '__self__', None) is sys.stdout and method.__name__ == method_name:
        sys.setprofile(None)
        os.kill(os.getpid(), int(signum))
sys.setprofile(at_output)
runpy.run_path(script, run_name='__main__')
"""
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd, "rb"), os.fdopen(write_fd, "wb", buffering=0) as pipe:
            os.set_blocking(write_fd, False)
            for block in (b"x" * 4096, b"x"):
                try:
                    while True:
                        os.write(write_fd, block)
                except BlockingIOError:
                    pass
            os.set_blocking(write_fd, True)
            for options, method in (([], "flush"), (["-u"], "write")):
                for sig in (signal.SIGINT, signal.SIGTERM):
                    with self.subTest(options=options, signal=sig):
                        proc = run_python(*options, "-c", probe, str(self.root / example.SCRIPT),
                                          method, str(int(sig)), stdout=pipe, stderr=subprocess.PIPE,
                                          cwd=self.workspace, timeout=8)
                        self.assertEqual(proc.returncode, 128 + sig, proc.stderr)
                        self.check_saved_result(proc.stderr)
                        self.assertIn(sig.name, proc.stderr)

    def test_failed_run_keeps_previous_success_and_can_retry(self):
        original, _ = self.invoke()
        first_status = (original / "status.json").read_bytes()
        first_metrics = (original / "metrics.csv").read_bytes()
        fixture = self.root / example.INPUT
        data = fixture.read_bytes()
        # 校正の最小値だけを変えた場合にも、変更前と同じ中央値／MAEになる。
        changed = data.replace(b"1037", b"1036")
        fixture.write_bytes(changed)
        failed, process = self.invoke(expected_status="failed")
        self.assertIn("SHA-256 mismatch", process.stderr)
        self.assertFalse((failed / "metrics.csv").exists())
        self.assertFalse((failed / "manifest.json").exists())
        fixture.write_bytes(data)
        retried, _ = self.invoke()
        self.assertEqual(len({original, failed, retried}), 3)
        self.assertEqual((original / "status.json").read_bytes(), first_status)
        self.assertEqual((original / "metrics.csv").read_bytes(), first_metrics)
        self.assertEqual((retried / "metrics.csv").read_bytes(), first_metrics)
        status = json.loads((failed / "status.json").read_bytes())
        self.assertEqual(status["stage"], "evaluate")
        snapshot = failed / status["snapshot_root"]
        for relative in example.STUDIES["example"].sources:
            expected_bytes = changed if relative == example.INPUT else (self.root / relative).read_bytes()
            self.assertEqual((snapshot / relative).read_bytes(), expected_bytes)
            digest = hashlib.sha256(expected_bytes).hexdigest()
            self.assertEqual(status["captured_sha256"][relative.as_posix()], digest)

    def test_failure_during_capture_records_only_available_sources(self):
        (self.root / example.INPUT).unlink()
        failed, _ = self.invoke(expected_status="failed")
        status = json.loads((failed / "status.json").read_bytes())
        self.assertEqual(status["stage"], "snapshot")
        snapshot = failed / status["snapshot_root"]
        self.assertEqual(status["captured_sha256"], {
            path.relative_to(snapshot).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in snapshot.rglob("*") if path.is_file()
        })
        self.assertIn(example.SCRIPT.as_posix(), status["captured_sha256"])
        self.assertNotIn(example.INPUT.as_posix(), status["captured_sha256"])
        self.assertFalse((failed / "metrics.csv").exists())

    @unittest.skipUnless(os.name == "posix", "POSIX signals")
    def test_interrupted_cli_records_signal_and_stage(self):
        path = self.root / example.SCRIPT
        original = path.read_text(encoding="utf-8")
        signature = "def compare(calibration, evaluation):"
        self.assertIn(signature, original)
        for sig in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(signal=sig):
                # 実際のCLIの比較計算中に送る。sleepやタイミングに依存しない。
                path.write_text(original.replace(signature, signature + f"\n    os.kill(os.getpid(), {int(sig)})"),
                                encoding="utf-8")
                proc = run_python(str(path), cwd=self.workspace, capture_output=True)
                self.assertEqual(proc.returncode, 128 + sig, proc.stderr)
                trial = self.reported_trial(self.root, proc.stderr)
                status = json.loads((trial / "status.json").read_bytes())
                self.assertEqual((status["status"], status["stage"]), ("interrupted", "evaluate"))
                self.assertIn(sig.name, status["error"])
                self.assertIn("finished_at", status)
                self.assertFalse((trial / "metrics.csv").exists())
                self.assertNotEqual(self.restore(trial).returncode, 0)

    def test_changed_cutoff_fails_under_original_plan_version(self):
        plan = self.root / example.PLAN
        original = plan.read_text(encoding="utf-8")
        changed = original.replace("補正後MAEは2 ms", "補正後MAEは9 ms")
        self.assertNotEqual(original, changed)
        plan.write_text(changed, encoding="utf-8")
        failed, process = self.invoke(expected_status="failed")
        self.assertIn("plan SHA-256 mismatch", process.stderr)
        self.assertFalse((failed / "manifest.json").exists())
        self.assertFalse((failed / "metrics.csv").exists())

    def test_revised_and_swapped_research_and_experiment_plans(self):
        trial, _ = self.invoke()
        digest = hashlib.sha256((trial / "manifest.json").read_bytes()).hexdigest()
        research = example.RESEARCH_PLAN
        experiment = example.PLAN
        archive = trial / "snapshot"
        originals = {path: (archive / path).read_bytes() for path in (research, experiment)}
        for path in originals:
            (self.root / path).write_bytes(originals[path] + b"\n# revised after selection\n")
        failed, process = self.invoke(expected_status="failed")
        self.assertIn("research plan SHA-256 mismatch", process.stderr)
        self.assertNotEqual(failed.name, trial.name)

        # 現行計画を読まず当初版だけで復元でき、どちらの原文を混同しても照合に失敗する。
        pinned = ["--manifest-sha256", digest]
        result = self.restore(trial, *pinned)
        self.assertEqual(result.returncode, 0, result.stderr)
        for path, other in ((research, experiment), (experiment, research)):
            for wrong in ((self.root / path).read_bytes(), originals[other]):
                with self.subTest(role=path, other_role=(wrong == originals[other])):
                    (archive / path).write_bytes(wrong)
                    result = self.restore(trial, *pinned, "--verify-only")
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(f"SHA-256 mismatch: {path.as_posix()}", result.stderr)
                    (archive / path).write_bytes(originals[path])
        self.assertEqual(self.restore(trial, *pinned, "--verify-only").returncode, 0)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def commit_fixture(self):
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.git("add", "-f", "--", *example.STUDIES["example"].sources)
        self.git("-c", "user.name=Example", "-c", "user.email=example@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "Fixture")

    @unittest.skipUnless(shutil.which("git"), "Git is optional")
    def test_fresh_clone_keeps_register_and_fixture_under_global_ignores(self):
        shutil.copyfile(example.ROOT / ".gitignore", self.root / ".gitignore")
        register = Path("data/README.md")
        (self.root / register).parent.mkdir()
        shutil.copyfile(example.ROOT / register, self.root / register)
        # The sample adoption ledger and the archived inputs must survive the first git add.
        shared = ("experiments/adoptions.tsv", "tests/fixtures/catalog_years.csv",
                  "experiments/evidence/study/trial/metrics.csv", "experiments/evidence/study/trial/status.json")
        for name in shared:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"shared example\n")
        private_files = ("local-data.csv", "data/raw/input.bin", "data/processed/result.bin", "data/notes.txt")
        for name in private_files:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"local test data\n")
        excludes = self.workspace / "ignored-files"
        excludes.write_text("*.csv\n*.tsv\n*.json\ndata/\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(self.workspace / "gitconfig")}):
            self.git("init", "-q")
            self.git("config", "--global", "core.excludesFile", excludes)
            self.git("add", ".")
            self.git("-c", "user.name=Example", "-c", "user.email=example@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "-qm", "First commit")
            clone = self.workspace / "clone"
            self.git("clone", "-q", str(self.root), str(clone))
            self.assertTrue((clone / register).is_file(), "data register missing in the clone")
            self.assertEqual((clone / register).read_bytes(), (self.root / register).read_bytes())
            for name in shared:
                self.assertEqual((clone / name).read_bytes(), (self.root / name).read_bytes())
            for name in private_files:
                self.assertFalse((clone / name).exists(), name)
            self.invoke(root=clone)

    @unittest.skipUnless(shutil.which("git"), "Git is optional")
    def test_git_provenance_for_uncommitted_experiment_code(self):
        self.commit_fixture()
        script = self.root / example.SCRIPT
        clean_run, _ = self.invoke()
        clean = json.loads((clean_run / "manifest.json").read_text())
        self.assertEqual(clean["git_head"], self.git("rev-parse", "HEAD"))
        self.assertFalse(clean["git_source_dirty"])
        with script.open("a", encoding="utf-8") as stream:
            stream.write("\n# local experiment revision\n")
        dirty_run, _ = self.invoke()
        manifest = json.loads((dirty_run / "manifest.json").read_text())
        self.assertEqual(manifest["git_head"], clean["git_head"])
        self.assertTrue(manifest["git_source_dirty"])
        self.assertNotEqual(manifest["code_sha256"], clean["code_sha256"])
        self.assertEqual((dirty_run / "snapshot" / example.SCRIPT).read_bytes(), script.read_bytes())

    @unittest.skipUnless(shutil.which("git"), "Git is optional")
    def test_git_provenance_uses_experiment_repository_despite_foreign_environment(self):
        standalone = self.workspace / "standalone"
        shutil.copytree(self.root, standalone)
        self.commit_fixture()
        head = self.git("rev-parse", "HEAD")
        foreign = self.workspace / "other-repo"
        self.git("clone", "-q", self.root, foreign)
        self.git("-C", foreign, "-c", "user.name=Example", "-c", "user.email=example@example.invalid",
                 "commit", "--allow-empty", "-qm", "Separate repository history")
        self.assertNotEqual(self.git("-C", foreign, "rev-parse", "HEAD"), head)
        linked = self.workspace / "linked"
        self.git("worktree", "add", "-q", "--detach", linked, head)

        git_dir = {"GIT_DIR": str(foreign / ".git")}
        hook_env = dict(git_dir, GIT_WORK_TREE=str(foreign), GIT_COMMON_DIR=str(foreign / ".git"),
                        GIT_OBJECT_DIRECTORY=str(foreign / ".git/objects"))
        for root, env, expected in ((self.root, git_dir, (head, False)),
                                    (linked, hook_env, (head, False)),
                                    (standalone, git_dir, (None, None))):
            with self.subTest(root=root.name), mock.patch.dict(os.environ, env):
                trial, _ = self.invoke(root=root)
                record = json.loads((trial / "manifest.json").read_bytes())
                self.assertEqual((record["git_head"], record["git_source_dirty"]), expected)

    @unittest.skipUnless(shutil.which("git"), "Git is optional")
    def test_git_provenance_uses_the_captured_revision(self):
        self.commit_fixture()
        live = self.root / example.SCRIPT
        original = live.read_bytes()
        changed = original + b"\n# revision during capture\n"
        snapshot_sources = example.snapshot_sources

        def edit_during_capture(root, snapshot, sources):
            live.write_bytes(changed)
            try:
                return snapshot_sources(root, snapshot, sources)
            finally:
                live.write_bytes(original)

        with mock.patch.object(example, "snapshot_sources", side_effect=edit_during_capture):
            example.run(self.root)
        trial, = (self.root / example.RUNS).iterdir()
        manifest = json.loads((trial / "manifest.json").read_bytes())
        self.assertEqual(manifest["git_head"], self.git("rev-parse", "HEAD"))
        self.assertIs(manifest["git_source_dirty"], True)
        self.assertEqual((trial / "snapshot" / example.SCRIPT).read_bytes(), changed)
        self.assertEqual(self.git("status", "--porcelain", "--", example.SCRIPT.as_posix()), "")

    @unittest.skipUnless(shutil.which("git"), "Git is optional")
    def test_git_provenance_counts_checkout_line_ending_changes(self):
        # Git正規化後は同一でも、保存されたCRLFバイトはコミットのLFバイトと異なる。
        script = self.root / example.SCRIPT
        (self.root / ".gitattributes").write_text("scripts/run_example.py text eol=crlf\n", encoding="ascii")
        crlf = script.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        script.write_bytes(crlf)
        self.commit_fixture()
        self.assertEqual(self.git("status", "--porcelain", "--", example.SCRIPT.as_posix()), "")
        trial, _ = self.invoke()
        manifest = json.loads((trial / "manifest.json").read_bytes())
        self.assertEqual(manifest["git_head"], self.git("rev-parse", "HEAD"))
        self.assertIs(manifest["git_source_dirty"], True)
        self.assertEqual((trial / "snapshot" / example.SCRIPT).read_bytes(), crlf)
