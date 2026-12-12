"""อ่านหัวข้อเหตุผลจากเนื้อ PR ใช้ร่วมกันโดย check-doc-change.py และ check-id-links.py

ก่อนหาหัวข้อจะตัดออก: comment HTML (ทั้งที่ปิดและไม่ปิด), code fence ทั้ง ``` และ ~~~
(ปิดเมื่อเจอตัวเดียวกันยาวเท่าหรือยาวกว่าตัวเปิด ไม่ปิดถือว่าถึงท้ายเนื้อ), บรรทัดที่เยื้อง 4 ช่องขึ้นไปหรือขึ้นต้นด้วย tab
(indented code) และ tag ของ HTML เนื้อของหัวข้อหยุดที่หัวข้อถัดไปทุกระดับ

ในเนื้อของหัวข้อจะตัด checkbox ที่ไม่ติ๊ก, inline code, URL และปลายทางของ link ออกก่อนนับ
นับเฉพาะตัวอักษรหมวด L และ N ของ Unicode ส่วนหมวด M (สระและวรรณยุกต์ไทย) นับเมื่อตามหลังตัวที่นับแล้ว
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


MIN_CHARS = 30
MIN_DISTINCT = 12
MIN_LETTERS = MIN_CHARS // 2

COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
TAG = re.compile(r"</?[A-Za-z][^>]*>")
HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*#*[ \t]*$")
UNCHECKED = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\[ \]")
INLINE_CODE = re.compile(r"(`+).*?\1")
LINK_TARGET = re.compile(r"\]\([^)]*\)")
URL = re.compile(r"(?:https?://|www\.)\S+", re.I)


def visible_lines(body: str) -> list[str]:
    """บรรทัดที่ผู้อ่านเห็นเป็นข้อความ ไม่รวม comment, code fence, indented code และ tag"""
    text = COMMENT.sub("", body.replace("\r\n", "\n").replace("\r", "\n"))
    kept: list[str] = []
    fence: str | None = None
    for line in text.split("\n"):
        if fence is not None:
            stripped = line.strip()
            if stripped.startswith(fence[0] * len(fence)) and set(stripped) == {fence[0]}:
                fence = None
            continue
        match = FENCE_OPEN.match(line)
        if match and not (match[1][0] == "`" and "`" in match[2]):
            fence = match[1]
            continue
        if line.startswith("\t") or line.startswith("    "):
            continue
        kept.append(TAG.sub("", line))
    return kept


def section(body: str, heading: str) -> str | None:
    """เนื้อใต้หัวข้อ `heading` (เช่น "## เหตุผลที่ไม่แก้เอกสาร") None เมื่อไม่มีหัวข้อนี้"""
    level, title = heading.split(" ", 1)
    found: list[str] | None = None
    for line in visible_lines(body):
        match = HEADING.match(line)
        if match:
            if found is not None:
                break
            if match[1] == level and (match[2] or "").strip() == title:
                found = []
            continue
        if found is not None:
            found.append(line)
    return None if found is None else "\n".join(found)


@dataclass
class Count:
    total: int
    distinct: int
    letters: int

    @property
    def ok(self) -> bool:
        return self.total >= MIN_CHARS and self.distinct >= MIN_DISTINCT and self.letters >= MIN_LETTERS


def count(text: str) -> Count:
    lines = [line for line in text.split("\n") if not UNCHECKED.match(line)]
    text = URL.sub(" ", LINK_TARGET.sub("]", INLINE_CODE.sub(" ", "\n".join(lines))))
    counted: list[str] = []
    letters = 0
    previous_counted = False
    for char in text:
        category = unicodedata.category(char)[0]
        if category in "LN" or (category == "M" and previous_counted):
            counted.append(char.lower())
            letters += category == "L"
            previous_counted = True
        else:
            previous_counted = False
    return Count(len(counted), len(set(counted)), letters)


def check(body: str, heading: str) -> tuple[bool, str]:
    text = section(body, heading)
    rule = (
        f"ต้องมีตัวอักษรหรือตัวเลขอย่างน้อย {MIN_CHARS} ตัว ไม่ซ้ำกันอย่างน้อย {MIN_DISTINCT} ตัว "
        f"และเป็นตัวอักษรอย่างน้อย {MIN_LETTERS} ตัว นอก code, comment และ checkbox ที่ไม่ติ๊ก"
    )
    if text is None:
        return False, f"ไม่มีหัวข้อ '{heading}' ในเนื้อ PR ({rule})"
    result = count(text)
    summary = f"{result.total} ตัว ไม่ซ้ำ {result.distinct} ตัว ตัวอักษร {result.letters} ตัว"
    if result.ok:
        return True, f"มีหัวข้อ '{heading}' ({summary})"
    return False, f"หัวข้อ '{heading}' {rule} ตอนนี้มี {summary}"
