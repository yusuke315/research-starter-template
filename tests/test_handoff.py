"""配布済みの採用台帳と保存試行を、作業用コピーで照合する。"""

import csv
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class HandoffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.copy = Path(temp.name) / "recipient"
        self.ledger = self.copy / "experiments/adoptions.tsv"
        self.ledger.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / "experiments/adoptions.tsv", self.ledger)
        (self.copy / "scripts").mkdir()
        for name in ("restore_example.py", "check_handoff.py"):
            shutil.copyfile(ROOT / "scripts" / name, self.copy / "scripts" / name)
        with self.ledger.open(encoding="utf-8", newline="") as stream:
            self.rows = list(csv.DictReader(stream, delimiter="\t"))
        for row in self.rows:
            trial = Path("experiments/evidence") / row["experiment_id"] / row["run_id"]
            shutil.copytree(ROOT / trial, self.copy / trial)

    def check(self, *options):
        return subprocess.run([sys.executable, "scripts/check_handoff.py", *options],
                              cwd=self.copy, capture_output=True, text=True)

    def test_replay_from_adopted_files_alone(self):
        # 受取先に作業中の計画・解析コード・入力を置かずに再生成する。
        proc = self.check()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.count("reproduced; within_limit=True"), 2)
        self.assertIn("corrected,4,2.0", proc.stdout)
        self.assertIn("8,2,25.0", proc.stdout)

    def test_wrong_original_in_each_study_and_role(self):
        for row in self.rows:
            snapshot = self.copy / "experiments/evidence" / row["experiment_id"] / row["run_id"] / "snapshot"
            for role, other in (("research_plan", "experiment_plan"), ("experiment_plan", "research_plan")):
                path = snapshot / row[role]
                original = path.read_bytes()
                for source in (ROOT / row[role].replace("-v1.md", "-v2.md"), snapshot / row[other]):
                    with self.subTest(study=row["experiment_id"], role=role, substitute=source.name):
                        path.write_bytes(source.read_bytes())
                        try:
                            proc = self.check("--verify-only")
                            self.assertEqual(proc.returncode, 1, proc.stderr)
                            self.assertIn("SHA-256 mismatch: " + row[role], proc.stderr)
                        finally:
                            path.write_bytes(original)
        normal = self.check("--verify-only")
        self.assertEqual(normal.returncode, 0, normal.stderr)
        self.assertEqual(normal.stdout.count("verified; within_limit=True"), 2)

    def test_requires_manifest_digest_in_every_adoption_row(self):
        # DictReader supplies None when a short row ends before the final column.
        fields = [key for key in self.rows[0] if key != "manifest_sha256"] + ["manifest_sha256"]
        for tail in ([], [""], ["1234"]):
            with self.subTest(tail=tail):
                with self.ledger.open("w", encoding="utf-8", newline="") as stream:
                    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
                    writer.writerow(fields)
                    for row in self.rows:
                        writer.writerow([row[key] for key in fields[:-1]] + tail)
                proc = self.check("--verify-only")
                self.assertEqual(proc.returncode, 1)
                self.assertIn("manifest_sha256", proc.stderr)

    def test_wrong_adoption_record(self):
        original = self.ledger.read_text(encoding="utf-8")
        for field in ("manifest_sha256", "experiment_plan_sha256", "research_plan_sha256"):
            with self.subTest(field=field):
                self.ledger.write_text(original.replace(self.rows[0][field], "0" * 64), encoding="utf-8")
                proc = self.check("--verify-only")
                self.assertEqual(proc.returncode, 1, proc.stderr)
                self.assertIn("manifest", proc.stderr)


if __name__ == "__main__":
    unittest.main()
