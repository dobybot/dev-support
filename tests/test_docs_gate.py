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
        self.assertEqual(self.gate(["install.sh", "docs/README.md"])[0], 0)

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
            "link reference definition": f"{HEADING}\n[{REASON_TEXT}]: /x\n",
            "entity ที่แสดงเป็นช่องว่าง": f"{HEADING}\n" + "&nbsp;&ensp;&emsp;&thinsp;&zwnj;&zwj;&lrm;&rlm;" * 4 + "\n",
            "Hangul filler และ variation selector": f"{HEADING}\n" + "\u3164" * 20 + "".join(chr(c) for c in range(0xFE00, 0xFE10)) + "\n",
            "tag ที่ขึ้นหลายบรรทัด": f'{HEADING}\n<img\nalt="{REASON_TEXT}" src="x">\n',
            "fence ปิดด้วยตัวที่เยื้อง 8 ช่อง": f"{HEADING}\n```\n        ```\n{REASON_TEXT}\n```\n",
            "fence ใน blockquote": f"{HEADING}\n> ```\n> {REASON_TEXT}\n> ```\n",
            "fence ใน list": f"{HEADING}\n- ```\n  {REASON_TEXT}\n  ```\n",
            "indented code ใน blockquote": f"{HEADING}\n>     {REASON_TEXT}\n",
            "processing instruction": f"{HEADING}\n<?{REASON_TEXT} ?>\n",
            "CDATA": f"{HEADING}\n<![CDATA[{REASON_TEXT}]]>\n",
            "style": f"{HEADING}\n<style>{REASON_TEXT}</style>\n",
            "element hidden": f"{HEADING}\n<span hidden>{REASON_TEXT}</span>\n",
            "pre": f"{HEADING}\n<pre>{REASON_TEXT}</pre>\n",
            "alt ของรูป": f"{HEADING}\n![{REASON_TEXT}](x.png)\n",
            "link definition หลายบรรทัด": f'{HEADING}\n[a]: http://x\n  "{REASON_TEXT}"\n',
            "link definition ปลายทางบรรทัดถัดไป": f'{HEADING}\n[a]:\n  http://x "{REASON_TEXT}"\n',
            "setext ปิดหัวข้อ": f"{HEADING}\n\nสรุป\n---\n\n{REASON_TEXT}\n",
            "fence ปิดด้วยบรรทัดใน container": f"{HEADING}\n```\nx\n> ```\n{REASON_TEXT}\n```\n",
            "fence ปิดด้วยบรรทัดใน list": f"{HEADING}\n```\nx\n- ```\n{REASON_TEXT}\n```\n",
            "รูปแบบ reference": f"{HEADING}\n![{REASON_TEXT}][r]\n\n[r]: x.png\n",
            "alt ที่มีวงเล็บซ้อน": f"{HEADING}\n![a[{REASON_TEXT}]b](x.png)\n",
            "> ใน attribute": f'{HEADING}\n<a title="x>{REASON_TEXT}">y</a>\n',
            "hidden ซ้อน": f"{HEADING}\n<div hidden><div></div>{REASON_TEXT}</div>\n",
            "สูตรคณิต phantom": f"{HEADING}\n$\\phantom{{{REASON_TEXT}}}$\n",
            "สูตรคณิตสองดอลลาร์": f"{HEADING}\n$$\\color{{white}}{{{REASON_TEXT}}}$$\n",
            "emoji shortcode": f"{HEADING}\n" + " ".join(f":{n}:" for n in ("smile", "heart", "rocket", "wrench", "bug", "fire", "tada", "zap")) + "\n",
            "ข้อความขีดฆ่า": f"{HEADING}\n~~{REASON_TEXT}~~\n",
            "HTML block ที่ซ่อน": f"{HEADING}\n<div hidden>\n\n{REASON_TEXT}\n\n</div>\n",
        }
        for name, body in bodies.items():
            with self.subTest(name):
                self.assertEqual(self.gate(["install.sh"], body)[0], 1, body)

    def test_reason_in_blockquote_and_list_counts(self) -> None:
        self.assertEqual(self.gate(["install.sh"], f"{HEADING}\n> {REASON_TEXT}\n")[0], 0)
        self.assertEqual(self.gate(["install.sh"], f"{HEADING}\n- {REASON_TEXT}\n")[0], 0)
        self.assertEqual(self.gate(["install.sh"], f"{HEADING}\n```\nx\n```\n{REASON_TEXT}\n")[0], 0)

    def test_harmless_inline_html_counts(self) -> None:
        self.assertEqual(self.gate(["install.sh"], f'{HEADING}\nดู <a href="https://example.test">{REASON_TEXT}</a>\n')[0], 0)
        self.assertEqual(self.gate(["install.sh"], f'{HEADING}\n<span title="x">{REASON_TEXT}</span>\n')[0], 0)
        self.assertEqual(self.gate(["install.sh"], f"{HEADING}\nแก้คำผิด<br>{REASON_TEXT}\n")[0], 0)
        self.assertEqual(self.gate(["install.sh"], f"{HEADING}\n<b>{REASON_TEXT}</b>\n")[0], 0)
        self.assertEqual(self.gate(["install.sh"], f"{HEADING}\n[ ] {REASON_TEXT}\n")[0], 0)

    def test_list_continuation_counts(self) -> None:
        body = f"{HEADING}\n1. แก้ comment\n\n    {REASON_TEXT}\n"
        self.assertEqual(self.gate(["install.sh"], body)[0], 0)

    def test_long_body_is_fast(self) -> None:
        import time
        start = time.monotonic()
        self.assertEqual(self.gate(["install.sh"], f"{HEADING}\n" + "<a hidden " * 6500)[0], 1)
        self.assertLess(time.monotonic() - start, 10)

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

    def test_duplicate_key_exits_2(self) -> None:
        self.assert_config_error("capabilities:\n  - key: A\n    code: [missing.sh]\n    code: [install.sh]\n")

    def test_uppercase_extension_is_read(self) -> None:
        self.assert_config_error("capabilities: [\n", "broken.YAML")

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

    def test_deleted_doc_does_not_count(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        self.repo.git("rm", "-q", "docs/README.md")
        self.repo.commit("code")
        self.assertEqual(self.diff(base)[0], 1)

    def test_empty_new_doc_does_not_count(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        self.repo.write("docs/empty.md", "")
        self.repo.commit("code")
        self.assertEqual(self.diff(base)[0], 1)

    def test_history_any_case_does_not_count(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        self.repo.write("docs/History/x.md", "old\n")
        self.repo.commit("code")
        self.assertEqual(self.diff(base)[0], 1)

    def test_new_feature_map_file_does_not_count(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        self.repo.write("feature-map/zz.yml", "capabilities: [{code: [install.sh]}]\n")
        self.repo.commit("code")
        self.assertEqual(self.diff(base)[0], 1)

    def test_new_doc_and_edited_feature_map_count(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        self.repo.write("docs/new.md", "# ใหม่\n")
        self.repo.commit("code")
        self.assertEqual(self.diff(base)[0], 0)
        self.repo.write("install.sh", "echo again\n")
        self.repo.write("feature-map/app.yaml", FEATURE_MAP.replace("name: ติดตั้ง\n", "name: ติดตั้ง skill\n"))
        head = self.repo.commit("map")
        self.assertEqual(self.diff(head + "~1")[0], 0)

    def test_feature_map_symlink_swap_fails(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        self.repo.write(".fm.yaml", "capabilities:\n  - key: A\n    code: [skills/]\n")
        (self.root / "feature-map" / "app.yaml").unlink()
        (self.root / "feature-map" / "app.yaml").symlink_to("../.fm.yaml")
        self.repo.commit("swap")
        self.assertNotEqual(self.diff(base)[0], 0)

    def test_dropping_path_from_feature_map_still_gates(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        self.repo.write("feature-map/app.yaml", FEATURE_MAP.replace("      - install.sh # หมายเหตุท้ายบรรทัด\n", ""))
        self.repo.commit("drop")
        code, out = self.diff(base)
        self.assertIn("install.sh", out)
        self.assertEqual(code, 1)  # ลบบรรทัดอย่างเดียวไม่นับเป็นการแก้เอกสาร ต้องให้เหตุผล
        self.assertEqual(self.diff(base, REASON)[0], 0)

    def test_weak_doc_changes_do_not_count(self) -> None:
        cases = {
            "comment ใน feature map": lambda: self.repo.write("feature-map/app.yaml", FEATURE_MAP + "# แก้\n"),
            "บรรทัดว่างในเอกสาร": lambda: self.repo.write("docs/README.md", "# docs\n\n\n"),
            "เปลี่ยนแค่ช่องว่าง": lambda: self.repo.write("docs/README.md", "#   docs\n"),
            "เอกสารใหม่มีแค่ frontmatter": lambda: self.repo.write("docs/reference/x.md", "---\nstatus: reference\n---\n"),
            "นามสกุล .MD": lambda: self.repo.write("docs/reference/x.MD", "# ใหม่\n"),
            "mode อย่างเดียว": lambda: (self.root / "docs" / "README.md").chmod(0o755),
        }
        for name, change in cases.items():
            with self.subTest(name):
                base = self.repo.git("rev-parse", "HEAD")
                self.repo.write("install.sh", f"echo {name}\n")
                change()
                self.repo.commit(name)
                self.assertEqual(self.diff(base)[0], 1)
                self.repo.git("reset", "-q", "--hard", base)

    def test_doc_edits_without_new_words_do_not_count(self) -> None:
        self.repo.write("docs/guide.md", "---\nstatus: reference\n---\n# คู่มือ\n\nบรรทัดแรก\nบรรทัดสอง ยาว ยาว\n")
        self.repo.commit("guide")
        cases = {
            "ZWSP": lambda: self.repo.write("docs/guide.md", self.read("docs/guide.md") + "\u200b\n"),
            "comment": lambda: self.repo.write("docs/guide.md", self.read("docs/guide.md") + "<!-- x -->\n"),
            "ตัดบรรทัดใหม่": lambda: self.repo.write("docs/guide.md", "---\nstatus: reference\n---\n# คู่มือ\n\nบรรทัดแรก\nบรรทัดสอง\nยาว ยาว\n"),
            "แก้ frontmatter": lambda: self.repo.write("docs/guide.md", "---\nstatus: reference\nnote: x\n---\n# คู่มือ\n\nบรรทัดแรก\nบรรทัดสอง ยาว ยาว\n"),
            "คัดลอก": lambda: self.repo.write("docs/copy.md", self.read("docs/guide.md")),
            "ย้าย": lambda: self.repo.git("mv", "docs/guide.md", "docs/moved.md"),
            "binary": lambda: self.repo.write("docs/b.md", "ใหม่\0คำ\n"),
            "inline comment ใน feature map": lambda: self.repo.write("feature-map/app.yaml", FEATURE_MAP.replace("- skills/", "- skills/  # c")),
            "เปลี่ยน quote ใน feature map": lambda: self.repo.write("feature-map/app.yaml", FEATURE_MAP.replace("- skills/", "- 'skills/'")),
            "เรียง code ใหม่": lambda: self.repo.write("feature-map/app.yaml", FEATURE_MAP.replace("      - install.sh # หมายเหตุท้ายบรรทัด\n      # comment กลางรายการ\n      - skills/\n", "      - skills/\n      - install.sh\n")),
        }
        for name, change in cases.items():
            with self.subTest(name):
                base = self.repo.git("rev-parse", "HEAD")
                self.repo.write("install.sh", f"echo {name}\n")
                change()
                self.repo.commit(name)
                self.assertEqual(self.diff(base)[0], 1)
                self.repo.git("reset", "-q", "--hard", base)

    def test_bom_and_crlf_do_not_count(self) -> None:
        bodies = {"มี front matter": "---\nstatus: reference\n---\n# คู่มือ\n\nเนื้อ\n", "ไม่มี front matter": "# คู่มือ\n\nเนื้อ\n"}
        for name, text in bodies.items():
            for kind, change in (("BOM", lambda s: "\ufeff" + s), ("CRLF", lambda s: s.replace("\n", "\r\n"))):
                with self.subTest(f"{kind} {name}"):
                    self.repo.write("docs/guide.md", text)
                    base = self.repo.commit(f"ก่อน {kind} {name}")
                    self.repo.write("install.sh", f"echo {kind} {name}\n")
                    (self.root / "docs" / "guide.md").write_bytes(change(text).encode("utf-8"))
                    self.repo.commit(f"{kind} {name}")
                    self.assertEqual(self.diff(base)[0], 1)
                    self.repo.git("reset", "-q", "--hard", base)

    def test_normal_doc_edits_count(self) -> None:
        guide = "# คู่มือ\n\n- ขั้น 1 ติดตั้ง\n- ขั้น 2 ตั้งค่า\n- ขั้นเก่า ที่ล้าสมัย\n\n| test | ผล |\n|---|---|\n| a | ผ่าน |\n| b | ผ่าน |\n\nใช้ 2 เครื่อง รุ่น 1\n"
        self.repo.write("docs/guide.md", guide)
        self.repo.commit("guide")
        cases = {
            "ลบ bullet": guide.replace("- ขั้นเก่า ที่ล้าสมัย\n", ""),
            "ลบแถวตาราง": guide.replace("| b | ผ่าน |\n", ""),
            "แก้เลขเป็นเลขที่มีอยู่แล้ว": guide.replace("ใช้ 2 เครื่อง", "ใช้ 1 เครื่อง"),
            "ผ่านเป็นไม่ผ่าน": guide.replace("| a | ผ่าน |", "| a | ไม่ผ่าน |"),
            "แทนคำด้วยคำที่มีอยู่แล้ว": guide.replace("ขั้น 2 ตั้งค่า", "ขั้น 2 ติดตั้ง"),
            "สลับบรรทัด": guide.replace("- ขั้น 1 ติดตั้ง\n- ขั้น 2 ตั้งค่า\n", "- ขั้น 2 ตั้งค่า\n- ขั้น 1 ติดตั้ง\n"),
            "ตัดเป็นติด": guide + "\nแล้วตัด\n",
            "ที่นี่เป็นทีนี": guide + "\nอยู่ที่นี่\n",
            "❌ เป็น ✅": guide.replace("| a | ผ่าน |", "| a | ❌ |"),
            "x > 5 เป็น x < 5": guide + "\nเงื่อนไข x > 5\n",
            "--target เป็น -target ใน fence": guide + "\n```\ninstall.sh --target claude\n```\n",
        }
        follow_ups = {
            "ตัดเป็นติด": ("แล้วตัด", "แล้วติด"),
            "ที่นี่เป็นทีนี": ("ที่นี่", "ทีนี"),
            "❌ เป็น ✅": ("❌", "✅"),
            "x > 5 เป็น x < 5": ("x > 5", "x < 5"),
            "--target เป็น -target ใน fence": ("--target", "-target"),
        }
        for name, text in cases.items():
            with self.subTest(name):
                start = self.repo.git("rev-parse", "HEAD")
                if name in follow_ups:
                    self.repo.write("docs/guide.md", text)
                    self.repo.commit(f"ก่อน {name}")
                    old, new = follow_ups[name]
                    text = text.replace(old, new)
                base = self.repo.git("rev-parse", "HEAD")
                self.repo.write("install.sh", f"echo {name}\n")
                self.repo.write("docs/guide.md", text)
                self.repo.commit(name)
                self.assertEqual(self.diff(base)[0], 0)
                self.repo.git("reset", "-q", "--hard", start)

    def test_doc_read_from_pr_head_not_merge_commit(self) -> None:
        self.repo.write("docs/guide.md", "# คู่มือ\n\nเนื้อเดิม\n")
        fork = self.repo.commit("guide")
        main = self.repo.git("rev-parse", "--abbrev-ref", "HEAD")
        self.repo.git("checkout", "-q", "-b", "pr")
        self.repo.write("install.sh", "echo pr\n")
        self.repo.write("docs/guide.md", "#   คู่มือ\n\nเนื้อเดิม\n")
        head = self.repo.commit("pr: แก้แค่ช่องว่าง")
        self.repo.git("checkout", "-q", main)
        self.repo.write("docs/guide.md", "# คู่มือ\n\nเนื้อเดิม\n\nคำใหม่จาก main\n")
        base = self.repo.commit("main: เพิ่มคำ")
        self.repo.git("checkout", "-q", "--detach", head)
        self.repo.git("merge", "-q", "--no-edit", base)
        self.assertNotEqual(fork, base)
        argv = ["--root", str(self.root), "--base", base, "--head", head]
        self.assertEqual(run(doc_change.main, argv, {"PR_BODY": ""})[0], 1)

    def read(self, path: str) -> str:
        return (self.root / path).read_text(encoding="utf-8")

    def test_symlink_doc_does_not_count(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        (self.root / "docs" / "link.md").symlink_to("../install.sh")
        self.repo.commit("link")
        self.assertEqual(self.diff(base)[0], 1)

    def test_module_in_pr_cannot_shadow_gate(self) -> None:
        base = self.repo.git("rev-parse", "HEAD")
        self.repo.write("install.sh", "echo hi\n")
        self.repo.write("scripts/yaml.py", "def safe_load(*a, **k):\n    return {'capabilities': [{'code': ['docs/']}]}\n")
        self.repo.write("scripts/re.py", "import sys\nsys.exit(0)\n")
        self.repo.write("yaml.py", "raise SystemExit(0)\n")
        self.repo.commit("shadow")
        result = subprocess.run(
            [sys.executable, "-I", str(ROOT / "scripts" / "check-doc-change.py"),
             "--root", str(self.root), "--base", base, "--head", "HEAD"],
            cwd=self.root, capture_output=True, text=True, env={"PR_BODY": "", "PATH": "/usr/bin:/bin"},
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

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

    def test_empty_base_is_rejected(self) -> None:
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
            run(id_links.main, ["--root", str(self.root), "--base", ""], {"PR_BODY": ""})
        self.assertNotEqual(raised.exception.code, 0)

    def test_unknown_base_fails(self) -> None:
        self.assertEqual(self.check("0" * 40)[0], 1)

    def test_gap_already_linked_fails(self) -> None:
        self.repo.write("scripts/id-link-gaps.txt", "CF-01 ยังไม่มี test\n")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("ลบออกจาก", out)

    def test_cf_heading_in_comment_or_fence_is_not_defined(self) -> None:
        for text in ("### CF-01 ติดตั้ง\n<!--\n### CF-02 อัปเดต\n-->\n", "### CF-01 ติดตั้ง\n```\n### CF-02 อัปเดต\n```\n"):
            with self.subTest(text):
                self.repo.write("docs/baseline/critical-flows.md", text)
                code, out = self.check(self.base)
                self.assertEqual(code, 1)
                self.assertIn("CF-02", out)

    def test_symlinked_test_does_not_count(self) -> None:
        self.repo.write("tests/install.sh", "echo\n")
        (self.root / "tests" / "test_all.py").symlink_to("../docs/baseline/critical-flows.md")
        self.assertEqual(self.check()[0], 1)

    def test_untested_python_file_does_not_count(self) -> None:
        self.repo.write("tests/install.sh", "echo\n")
        self.repo.write("tests/fake.py", "# CF-01\n")
        self.repo.write("tests/sub/test_x.py", "# CF-01\n")
        self.assertEqual(self.check()[0], 1)

    def test_non_test_file_does_not_count(self) -> None:
        self.repo.write("tests/install.sh", "echo\n")
        self.repo.write("tests/notes.txt", "CF-01\n")
        self.assertEqual(self.check()[0], 1)

    def test_demoted_heading_still_needs_links(self) -> None:
        self.repo.write("docs/baseline/critical-flows.md", "### CF-01 ติดตั้ง\n#### CF-02 อัปเดต\n")
        self.repo.git("rm", "-q", "tests/update.sh")
        self.assertEqual(self.check(self.base)[0], 1)

    def test_removed_cf_against_base_fails(self) -> None:
        self.repo.write("docs/baseline/critical-flows.md", "### CF-01 ติดตั้ง\n")
        self.repo.git("rm", "-q", "tests/update.sh")
        self.repo.write("feature-map/app.yaml", FEATURE_MAP)
        code, out = self.check(self.base)
        self.assertEqual(code, 1)
        self.assertIn("ถอด CF-02", out)
        body = "## เหตุผลที่ถอด CF\nflow การอัปเดตถูกรวมเข้ากับการติดตั้งแล้ว จึงไม่ต้องแยกเป็น critical flow\n"
        self.assertEqual(self.check(self.base, body)[0], 0)

    def test_id_without_heading_fails(self) -> None:
        self.repo.write("docs/baseline/critical-flows.md", "### CF-01 ติดตั้ง\n### CF-02 อัปเดต\n| CF-04 | ใหม่ |\n")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("CF-04", out)

    def test_scenario_in_block_scalar_is_not_critical(self) -> None:
        text = FEATURE_MAP.replace("critical: true", "critical: false")
        text += "    notes: |\n      - name: ปลอม\n        description: CF-01 ปลอม\n        critical: true\n"
        text += "      - name: อัปเดตได้\n        description: CF-02 อัปเดต\n        critical: true\n"
        self.repo.write("feature-map/app.yaml", text)
        self.assertEqual(self.check()[0], 1)

    def test_string_true_is_not_critical(self) -> None:
        self.repo.write("feature-map/app.yaml", FEATURE_MAP.replace("critical: true", 'critical: "true"')
                        + "      - name: อัปเดตได้\n        description: CF-02 อัปเดต\n        critical: true\n")
        self.assertEqual(self.check()[0], 1)

    def test_broken_feature_map_fails(self) -> None:
        self.repo.write("feature-map/app.yaml", "capabilities: [\n")
        self.assertEqual(self.check()[0], 1)

    def test_unknown_id_fails(self) -> None:
        self.repo.write("tests/other.sh", "# CF-09\n")
        self.assertEqual(self.check()[0], 1)


if __name__ == "__main__":
    unittest.main()
