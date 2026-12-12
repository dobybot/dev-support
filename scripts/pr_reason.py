"""อ่านหัวข้อเหตุผลจากเนื้อ PR ใช้ร่วมกันโดย check-doc-change.py และ check-id-links.py

แปลงเนื้อ PR ด้วย markdown-it-py (CommonMark) แล้วนับเฉพาะข้อความธรรมดาที่คนอ่านเห็น
- หัวข้อต้องเป็น heading ระดับบนสุด (ATX หรือ setext) ที่ระดับและชื่อตรง เนื้อหยุดที่ heading ถัดไปทุกระดับ
- ไม่นับ code block, fence, HTML block, inline code, รูป (รวม alt), link reference definition และปลายทางของ link
- paragraph ที่มี HTML inline ไม่นับทั้ง paragraph เพราะ tag อาจซ่อนข้อความ (เช่น hidden หรือ style)
- ไม่นับ paragraph ที่ขึ้นต้นด้วย checkbox ที่ไม่ติ๊ก `[ ]` และตัด URL ออกจากข้อความ
- นับเฉพาะตัวอักษรหมวด L และ N ของ Unicode หมวด M (สระและวรรณยุกต์ไทย) นับเมื่อตามหลังตัวที่นับแล้ว
  ไม่นับตัวที่แสดงเป็นช่องว่าง เช่น Hangul filler และ variation selector
ตัดเนื้อ PR ที่ยาวเกิน MAX_BODY ตัวอักษรก่อนแปลง
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata

from markdown_it import MarkdownIt


MIN_CHARS = 30
MIN_DISTINCT = 12
MIN_LETTERS = MIN_CHARS // 2
MAX_BODY = 70_000

URL = re.compile(r"(?:[a-z][a-z0-9+.-]*://|www\.)\S+", re.I)
UNCHECKED = re.compile(r"^\[ \](?:\s|$)")
BLANK_LOOKING = {0x115F, 0x1160, 0x3164, 0xFFA0, 0x034F, *range(0x180B, 0x1810), *range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)}
PARSER = MarkdownIt("commonmark").enable(["table", "strikethrough"])


def headings(text: str) -> list[tuple[int, str]]:
    """(ระดับ, ชื่อ) ของ heading ระดับบนสุดที่ render จริง ใช้กับเอกสาร Critical flow ด้วย"""
    tokens = PARSER.parse(text[:MAX_BODY])
    return [
        (int(token.tag[1]), tokens[index + 1].content.strip())
        for index, token in enumerate(tokens)
        if token.type == "heading_open" and token.level == 0
    ]


def visible_inline(token) -> str:
    """ข้อความที่เห็นของ inline token หนึ่งตัว "" เมื่อมี HTML inline หรือเป็น checkbox ที่ไม่ติ๊ก"""
    children = token.children or []
    if any(child.type == "html_inline" for child in children):
        return ""
    if UNCHECKED.match(token.content):
        return ""
    parts: list[str] = []
    for child in children:
        if child.type == "text":
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append("\n")
    return URL.sub(" ", "".join(parts))


def section(body: str, heading: str) -> str | None:
    """ข้อความที่เห็นใต้หัวข้อ `heading` (เช่น "## เหตุผลที่ไม่แก้เอกสาร") None เมื่อไม่มีหัวข้อนี้"""
    level, title = heading.split(" ", 1)
    tag = f"h{len(level)}"
    tokens = PARSER.parse(body[:MAX_BODY])
    found: list[str] | None = None
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.type == "heading_open" and token.level == 0:
            if found is not None:
                break
            if token.tag == tag and tokens[index + 1].content.strip() == title:
                found = []
            index += 3
            continue
        if found is not None and token.type == "inline":
            found.append(visible_inline(token))
        index += 1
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
        f"และเป็นตัวอักษรอย่างน้อย {MIN_LETTERS} ตัว นอก code, HTML, URL และ checkbox ที่ไม่ติ๊ก"
    )
    if text is None:
        return False, f"ไม่มีหัวข้อ '{heading}' ในเนื้อ PR ({rule})"
    result = count(text)
    summary = f"{result.total} ตัว ไม่ซ้ำ {result.distinct} ตัว ตัวอักษร {result.letters} ตัว"
    if result.ok:
        return True, f"มีหัวข้อ '{heading}' ({summary})"
    return False, f"หัวข้อ '{heading}' {rule} ตอนนี้มี {summary}"
