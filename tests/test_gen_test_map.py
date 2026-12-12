"""test ของ scripts/gen-test-map.py ที่ระดับ main() ยืนยัน exit code (ต้องมี PyYAML)"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("gen_test_map", REPO / "scripts" / "gen-test-map.py")
gen = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gen
spec.loader.exec_module(gen)

FLOW = "CF" + "-01"  # ประกอบตอนรัน ไม่ให้ไฟล์นี้นับเป็น test ของ CF ใน check-id-links.py
DOC = f"---\nstatus: reference\n---\n\n# test\n\n{gen.START}\n{gen.END}\n"
FEATURE_MAP = f"""feature: ติดตั้ง
capabilities:
  - key: INSTALL
    name: ติดตั้ง skill
    code: [install.sh]
    scenarios:
      - name: เลือก skill แล้วได้ link
        description: {FLOW} ลง link
        tests: ["tests/install.sh", "tests/test_install.py"]
      - name: กรณีลับที่ยังไม่มี test
        description: ไม่มี test
        tests: []
"""
SHELL_TEST = "#!/usr/bin/env bash\nset -e\necho ok\necho \"PASS: install links skills\"\n"
PY_TEST = (
    "import unittest\n\n\nclass InstallTest(unittest.TestCase):\n"
    "    def test_links_skill(self):\n        pass\n\n"
    "    def test_token_is_not_logged(self):\n        pass\n\n"
    "    def helper(self):\n        pass\n"
)


def run(argv: list[str]) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = gen.main(argv)
    return code, out.getvalue()


class GenTestMapTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.git("init", "-q")
        self.write("feature-map/app.yaml", FEATURE_MAP)
        self.write("tests/install.sh", SHELL_TEST)
        self.write("tests/test_install.py", PY_TEST)
        self.write("tests/test_unbound.py", "def test_x():\n    pass\n")
        self.write("docs/reference/test-map.md", DOC)
        self.git("add", "-A")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, path: str, text: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def doc(self) -> str:
        return (self.root / "docs/reference/test-map.md").read_text(encoding="utf-8")

    def gen(self, *extra: str) -> tuple[int, str]:
        return run(["--root", str(self.root), *extra])

    def test_write_then_check_passes_and_is_stable(self) -> None:
        self.assertEqual(self.gen("--write")[0], 0)
        first = self.doc()
        self.assertEqual(self.gen()[0], 0)
        self.assertEqual(self.gen("--write")[0], 0)
        self.assertEqual(self.doc(), first)

    def test_cases_and_locations(self) -> None:
        self.gen("--write")
        doc = self.doc()
        self.assertIn(f"| `เลือก skill แล้วได้ link` | {FLOW} | `tests/install.sh` | `bash tests/install.sh` |", doc)
        self.assertIn("| `install links skills` | `tests/install.sh:4` |", doc)
        self.assertIn("| `InstallTest.test_links_skill` | `tests/test_install.py:5` |", doc)
        self.assertNotIn("helper", doc)

    def test_sensitive_case_names_show_location_only(self) -> None:
        self.gen("--write")
        doc = self.doc()
        self.assertNotIn("test_token_is_not_logged", doc)
        self.assertIn("| แสดงเฉพาะตำแหน่ง | `tests/test_install.py:8` |", doc)

    def test_untested_scenarios_and_unbound_files_are_counts_only(self) -> None:
        self.gen("--write")
        doc = self.doc()
        self.assertNotIn("กรณีลับที่ยังไม่มี test", doc)
        self.assertIn("scenario ที่ยังไม่มี test: 1", doc)
        self.assertNotIn("test_unbound.py", doc)
        self.assertIn("มี 1 ไฟล์ test ที่ไม่มี scenario", doc)

    def test_stale_table_fails(self) -> None:
        self.gen("--write")
        self.write("tests/install.sh", SHELL_TEST.replace("install links skills", "install renamed"))
        code, out = self.gen()
        self.assertEqual(code, 1)
        self.assertIn("--write", out)

    def test_hand_edit_inside_block_fails(self) -> None:
        self.gen("--write")
        self.write("docs/reference/test-map.md", self.doc().replace(FLOW, "CF" + "-09"))
        self.assertEqual(self.gen()[0], 1)

    def test_missing_test_file_exits_2_with_feature_map_name(self) -> None:
        self.write("feature-map/app.yaml", FEATURE_MAP.replace("tests/install.sh", "tests/gone.sh"))
        code, out = self.gen()
        self.assertEqual(code, 2)
        self.assertIn("feature-map/app.yaml", out)
        self.assertIn("tests/gone.sh", out)

    def test_untracked_test_file_exits_2(self) -> None:
        self.write("tests/new.sh", SHELL_TEST)
        self.write("feature-map/app.yaml", FEATURE_MAP.replace("tests/install.sh", "tests/new.sh"))
        self.assertEqual(self.gen()[0], 2)

    def test_broken_yaml_exits_2(self) -> None:
        self.write("feature-map/app.yaml", "capabilities: [\n")
        code, out = self.gen()
        self.assertEqual(code, 2)
        self.assertIn("feature-map/app.yaml", out)

    def test_duplicate_key_exits_2(self) -> None:
        self.write("feature-map/app.yaml", FEATURE_MAP + "feature: ซ้ำ\n")
        self.assertEqual(self.gen()[0], 2)

    def test_tests_not_a_list_exits_2(self) -> None:
        self.write("feature-map/app.yaml", FEATURE_MAP.replace('tests: []', 'tests: "tests/install.sh"'))
        self.assertEqual(self.gen()[0], 2)

    def test_missing_doc_or_marker_exits_2(self) -> None:
        (self.root / "docs/reference/test-map.md").unlink()
        self.assertEqual(self.gen()[0], 2)
        self.write("docs/reference/test-map.md", "# test\n")
        self.assertEqual(self.gen()[0], 2)
        self.write("docs/reference/test-map.md", DOC + gen.END + "\n")
        self.assertEqual(self.gen()[0], 2)

    def test_junction_bypass_and_word_tokens_hidden(self) -> None:
        self.write("tests/test_install.py", PY_TEST + (
            "\n\nclass MoreTest(unittest.TestCase):\n"
            "    def test_junction_target(self):\n        pass\n\n"
            "    def test_bypass_guard(self):\n        pass\n\n"
            "    def test_pat_rotated(self):\n        pass\n\n"
            "    def test_apiKey_missing(self):\n        pass\n\n"
            "    def test_patch_applies(self):\n        pass\n\n"
            "    def test_monkey_runs(self):\n        pass\n"
        ))
        self.gen("--write")
        doc = self.doc()
        for name in ("junction", "bypass", "test_pat_rotated", "apiKey"):
            self.assertNotIn(name, doc)
        self.assertIn("`MoreTest.test_patch_applies`", doc)
        self.assertIn("`MoreTest.test_monkey_runs`", doc)
        self.assertIn("| แสดงเฉพาะตำแหน่ง | `tests/test_install.py:", doc)

    def test_sensitive_capability_and_scenario_names_hidden(self) -> None:
        self.write("feature-map/app.yaml", FEATURE_MAP + (
            "  - key: AUTHZ\n    name: ตรวจสิทธิ์ token\n    code: [install.sh]\n    scenarios:\n"
            "      - name: ปฏิเสธเมื่อไม่มีสิทธิ์\n        tests: [\"tests/install.sh\"]\n"
            "      - name: ยังไม่ทำ\n        tests: []\n"
        ))
        self.assertEqual(self.gen("--write")[0], 0)
        doc = self.doc()
        for text in ("AUTHZ", "ตรวจสิทธิ์", "ปฏิเสธเมื่อไม่มีสิทธิ์", "ยังไม่ทำ"):
            self.assertNotIn(text, doc)
        self.assertIn("### capability ที่แสดงเฉพาะตำแหน่ง (`feature-map/app.yaml`)", doc)
        self.assertEqual(doc.count("scenario ที่ยังไม่มี test: 1"), 1)
        self.assertIn("ยังไม่มี 2)", doc)

    def test_unreadable_pass_line_exits_2(self) -> None:
        self.write("tests/install.sh", SHELL_TEST + "printf '%s\\n' \"PASS: $name\"\n")
        code, out = self.gen()
        self.assertEqual(code, 2)
        self.assertIn("tests/install.sh:5", out)

    def test_uncounted_python_test_exits_2(self) -> None:
        self.write("tests/test_install.py", PY_TEST + "\nif True:\n    class Hidden(unittest.TestCase):\n        def test_x(self):\n            pass\n")
        code, out = self.gen()
        self.assertEqual(code, 2)
        self.assertIn("tests/test_install.py:", out)

    def test_null_byte_python_exits_2(self) -> None:
        (self.root / "tests/test_install.py").write_bytes(b"def test_a():\n    pass\n\0\n")
        self.assertEqual(self.gen()[0], 2)

    def test_recursion_and_memory_errors_exit_2(self) -> None:
        from unittest import mock

        for error in (RecursionError, MemoryError, ValueError):
            with self.subTest(error.__name__), mock.patch.object(gen, "cases", side_effect=error("x")):
                self.assertEqual(self.gen()[0], 2)

    def test_pipe_in_path_is_escaped(self) -> None:
        self.write("tests/a|b.sh", SHELL_TEST)
        self.git("add", "-A")
        self.write("feature-map/app.yaml", FEATURE_MAP.replace("tests/install.sh", "tests/a|b.sh"))
        self.assertEqual(self.gen("--write")[0], 0)
        self.assertIn("`tests/a\\|b.sh`", self.doc())
        self.assertNotIn("`tests/a|b.sh`", self.doc())

    def test_repo_table_matches_code(self) -> None:
        code, out = run(["--root", str(REPO)])
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
