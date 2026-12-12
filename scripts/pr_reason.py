"""อ่านหัวข้อเหตุผลจากเนื้อ PR ใช้ร่วมกันโดย check-doc-change.py และ check-id-links.py

แปลงเนื้อ PR ด้วย markdown-it-py (CommonMark) แล้วนับเฉพาะข้อความธรรมดาที่คนอ่านเห็น
- หัวข้อต้องเป็น heading ระดับบนสุด (ATX หรือ setext) ที่ระดับและชื่อตรง เนื้อหยุดที่ heading ถัดไปทุกระดับ
- ไม่นับ code block, fence, HTML block, inline code, รูป (รวม alt), link reference definition และปลายทางของ link
- นับข้อความใน tag HTML inline ทั่วไป เช่น <a href>, <b> แต่ paragraph ที่มี tag ที่อาจซ่อนข้อความ
  (attribute hidden หรือ style หรือ element อย่าง script, style, template, noscript) ไม่นับทั้ง paragraph
  และไม่นับ paragraph ที่อยู่ใน HTML block ที่ยังไม่ปิด
- ไม่นับ list item ที่ขึ้นต้นด้วย checkbox ที่ไม่ติ๊ก `[ ]`, ข้อความที่ขีดฆ่า, สูตรคณิต `$...$` และ emoji shortcode
  และตัด URL ออกจากข้อความ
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
SAFE_TAG = re.compile(r"^</?(?:br|b|i|em|strong|sub|sup|kbd|u|mark|small|ins)\s*/?>$", re.I)
RISKY_TAG = re.compile(
    r"^<(?:script|style|template|textarea|noscript|select|option|iframe|object|embed|svg|math)\b"
    r"|\s(?:hidden|style|aria-hidden)\b",
    re.I,
)
OPEN_TAG = re.compile(r"<([A-Za-z][\w-]*)\b[^>]*>")
MATH = re.compile(r"\$\$.*?\$\$|\$[^$\n]+\$", re.S)
EMOJI = re.compile(r":[a-z0-9_+-]+:", re.I)
BLANK_LOOKING = {0x115F, 0x1160, 0x3164, 0xFFA0, 0x034F, 0x2800, 0x17B4, 0x17B5, *range(0x180B, 0x1810), *range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)}
PARSER = MarkdownIt("commonmark").enable(["table", "strikethrough"])


def headings(text: str) -> list[tuple[int, str]]:
    """(ระดับ, ชื่อ) ของ heading ระดับบนสุดที่ render จริง ใช้กับเอกสาร Critical flow ด้วย"""
    tokens = PARSER.parse(text[:MAX_BODY])
    return [
        (int(token.tag[1]), tokens[index + 1].content.strip())
        for index, token in enumerate(tokens)
        if token.type == "heading_open" and token.level == 0
    ]


def visible_inline(token, in_list_item: bool) -> str:
    """ข้อความที่เห็นของ inline token หนึ่งตัว "" เมื่อมี HTML ที่อาจซ่อนข้อความหรือเป็น checkbox ที่ไม่ติ๊ก"""
    children = token.children or []
    if any(child.type == "html_inline" and RISKY_TAG.search(child.content.strip()) for child in children):
        return ""
    if in_list_item and UNCHECKED.match(token.content):
        return ""
    parts: list[str] = []
    struck = 0
    for child in children:
        if child.type == "s_open":
            struck += 1
        elif child.type == "s_close":
            struck -= 1
        elif struck:
            continue
        elif child.type == "text":
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append("\n")
    return URL.sub(" ", EMOJI.sub(" ", MATH.sub(" ", "".join(parts))))


def unclosed_tag(html_block: str) -> str | None:
    """ชื่อ element ตัวแรกใน HTML block ที่เปิดแต่ไม่ปิดใน block เดียวกัน"""
    for match in OPEN_TAG.finditer(html_block):
        name = match[1].lower()
        if not SAFE_TAG.match(match[0]) and f"</{name}" not in html_block.lower()[match.end():]:
            return name
    return None


def section(body: str, heading: str) -> str | None:
    """ข้อความที่เห็นใต้หัวข้อ `heading` (เช่น "## เหตุผลที่ไม่แก้เอกสาร") None เมื่อไม่มีหัวข้อนี้"""
    level, title = heading.split(" ", 1)
    tag = f"h{len(level)}"
    tokens = PARSER.parse(body[:MAX_BODY])
    found: list[str] | None = None
    open_html: str | None = None
    list_depth = 0
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if open_html is not None:
            if token.type == "html_block" and f"</{open_html}" in token.content.lower():
                open_html = None
            index += 1
            continue
        if token.type == "html_block":
            open_html = unclosed_tag(token.content)
        list_depth += {"list_item_open": 1, "list_item_close": -1}.get(token.type, 0)
        if token.type == "heading_open" and token.level == 0:
            if found is not None:
                break
            if token.tag == tag and tokens[index + 1].content.strip() == title:
                found = []
            index += 3
            continue
        if found is not None and token.type == "inline":
            found.append(visible_inline(token, list_depth > 0))
        index += 1
    return None if found is None else "\n".join(found)


def visible_chars(text: str) -> list[str]:
    """ตัวอักษรที่เห็นตามลำดับ ไม่รวมช่องว่าง ตัวควบคุมที่มองไม่เห็น (หมวด Cf) และตัวที่แสดงเป็นช่องว่าง
    เก็บสระ วรรณยุกต์ และสัญลักษณ์ไว้ การแก้ ตัด เป็น ติด หรือ ❌ เป็น ✅ จึงนับเป็นการแก้"""
    return [
        char for char in text
        if not char.isspace() and unicodedata.category(char) != "Cf" and ord(char) not in BLANK_LOOKING
    ]


def doc_words(text: str) -> list[str]:
    """ลำดับของตัวอักษรที่เห็นในเอกสาร Markdown (ไม่รวม frontmatter, comment และ HTML) ใช้ดูว่าเอกสารเปลี่ยนจริงไหม
    นับข้อความ, inline code และ code block เพราะการแก้ path หรือคำสั่งในเอกสารเป็นการแก้เอกสารจริง
    ลำดับเดิมแต่ช่องว่าง การตัดบรรทัด comment หรือตัวที่มองไม่เห็นต่างกันได้ลำดับเดียวกัน
    ตัด BOM แปลง CRLF เป็น LF และ normalize เป็น NFC ก่อน editor ที่เปลี่ยนแค่สิ่งเหล่านี้จึงไม่นับว่าแก้"""
    text = unicodedata.normalize("NFC", text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n"))
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        text = text[end + 4:] if end != -1 else ""
    words: list[str] = []
    for token in PARSER.parse(text):
        if token.type in ("fence", "code_block"):
            words += visible_chars(token.content)
        elif token.type == "inline":
            for child in token.children or []:
                if child.type in ("text", "code_inline"):
                    words += visible_chars(child.content)
    return words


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
