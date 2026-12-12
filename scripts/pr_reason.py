"""อ่านหัวข้อเหตุผลจากเนื้อ PR ใช้ร่วมกันโดย check-doc-change.py และ check-id-links.py

นับเฉพาะข้อความที่คนอ่านเห็นเป็นข้อความธรรมดาบน GitHub จึงตัดออกก่อน:
- comment HTML (ปิดและไม่ปิด), processing instruction, CDATA, declaration
- เนื้อของ element pre, code, script, style, textarea, template และ element ที่มี attribute hidden
- code fence ทั้ง ``` และ ~~~ ในทุก container (blockquote และ list) ปิดเมื่อเจอตัวเดียวกันยาวเท่าหรือยาวกว่าตัวเปิด
  ที่เยื้องไม่เกิน 3 ช่อง ไม่ปิดถือว่าถึงท้ายเนื้อ
- บรรทัดที่เยื้อง 4 ช่องขึ้นไปหรือขึ้นต้นด้วย tab หลังตัด container (indented code)
- link reference definition, รูป, tag ของ HTML (รวมที่ขึ้นหลายบรรทัด)
หัวข้อต้องเป็น ATX heading ที่ระดับและชื่อตรง เนื้อหยุดที่หัวข้อถัดไปทุกระดับ
ในเนื้อจะตัด checkbox ที่ไม่ติ๊ก, inline code, URL และปลายทางของ link แล้วถอด HTML entity ก่อนนับ
นับเฉพาะตัวอักษรหมวด L และ N ของ Unicode ส่วนหมวด M (สระและวรรณยุกต์ไทย) นับเมื่อตามหลังตัวที่นับแล้ว
ไม่นับตัวที่แสดงเป็นช่องว่าง เช่น Hangul filler และ variation selector
"""

from __future__ import annotations

from dataclasses import dataclass
import html
import re
import unicodedata


MIN_CHARS = 30
MIN_DISTINCT = 12
MIN_LETTERS = MIN_CHARS // 2

COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
RAW_MARKUP = re.compile(r"<\?.*?(?:\?>|\Z)|<!\[CDATA\[.*?(?:\]\]>|\Z)|<![A-Za-z].*?(?:>|\Z)", re.S)
HIDDEN_ELEMENT = re.compile(
    r"<(pre|code|script|style|textarea|template)\b[^>]*>.*?(?:</\1\s*>|\Z)"
    r"|<([A-Za-z][\w-]*)\b[^>]*\shidden\b[^>]*>.*?(?:</\2\s*>|\Z)",
    re.S | re.I,
)
CONTAINER = re.compile(r"^ {0,3}(?:>[ \t]?|(?:[-*+]|\d{1,9}[.)])(?:[ \t]|$))")
FENCE_OPEN = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
TAG = re.compile(r"</?[A-Za-z][^<>]*>", re.S)
HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
LINK_DEFINITION = re.compile(r"^ {0,3}\[[^\]]+\]:")
UNCHECKED = re.compile(r"^\s*(?:>\s*)*(?:[-*+]|\d+[.)])\s+\[ \]")
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
INLINE_CODE = re.compile(r"(`+).*?\1", re.S)
LINK_TARGET = re.compile(r"\]\([^)]*\)")
URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
BLANK_LOOKING = {0x115F, 0x1160, 0x3164, 0xFFA0, 0x034F, *range(0x180B, 0x1810), *range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)}


def strip_containers(line: str) -> str:
    while (match := CONTAINER.match(line)) and match.end() > 0:
        line = line[match.end():]
    return line


def visible_lines(body: str) -> list[str]:
    """บรรทัดที่ผู้อ่านเห็นเป็นข้อความ (ยังมี tag ที่ขึ้นหลายบรรทัดอยู่ ตัดใน section)"""
    text = body.replace("\r\n", "\n").replace("\r", "\n")
    text = HIDDEN_ELEMENT.sub("", RAW_MARKUP.sub("", COMMENT.sub("", text)))
    kept: list[str] = []
    fence: str | None = None
    for line in text.split("\n"):
        inner = strip_containers(line)
        if fence is not None:
            match = FENCE_OPEN.match(inner)
            if match and match[2][0] == fence[0] and len(match[2]) >= len(fence) and not match[3].strip():
                fence = None
            continue
        match = FENCE_OPEN.match(inner)
        if match and not (match[2][0] == "`" and "`" in match[3]):
            fence = match[2]
            continue
        if inner.startswith(("\t", "    ")) or LINK_DEFINITION.match(inner):
            continue
        kept.append(line)
    return TAG.sub("", "\n".join(kept)).split("\n")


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
    text = "\n".join(lines)
    text = URL.sub(" ", LINK_TARGET.sub("]", INLINE_CODE.sub(" ", IMAGE.sub(" ", text))))
    text = html.unescape(text)
    counted: list[str] = []
    letters = 0
    previous_counted = False
    for char in text:
        category = unicodedata.category(char)[0]
        if ord(char) not in BLANK_LOOKING and (category in "LN" or (category == "M" and previous_counted)):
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
        f"และเป็นตัวอักษรอย่างน้อย {MIN_LETTERS} ตัว นอก code, comment, URL และ checkbox ที่ไม่ติ๊ก"
    )
    if text is None:
        return False, f"ไม่มีหัวข้อ '{heading}' ในเนื้อ PR ({rule})"
    result = count(text)
    summary = f"{result.total} ตัว ไม่ซ้ำ {result.distinct} ตัว ตัวอักษร {result.letters} ตัว"
    if result.ok:
        return True, f"มีหัวข้อ '{heading}' ({summary})"
    return False, f"หัวข้อ '{heading}' {rule} ตอนนี้มี {summary}"
