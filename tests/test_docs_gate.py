"""test ระดับ main() ของ scripts/check-doc-change.py และ scripts/check-id-links.py ยืนยัน exit code
ต้องมี PyYAML (scripts/requirements-docs-gate.txt) เพราะ check-doc-change.py อ่าน feature map ด้วย yaml.safe_load"""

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
FIXTURES = Path(__file__).resolve().parent / "fixtures"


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
      - install.sh # หมายเหตุท้ายบรรทัด
      # comment กลางรายการ
      - skills/
    scenarios:
      - name: ติดตั้งได้
        description: CF-01 ติดตั้งแล้วได้ link
        critical: true
"""
REASON_TEXT = "แก้แค่คำสะกดผิดในข้อความ error ของตัวติดตั้ง พฤติกรรมไม่เปลี่ยน"
REASON = f"## เหตุผลที่ไม่แก้เอกสาร\n{REASON_TEXT}\n"
HEADING = "## เหตุผลที่ไม่แก้เอกสาร"


def run(main, argv, env) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(argv, env)
    return code, out.getvalue()


class Repo:
    """repo ชั่วคราวที่มี install.sh, skills/ และ feature map"""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.write("feature-map/app.yaml", FEATURE_MAP)
        self.write("install.sh", "echo install\n")
        self.write("skills/old/x/SKILL.md", "# x\n")
        self.write("docs/README.md", "# docs\n")
        self.write("README.md", "# repo\n")
        self.git("init", "-q")
        self.commit("base")

    def write(self, path: str, text: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.test", *args],
            check=True, capture_output=True, text=True,
        ).stdout.strip()

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-qm", message, "--allow-empty")
        return self.git("rev-parse", "HEAD")


class DocChangeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()
        self.root = self.repo.root

    def tearDown(self) -> None:
        self.repo.tmp.cleanup()

    def gate(self, files: list[str], body: str = "") -> tuple[int, str]:
        listing = self.root / ".git" / "changed.txt"
        listing.write_text("\n".join(files), encoding="utf-8")
        return run(doc_change.main, ["--root", str(self.root), "--files", str(listing)], {"PR_BODY": body})

    def diff(self, base: str, body: str = "") -> tuple[int, str]:
        argv = ["--root", str(self.root), "--base", base, "--head", "HEAD"]
        return run(doc_change.main, argv, {"PR_BODY": body})

    # ไฟล์ที่นับเป็นโค้ดและเอกสาร
    def test_code_without_docs_fails(self) -> None:
        code, out = self.gate(["skills/old/x/SKILL.md"])
        self.assertEqual(code, 1)
        self.assertIn("skills/old/x/SKILL.md", out)

    def test_code_with_doc_md_passes(self) -> None:
        self.assertEqual(self.gate(["install.sh", "docs/reference/tests.md"])[0], 0)

    def test_code_with_feature_map_passes(self) -> None:
        self.assertEqual(self.gate(["install.sh", "feature-map/app.yaml"])[0], 0)

    def test_non_markdown_in_docs_does_not_count(self) -> None:
        self.assertEqual(self.gate(["install.sh", "docs/image.png"])[0], 1)

    def test_docs_history_does_not_count(self) -> None:
        self.assertEqual(self.gate(["install.sh", "docs/history/old.md"])[0], 1)

    def test_nested_feature_map_file_does_not_count(self) -> None:
        self.assertEqual(self.gate(["install.sh", "feature-map/notes/x.yaml"])[0], 1)

    def test_no_code_passes(self) -> None:
        self.assertEqual(self.gate(["README.md", "installer.sh"])[0], 0)

    # หัวข้อเหตุผล
    def test_reason_passes(self) -> None:
        self.assertEqual(self.gate(["install.sh"], REASON)[0], 0)

    def test_checked_checkbox_counts(self) -> None:
        self.assertEqual(self.gate(["install.sh"], f"{HEADING}\n- [x] {REASON_TEXT}\n")[0], 0)

    def test_reason_bypasses_fail(self) -> None:
        bodies = {
            "เหตุผลใน fence": f"{HEADING}\n```\n{REASON_TEXT}\n```\n",
            "เหตุผลใน ~~~ ที่ไม่ปิด": f"{HEADING}\n~~~\n{REASON_TEXT}\n",
            "``` ปิดด้วย ~~~ ไม่ได้": f"{HEADING}\n```\nx\n~~~\n{REASON_TEXT}\n",
            "fence ยาวปิดด้วยตัวสั้นไม่ได้": f"{HEADING}\n````\nx\n```\n{REASON_TEXT}\n",
            "หัวข้อใน fence": f"```\n{REASON}```\n",
            "หัวข้อใน comment": f"<!--\n{REASON}-->\n",
            "หัวข้อใน comment ที่ไม่ปิด": f"<!--\n{REASON}",
            "เหตุผลใน comment": f"{HEADING}\n<!-- {REASON_TEXT} -->\n",
            "เหตุผลเป็น indented code": f"{HEADING}\n\n    {REASON_TEXT}\n",
            "เหตุผลขึ้นต้นด้วย tab": f"{HEADING}\n\t{REASON_TEXT}\n",
            "checkbox ที่ไม่ติ๊ก": f"{HEADING}\n- [ ] {REASON_TEXT}\n",
            "checkbox มีเลขที่ไม่ติ๊ก": f"{HEADING}\n1. [ ] {REASON_TEXT}\n",
            "ตัวเลขล้วน": f"{HEADING}\n" + "1234567890 " * 6 + "\n",
            "URL ล้วน": f"{HEADING}\nhttps://github.com/dobybot/dev-support/pull/123456789abcdefghijk\n",
            "ปลายทางของ link": f"{HEADING}\n[x](https://example.test/abcdefghijklmnopqrstuvwxyz0123456789)\n",
            "inline code": f"{HEADING}\n`{REASON_TEXT}`\n",
            "ตัวเดียวซ้ำ": f"{HEADING}\n" + "ก" * 80 + "\n",
            "เครื่องหมายล้วน": f"{HEADING}\n" + "- . , ! ? " * 20 + "\n",
            "สระและวรรณยุกต์ล้วน": f"{HEADING}\n" + "ิ่ ื้ ั๊ ุ" * 20 + "\n",
            "หัวข้อระดับอื่น": REASON.replace("## ", "### "),
            "ชื่อหัวข้ออื่น": REASON.replace("เหตุผลที่ไม่แก้เอกสาร", "หมายเหตุ"),
            "เหตุผลอยู่ใต้หัวข้อย่อย": f"{HEADING}\n### รายละเอียด\n{REASON_TEXT}\n",
            "หัวข้อเป็น tag HTML": f"<h2>เหตุผลที่ไม่แก้เอกสาร</h2>\n{REASON_TEXT}\n",
        }
        for name, body in bodies.items():
            with self.subTest(name):
                self.assertEqual(self.gate(["install.sh"], body)[0], 1, body)

    def test_reason_stops_at_next_heading(self) -> None:
        body = f"{HEADING}\nสั้น\n## หลักฐาน\n{REASON_TEXT}\n"
        self.assertEqual(self.gate(["install.sh"], body)[0], 1)

    def test_real_pr_body(self) -> None:
        for name in ("pr-body-52.txt", "pr-body-54.txt"):
            real = (FIXTURES / name).read_text(encoding="utf-8")
            with self.subTest(name):
                self.assertEqual(self.gate(["install.sh"], real)[0], 1)
                self.assertEqual(self.gate(["install.sh"], real + "\n" + REASON)[0], 0)
                self.assertEqual(self.gate(["install.sh"], f"{REASON}\n{real}")[0], 0)
                self.assertEqual(self.gate(["install.sh"], f"{real}\n```\n{REASON}```\n")[0], 1)
                self.assertEqual(self.gate(["install.sh"], f"{real}\n<!--\n{REASON}-->\n")[0], 1)

    # feature map
    def assert_config_error(self, text: str, name: str = "app.yaml") -> None:
        self.repo.write(f"feature-map/{name}", text)
        self.repo.commit("feature map")
        code, out = self.gate(["README.md"])
        self.assertEqual(code, 2, out)
        self.assertIn(f"feature-map/{name}", out)

    def test_yaml_comments_are_read(self) -> None:
        self.assertEqual(self.gate(["install.sh"])[0], 1)
        self.assertEqual(self.gate(["skills/old/x/SKILL.md"])[0], 1)

    def test_broken_yaml_exits_2(self) -> None:
        self.assert_config_error("feature: x\ncapabilities: [\n")

    def test_broken_yml_exits_2(self) -> None:
        self.assert_config_error("capabilities:\n  - code: [\n", "extra.yml")

    def test_bad_structure_exits_2(self) -> None:
        cases = {
            "ไม่มี capabilities": "feature: x\n",
            "capabilities ว่าง": "capabilities: []\n",
            "capabilities ไม่ใช่ list": "capabilities: {a: 1}\n",
            "capability ไม่ใช่ mapping": "capabilities:\n  - install.sh\n",
            "ไม่มี code": "capabilities:\n  - key: A\n    name: a\n",
            "code ว่าง": "capabilities:\n  - key: A\n    code: []\n",
            "code ไม่ใช่ list": "capabilities:\n  - key: A\n    code: install.sh\n",
            "entry ไม่ใช่ string": "capabilities:\n  - key: A\n    code: [{a: 1}]\n",
            "ไฟล์ว่าง": "",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assert_config_error(text)

    def test_bad_paths_exit_2(self) -> None:
        for entry in ("missing.sh", "skills/*", "skills/**/SKILL.md", "./install.sh", "skills//old",
                      "skills/../install.sh", "/install.sh", "skills\\old", "skills/old/x/SKILL.md/"):
            with self.subTest(entry):
                self.assert_config_error(f"capabilities:\n  - key: A\n    code: [{entry!r}]\n")

    def test_directory_without_slash_is_folder(self) -> None:
        self.repo.write("feature-map/app.yaml", "capabilities:\n  - key: A\n    code: [skills]\n")
        self.repo.commit("feature map")
        self.assertEqual(self.gate(["skills/old/x/SKILL.md"])[0], 1)
        self.assertEqual(self.gate(["skillset/a.md"])[0], 0)

    def test_missing_feature_map_exits_2(self) -> None:
        self.repo.git("rm", "-q", "feature-map/app.yaml")
        self.assertEqual(self.gate(["install.sh"])[0], 2)

    # git diff
    def test_git_diff_mode(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        self.repo.commit("code")
        self.assertEqual(self.diff(base)[0], 1)
        self.assertEqual(self.diff(base, REASON)[0], 0)

    def test_non_ascii_path_is_matched(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("skills/old/ทดสอบ/SKILL.md", "# ไทย\n")
        self.repo.commit("thai")
        code, out = self.diff(base)
        self.assertEqual(code, 1)
        self.assertIn("skills/old/ทดสอบ/SKILL.md", out)

    def test_rename_out_of_code_counts_old_path(self) -> None:
        self.repo.write("skills/old/x/helper.md", "helper\n")
        base = self.repo.commit("helper")
        self.repo.git("mv", "skills/old/x/helper.md", "notes.md")
        self.repo.commit("move")
        code, out = self.diff(base)
        self.assertEqual(code, 1)
        self.assertIn("skills/old/x/helper.md", out)

    def test_rename_of_listed_file_fails(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.git("mv", "install.sh", "tests-install.sh")
        self.repo.commit("move")
        self.assertNotEqual(self.diff(base)[0], 0)

    def test_bad_git_ref_exits_2(self) -> None:
        self.assertEqual(self.diff("nope")[0], 2)


class IdLinksTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = Repo()
        self.root = self.repo.root
        self.repo.write("docs/baseline/critical-flows.md", "### CF-01 ติดตั้ง\n### CF-02 อัปเดต\n")
        self.repo.write("tests/install.sh", "# CF-01\n")
        self.repo.write("tests/update.sh", "# CF-02\n")
        self.repo.write(
            "feature-map/app.yaml",
            FEATURE_MAP + "      - name: อัปเดตได้\n        description: CF-02 อัปเดต\n        critical: true\n",
        )
        self.base = self.repo.commit("ids")

    def tearDown(self) -> None:
        self.repo.tmp.cleanup()

    def check(self, base: str | None = None, body: str = "") -> tuple[int, str]:
        self.repo.git("add", "-A")
        argv = ["--root", str(self.root)] + (["--base", base] if base else [])
        return run(id_links.main, argv, {"PR_BODY": body})

    def test_linked_passes(self) -> None:
        self.assertEqual(self.check(self.base)[0], 0)

    def test_untagged_test_fails(self) -> None:
        self.repo.write("tests/install.sh", "echo\n")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("CF-01 ไม่มี test", out)

    def test_fixture_is_not_a_test(self) -> None:
        self.repo.write("tests/install.sh", "echo\n")
        self.repo.write("tests/fixtures/body.txt", "CF-01\n")
        self.assertEqual(self.check()[0], 1)

    def test_listed_gap_passes_without_base(self) -> None:
        self.repo.write("tests/install.sh", "echo\n")
        self.repo.write("scripts/id-link-gaps.txt", "CF-01 ยังไม่มี test\n")
        self.assertEqual(self.check()[0], 0)

    def test_new_gap_against_base_fails(self) -> None:
        self.repo.git("rm", "-q", "tests/update.sh")
        self.repo.write("scripts/id-link-gaps.txt", "CF-02 ลบ test ชั่วคราว\n")
        code, out = self.check(self.base)
        self.assertEqual(code, 1)
        self.assertIn("เพิ่ม CF-02", out)

    def test_new_gap_with_reason_passes(self) -> None:
        self.repo.git("rm", "-q", "tests/update.sh")
        self.repo.write("scripts/id-link-gaps.txt", "CF-02 ลบ test ชั่วคราว\n")
        body = "## เหตุผลที่เพิ่มช่องว่างของ CF\ntest ของการอัปเดตพังเพราะ API ภายนอกเปลี่ยน จะเขียนใหม่ใน ticket ถัดไป\n"
        self.assertEqual(self.check(self.base, body)[0], 0)
        self.assertEqual(self.check(self.base, REASON)[0], 1)

    def test_existing_gap_against_base_passes(self) -> None:
        self.repo.git("rm", "-q", "tests/update.sh")
        self.repo.write("scripts/id-link-gaps.txt", "CF-02 ลบ test ชั่วคราว\n")
        base = self.repo.commit("gap")
        self.assertEqual(self.check(base)[0], 0)

    def test_unknown_base_fails(self) -> None:
        self.assertEqual(self.check("0" * 40)[0], 1)

    def test_gap_already_linked_fails(self) -> None:
        self.repo.write("scripts/id-link-gaps.txt", "CF-01 ยังไม่มี test\n")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("ลบออกจาก", out)

    def test_unknown_id_fails(self) -> None:
        self.repo.write("tests/other.sh", "# CF-09\n")
        self.assertEqual(self.check()[0], 1)


if __name__ == "__main__":
    unittest.main()
