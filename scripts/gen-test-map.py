"""usage: python scripts/gen-test-map.py [--write] [--root PATH]  (ต้องมี PyYAML)

สร้างตาราง "test ไหนครอบอะไร" ใน docs/reference/test-map.md จาก feature map และไฟล์ test จริง
ไม่พิมพ์ตารางด้วยมือ เพราะชื่อ test และเลขบรรทัดเปลี่ยนตามโค้ด ผลเหมือนเดิมทุกครั้งที่รันกับ commit เดียวกัน

- ส่วนแรก: ต่อ capability ในทุกไฟล์ feature-map/*.yaml ต่อ scenario ที่มี `tests:` ลงไฟล์ test, CF และคำสั่งรัน
  scenario ที่ยังไม่มี test ลงแค่จำนวน ไม่ลงชื่อ
- ส่วนที่สอง: กรณีในแต่ละไฟล์ test ที่ feature map อ้าง พร้อม `ไฟล์:บรรทัด`
  Python ใช้ method หรือฟังก์ชัน test_* (อ่านด้วย ast) shell และ PowerShell ใช้ข้อความ `PASS:` ของสคริปต์
  ไฟล์ .test.ts ใช้ชื่อใน it() หรือ test()
  ชื่อกรณี ชื่อ scenario และชื่อหรือ key ของ capability ที่มีคำใน HIDDEN_WORDS หรือ HIDDEN_TOKENS
  (สิทธิ์, token, การยืนยันตัวตน, path ที่ชี้ออกนอก clone) แสดงแค่ตำแหน่ง capability แบบนี้ไม่ลงจำนวน
  scenario ที่ยังไม่มี test แยก แต่นับรวมในยอดรวม
  บรรทัดที่มี PASS: แต่อ่านชื่อไม่ได้ หรือ def test ที่ไม่อยู่ชั้นบนสุดของ class หรือ module จบด้วย exit 2
- ไฟล์ test ที่ไม่มี scenario ไหนอ้าง ลงแค่จำนวน

ไม่ใส่ --write: เทียบกับเอกสาร ไม่ตรงจบด้วย exit 1 (docs-gate ใช้โหมดนี้)
--write: เขียนตารางใหม่ลงระหว่าง marker
อ่าน feature map ไม่ได้, `tests:` ชี้ไฟล์ที่ไม่มี หรือ marker ผิด จบด้วย exit 2 พร้อมชื่อไฟล์
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path


def load_sibling(name: str):
    """โหลด scripts/<name>.py ข้างไฟล์นี้ตรง ๆ ไม่ให้ไฟล์ชื่อซ้ำใน checkout ของ PR มาแทน"""
    spec = importlib.util.spec_from_file_location(f"docs_gate_{name}", Path(__file__).resolve().with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


REPO_ROOT = Path(__file__).resolve().parent.parent
DOC = "docs/reference/test-map.md"
START = "<!-- test-map:start (สร้างด้วย python scripts/gen-test-map.py --write ห้ามแก้ด้วยมือ) -->"
END = "<!-- test-map:end -->"
MARKER_WORD = "test-map:"
HIDDEN_WORDS = (
    "token", "auth", "perm", "สิทธิ์", "ยืนยันตัวตน", "admin", "credential", "secret", "password", "passwd",
    "login", "outside", "นอก", "escape", "traversal", "symlink", "..", "junction", "bypass", "privilege",
    "ssh", "sudo", "bearer", "oauth",
)
# คำสั้นที่เป็น substring ของคำทั่วไป (patch, monkey) เทียบเป็นคำในชื่อที่คั่นด้วย _ - ช่องว่าง หรือ camelCase
HIDDEN_TOKENS = frozenset({"pat", "key", "keys"})
TEST_FILE = re.compile(r"^tests/[^/]+\.(sh|ps1)$|(^|/)test_[^/]+\.py$|\.(test|spec)\.[jt]sx?$")
PASS_LINE = re.compile(r"""(?:echo|printf|Write-Host)\s+['"]PASS:\s*([^'"\\\n]+)""")
JS_CASE = re.compile(r"""\b(?:it|test)\(\s*(['"`])(.+?)\1""")
CF = re.compile(r"^(CF-\d+)\b")


class ConfigError(Exception):
    pass


def tracked(root: Path) -> set[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True).stdout
    return {p for p in out.decode("utf-8").split("\0") if p}


def hidden(name: object) -> bool:
    text = str(name)
    if any(word in text.lower() for word in HIDDEN_WORDS):
        return True
    words = re.split(r"[^a-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text).lower())
    return any(word in HIDDEN_TOKENS for word in words)


def shown(name: object) -> str:
    return "แสดงเฉพาะตำแหน่ง" if hidden(name) else f"`{cell(name)}`"


def cell(text: object) -> str:
    return " ".join(str(text).split()).replace("|", "\\|").replace("`", "'")


def run_command(path: str) -> str:
    if path.endswith(".py"):
        return f"`python3 -m unittest {path}`"
    if path.endswith(".sh"):
        return f"`bash {path}`"
    if path.endswith(".ps1"):
        return f"`pwsh -File {path}`"
    return "`pnpm test` ในโฟลเดอร์ app ของไฟล์"


def cases(root: Path, path: str) -> list[tuple[str, int]]:
    """(ชื่อกรณี, บรรทัด) เรียงตามบรรทัด ไฟล์ที่ไม่พบกรณีใดนับทั้งไฟล์เป็นหนึ่งกรณีที่บรรทัด 1"""
    text = (root / path).read_text(encoding="utf-8-sig")
    found: list[tuple[str, int]] = []
    if path.endswith(".py"):
        try:
            tree = ast.parse(text, filename=path)
        except SyntaxError as error:
            raise ConfigError(f"{path} อ่านด้วย ast ไม่ได้ ({error.msg})") from error
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                found += [
                    (f"{node.name}.{item.name}", item.lineno)
                    for item in node.body
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test")
                ]
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                found.append((node.name, node.lineno))
        counted = {line for _, line in found}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test") and node.lineno not in counted:
                raise ConfigError(f"{path}:{node.lineno} มี {node.name} ที่ตัวสร้างนับไม่ได้ (อยู่ใต้ if, try หรือฟังก์ชันอื่น) ย้ายขึ้นชั้นบนสุดของ class หรือ module")
    else:
        pattern = JS_CASE if re.search(r"\.[jt]sx?$", path) else PASS_LINE
        for number, line in enumerate(text.split("\n"), start=1):
            matches = list(pattern.finditer(line))
            if pattern is PASS_LINE and "PASS:" in line and not matches:
                raise ConfigError(f"{path}:{number} มี PASS: ที่ตัวสร้างอ่านชื่อไม่ได้ ใช้รูป echo \"PASS: ชื่อ\" บรรทัดเดียว")
            found += [(match.group(match.lastindex).strip(), number) for match in matches]
    return sorted(found, key=lambda item: item[1]) or [("ทั้งไฟล์", 1)]


def load_capabilities(root: Path, files: set[str]) -> list[tuple[str, str, dict]]:
    strict_yaml = load_sibling("strict_yaml")
    found = []
    maps = strict_yaml.feature_map_files(root)
    if not maps:
        raise ConfigError("ไม่พบไฟล์ใน feature-map/")
    for path in maps:
        where = f"feature-map/{path.name}"
        try:
            data = strict_yaml.load(path)
        except (strict_yaml.YAMLError, OSError, UnicodeDecodeError) as error:
            raise ConfigError(f"{where} อ่านไม่ได้ ({error})") from error
        if not isinstance(data, dict) or not isinstance(data.get("capabilities"), list):
            raise ConfigError(f"{where} ต้องมี capabilities เป็น list")
        for cap in data["capabilities"]:
            if not isinstance(cap, dict) or not isinstance(cap.get("scenarios") or [], list):
                raise ConfigError(f"{where} มี capability ที่โครงผิด")
            for scenario in cap.get("scenarios") or []:
                tests = (scenario.get("tests") or []) if isinstance(scenario, dict) else None
                if not isinstance(tests, list) or not all(isinstance(t, str) for t in tests):
                    raise ConfigError(f"{where} capability {cap.get('key')} มี scenario ที่ tests ไม่ใช่ list ของ path")
                for test in tests:
                    if test not in files or (root / test).is_symlink():
                        raise ConfigError(f"{where} อ้าง test {test} ที่ไม่ใช่ไฟล์ที่ git track")
            found.append((where, str(data.get("feature", "")), cap))
    return found


def render(root: Path) -> tuple[str, dict[str, int]]:
    files = tracked(root)
    capabilities = load_capabilities(root, files)
    stats = {"capability": len(capabilities), "scenario": 0, "untested": 0, "file": 0, "case": 0, "unbound": 0}
    body: list[str] = ["## ราย capability", ""]
    referenced: list[str] = []
    current = None
    for source, feature, cap in capabilities:
        if source != current:
            current = source
            body += [f"feature map `{source}`: {cell(feature)}", ""]
        secret = hidden(cap.get("key", "")) or hidden(cap.get("name", ""))
        if secret:
            body += [f"### capability ที่แสดงเฉพาะตำแหน่ง (`{cell(source)}`)", ""]
        else:
            body += [f"### `{cell(cap.get('key', ''))}` {cell(cap.get('name', ''))}", ""]
        rows = []
        untested = 0
        for scenario in cap.get("scenarios") or []:
            stats["scenario"] += 1
            tests = scenario.get("tests") or []
            if not tests:
                untested += 1
                continue
            flow = CF.match(str(scenario.get("description", "")))
            for test in tests:
                rows.append(f"| {shown(scenario.get('name', ''))} | {flow[1] if flow else '-'} | `{cell(test)}` | {run_command(cell(test))} |")
                if test not in referenced:
                    referenced.append(test)
        stats["untested"] += untested
        if rows:
            body += ["| scenario | CF | ไฟล์ test | รันอย่างไร |", "|---|---|---|---|", *rows, ""]
        if not secret:
            body.append(f"scenario ที่ยังไม่มี test: {untested}" if untested else "ทุก scenario มี test")
            body.append("")
    body += ["## กรณีในแต่ละไฟล์ test", ""]
    for test in sorted(referenced):
        found = cases(root, test)
        stats["file"] += 1
        stats["case"] += len(found)
        body += [f"### `{cell(test)}`", "", f"รัน: {run_command(cell(test))}", "", "| กรณี | ตำแหน่ง |", "|---|---|"]
        body += [f"| {shown(name)} | `{cell(test)}:{line}` |" for name, line in found]
        body.append("")
    unbound = sorted(p for p in files if TEST_FILE.search(p) and p not in referenced)
    stats["unbound"] = len(unbound)
    body += [
        "## ไฟล์ test ที่ไม่มี scenario อ้าง",
        "",
        f"มี {len(unbound)} ไฟล์ test ที่ไม่มี scenario ใน feature map อ้าง หน้านี้ลงแค่จำนวน"
        " นับใหม่ด้วย `python scripts/gen-test-map.py --write`",
        "",
    ]
    summary = (
        f"รวม {stats['capability']} capability, {stats['scenario']} scenario"
        f" (มี test {stats['scenario'] - stats['untested']}, ยังไม่มี {stats['untested']}),"
        f" {stats['file']} ไฟล์ test และ {stats['case']} กรณี"
    )
    return "\n".join([START, "", summary, "", *body, END]), stats


def splice(doc: str, block: str) -> str:
    lines = doc.split("\n")
    starts, ends = [], []
    for index, line in enumerate(lines):
        if MARKER_WORD not in line:
            continue
        if line == START:
            starts.append(index)
        elif line == END:
            ends.append(index)
        else:
            raise ConfigError(f"{DOC} บรรทัด {index + 1} มี {MARKER_WORD} แต่ไม่ใช่ marker ตรงตัว")
    if len(starts) != 1 or len(ends) != 1 or starts[0] > ends[0]:
        raise ConfigError(f"{DOC} ต้องมี marker เริ่มและจบอย่างละหนึ่งตัวตามลำดับ")
    return "\n".join(lines[: starts[0]] + [block] + lines[ends[0] + 1 :])


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gen-test-map")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    path = args.root / DOC
    try:
        if not path.is_file() or path.is_symlink():
            raise ConfigError(f"ไม่พบ {DOC} ให้สร้างไฟล์ที่มี marker เริ่มและจบ แล้วรัน --write")
        doc = path.read_text(encoding="utf-8")
        block, stats = render(args.root)
        expected = splice(doc, block)
    except (
        ConfigError, OSError, ValueError, UnicodeError, RecursionError, MemoryError, subprocess.CalledProcessError
    ) as error:
        print(f"ตาราง test ราย capability: ล้ม ({error})")
        return 2
    if args.write:
        path.write_text(expected, encoding="utf-8")
        print(f"เขียนตารางลง {DOC} แล้ว ({', '.join(f'{k} {v}' for k, v in stats.items())})")
        return 0
    if expected != doc:
        print(f"ตาราง test ใน {DOC} ไม่ตรงกับโค้ด ให้รัน `python scripts/gen-test-map.py --write` แล้ว commit")
        return 1
    print("ตาราง test ราย capability ตรงกับโค้ด")
    return 0


if __name__ == "__main__":
    sys.exit(main())
