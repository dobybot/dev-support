"""usage: PR_BODY=... python3 scripts/check-id-links.py [--root PATH] [--base SHA]

ตรวจว่า critical flow (CF-xx) และ SLO (SLO-xx) ทุกตัวใน docs/baseline/critical-flows.md ผูกกับของที่คุมมันจริง
- ID ถูกนิยามด้วยหัวข้อ `## CF-xx ชื่อ` ระดับ 2 ถึง 6 ที่ render จริง (อ่านด้วย markdown-it-py หัวข้อใน comment
  หรือ code ไม่นับ) ID ที่เขียนในเอกสารนี้แต่ไม่มีหัวข้อของตัวเองไม่ผ่าน
- CF-xx มี test ในชั้นบนสุดของ tests/ (test_*.py, *.sh หรือ *.ps1) อย่างน้อยหนึ่งไฟล์ที่เขียน ID นั้นไว้
  ตัวตรวจดูแค่ว่าไฟล์เขียน ID ไว้ ไม่ได้ดูว่า test ทดสอบ flow นั้นจริง ส่วนนั้นต้องอาศัยคน review
  และมี scenario ใน feature-map/*.yaml หรือ *.yml ที่ `critical: true` (boolean) และ description ขึ้นต้นด้วย ID นั้น
  อ่าน feature map ด้วย PyYAML แบบปฏิเสธ key ซ้ำ อ่านไม่ได้ถือว่าไม่ผ่าน
- SLO-xx มี monitor ใน monitoring/ ที่เขียน ID นั้นไว้
- ID ที่ test และ feature-map/ อ้างต้องมีใน Baseline
ช่องว่างที่รู้แล้วอยู่ใน scripts/id-link-gaps.txt บรรทัดละ ID ตามด้วยเหตุผล ID ที่อยู่ในรายการแต่ผูกครบแล้วไม่ผ่าน
เมื่อให้ --base (CI ให้ทุก PR) และเนื้อ PR อ่านจาก env PR_BODY
- ID ที่เพิ่มในรายการช่องว่างจากฉบับของ base ไม่ผ่าน เว้นแต่มีหัวข้อ `## เหตุผลที่เพิ่มช่องว่างของ CF`
- ID ที่มีในเอกสาร Critical flow ของ base แต่หายไปไม่ผ่าน เว้นแต่มีหัวข้อ `## เหตุผลที่ถอด CF`
  ทั้งสองหัวข้อต้องผ่านเกณฑ์ของ scripts/pr_reason.py
ปรับจาก scripts/check-id-links.py ของ dobycraft (TMG-47) ให้เข้ากับ repo ที่ test เป็น shell script
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys


def load_sibling(name: str):
    """โหลด scripts/<name>.py ข้างไฟล์นี้ตรง ๆ ไม่ให้ไฟล์ชื่อซ้ำใน checkout ของ PR มาแทน"""
    spec = importlib.util.spec_from_file_location(f"docs_gate_{name}", Path(__file__).resolve().with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


pr_reason = load_sibling("pr_reason")

REPO_ROOT = Path(__file__).resolve().parent.parent
SCOPE_DOC = "docs/baseline/critical-flows.md"
GAPS_FILE = "scripts/id-link-gaps.txt"
FEATURE_MAP = "feature-map"
TEST_DIR = "tests/"
MONITOR_DIR = "monitoring/"
# test ของตัวตรวจเองมี ID ปลอมใน fixture
CHECKER_TESTS = ("tests/test_docs_gate.py",)
HEADING_TITLE = re.compile(r"^((?:CF|SLO)-\d{2})\s+(.+)$")
TEST_FILE = re.compile(r"^tests/(?:test_[^/]+\.py|[^/]+\.sh|[^/]+\.ps1)$")
ANY_ID = re.compile(r"(?<![\w-])((?:CF|SLO)-\d{2})(?![\w-])")
LEADING_ID = re.compile(r"^((?:CF|SLO)-\d{2})(?![\w-])")
GAP_REASON_HEADING = "## เหตุผลที่เพิ่มช่องว่างของ CF"
REMOVED_REASON_HEADING = "## เหตุผลที่ถอด CF"


@dataclass
class Links:
    title: str
    tests: list[str] = field(default_factory=list)
    scenarios: list[str] = field(default_factory=list)
    monitors: list[str] = field(default_factory=list)


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "-c", "core.quotepath=off", "ls-files", "-z"], cwd=root, check=True, capture_output=True
    ).stdout
    return [path for path in out.decode("utf-8", errors="surrogateescape").split("\0") if path]


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return ""


def git_show(root: Path, base: str, path: str) -> str | None:
    """เนื้อของ path บน base "" เมื่อไม่มีไฟล์ None เมื่ออ่าน commit ไม่ได้"""
    exists = subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"], cwd=root, capture_output=True)
    if exists.returncode != 0:
        return None
    shown = subprocess.run(["git", "show", f"{base}:{path}"], cwd=root, capture_output=True)
    return shown.stdout.decode("utf-8", errors="replace") if shown.returncode == 0 else ""


def defined_ids(text: str) -> tuple[dict[str, Links], list[str]]:
    ids: dict[str, Links] = {}
    errors: list[str] = []
    for level, title in pr_reason.headings(text):
        match = HEADING_TITLE.match(title)
        if level < 2 or not match:
            continue
        if match[1] in ids:
            errors.append(f"{SCOPE_DOC}: หัวข้อ {match[1]} ซ้ำ")
        ids[match[1]] = Links(match[2])
    errors += [
        f"{SCOPE_DOC}: {ref} อยู่ในเอกสารแต่ไม่มีหัวข้อ ## {ref} ของตัวเอง"
        for ref in sorted(set(ANY_ID.findall(text)) - ids.keys())
    ]
    return ids, errors


def critical_scenarios(root: Path) -> tuple[list[tuple[str, str, str]], list[str]]:
    """(ไฟล์, ชื่อ scenario, description) ของ scenario ที่ critical เป็น true แบบ boolean"""
    try:
        strict_yaml = load_sibling("strict_yaml")
    except ImportError:
        return [], ["ไม่มี PyYAML ติดตั้งด้วย scripts/requirements-docs-gate.txt"]
    found: list[tuple[str, str, str]] = []
    errors: list[str] = []
    for path in strict_yaml.feature_map_files(root):
        name = f"{FEATURE_MAP}/{path.name}"
        try:
            data = strict_yaml.load(path)
        except (OSError, UnicodeDecodeError, strict_yaml.YAMLError) as error:
            errors.append(f"{name}: อ่าน YAML ไม่ได้ ({error})")
            continue
        capabilities = data.get("capabilities") if isinstance(data, dict) else None
        if not isinstance(capabilities, list):
            errors.append(f"{name}: capabilities ต้องเป็น list")
            continue
        for capability in capabilities:
            scenarios = capability.get("scenarios", []) if isinstance(capability, dict) else None
            if not isinstance(scenarios, list):
                errors.append(f"{name}: scenarios ต้องเป็น list")
                continue
            for scenario in scenarios:
                if not isinstance(scenario, dict):
                    errors.append(f"{name}: scenario ต้องเป็น mapping")
                elif scenario.get("critical") is True:
                    found.append((name, str(scenario.get("name", "")), str(scenario.get("description", ""))))
    return found, errors


def known_gaps(text: str) -> tuple[dict[str, str], list[str]]:
    gaps: dict[str, str] = {}
    errors: list[str] = []
    for number, line in enumerate(text.lstrip("﻿").splitlines(), 1):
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
        missing.append(f"ไม่มี test (test_*.py, *.sh, *.ps1) ในชั้นบนสุดของ {TEST_DIR} ที่เขียน ID นี้")
    if not links.scenarios:
        missing.append(f"ไม่มี scenario ใน {FEATURE_MAP}/ ที่ critical: true และ description ขึ้นต้นด้วย ID นี้")
    return missing


def against_base(root: Path, base: str, body: str, ids: dict[str, Links], listed: dict[str, str]) -> list[str]:
    before_doc = git_show(root, base, SCOPE_DOC)
    before_gaps = git_show(root, base, GAPS_FILE)
    if before_doc is None or before_gaps is None:
        return [f"อ่าน commit {base} ไม่ได้ จึงเทียบกับ base ไม่ได้"]
    errors: list[str] = []
    added = sorted(set(listed) - set(known_gaps(before_gaps)[0]))
    if added:
        ok, message = pr_reason.check(body, GAP_REASON_HEADING)
        if not ok:
            errors.append(f"{GAPS_FILE} เพิ่ม {', '.join(added)} จากฉบับของ base และ{message}")
    removed = sorted(defined_ids(before_doc)[0].keys() - ids.keys())
    if removed:
        ok, message = pr_reason.check(body, REMOVED_REASON_HEADING)
        if not ok:
            errors.append(f"{SCOPE_DOC} ถอด {', '.join(removed)} ที่มีบน base และ{message}")
    return errors


def check(root: Path, base: str | None = None, body: str = "") -> tuple[str, list[str]]:
    ids, errors = defined_ids(read_text(root / SCOPE_DOC))
    if not ids:
        errors.append(f"{SCOPE_DOC}: ไม่พบหัวข้อ ## CF-xx")
    for path in tracked_files(root):
        is_test = TEST_FILE.match(path) is not None and path not in CHECKER_TESTS
        is_monitor = path.startswith(MONITOR_DIR)
        if (root / path).is_symlink():
            if is_test or is_monitor:
                errors.append(f"{path}: เป็น symlink ไม่นับเป็น test หรือ monitor")
            continue
        if not (is_test or is_monitor):
            continue
        refs = set(ANY_ID.findall(read_text(root / path)))
        errors += [f"{path}: อ้าง {ref} ที่ไม่มีใน Baseline" for ref in sorted(refs - ids.keys())]
        for ref in refs & ids.keys():
            (ids[ref].tests if is_test else ids[ref].monitors).append(path)
    scenarios, scenario_errors = critical_scenarios(root)
    errors += scenario_errors
    for where, name, description in scenarios:
        match = LEADING_ID.match(description)
        if not match:
            errors.append(f"{where}: scenario '{name}' เป็น critical แต่ description ไม่ขึ้นต้นด้วย CF-xx")
        elif match[1] not in ids:
            errors.append(f"{where}: scenario '{name}' อ้าง {match[1]} ที่ไม่มีใน Baseline")
        else:
            ids[match[1]].scenarios.append(f"{where}: {name}")
    listed, gap_errors = known_gaps(read_text(root / GAPS_FILE))
    errors += gap_errors
    if base:
        errors += against_base(root, base, body, ids, listed)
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
    parser.add_argument("--base", help="commit ของ base สำหรับตรวจว่าช่องว่างไม่เพิ่มและ CF ไม่หาย")
    args = parser.parse_args(argv)
    if args.base is not None and not args.base.strip():
        parser.error("--base ต้องเป็น commit ไม่ใช่ค่าว่าง")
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
