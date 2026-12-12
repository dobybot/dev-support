---
status: reference
owner: tanin-t
---

# ของที่ลบแล้ว

ก่อนตอบว่า repo นี้ "ยังมี" อะไร ให้ดูรายการนี้ก่อน ชื่อในตารางเขียนเป็นชื่อแทน path เพราะไฟล์ไม่มีแล้ว รายการทำจาก `git log --diff-filter=D --name-only origin/main` ที่ commit `df99d6c` (2026-12-12) skill ที่ย้ายกลุ่มเป็นการเปลี่ยนชื่อ ไม่ใช่การลบ จึงไม่อยู่ในตารางนี้

| ของที่ลบ | ลบเมื่อ (commit) | ใช้อะไรแทน |
|---|---|---|
| ระบบ sync skill อัตโนมัติ: สคริปต์ sync-skills.sh ใต้ `.agents/` และ SessionStart hook ในไฟล์ settings.json ใต้ .claude ของ repo | 2026-07-22 (`92f1dc9`) | ตัวติดตั้งแบบเลือกราย skill `install.sh` และ `install.ps1` ซึ่งถอด hook เก่าออกจาก `~/.claude/settings.json` ให้เอง |
| โฟลเดอร์ skill เดิมใต้ `.agents/skills/` | 2026-07-22 (`92f1dc9`) ย้ายไม่ได้ลบ | `skills/old/` และ `skills/in-development/` |
| docs เดิม (สเปก PDPA encryption), learning (README), lib/rules (กติกา Django 6 ฉบับ), เอกสาร plan ของ dobybot/tnp (sigle-pick และ socket-location-setter), docker-compose.yml ที่ root และสคริปต์ clone-uat-to-local กับ wt-rm | 2026-07-22 (`92f1dc9`) | ไม่มี ข้อความ commit บอกว่าเป็นของที่เลิกใช้ เอกสารของ product อยู่ใน repo ของ product นั้น |
| skill start-work-on-jira-issue, investigate-jira-issue และ submit-work รุ่น Jira (เคยอยู่ใต้ `.agents/skills/`) | 2026-06-30 (`802b62b`) | ย้ายไปโฟลเดอร์ skill ของ Claude Code ใน dobybot-monorepo ส่วน `skills/in-development/start-work` และ `skills/in-development/submit-work` ใน repo นี้เป็นรุ่นใหม่ที่เขียนภายหลังสำหรับ dobybot-monorepo และ ez-act |
| สคริปต์ wt-add (เคยอยู่ใต้ `scripts/`) | 2026-06-22 (`099e82b`) | ย้ายเข้า skill start-work-on-jira-issue แล้วลบไปพร้อม skill นั้นใน `802b62b` |
| หน้า HTML ที่ learn-diff สร้างเอง (learn-diff.css, learn-diff.js และ references ชื่อ html-page) | 2026-08-05 (`45faf52`) | viewer app ที่ `skills/in-development/learn-diff/viewer/` (learn-diff v3) |
| ไฟล์สำรองของ bundle artemis ก่อน ART-124 (artemis-mcp.mjs.bak-preART124) | 2026-08-31 (`8f384f2`) | `mcp/artemis/artemis-mcp.mjs` รุ่นปัจจุบัน ดูตาราง "เวอร์ชัน bundle" ใน [`mcp/artemis/README.md`](../../mcp/artemis/README.md) |
