"""usage: PR_BODY=... python3 scripts/check-doc-change.py (--base SHA --head SHA | --files FILE)

ตรวจว่า PR ที่แก้โค้ดของ flow แก้เอกสารด้วย
- โค้ดของ flow คือ path ในรายการ `code:` ของทุก capability ใน feature-map/*.yaml และ *.yml
  อ่านด้วย PyYAML (yaml.safe_load) แต่ละ path ต้องเป็นไฟล์หรือโฟลเดอร์ที่ git track อยู่
  โฟลเดอร์หมายถึงทุกไฟล์ข้างใน ห้ามมี glob, `.`, `..`, `//` หรือ / นำหน้า
- ถ้า PR แก้ไฟล์ที่ตรงกับรายการนี้ ต้องเพิ่มหรือแก้ไฟล์ .md ที่ไม่ว่างใน docs/ (ไม่นับโฟลเดอร์ history)
  หรือแก้ไฟล์ yaml ใน feature-map/ ที่มีอยู่แล้วบน base (การลบเอกสารหรือเพิ่ม feature map ใหม่ไม่นับ)
  หรือเนื้อ PR มีหัวข้อ `## เหตุผลที่ไม่แก้เอกสาร` ที่ผ่านเกณฑ์ของ scripts/pr_reason.py
- รายการไฟล์ที่เปลี่ยนมาจาก `git diff -z --no-renames` การย้ายไฟล์จึงนับทั้งชื่อเก่าและชื่อใหม่
- เนื้อ PR อ่านจาก env PR_BODY เท่านั้น workflow ส่งผ่าน `env:` ไม่ต่อเข้า shell
- workflow รันตัวตรวจฉบับของ base ด้วย `python -I` กับ checkout ของ PR (--root) PR จึงแก้ตัวตรวจที่ตัดสินตัวเองไม่ได้
  และโหลดโมดูลข้างเคียงจากไฟล์ข้างตัวตรวจโดยตรง ไม่ผ่าน sys.path
exit 0 ผ่าน, 1 ไม่ผ่าน, 2 อ่าน feature map หรือรายการไฟล์ไม่ได้ (ไม่ถือว่าผ่าน)
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import importlib.util
import os
from pathlib import Path, PurePosixPath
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
FEATURE_MAP = "feature-map"
REASON_HEADING = "## เหตุผลที่ไม่แก้เอกสาร"
GLOB_CHARS = set("*?[]{}")


class ConfigError(Exception):
    pass


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True)
    if result.returncode != 0:
        raise ConfigError(f"git {' '.join(args)} ไม่สำเร็จ: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def split_z(raw: bytes) -> list[str]:
    return [path for path in raw.decode("utf-8", errors="surrogateescape").split("\0") if path]


def normalize(entry: object, where: str) -> str:
    if not isinstance(entry, str) or not entry.strip():
        raise ConfigError(f"{where}: ต้องเป็น path ที่ไม่ว่าง ได้ {entry!r}")
    raw = entry.strip()
    if GLOB_CHARS & set(raw) or "\\" in raw:
        raise ConfigError(f"{where}: ห้ามใช้ glob หรือ backslash ใน {raw!r}")
    body = raw[:-1] if raw.endswith("/") else raw
    if raw.startswith("/") or any(part in ("", ".", "..") for part in body.split("/")):
        raise ConfigError(f"{where}: path {raw!r} ต้องเป็น path ตรงจาก root ของ repo ไม่มี //, . หรือ ..")
    return str(PurePosixPath(body))


def code_paths(root: Path, tracked: set[str]) -> list[str]:
    """path ของโค้ดจาก feature map โฟลเดอร์ลงท้ายด้วย / รูปแบบที่ไม่ตรงเป็น ConfigError พร้อมชื่อไฟล์"""
    try:
        strict_yaml = load_sibling("strict_yaml")
    except ImportError as error:
        raise ConfigError("ไม่มี PyYAML ติดตั้งด้วย scripts/requirements-docs-gate.txt") from error
    files = strict_yaml.feature_map_files(root)
    if not files:
        raise ConfigError(f"{FEATURE_MAP}/: ไม่มีไฟล์ *.yaml หรือ *.yml")
    tracked_dirs = {str(parent) for path in tracked for parent in PurePosixPath(path).parents} - {"."}
    paths: list[str] = []
    for path in files:
        name = f"{FEATURE_MAP}/{path.name}"
        try:
            data = strict_yaml.load(path)
        except (OSError, UnicodeDecodeError, strict_yaml.YAMLError) as error:
            raise ConfigError(f"{name}: อ่าน YAML ไม่ได้ ({error})") from error
        capabilities = data.get("capabilities") if isinstance(data, dict) else None
        if not isinstance(capabilities, list) or not capabilities:
            raise ConfigError(f"{name}: capabilities ต้องเป็น list ที่ไม่ว่าง")
        for index, capability in enumerate(capabilities):
            if not isinstance(capability, dict):
                raise ConfigError(f"{name}: capabilities[{index}] ต้องเป็น mapping")
            where = f"{name}: capability {capability.get('key', index)}"
            code = capability.get("code")
            if not isinstance(code, list) or not code:
                raise ConfigError(f"{where}: code ต้องเป็น list ที่ไม่ว่าง")
            for entry in code:
                clean = normalize(entry, where)
                if clean in tracked and not entry.strip().endswith("/"):
                    paths.append(clean)
                elif clean in tracked_dirs:
                    paths.append(clean + "/")
                else:
                    raise ConfigError(f"{where}: {entry!r} ไม่ใช่ไฟล์หรือโฟลเดอร์ที่ git track อยู่")
    return paths


def is_code(path: str, paths: Sequence[str]) -> bool:
    return any(path.startswith(entry) if entry.endswith("/") else path == entry for entry in paths)


def is_doc(root: Path, path: str, status: str) -> bool:
    """เอกสารที่นับ: .md ใน docs/ ที่เพิ่มหรือแก้และไม่ว่าง หรือ yaml ใน feature-map/ ที่แก้ (มีอยู่แล้วบน base)"""
    lower = path.lower()
    if lower.startswith("docs/") and "/history/" not in f"/{lower}":
        return status in ("A", "M") and lower.endswith(".md") and (root / path).is_file() and (root / path).stat().st_size > 0
    return status == "M" and lower.startswith(f"{FEATURE_MAP}/") and path.count("/") == 1 and lower.endswith((".yaml", ".yml"))


def changed_files(root: Path, args: argparse.Namespace) -> list[tuple[str, str]]:
    """(สถานะ, path) จาก git diff --name-status โหมด --files ถือว่าทุกไฟล์ถูกแก้ (M)"""
    if args.files:
        try:
            text = Path(args.files).read_text(encoding="utf-8")
        except OSError as error:
            raise ConfigError(f"{args.files}: อ่านรายการไฟล์ไม่ได้ ({error})") from error
        return [("M", line.strip()) for line in text.splitlines() if line.strip()]
    fields = split_z(git(root, "diff", "-z", "--name-status", "--no-renames", f"{args.base}...{args.head}"))
    if len(fields) % 2:
        raise ConfigError("อ่านผลของ git diff --name-status ไม่ได้")
    return [(fields[i][0], fields[i + 1]) for i in range(0, len(fields), 2)]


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
        tracked = set(split_z(git(args.root, "ls-files", "-z")))
        paths = code_paths(args.root, tracked)
        changed = changed_files(args.root, args)
    except ConfigError as error:
        print(f"อ่านค่าตั้งไม่ได้: {error}")
        return 2
    code = [path for _, path in changed if is_code(path, paths)]
    docs = [path for status, path in changed if is_doc(args.root, path, status)]
    if not code:
        print("ผ่าน: PR ไม่ได้แก้โค้ดที่ feature map ระบุ")
        return 0
    print("ไฟล์ที่เป็นโค้ดของ flow:\n" + "".join(f"  {path}\n" for path in code), end="")
    if docs:
        print("ผ่าน: แก้เอกสารด้วย\n" + "".join(f"  {path}\n" for path in docs), end="")
        return 0
    ok, message = pr_reason.check(body, REASON_HEADING)
    prefix = "ผ่าน: " if ok else "ไม่ผ่าน: ไม่ได้แก้ .md ใน docs/ หรือ yaml ใน feature-map/ และ"
    print(prefix + message)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
