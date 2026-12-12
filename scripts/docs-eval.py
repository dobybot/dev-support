from __future__ import annotations

import argparse
import json
import shutil
import statistics
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
# dev-support ไม่มีโฟลเดอร์เอกสารแยก เอกสารคือไฟล์ Markdown ที่ track ทุกไฟล์ (README, CLAUDE.md,
# SKILL.md, references/ และ README ของ MCP) ไม่นับชุดคำถามและผลวัดใน tests/docs_eval/
READABLE_SUFFIXES = (".md",)
EXCLUDED_PREFIXES = ("tests/docs_eval/",)
PROJECT = "dev-support (ศูนย์รวม skill และ MCP server ของทีม dobybot)"
CATEGORIES = ("feature", "critical", "coverage", "change", "stale")
SESSION_TIMEOUT_SECONDS = 1800

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "answer": {"type": "string"},
                    "found": {"type": "boolean"},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                    "sources": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["id", "answer", "found", "confidence", "sources"],
            },
        }
    },
    "required": ["answers"],
}

PROMPT = """คุณเป็นนักพัฒนาคนใหม่ของ {project} และอ่านได้แค่เอกสารในโฟลเดอร์นี้ ไม่มี source code
ตอบคำถามทุกข้อด้านล่างเป็นภาษาไทยจากเอกสารเท่านั้น ห้ามเดาจากความรู้ทั่วไป
- answer: คำตอบสั้น ใส่ชื่อไฟล์, path, ID หรือชื่อ service ที่เอกสารระบุ
- found: true เมื่อเอกสารตอบเรื่องนี้ได้ false เมื่อหาไม่เจอ
- confidence: high, medium หรือ low
- sources: path ของเอกสารที่ใช้ตอบ
ตอบครบทุก id

คำถาม:
{questions}
"""


@dataclass(frozen=True)
class Question:
    id: str
    category: str
    question: str
    must_include: tuple[tuple[str, ...], ...]
    must_not: tuple[str, ...]


def load_questions(path: Path) -> list[Question]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    questions = []
    for item in raw:
        if item["category"] not in CATEGORIES:
            raise ValueError(f"{item['id']}: category {item['category']!r} not in {CATEGORIES}")
        questions.append(
            Question(
                id=item["id"],
                category=item["category"],
                question=item["question"],
                must_include=tuple(tuple(group) for group in item["must_include"]),
                must_not=tuple(item.get("must_not", [])),
            )
        )
    return questions


def readable_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, check=True, capture_output=True
    ).stdout.decode()
    return sorted(
        p
        for p in out.split("\0")
        if p.endswith(READABLE_SUFFIXES) and not p.startswith(EXCLUDED_PREFIXES)
    )


def build_sandbox(target: Path) -> None:
    for name in readable_files():
        source = REPO_ROOT / name
        if source.is_file():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target / name)


def ask(model: str, questions: list[Question], sandbox: Path) -> dict:
    listing = "\n".join(f"{q.id}: {q.question}" for q in questions)
    command = [
        "claude",
        "-p",
        PROMPT.format(project=PROJECT, questions=listing),
        "--model",
        model,
        "--tools",
        "Read,Glob,Grep",
        "--permission-mode",
        "dontAsk",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--setting-sources",
        "",
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(ANSWER_SCHEMA),
    ]
    completed = subprocess.run(
        command,
        cwd=sandbox,
        capture_output=True,
        text=True,
        timeout=SESSION_TIMEOUT_SECONDS,
        check=True,
    )
    events = json.loads(completed.stdout)
    result = next(event for event in events if event.get("type") == "result")
    usage = result.get("usage", {})
    return {
        "answers": result["structured_output"]["answers"],
        "models": sorted(result.get("modelUsage", {}).keys()),
        "cost_usd": result.get("total_cost_usd"),
        "duration_ms": result.get("duration_ms"),
        "num_turns": result.get("num_turns"),
        "output_tokens": usage.get("output_tokens"),
    }


def grade_answer(question: Question, answer: dict | None) -> dict:
    if answer is None:
        return {
            "id": question.id,
            "category": question.category,
            "correct": False,
            "confident_wrong": False,
            "missing": True,
        }
    text = answer["answer"].lower()
    included = all(
        any(option.lower() in text for option in group) for group in question.must_include
    )
    forbidden = any(phrase.lower() in text for phrase in question.must_not)
    # คำตอบที่บอกเองว่าหาไม่เจอในเอกสารนับผิด แม้คำจะตรงเฉลย เช่น "ไม่พบ" ไปตรงกับเฉลย "ไม่มี test"
    # ยกเว้นหมวด stale ซึ่งคำตอบที่ถูกคือของนั้นไม่มีแล้ว
    gave_up = not answer["found"] and question.category != "stale"
    correct = included and not forbidden and not gave_up
    return {
        "id": question.id,
        "category": question.category,
        "correct": correct,
        "confident_wrong": not correct and answer["found"] and answer["confidence"] == "high",
        "missing": False,
    }


def measured_commit() -> str:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", *readable_files()],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return head + ("-dirty" if dirty else "")


def write_results(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def run(args: argparse.Namespace) -> None:
    question_sets = {name: load_questions(Path(path)) for name, path in args.set}
    sessions = []
    # เขียนผลทุกครั้งที่จบหนึ่ง session รอบที่ล้มกลางทางจึงยังเก็บ session ที่เสร็จแล้วไว้
    data = {"label": args.label, "commit": measured_commit(), "sessions": sessions}
    with tempfile.TemporaryDirectory(prefix="docs-eval-") as tmp:
        sandbox = Path(tmp)
        build_sandbox(sandbox)
        for model in args.model:
            for round_number in range(1, args.rounds + 1):
                for set_name, questions in question_sets.items():
                    print(
                        f"{model} round {round_number} set {set_name}", file=sys.stderr, flush=True
                    )
                    response = ask(model, questions, sandbox)
                    by_id = {item["id"]: item for item in response.pop("answers")}
                    sessions.append(
                        {
                            "model": model,
                            "round": round_number,
                            "set": set_name,
                            **response,
                            "answers": [by_id.get(q.id) for q in questions],
                            "grades": [grade_answer(q, by_id.get(q.id)) for q in questions],
                        }
                    )
                    write_results(Path(args.out), data)
    write_results(Path(args.out), data)


def redact(args: argparse.Namespace) -> None:
    """ตัดคำตอบของชุดที่ระบุ (ชุดปิด) ออก เหลือ grades ตัวเลข และ metadata ไว้ commit ได้"""
    data = json.loads(Path(args.results).read_text(encoding="utf-8"))
    for session in data["sessions"]:
        if session["set"] in args.hide:
            session["answers"] = None
    write_results(Path(args.out), data)


def rate(grades: list[dict], key: str) -> float:
    return sum(grade[key] for grade in grades) / len(grades) if grades else 0.0


def regrade(args: argparse.Namespace) -> None:
    question_sets = {name: load_questions(Path(path)) for name, path in args.set}
    path = Path(args.results)
    data = json.loads(path.read_text(encoding="utf-8"))
    for session in data["sessions"]:
        if session.get("answers") is None:
            continue  # redact ลบคำตอบไปแล้ว คงคะแนนเดิมไว้
        questions = question_sets[session["set"]]
        session["grades"] = [
            grade_answer(q, answer) for q, answer in zip(questions, session["answers"], strict=True)
        ]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def summarize(args: argparse.Namespace) -> None:
    data = json.loads(Path(args.results).read_text(encoding="utf-8"))
    sessions = data["sessions"]
    rows = []
    for model in sorted({s["model"] for s in sessions}):
        for set_name in sorted({s["set"] for s in sessions}):
            picked = [s for s in sessions if s["model"] == model and s["set"] == set_name]
            per_round = [rate(s["grades"], "correct") for s in picked]
            by_category = {
                category: rate(
                    [g for s in picked for g in s["grades"] if g["category"] == category], "correct"
                )
                for category in CATEGORIES
            }
            rows.append(
                {
                    "model": model,
                    "set": set_name,
                    "rounds": len(picked),
                    "accuracy_mean": statistics.mean(per_round),
                    "accuracy_min": min(per_round),
                    "accuracy_max": max(per_round),
                    "confident_wrong": rate(
                        [g for s in picked for g in s["grades"]], "confident_wrong"
                    ),
                    "by_category": by_category,
                    "cost_usd": sum(s["cost_usd"] or 0 for s in picked),
                    "duration_s_mean": statistics.mean(
                        (s["duration_ms"] or 0) / 1000 for s in picked
                    ),
                }
            )
    print(json.dumps({"label": data["label"], "commit": data.get("commit"), "rows": rows}, ensure_ascii=False, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="วัดว่า agent ที่อ่านแค่เอกสารตอบคำถามเรื่อง dev-support ได้ถูกแค่ไหน"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run")
    run_parser.add_argument(
        "--set", nargs=2, action="append", metavar=("NAME", "PATH"), required=True
    )
    run_parser.add_argument("--model", action="append", required=True)
    run_parser.add_argument("--rounds", type=int, default=3)
    run_parser.add_argument("--label", required=True)
    run_parser.add_argument("--out", required=True)
    run_parser.set_defaults(func=run)
    regrade_parser = sub.add_parser("regrade")
    regrade_parser.add_argument(
        "--set", nargs=2, action="append", metavar=("NAME", "PATH"), required=True
    )
    regrade_parser.add_argument("results")
    regrade_parser.set_defaults(func=regrade)
    redact_parser = sub.add_parser("redact")
    redact_parser.add_argument("results")
    redact_parser.add_argument("--hide", action="append", required=True, metavar="SET")
    redact_parser.add_argument("--out", required=True)
    redact_parser.set_defaults(func=redact)
    summary_parser = sub.add_parser("summarize")
    summary_parser.add_argument("results")
    summary_parser.set_defaults(func=summarize)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
