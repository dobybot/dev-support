"""usage: python3 scripts/check-id-links.py [--root PATH]

ตรวจว่า critical flow (CF-xx) และ SLO (SLO-xx) ทุกตัวในหัวข้อ `### CF-xx` ของ
docs/baseline/critical-flows.md ผูกกับของที่คุมมันจริง
- CF-xx มี test ใน tests/ อย่างน้อยหนึ่งไฟล์ที่เขียน ID นั้นไว้ (เช่นคอมเมนต์ `# CF-02`)
  และมี scenario ใน feature-map/ ที่ critical: true และ description ขึ้นต้นด้วย ID นั้น
- SLO-xx มี monitor ใน monitoring/ ที่เขียน ID นั้นไว้
- ID ที่ test และ feature-map/ อ้างต้องมีใน Baseline
ช่องว่างที่รู้แล้วอยู่ใน scripts/id-link-gaps.txt บรรทัดละ ID ตามด้วยเหตุผล รายการนี้ลดได้อย่างเดียว
ID ที่อยู่ในรายการแต่ผูกครบแล้วทำให้ gate ไม่ผ่าน
เมื่อให้ --base (CI ให้ทุก PR) ID ที่มีในรายการแต่ไม่มีในฉบับของ base ทำให้ไม่ผ่าน
เว้นแต่เนื้อ PR (env PR_BODY) มีหัวข้อ `## เหตุผลที่เพิ่มช่องว่างของ CF` ที่ผ่านเกณฑ์ของ scripts/pr_reason.py
ปรับจาก scripts/check-id-links.py ของ dobycraft (TMG-47) ให้เข้ากับ repo ที่ test เป็น shell script
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_reason  # noqa: E402


REPO_ROOT = Path(__file__).resolve().parent.parent
SCOPE_DOC = "docs/baseline/critical-flows.md"
GAPS_FILE = "scripts/id-link-gaps.txt"
FEATURE_MAP = "feature-map"
TEST_DIR = "tests/"
MONITOR_DIR = "monitoring/"
# test ของตัวตรวจเองมี fixture ที่เขียน ID ปลอม จึงไม่นับเป็น test ของ flow
# fixture ของ test ตัวตรวจ (เช่นเนื้อ PR จริง) มี ID ที่ไม่ใช่ test ของ flow
FIXTURES = "tests/fixtures/"
CHECKER_TESTS = ("tests/test_check_id_links.py", "tests/test_docs_gate.py")
HEADING = re.compile(r"^### ((?:CF|SLO)-\d{2}) (.+)$", re.MULTILINE)
ANY_ID = re.compile(r"(?<![\w-])((?:CF|SLO)-\d{2})(?![\w-])")
LEADING_ID = re.compile(r"^((?:CF|SLO)-\d{2})(?![\w-])")
GAP_REASON_HEADING = "## เหตุผลที่เพิ่มช่องว่างของ CF"
SCENARIO = re.compile(r"^(\s*)- name:(.*)$")
SCENARIO_KEY = re.compile(r"^(\s*)(critical|description):(.*)$")


@dataclass
class Links:
    title: str
    tests: list[str] = field(default_factory=list)
    scenarios: list[str] = field(default_factory=list)
    monitors: list[str] = field(default_factory=list)


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True).stdout
    return [path for path in out.decode().split("\0") if path]


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return ""


def critical_scenarios(root: Path) -> list[tuple[str, str, str]]:
    """(ไฟล์, ชื่อ scenario, description) ของ scenario ที่ critical: true อ่านตามรูปแบบของ
    feature-map/*.yaml โดยไม่ใช้ PyYAML: scenario ขึ้นต้นด้วย `- name:` และ key เยื้องลึกกว่าขีดสองช่อง"""
    found = []
    for path in sorted((root / FEATURE_MAP).glob("*.yaml")):
        scenarios: list[dict[str, str]] = []
        key_indent = -1
        for line in read_text(path).splitlines():
            if match := SCENARIO.match(line):
                key_indent = len(match[1]) + 2
                scenarios.append({"name": match[2].strip()})
            elif (match := SCENARIO_KEY.match(line)) and len(match[1]) == key_indent:
                scenarios[-1][match[2]] = match[3].strip().strip("\"'")
        found += [
            (f"{FEATURE_MAP}/{path.name}", s["name"], s.get("description", ""))
            for s in scenarios
            if s.get("critical") == "true"
        ]
    return found


def known_gaps(text: str) -> tuple[dict[str, str], list[str]]:
    gaps: dict[str, str] = {}
    errors: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        target, _, reason = line.strip().partition(" ")
        if not ANY_ID.fullmatch(target) or not reason.strip():
            errors.append(f"{GAPS_FILE}:{number}: ต้องเป็น ID ตามด้วยเหตุผล")
            continue
        gaps[target] = reason.strip()
    return gaps, errors


def missing_links(target: str, links: Links) -> list[str]:
    if target.startswith("SLO-"):
        return [] if links.monitors else [f"ไม่มี monitor ใน {MONITOR_DIR} ที่เขียน ID นี้"]
    missing = []
    if not links.tests:
        missing.append(f"ไม่มี test ใน {TEST_DIR} ที่เขียน ID นี้")
    if not links.scenarios:
        missing.append(f"ไม่มี scenario ใน {FEATURE_MAP}/ ที่ critical: true และ description ขึ้นต้นด้วย ID นี้")
    return missing


def added_gaps(root: Path, base: str, listed: dict[str, str]) -> list[str] | None:
    """ID ในรายการช่องว่างที่ฉบับของ base ไม่มี None เมื่ออ่าน base ไม่ได้"""
    exists = subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"], cwd=root, capture_output=True)
    if exists.returncode != 0:
        return None
    shown = subprocess.run(["git", "show", f"{base}:{GAPS_FILE}"], cwd=root, capture_output=True)
    before, _ = known_gaps(shown.stdout.decode("utf-8", errors="replace") if shown.returncode == 0 else "")
    return sorted(set(listed) - set(before))


def check(root: Path, base: str | None = None, body: str = "") -> tuple[str, list[str]]:
    ids = {m[1]: Links(m[2].strip()) for m in HEADING.finditer(read_text(root / SCOPE_DOC))}
    errors: list[str] = []
    if not ids:
        errors.append(f"{SCOPE_DOC}: ไม่พบหัวข้อ ### CF-xx")
    for path in tracked_files(root):
        is_test = path.startswith(TEST_DIR) and path not in CHECKER_TESTS and not path.startswith(FIXTURES)
        is_monitor = path.startswith(MONITOR_DIR)
        if not (is_test or is_monitor):
            continue
        refs = set(ANY_ID.findall(read_text(root / path)))
        errors += [f"{path}: อ้าง {ref} ที่ไม่มีใน Baseline" for ref in sorted(refs - ids.keys())]
        for ref in refs & ids.keys():
            (ids[ref].tests if is_test else ids[ref].monitors).append(path)
    for where, name, description in critical_scenarios(root):
        match = LEADING_ID.match(description)
        if not match:
            errors.append(f"{where}: scenario '{name}' เป็น critical แต่ description ไม่ขึ้นต้นด้วย CF-xx")
        elif match[1] not in ids:
            errors.append(f"{where}: scenario '{name}' อ้าง {match[1]} ที่ไม่มีใน Baseline")
        else:
            ids[match[1]].scenarios.append(f"{where}: {name}")
    gaps_path = root / GAPS_FILE
    listed, gap_errors = known_gaps(read_text(gaps_path))
    errors += gap_errors
    if base:
        added = added_gaps(root, base, listed)
        if added is None:
            errors.append(f"อ่าน commit {base} ไม่ได้ จึงเทียบ {GAPS_FILE} กับ base ไม่ได้")
        elif added:
            ok, message = pr_reason.check(body, GAP_REASON_HEADING)
            if not ok:
                errors.append(f"{GAPS_FILE} เพิ่ม {', '.join(added)} จากฉบับของ base และ{message}")
    lines: list[str] = []
    for target, links in ids.items():
        missing = missing_links(target, links)
        if missing and target in listed:
            status = f"ช่องว่างที่รู้แล้ว: {listed[target]}"
        elif missing:
            status = "ไม่ผ่าน"
            errors += [f"{target} {gap}" for gap in missing]
        elif target in listed:
            status = "ไม่ผ่าน"
            errors.append(f"{target} ผูกครบแล้ว ลบออกจาก {GAPS_FILE}")
        else:
            status = "ผ่าน"
        lines.append(f"{target} {links.title}: {status}")
        for label, paths in (("test", links.tests), ("feature-map", links.scenarios), ("monitor", links.monitors)):
            lines += [f"  {label}: {path}" for path in paths]
    errors += [f"{target} ใน {GAPS_FILE} ไม่มีใน Baseline" for target in listed if target not in ids]
    return "\n".join(lines) + "\n", errors


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ตรวจว่า CF-xx และ SLO-xx ผูกกับ test, feature-map และ monitor")
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--base", help="commit ของ base สำหรับตรวจว่ารายการช่องว่างไม่เพิ่ม")
    args = parser.parse_args(argv)
    body = (os.environ if env is None else env).get("PR_BODY", "")
    report, errors = check(args.root, args.base, body)
    sys.stdout.write(report)
    if errors:
        sys.stdout.write("\nไม่ผ่าน\n" + "".join(f"  {error}\n" for error in errors))
        return 1
    sys.stdout.write("\nผ่าน: ทุก ID ผูกครบหรืออยู่ในช่องว่างที่รู้แล้ว\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
