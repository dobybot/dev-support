---
status: reference
owner: tanin-t
---

# เอกสารของ dev-support

repo นี้แจก skill และ MCP server ให้ทีม เอกสารจึงมีไม่มาก แต่ละฉบับอยู่ในชั้นตามความหมาย และทุกไฟล์มี `status:` ใน frontmatter ที่ตรงกับชั้น

| ชั้น | ใช้กับ | มีอะไร |
|---|---|---|
| Baseline (`docs/baseline/`) | สิ่งที่ทีมสัญญาไว้ ผิดแล้วทั้งทีมเสียหาย แก้ได้เมื่อเจ้าของอนุมัติ | [Critical flow](baseline/critical-flows.md) |
| Reference (`docs/reference/`) | ข้อเท็จจริงจากโค้ด ต้องแก้ให้ตรงทุกครั้งที่โค้ดเปลี่ยน | [test ใน tests/](reference/tests.md), [ของที่ลบแล้ว](reference/removed.md) |
| Draft (โฟลเดอร์ draft ใต้ docs) | แผนหรือข้อเสนอที่ยังไม่ตัดสิน | ยังไม่มี สร้างโฟลเดอร์เมื่อมีฉบับแรก |
| History (โฟลเดอร์ history ใต้ docs) | ของที่จบหรือเลิกใช้แล้วแต่ยังมีค่าเป็นประวัติ | ยังไม่มี สร้างโฟลเดอร์เมื่อมีฉบับแรก |

`docs/agents/` เป็นชั้น Reference ที่ skill ของ agent อ่านเรื่อง issue tracker, label และ domain doc ของ repo นี้ จึงคงไว้ที่ path เดิม

ทะเบียน Baseline: [BASELINE_REGISTER.md](BASELINE_REGISTER.md)

## ลำดับอ่าน

1. [Critical flow](baseline/critical-flows.md) — CF-01 ติดตั้ง skill, CF-02 ติดตั้ง MCP และ CF-03 refresh bundle
2. [Feature map](../feature-map/dev-support.yaml) — scenario ของแต่ละ CF พร้อมไฟล์และ test
3. [test ใน tests/](reference/tests.md) — test แต่ละตัวคุมอะไร และรันอย่างไร
4. [test ไหนครอบอะไร](reference/test-map.md) — ตารางราย capability และ scenario สร้างจากโค้ดด้วย `scripts/gen-test-map.py`
5. [ของที่ลบแล้ว](reference/removed.md)
6. เอกสารของแต่ละ skill (`SKILL.md` และ `DEVELOPMENT.md`) และของ MCP ใน [`mcp/artemis/README.md`](../mcp/artemis/README.md)

วิธีติดตั้งสำหรับผู้ใช้อยู่ใน [README.md](../README.md) ที่ root ส่วนกติกาของ agent อยู่ใน [AGENTS.md](../AGENTS.md)

## gate ของเอกสาร

workflow `docs-gate` รันทุก PR ที่เข้า `main`
- `scripts/check-docs.py` ตรวจ link, path, `status:` และทะเบียน
- `scripts/check-id-links.py` ตรวจว่า CF ทุกตัวมี test ที่เขียน ID ไว้และมี scenario ใน Feature map ช่องว่างที่รู้แล้วอยู่ใน `scripts/id-link-gaps.txt` PR ที่เพิ่ม ID ในรายการนี้ต้องมีหัวข้อ `## เหตุผลที่เพิ่มช่องว่างของ CF` และ PR ที่ถอดหัวข้อ CF ต้องมีหัวข้อ `## เหตุผลที่ถอด CF` ในเนื้อ PR
- `scripts/check-doc-change.py` ไม่ให้ผ่านเมื่อ PR แก้ไฟล์ในรายการ `code:` ของ Feature map แต่ไม่แก้ไฟล์ `.md` ใน `docs/` (ไม่นับโฟลเดอร์ history) หรือ yaml ใน `feature-map/` ยกเว้นเนื้อ PR มีหัวข้อ `## เหตุผลที่ไม่แก้เอกสาร` ที่ผ่านเกณฑ์ใน `scripts/pr_reason.py` ทุก path ในรายการ `code:` ต้องเป็นไฟล์หรือโฟลเดอร์ที่มีอยู่จริง ไม่อย่างนั้น gate ไม่ผ่าน

ตัวตรวจทั้งสามใน CI เป็นฉบับของ `main` ไม่ใช่ของ PR การแก้กติกาของ gate จึงมีผลกับ PR ถัดไปหลัง merge

## ตัววัดเอกสาร

`scripts/docs-eval.py` วัดว่าเอกสารช่วย agent ตอบคำถามเกี่ยวกับ repo ได้แค่ไหน ค่าตั้งต้นและเกณฑ์อยู่ใน `tests/docs_eval/README.md` (DSF-263)
