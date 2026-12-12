"""usage: PR_BODY=... python3 scripts/check-doc-change.py (--base SHA --head SHA | --files FILE)

ตรวจว่า PR ที่แก้โค้ดของ flow แก้เอกสารด้วย
- โค้ดของ flow คือ path ในรายการ `code:` ของทุก capability ใน feature-map/*.yaml และ *.yml
  อ่านด้วย PyYAML (yaml.safe_load) แต่ละ path ต้องเป็นไฟล์หรือโฟลเดอร์ที่ git track อยู่
  โฟลเดอร์หมายถึงทุกไฟล์ข้างใน ห้ามมี glob, `.`, `..`, `//` หรือ / นำหน้า
- ถ้า PR แก้ไฟล์ที่ตรงกับรายการนี้ ต้องแก้ไฟล์ .md ใน docs/ (ไม่นับ docs/history/) หรือ .yaml/.yml ใน feature-map/
  หรือเนื้อ PR มีหัวข้อ `## เหตุผลที่ไม่แก้เอกสาร` ที่ผ่านเกณฑ์ของ scripts/pr_reason.py
- รายการไฟล์ที่เปลี่ยนมาจาก `git diff -z --no-renames` การย้ายไฟล์จึงนับทั้งชื่อเก่าและชื่อใหม่
- เนื้อ PR อ่านจาก env PR_BODY เท่านั้น workflow ส่งผ่าน `env:` ไม่ต่อเข้า shell
exit 0 ผ่าน, 1 ไม่ผ่าน, 2 อ่าน feature map หรือรายการไฟล์ไม่ได้ (ไม่ถือว่าผ่าน)
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_reason  # noqa: E402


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
        import yaml
    except ImportError as error:
        raise ConfigError("ไม่มี PyYAML ติดตั้งด้วย scripts/requirements-docs-gate.txt") from error
    files = sorted([*(root / FEATURE_MAP).glob("*.yaml"), *(root / FEATURE_MAP).glob("*.yml")])
    if not files:
        raise ConfigError(f"{FEATURE_MAP}/: ไม่มีไฟล์ *.yaml หรือ *.yml")
    tracked_dirs = {str(parent) for path in tracked for parent in PurePosixPath(path).parents} - {"."}
    paths: list[str] = []
    for path in files:
        name = f"{FEATURE_MAP}/{path.name}"
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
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


def is_doc(path: str) -> bool:
    if path.startswith("docs/") and not path.startswith("docs/history/"):
        return path.endswith(".md")
    return path.startswith(f"{FEATURE_MAP}/") and path.count("/") == 1 and path.endswith((".yaml", ".yml"))


def changed_files(root: Path, args: argparse.Namespace) -> list[str]:
    if args.files:
        try:
            text = Path(args.files).read_text(encoding="utf-8")
        except OSError as error:
            raise ConfigError(f"{args.files}: อ่านรายการไฟล์ไม่ได้ ({error})") from error
        return [line.strip() for line in text.splitlines() if line.strip()]
    return split_z(git(root, "diff", "-z", "--name-only", "--no-renames", f"{args.base}...{args.head}"))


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
    code = [path for path in changed if is_code(path, paths)]
    docs = [path for path in changed if is_doc(path)]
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
