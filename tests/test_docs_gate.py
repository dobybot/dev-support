"""test ระดับ main() ของ scripts/check-doc-change.py และ scripts/check-id-links.py ยืนยัน exit code"""

from __future__ import annotations

import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclass ต้องหา module ของตัวเองเจอ
    spec.loader.exec_module(module)
    return module


doc_change = load("check-doc-change")
id_links = load("check-id-links")

FEATURE_MAP = """feature: ตัวอย่าง
capabilities:
  - key: INSTALL
    name: ติดตั้ง
    code:
      - install.sh
      - skills/
    scenarios:
      - name: ติดตั้งได้
        description: CF-01 ติดตั้งแล้วได้ link
        critical: true
"""
REASON = "## เหตุผลที่ไม่แก้เอกสาร\nแก้แค่คำสะกดผิดในข้อความ error ของตัวติดตั้ง พฤติกรรมไม่เปลี่ยน\n"


def run(main, argv, env=None) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(argv, env) if env is not None else main(argv)
    return code, out.getvalue()


class DocChangeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "feature-map").mkdir()
        (self.root / "feature-map" / "app.yaml").write_text(FEATURE_MAP, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def gate(self, files: list[str], body: str = "") -> tuple[int, str]:
        listing = self.root / "changed.txt"
        listing.write_text("\n".join(files), encoding="utf-8")
        return run(doc_change.main, ["--root", str(self.root), "--files", str(listing)], {"PR_BODY": body})

    def test_code_without_docs_fails(self) -> None:
        code, out = self.gate(["skills/old/x/SKILL.md"])
        self.assertEqual(code, 1)
        self.assertIn("skills/old/x/SKILL.md", out)

    def test_code_with_docs_passes(self) -> None:
        self.assertEqual(self.gate(["install.sh", "docs/reference/tests.md"])[0], 0)

    def test_code_with_feature_map_passes(self) -> None:
        self.assertEqual(self.gate(["install.sh", "feature-map/app.yaml"])[0], 0)

    def test_no_code_passes(self) -> None:
        self.assertEqual(self.gate(["README.md", "installer.sh"])[0], 0)

    def test_reason_passes(self) -> None:
        self.assertEqual(self.gate(["install.sh"], REASON)[0], 0)

    def test_reason_inside_fence_fails(self) -> None:
        body = "## เหตุผลที่ไม่แก้เอกสาร\n```\nแก้แค่คำสะกดผิดในข้อความ error ของตัวติดตั้ง พฤติกรรมไม่เปลี่ยน\n```\n"
        self.assertEqual(self.gate(["install.sh"], body)[0], 1)

    def test_repeated_characters_fail(self) -> None:
        body = "## เหตุผลที่ไม่แก้เอกสาร\n" + "ก" * 80 + "\n"
        code, out = self.gate(["install.sh"], body)
        self.assertEqual(code, 1)
        self.assertIn("ไม่ซ้ำ", out)

    def test_punctuation_does_not_count(self) -> None:
        body = "## เหตุผลที่ไม่แก้เอกสาร\n" + "- . , ! ? " * 20 + "\n"
        self.assertEqual(self.gate(["install.sh"], body)[0], 1)

    def test_reason_under_other_heading_fails(self) -> None:
        body = REASON.replace("เหตุผลที่ไม่แก้เอกสาร", "หมายเหตุ")
        self.assertEqual(self.gate(["install.sh"], body)[0], 1)

    def test_unreadable_feature_map_exits_2_with_name(self) -> None:
        (self.root / "feature-map" / "broken.yaml").write_text("feature: x\n\tcapabilities: [\n", encoding="utf-8")
        code, out = self.gate(["README.md"])
        self.assertEqual(code, 2)
        self.assertIn("feature-map/broken.yaml", out)

    def test_capability_without_code_exits_2(self) -> None:
        (self.root / "feature-map" / "app.yaml").write_text(
            FEATURE_MAP + "  - key: EMPTY\n    name: ไม่มีโค้ด\n    scenarios: []\n", encoding="utf-8"
        )
        code, out = self.gate(["install.sh", "docs/x.md"])
        self.assertEqual(code, 2)
        self.assertIn("feature-map/app.yaml", out)

    def test_missing_feature_map_exits_2(self) -> None:
        (self.root / "feature-map" / "app.yaml").unlink()
        self.assertEqual(self.gate(["install.sh"])[0], 2)

    def test_git_diff_mode(self) -> None:
        git = ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.test"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", "base"], check=True)
        base = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        (self.root / "install.sh").write_text("echo hi\n", encoding="utf-8")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", "code"], check=True)
        argv = ["--root", str(self.root), "--base", base, "--head", "HEAD"]
        self.assertEqual(run(doc_change.main, argv, {"PR_BODY": ""})[0], 1)
        self.assertEqual(run(doc_change.main, argv, {"PR_BODY": REASON})[0], 0)

    def test_bad_git_ref_exits_2(self) -> None:
        subprocess.run(["git", "-C", str(self.root), "init", "-q"], check=True)
        argv = ["--root", str(self.root), "--base", "nope", "--head", "HEAD"]
        self.assertEqual(run(doc_change.main, argv, {"PR_BODY": ""})[0], 2)


class IdLinksTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for folder in ("docs/baseline", "feature-map", "tests", "scripts"):
            (self.root / folder).mkdir(parents=True)
        (self.root / "docs/baseline/critical-flows.md").write_text("### CF-01 ติดตั้ง\n", encoding="utf-8")
        (self.root / "feature-map/app.yaml").write_text(FEATURE_MAP, encoding="utf-8")
        (self.root / "tests/install.sh").write_text("# CF-01\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def check(self) -> tuple[int, str]:
        subprocess.run(["git", "-C", str(self.root), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True)
        return run(id_links.main, ["--root", str(self.root)])

    def test_linked_passes(self) -> None:
        self.assertEqual(self.check()[0], 0)

    def test_untagged_test_fails(self) -> None:
        (self.root / "tests/install.sh").write_text("echo\n", encoding="utf-8")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("CF-01 ไม่มี test", out)

    def test_listed_gap_passes(self) -> None:
        (self.root / "tests/install.sh").write_text("echo\n", encoding="utf-8")
        (self.root / "scripts/id-link-gaps.txt").write_text("CF-01 ยังไม่มี test\n", encoding="utf-8")
        self.assertEqual(self.check()[0], 0)

    def test_gap_already_linked_fails(self) -> None:
        (self.root / "scripts/id-link-gaps.txt").write_text("CF-01 ยังไม่มี test\n", encoding="utf-8")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("ลบออกจาก", out)

    def test_unknown_id_fails(self) -> None:
        (self.root / "tests/other.sh").write_text("# CF-09\n", encoding="utf-8")
        self.assertEqual(self.check()[0], 1)


if __name__ == "__main__":
    unittest.main()
