#!/usr/bin/env python3
# คัดลอกจาก components/documentation/skills/docs-adoption/scripts/check_docs.py ของ dobybot-factory ที่ 977374ff (DSF-263)
from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote


REGISTER = "docs/BASELINE_REGISTER.md"
STATUSES = ("baseline", "reference", "draft", "history")
TIER_DIRS = {f"docs/{status}/": status for status in STATUSES}
UNSTATUSED = ("docs/README.md", REGISTER)
EXEMPT_DEFAULT: tuple[str, ...] = ("docs/history/",)
# repo นี้ยกเว้นแค่ docs/history/ เขียนเป็นค่าคงที่เพราะตัวตรวจอ่านค่านี้ด้วย ast
EXEMPT_PREFIXES: tuple[str, ...] = ("docs/history/",)
CODE_ROOTS: tuple[str, ...] = ()
TOP_LEVEL: frozenset[str] = frozenset()
# ตัวตรวจเอกสารที่ repo เป้าหมายเขียนเอง อ่านแค่ค่าคงที่ EXEMPT_PREFIXES ด้วย ast ไม่รันโค้ดของ repo
REPO_CHECKERS = ("scripts/check-docs.py", "scripts/check_docs.py")
# นามสกุลไฟล์ที่พบบ่อย ใช้แยก `convex/tickets.test.ts` (ไฟล์) ออกจาก `convex/tickets.getTicket` (ชื่อฟังก์ชัน)
FILE_EXTENSIONS = frozenset(
    "ts tsx js jsx mjs cjs py pyi md mdx json yaml yml toml txt sql sh go kt kts java rb rs "
    "html css scss vue svelte swift dart php lock env ini cfg xml csv png jpg jpeg svg gif webp "
    "proto prisma graphql gql map config".split()
)
SOURCE_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".go", ".kt", ".java", ".rb", ".rs")
IDENTIFIER = re.compile(r"^[A-Za-z_]\w*$")
# link ข้าม repo ไป dobybot-factory ตรวจกับ checkout ของ factory ด้วย git cat-file ที่ ref ใน URL
FACTORY_URL = re.compile(r"^https://github\.com/dobybot/dobybot-factory/(?:blob|tree)/([^/#?]+)/([^#?]+)")
FACTORY_ROOT: Path | None = None
WARNINGS: list[str] = []
LITERAL_ERRORS = (ValueError, TypeError, SyntaxError, RecursionError, MemoryError)
LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
CODE_SPAN = re.compile(r"`([^`\n]+)`")
FENCE = re.compile(r"^\s*(```|~~~)")
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
STATUS = re.compile(r"^status:\s*(\S+)\s*$", re.M)
REGISTER_ROW = re.compile(r"^\|\s*\[[^\]]*\]\(([^)]+)\)", re.M)
PLACEHOLDER = re.compile(r"[*<>{}$]|\.\.\.")
HOW_TO_FIX = (
    "แก้ link หรือ path ให้ชี้ของที่มีอยู่จริง ถ้าเนื้อหาอธิบายโค้ดที่ลบแล้ว ให้ตัดออก หรือย้ายไฟล์ไป docs/history/ "
    "กติกาอยู่ที่ docs/baseline/governance/document-governance.md"
)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str
    detail: str

    def render(self) -> str:
        return f"{self.path}:{self.line}: {self.kind}: {self.detail}"


def top_level_dirs(root: Path) -> tuple[str, ...]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True
    ).stdout.decode()
    return tuple(sorted({p.split("/", 1)[0] + "/" for p in out.split("\0") if "/" in p}))


def top_level_entries(root: Path) -> frozenset[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True
    ).stdout.decode()
    return frozenset(p.split("/", 1)[0] for p in out.split("\0") if p)


@dataclass(frozen=True)
class RepoExempt:
    prefixes: tuple[str, ...]
    source: str | None
    warnings: tuple[str, ...]


def repo_exempt(root: Path) -> RepoExempt:
    """อ่าน EXEMPT_PREFIXES จากตัวตรวจของ repo เป้าหมายด้วย ast ไม่รันโค้ด ถ้าเจอแต่อ่านไม่ได้ให้คืนคำเตือน"""
    warnings: list[str] = []
    for rel in REPO_CHECKERS:
        path = root / rel
        if not path.is_file():
            continue
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        try:
            tree = ast.parse(source)
        except LITERAL_ERRORS as error:
            if "EXEMPT_PREFIXES" in source:
                warnings.append(f"{rel}: มี EXEMPT_PREFIXES แต่อ่านไฟล์ไม่ได้ ({type(error).__name__}) จึงไม่ใช้รายการนี้")
            continue
        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            else:
                continue
            if not any(isinstance(t, ast.Name) and t.id == "EXEMPT_PREFIXES" for t in targets):
                continue
            try:
                found = ast.literal_eval(value)
            except LITERAL_ERRORS as error:
                warnings.append(
                    f"{rel}:{node.lineno}: EXEMPT_PREFIXES ไม่ใช่ค่าคงที่ ({type(error).__name__}) จึงไม่ใช้รายการนี้"
                )
                continue
            if isinstance(found, (tuple, list)) and all(isinstance(p, str) for p in found):
                return RepoExempt(tuple(found), rel, tuple(warnings))
            warnings.append(f"{rel}:{node.lineno}: EXEMPT_PREFIXES ต้องเป็น tuple หรือ list ของ str จึงไม่ใช้รายการนี้")
    return RepoExempt((), None, tuple(warnings))


def exempt_prefixes(
    root: Path, extra: list[str] | tuple[str, ...], use_repo: bool = True
) -> tuple[str, ...]:
    """รวมค่าตั้งต้น รายการของ repo เป้าหมาย และ --exempt ตัด prefix ว่างทิ้ง และจดคำเตือนลง WARNINGS"""
    repo = repo_exempt(root) if use_repo else RepoExempt((), None, ())
    WARNINGS[:] = list(repo.warnings)
    merged: list[str] = []
    for prefix in (*EXEMPT_DEFAULT, *repo.prefixes, *extra):
        if not prefix.strip():
            WARNINGS.append("ตัด prefix ว่างทิ้ง เพราะ prefix ว่างทำให้ไม่ตรวจทุกไฟล์")
            continue
        if not prefix.endswith("/"):
            WARNINGS.append(f"prefix {prefix!r} ไม่ลงท้ายด้วย / จึงยกเว้นทุก path ที่ขึ้นต้นด้วยคำนี้ด้วย")
        merged.append(prefix)
    return tuple(dict.fromkeys(merged))


def find_factory_root(start: Path) -> Path | None:
    """checkout ของ dobybot-factory ที่สคริปต์นี้อยู่ ถ้าสคริปต์ถูกคัดลอกไป repo อื่นจะได้ None"""
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], cwd=start, check=True, capture_output=True
        ).stdout.decode().strip()
        url = subprocess.run(
            ["git", "remote", "get-url", "origin"], cwd=top, check=True, capture_output=True
        ).stdout.decode().strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(top) if url.rstrip("/").removesuffix(".git").endswith("dobybot-factory") else None


def factory_root_arg(parser: argparse.ArgumentParser, path: Path | None) -> Path | None:
    """--factory-root ที่ไม่ใช่ folder ให้จบด้วยข้อความ แทน crash ตอนรัน git ใน folder ที่ไม่มี"""
    if path is None:
        return None
    if not path.is_dir():
        parser.error(f"--factory-root ไม่ใช่ folder ที่มีอยู่: {path}")
    return path.resolve()


def factory_link_exists(url: str) -> bool | None:
    """True หรือ False เมื่อตรวจได้ None เมื่อไม่ใช่ link ไป factory หรือไม่มี checkout หรือ ref"""
    match = FACTORY_URL.match(url)
    if not match or FACTORY_ROOT is None:
        return None
    ref, rel = match.group(1), posixpath.normpath(unquote(match.group(2)).rstrip("/"))
    for candidate in (f"origin/{ref}", ref):
        known = subprocess.run(
            ["git", "rev-parse", "--verify", "-q", f"{candidate}^{{commit}}"],
            cwd=FACTORY_ROOT,
            capture_output=True,
        )
        if known.returncode == 0:
            found = subprocess.run(
                ["git", "cat-file", "-e", f"{candidate}:{rel}"], cwd=FACTORY_ROOT, capture_output=True
            )
            return found.returncode == 0
    return None


def tracked_markdown(root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "*.md"],
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout.decode()
    return sorted(p for p in out.split("\0") if p and (root / p).is_file())


def is_exempt(path: str) -> bool:
    return path.startswith(EXEMPT_PREFIXES) or "/node_modules/" in path


def status_of(text: str) -> str | None:
    match = FRONTMATTER.match(text)
    if not match:
        return None
    found = STATUS.search(match.group(1))
    return found.group(1) if found else None


def resolve(doc: str, target: str) -> str | None:
    # link ใน markdown มัก encode ช่องว่างเป็น %20 ต้องถอดก่อนเทียบกับชื่อไฟล์จริง
    target = unquote(target.split("#", 1)[0].split("?", 1)[0])
    if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("//"):
        return None
    if PLACEHOLDER.search(target):
        return None
    if target.startswith("/"):
        rel = posixpath.normpath(target.lstrip("/"))
        # `/guide/x` ที่ชั้นแรกไม่ใช่ของใน repo คือ route ของแอป ไม่ใช่ path
        # ยกเว้นที่ลงท้าย .md ซึ่งเป็นเอกสาร ไม่ใช่ route จึงยังตรวจเพื่อจับชั้นแรกที่พิมพ์ผิด
        if TOP_LEVEL and rel.split("/", 1)[0] not in TOP_LEVEL and not rel.endswith(".md"):
            return None
        return rel
    return posixpath.normpath(posixpath.join(posixpath.dirname(doc), target))


def code_path(token: str) -> str | None:
    token = token.strip().rstrip(".,:;")
    if " " in token or PLACEHOLDER.search(token) or not token.startswith(CODE_ROOTS):
        return None
    return posixpath.normpath(token.split("#", 1)[0].split(":", 1)[0])


def symbol_ref(root: Path, rel: str) -> bool:
    """`convex/tickets.getTicket` คือฟังก์ชัน getTicket ใน convex/tickets.ts ไม่ใช่ไฟล์ที่หายไป"""
    module, dot, name = rel.rpartition(".")
    if not dot or not IDENTIFIER.match(name) or name.lower() in FILE_EXTENSIONS:
        return False
    return any((root / f"{module}{ext}").is_file() for ext in SOURCE_EXTENSIONS)


def exists(root: Path, rel: str) -> bool:
    if rel.startswith("../") or rel == "..":
        return True
    if (root / rel).exists():
        return True
    # normpath ตัด / ท้ายทิ้ง แต่ pattern อย่าง `.claude/worktrees/` ใน .gitignore จับเฉพาะ folder
    # จึงถามทั้งแบบไฟล์และแบบ folder ตัวใดตัวหนึ่งถูก ignore ก็ถือว่ามีอยู่
    return any(
        subprocess.run(["git", "check-ignore", "-q", "--no-index", candidate], cwd=root).returncode == 0
        for candidate in (rel, f"{rel}/")
    )


def path_findings(root: Path, doc: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    in_fence = False
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for match in LINK.finditer(line):
            if factory_link_exists(match.group(1)) is False:
                findings.append(Finding(doc, number, "broken-link", match.group(1)))
                continue
            rel = resolve(doc, match.group(1))
            if rel is not None and not exists(root, rel):
                findings.append(Finding(doc, number, "broken-link", match.group(1)))
        for match in CODE_SPAN.finditer(line):
            rel = code_path(match.group(1))
            beside = posixpath.normpath(posixpath.join(posixpath.dirname(doc), rel)) if rel else None
            if (
                rel is not None
                and not exists(root, rel)
                and not (root / beside).exists()
                and not symbol_ref(root, rel)
            ):
                findings.append(Finding(doc, number, "missing-path", match.group(1)))
    return findings


def status_findings(doc: str, text: str) -> list[Finding]:
    if not doc.startswith("docs/") or doc in UNSTATUSED or is_exempt(doc):
        return []
    status = status_of(text)
    if status is None:
        return [Finding(doc, 1, "no-status", f"ต้องมี frontmatter status: {' | '.join(STATUSES)}")]
    if status not in STATUSES:
        return [Finding(doc, 1, "bad-status", f"status: {status} ไม่อยู่ใน {' | '.join(STATUSES)}")]
    for prefix, tier in TIER_DIRS.items():
        if doc.startswith(prefix) and status != tier:
            return [Finding(doc, 1, "status-dir", f"อยู่ใต้ {prefix} แต่ status: {status}")]
    return []


def register_findings(root: Path, statuses: dict[str, str | None]) -> list[Finding]:
    register = root / REGISTER
    if not register.is_file():
        if any(status == "baseline" for status in statuses.values()):
            return [Finding(REGISTER, 1, "register", "มีเอกสาร status: baseline แต่ไม่พบทะเบียน Baseline")]
        return []
    rows = {
        posixpath.normpath(posixpath.join("docs", m.group(1).split("#", 1)[0]))
        for m in REGISTER_ROW.finditer(register.read_text(encoding="utf-8"))
    }
    baselines = {doc for doc, status in statuses.items() if status == "baseline"}
    findings = [
        Finding(doc, 1, "register", f"status: baseline แต่ไม่อยู่ใน {REGISTER}")
        for doc in sorted(baselines - rows)
    ]
    findings += [
        Finding(REGISTER, 1, "register", f"{row} อยู่ในทะเบียนแต่ไม่มีไฟล์หรือไม่ใช่ status: baseline")
        for row in sorted(rows - baselines)
    ]
    return findings


def collect(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    statuses: dict[str, str | None] = {}
    for doc in tracked_markdown(root):
        if is_exempt(doc):
            continue
        text = (root / doc).read_text(encoding="utf-8", errors="replace")
        # เก็บ status ทุกไฟล์ ไม่เฉพาะ docs/ เพราะโครง component-first วาง Baseline ไว้ใน components/ และ workflows/
        statuses[doc] = status_of(text)
        findings += path_findings(root, doc, text)
        findings += status_findings(doc, text)
    findings += register_findings(root, statuses)
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="ตรวจ link, path, status และทะเบียน Baseline ของเอกสาร"
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--report", action="store_true", help="พิมพ์ทุกจุดที่พบแล้วจบด้วย 0")
    parser.add_argument("--exempt", action="append", default=[], help="prefix ของ path ที่ไม่ตรวจ ใส่ซ้ำได้ รวมกับ docs/history/ และ EXEMPT_PREFIXES ใน scripts/check-docs.py ของ repo")
    parser.add_argument("--no-repo-exempt", action="store_true", help="ไม่อ่าน EXEMPT_PREFIXES จาก repo เป้าหมาย")
    parser.add_argument(
        "--factory-root",
        type=Path,
        help="checkout ของ dobybot-factory สำหรับตรวจ link ข้าม repo ค่าตั้งต้นคือ checkout ที่สคริปต์นี้อยู่ ถ้าเป็น factory",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    global CODE_ROOTS, EXEMPT_PREFIXES, TOP_LEVEL, FACTORY_ROOT
    CODE_ROOTS = top_level_dirs(root)
    TOP_LEVEL = top_level_entries(root)
    EXEMPT_PREFIXES = exempt_prefixes(root, args.exempt, use_repo=not args.no_repo_exempt)
    FACTORY_ROOT = factory_root_arg(parser, args.factory_root) or find_factory_root(Path(__file__).parent)
    for warning in WARNINGS:
        print(f"คำเตือน: {warning}", file=sys.stderr)
    findings = collect(root)
    if args.report:
        source = None if args.no_repo_exempt else repo_exempt(root).source
        print(
            "ยกเว้น: " + ", ".join(EXEMPT_PREFIXES) + (f" (อ่านจาก {source} ด้วย)" if source else ""),
            file=sys.stderr,
        )
        for f in findings:
            print(f.render())
        print(f"รวม {len(findings)} จุด ใน {len({f.path for f in findings})} ไฟล์", file=sys.stderr)
        return 0
    if findings:
        for f in findings:
            print(f.render())
        print(f"\n{HOW_TO_FIX}", file=sys.stderr)
        return 1
    print("เอกสารผ่าน: link, path, status และทะเบียน Baseline ครบ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
