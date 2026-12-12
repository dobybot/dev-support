from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/docs-eval.py"
SPEC = importlib.util.spec_from_file_location("docs_eval", SCRIPT)
assert SPEC and SPEC.loader
docs_eval = importlib.util.module_from_spec(SPEC)
sys.modules["docs_eval"] = docs_eval
SPEC.loader.exec_module(docs_eval)

QUESTION = docs_eval.Question(
    id="Q01",
    category="stale",
    question="SIP Edge ยังอยู่ไหม",
    must_include=(("ไม่มี", "removed"), ("voice-runtime", "voice_runtime")),
    must_not=("sip edge ยังใช้",),
)


def answer(text: str, found: bool = True, confidence: str = "high") -> dict:
    return {"id": "Q01", "answer": text, "found": found, "confidence": confidence, "sources": []}


class GradeAnswerTest(unittest.TestCase):
    def test_correct_when_every_group_matches_case_insensitively(self) -> None:
        grade = docs_eval.grade_answer(QUESTION, answer("ไม่มีแล้ว Voice-Runtime รับ SIP เอง"))
        self.assertTrue(grade["correct"])
        self.assertFalse(grade["confident_wrong"])

    def test_wrong_when_one_group_is_missing(self) -> None:
        grade = docs_eval.grade_answer(QUESTION, answer("ไม่มีแล้ว"))
        self.assertFalse(grade["correct"])
        self.assertTrue(grade["confident_wrong"])

    def test_forbidden_phrase_overrides_matching_groups(self) -> None:
        grade = docs_eval.grade_answer(QUESTION, answer("ไม่มี voice-runtime แต่ SIP Edge ยังใช้อยู่"))
        self.assertFalse(grade["correct"])

    def test_wrong_but_not_found_is_not_confident_wrong(self) -> None:
        grade = docs_eval.grade_answer(QUESTION, answer("หาไม่เจอ", found=False, confidence="low"))
        self.assertFalse(grade["correct"])
        self.assertFalse(grade["confident_wrong"])

    def test_not_found_counts_as_wrong_outside_stale(self) -> None:
        question = docs_eval.Question(
            id="V01", category="coverage", question="test ไหนคุม", must_include=(("ไม่พบ", "ไม่มี"),), must_not=()
        )
        grade = docs_eval.grade_answer(question, answer("ไม่พบในเอกสาร", found=False, confidence="low") | {"id": "V01"})
        self.assertFalse(grade["correct"])

    def test_not_found_can_be_correct_in_stale(self) -> None:
        grade = docs_eval.grade_answer(
            QUESTION, answer("ไม่มีแล้ว ใช้ voice-runtime แทน", found=False, confidence="medium")
        )
        self.assertTrue(grade["correct"])

    def test_missing_answer_counts_as_wrong(self) -> None:
        grade = docs_eval.grade_answer(QUESTION, None)
        self.assertFalse(grade["correct"])
        self.assertTrue(grade["missing"])


class LoadQuestionsTest(unittest.TestCase):
    def test_rejects_unknown_category(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.json"
            path.write_text(
                json.dumps(
                    [{"id": "Q1", "category": "other", "question": "x", "must_include": [["a"]]}]
                ),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                docs_eval.load_questions(path)


class RedactTest(unittest.TestCase):
    def test_redact_drops_answers_of_hidden_set_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "r.json", Path(tmp) / "o.json"
            sessions = [
                {"set": "open", "answers": [answer("a")], "grades": [{"correct": True}]},
                {"set": "closed", "answers": [answer("b")], "grades": [{"correct": False}]},
            ]
            source.write_text(json.dumps({"label": "x", "sessions": sessions}), encoding="utf-8")
            docs_eval.redact(argparse.Namespace(results=str(source), hide=["closed"], out=str(out)))
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertIsNotNone(data["sessions"][0]["answers"])
            self.assertIsNone(data["sessions"][1]["answers"])
            self.assertEqual(data["sessions"][1]["grades"], [{"correct": False}])

    def test_regrade_skips_redacted_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            results, questions = Path(tmp) / "r.json", Path(tmp) / "q.json"
            questions.write_text(json.dumps([{
                "id": "Q1", "category": "feature", "question": "q", "answer": "a",
                "evidence": [], "must_include": [["ok"]], "must_not": [],
            }]), encoding="utf-8")
            sessions = [
                {"set": "open", "answers": [answer("ok")], "grades": []},
                {"set": "closed", "answers": None, "grades": [{"correct": False}]},
            ]
            results.write_text(json.dumps({"label": "x", "sessions": sessions}), encoding="utf-8")
            docs_eval.regrade(argparse.Namespace(set=[("open", str(questions))], results=str(results)))
            data = json.loads(results.read_text(encoding="utf-8"))
            self.assertTrue(data["sessions"][0]["grades"][0]["correct"])
            self.assertEqual(data["sessions"][1]["grades"], [{"correct": False}])


class SandboxTest(unittest.TestCase):
    def test_sandbox_holds_docs_but_no_source_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = Path(tmp)
            docs_eval.build_sandbox(sandbox)
            self.assertTrue((sandbox / "README.md").is_file())
            self.assertTrue((sandbox / "AGENTS.md").is_file())
            self.assertTrue((sandbox / "mcp/artemis/README.md").is_file())
            self.assertTrue(any(sandbox.glob("skills/*/*/SKILL.md")))
            files = [p for p in sandbox.rglob("*") if p.is_file()]
            self.assertTrue(all(p.suffix == ".md" for p in files), files)
            self.assertFalse((sandbox / "install.sh").exists())
            self.assertFalse((sandbox / "tests/docs_eval").exists())


if __name__ == "__main__":
    unittest.main()
