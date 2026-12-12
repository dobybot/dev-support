"""usage: PR_BODY=... python3 scripts/check-doc-change.py (--base SHA --head SHA | --files FILE)

ตรวจว่า PR ที่แก้โค้ดของ flow แก้เอกสารด้วย
- โค้ดของ flow คือ path ในรายการ `code:` ของทุก capability ใน feature-map/*.yaml และ *.yml
  อ่านด้วย PyYAML (yaml.safe_load) แต่ละ path ต้องเป็นไฟล์หรือโฟลเดอร์ที่ git track อยู่
  โฟลเดอร์หมายถึงทุกไฟล์ข้างใน ห้ามมี glob, `.`, `..`, `//` หรือ / นำหน้า
  โหมด --base รวมรายการ `code:` ของ feature map บน base ด้วย PR จึงถอด path ออกจากรายการเพื่อหลบ gate ไม่ได้
  feature map ที่เป็น symlink หรือมี key ซ้ำอ่านไม่ได้
- ถ้า PR แก้ไฟล์ที่ตรงกับรายการนี้ ต้องมีเอกสารที่เปลี่ยนจริงอย่างน้อยหนึ่งไฟล์ คือ
  ไฟล์ `.md` ใน `docs/` (ไม่นับโฟลเดอร์ history) ที่ลำดับของตัวอักษรที่เห็นต่างจากฉบับบน merge-base
  (ไฟล์ใหม่ต้องมีตัวอักษรและไม่ซ้ำลำดับกับเอกสารใดบน base) หรือไฟล์ yaml ใน feature-map/ ที่มีอยู่บน base และมีค่าใหม่หลังแปลง YAML
  อ่านเนื้อจาก commit ของ head และ merge-base ไม่อ่านจาก working tree (ใน CI เป็น merge commit)
  การลบไฟล์, การเปลี่ยนแค่ mode ช่องว่าง การตัดบรรทัด comment หรือ frontmatter, การคัดลอกหรือย้าย, symlink, binary
  และ feature map ไฟล์ใหม่ไม่นับ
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


def base_code_paths(root: Path, base: str) -> list[str]:
    """รายการ `code:` ของ feature map บน base แต่ละตัวใช้ได้ทั้งเป็นไฟล์และโฟลเดอร์"""
    strict_yaml = load_sibling("strict_yaml")
    names = split_z(git(root, "ls-tree", "-z", "--name-only", base, f"{FEATURE_MAP}/"))
    entries: list[str] = []
    for name in names:
        if not name.lower().endswith((".yaml", ".yml")):
            continue
        try:
            data = strict_yaml.yaml.load(git(root, "show", f"{base}:{name}").decode("utf-8"), Loader=strict_yaml.DuplicateKeyLoader)  # noqa: S506
        except (UnicodeDecodeError, strict_yaml.YAMLError) as error:
            raise ConfigError(f"{name} บน base: อ่าน YAML ไม่ได้ ({error})") from error
        for capability in (data or {}).get("capabilities") or [] if isinstance(data, dict) else []:
            for entry in capability.get("code") or [] if isinstance(capability, dict) else []:
                if isinstance(entry, str) and entry.strip().strip("/"):
                    clean = entry.strip().strip("/")
                    entries += [clean, clean + "/"]
    return entries


def is_code(path: str, paths: Sequence[str]) -> bool:
    return any(path.startswith(entry) if entry.endswith("/") else path == entry for entry in paths)


def leaves(data: object, path: tuple = ()) -> set[tuple]:
    """ค่าปลายของ YAML พร้อม key ที่พาไปถึง (ไม่รวมลำดับใน list) การเรียงใหม่หรือลบอย่างเดียวจึงไม่นับ"""
    if isinstance(data, dict):
        return set().union(*(leaves(value, path + (str(key),)) for key, value in data.items())) if data else set()
    if isinstance(data, list):
        return set().union(*(leaves(item, path) for item in data)) if data else set()
    return {(path, str(data))}


def base_text(root: Path, base: str, path: str) -> str | None:
    """เนื้อของไฟล์บน merge-base ของ base กับ head None เมื่อไม่มีไฟล์"""
    result = subprocess.run(["git", "show", f"{base}:{path}"], cwd=root, capture_output=True)
    return result.stdout.decode("utf-8") if result.returncode == 0 else None


def base_doc_sequences(root: Path, base: str) -> set[tuple[str, ...]]:
    """ลำดับของตัวอักษรของทุกเอกสาร .md ใน docs/ บน base ใช้จับเอกสารใหม่ที่คัดลอกหรือย้ายมาโดยไม่แก้"""
    sequences: set[tuple[str, ...]] = set()
    for path in split_z(git(root, "ls-tree", "-r", "-z", "--name-only", base, "docs/")):
        if path.endswith(".md"):
            try:
                sequences.add(tuple(pr_reason.doc_words(base_text(root, base, path) or "")))
            except UnicodeDecodeError:
                continue
    return sequences


def blob_mode(root: Path, commit: str, path: str) -> str | None:
    line = git(root, "ls-tree", "-z", commit, "--", path).decode("utf-8", "replace").split("\0")[0]
    return line.split(" ", 1)[0] if line else None


def is_doc(root: Path, path: str, status: str, args: argparse.Namespace) -> bool:
    """เอกสารที่เปลี่ยนจริง ดูกติกาในหัวไฟล์"""
    is_md = path.startswith("docs/") and path.endswith(".md") and "/history/" not in path.lower()
    is_map = path.startswith(f"{FEATURE_MAP}/") and path.count("/") == 1 and path.endswith((".yaml", ".yml"))
    if not (is_md or is_map):
        return False
    if args.files:
        target = root / path
        return not target.is_symlink() and target.is_file() and target.stat().st_size > 0
    if status not in ("A", "M") or (is_map and status != "M"):
        return False
    if blob_mode(root, args.head, path) not in ("100644", "100755"):
        return False
    try:
        head = base_text(root, args.head, path) or ""
        before = base_text(root, args.merge_base, path)
    except UnicodeDecodeError:
        return False
    if "\0" in head:
        return False
    if is_map:
        strict_yaml = load_sibling("strict_yaml")
        try:
            loader = strict_yaml.DuplicateKeyLoader
            new = leaves(strict_yaml.yaml.load(head, Loader=loader))  # noqa: S506
            old = leaves(strict_yaml.yaml.load(before or "", Loader=loader))  # noqa: S506
            return bool(new - old)
        except strict_yaml.YAMLError:
            return False
    words = tuple(pr_reason.doc_words(head))
    if not words:
        return False
    if before is not None:
        return words != tuple(pr_reason.doc_words(before))
    return words not in args.base_sequences()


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
        if args.base:
            paths += base_code_paths(args.root, args.base)
            args.merge_base = git(args.root, "merge-base", args.base, args.head).decode().strip()
            cache: dict[str, set[tuple[str, ...]]] = {}
            args.base_sequences = lambda: cache.setdefault("s", base_doc_sequences(args.root, args.merge_base))
        changed = changed_files(args.root, args)
    except ConfigError as error:
        print(f"อ่านค่าตั้งไม่ได้: {error}")
        return 2
    code = [path for _, path in changed if is_code(path, paths)]
    try:
        docs = [path for status, path in changed if is_doc(args.root, path, status, args)]
    except ConfigError as error:
        print(f"อ่านค่าตั้งไม่ได้: {error}")
        return 2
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
