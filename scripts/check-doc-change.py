"""usage: PR_BODY=... python3 scripts/check-doc-change.py (--base SHA --head SHA | --files FILE)

ตรวจว่า PR ที่แก้โค้ดของ flow แก้เอกสารด้วย
- โค้ดของ flow คือ path ในรายการ `code:` ของทุก capability ใน feature-map/*.yaml
  path ที่ลงท้ายด้วย / หมายถึงทุกไฟล์ในโฟลเดอร์นั้น
- ถ้า PR แก้ไฟล์ที่ตรงกับรายการนี้ ต้องแก้ไฟล์ใน docs/ หรือ feature-map/ ด้วย
  หรือเนื้อ PR มีหัวข้อ `## เหตุผลที่ไม่แก้เอกสาร` ที่มีตัวอักษรหรือตัวเลขนอก code fence
  อย่างน้อย MIN_REASON_CHARS ตัว และไม่ซ้ำกันอย่างน้อย MIN_DISTINCT_CHARS ตัว
- เนื้อ PR อ่านจาก env PR_BODY เท่านั้น workflow ส่งผ่าน `env:` ไม่ต่อเข้า shell
exit 0 ผ่าน, 1 ไม่ผ่าน, 2 อ่าน feature map หรือรายการไฟล์ไม่ได้ (ไม่ถือว่าผ่าน)
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import os
from pathlib import Path
import re
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parent.parent
FEATURE_MAP = "feature-map"
DOC_PREFIXES = ("docs/", "feature-map/")
REASON_HEADING = "## เหตุผลที่ไม่แก้เอกสาร"
MIN_REASON_CHARS = 30
MIN_DISTINCT_CHARS = 12
CAPABILITY = re.compile(r"^  - key:\s*\S")
CODE_KEY = re.compile(r"^    code:\s*$")
CODE_ITEM = re.compile(r"^      - (\S.*)$")
FENCE = re.compile(r"^\s*(```|~~~)")


class ConfigError(Exception):
    pass


def code_paths(root: Path) -> list[str]:
    """อ่านรายการ `code:` จาก feature-map/*.yaml ตามรูปแบบของ repo นี้โดยไม่ใช้ PyYAML
    รูปแบบที่ไม่ตรงทำให้เกิด ConfigError พร้อมชื่อไฟล์ ไม่ปล่อยให้ gate ผ่านเพราะอ่านไม่เจอ"""
    files = sorted((root / FEATURE_MAP).glob("*.yaml"))
    if not files:
        raise ConfigError(f"{FEATURE_MAP}/: ไม่มีไฟล์ *.yaml")
    paths: list[str] = []
    for path in files:
        name = f"{FEATURE_MAP}/{path.name}"
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as error:
            raise ConfigError(f"{name}: อ่านไฟล์ไม่ได้ ({error})") from error
        if any("\t" in line for line in lines):
            raise ConfigError(f"{name}: มี tab ใน YAML")
        if "capabilities:" not in lines:
            raise ConfigError(f"{name}: ไม่มี capabilities: ที่ระดับบนสุด")
        capabilities = 0
        in_code = False
        found_in_capability = 0
        for number, line in enumerate(lines, 1):
            if CAPABILITY.match(line):
                if capabilities and not found_in_capability:
                    raise ConfigError(f"{name}:{number}: capability ก่อนหน้าไม่มีรายการ code:")
                capabilities += 1
                found_in_capability = 0
                in_code = False
            elif CODE_KEY.match(line):
                in_code = True
            elif in_code and (match := CODE_ITEM.match(line)):
                paths.append(match[1].strip().strip("\"'"))
                found_in_capability += 1
            elif in_code and line.strip():
                in_code = False
        if not capabilities or not found_in_capability:
            raise ConfigError(f"{name}: ไม่พบ capability ที่มีรายการ code:")
    return paths


def is_code(path: str, paths: Sequence[str]) -> bool:
    return any(path.startswith(entry) if entry.endswith("/") else path == entry for entry in paths)


def reason_text(body: str) -> str:
    """เนื้อของหัวข้อเหตุผลจนถึงหัวข้อระดับ ## ถัดไป ไม่รวมบรรทัดใน code fence"""
    kept: list[str] = []
    inside = fenced = False
    for line in body.replace("\r\n", "\n").splitlines():
        if line.startswith("## "):
            inside = line.strip() == REASON_HEADING
            fenced = False
            continue
        if not inside:
            continue
        if FENCE.match(line):
            fenced = not fenced
            continue
        if not fenced:
            kept.append(line)
    return "\n".join(kept)


def reason_ok(body: str) -> tuple[bool, str]:
    chars = [c for c in reason_text(body) if c.isalnum()]
    distinct = len(set(c.lower() for c in chars))
    if len(chars) >= MIN_REASON_CHARS and distinct >= MIN_DISTINCT_CHARS:
        return True, f"มีหัวข้อเหตุผล ({len(chars)} ตัวอักษร ไม่ซ้ำ {distinct} ตัว)"
    return False, (
        f"หัวข้อ '{REASON_HEADING}' ต้องมีตัวอักษรหรือตัวเลขนอก code fence อย่างน้อย {MIN_REASON_CHARS} ตัว "
        f"และไม่ซ้ำกันอย่างน้อย {MIN_DISTINCT_CHARS} ตัว ตอนนี้มี {len(chars)} ตัว ไม่ซ้ำ {distinct} ตัว"
    )


def changed_files(root: Path, args: argparse.Namespace) -> list[str]:
    if args.files:
        try:
            text = Path(args.files).read_text(encoding="utf-8")
        except OSError as error:
            raise ConfigError(f"{args.files}: อ่านรายการไฟล์ไม่ได้ ({error})") from error
        return [line.strip() for line in text.splitlines() if line.strip()]
    result = subprocess.run(
        ["git", "diff", "--name-only", f"{args.base}...{args.head}"],
        cwd=root, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise ConfigError(f"git diff {args.base}...{args.head} ไม่สำเร็จ: {result.stderr.strip()}")
    return [line for line in result.stdout.splitlines() if line]


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ตรวจว่า PR ที่แก้โค้ดของ flow แก้เอกสารด้วย")
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--base")
    parser.add_argument("--head")
    parser.add_argument("--files", help="ไฟล์ที่มีรายชื่อไฟล์ที่เปลี่ยน บรรทัดละไฟล์")
    args = parser.parse_args(argv)
    if not args.files and not (args.base and args.head):
        parser.error("ต้องให้ --files หรือทั้ง --base และ --head")
    body = (os.environ if env is None else env).get("PR_BODY", "")
    try:
        paths = code_paths(args.root)
        changed = changed_files(args.root, args)
    except ConfigError as error:
        print(f"อ่านค่าตั้งไม่ได้: {error}")
        return 2
    code = [path for path in changed if is_code(path, paths)]
    docs = [path for path in changed if path.startswith(DOC_PREFIXES)]
    if not code:
        print("ผ่าน: PR ไม่ได้แก้โค้ดที่ feature map ระบุ")
        return 0
    print("ไฟล์ที่เป็นโค้ดของ flow:\n" + "".join(f"  {path}\n" for path in code), end="")
    if docs:
        print("ผ่าน: แก้เอกสารด้วย\n" + "".join(f"  {path}\n" for path in docs), end="")
        return 0
    ok, message = reason_ok(body)
    print(("ผ่าน: " if ok else "ไม่ผ่าน: ไม่ได้แก้ docs/ หรือ feature-map/ และ") + message)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
