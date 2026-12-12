---
status: reference
owner: tanin-t
---

# ทะเบียน Baseline ของ dev-support

ทะเบียนนี้เป็นรายชื่อเอกสารชั้น Baseline ที่เจ้าของอนุมัติแล้ว ถ้า path, status หรือ version ในเอกสารไม่ตรงกับทะเบียน ให้หยุดใช้เอกสารนั้นเป็น authority จนกว่าจะแก้ให้ตรงกัน

| Path | Version | Scope | Human reviewer | Evidence | Limitation | Re-review trigger |
|---|---:|---|---|---|---|---|
| [Critical flow](baseline/critical-flows.md) | 1.0.0 | CF-01 ติดตั้งและอัปเดต skill, CF-02 ติดตั้ง MCP artemis, CF-03 refresh bundle | tanin-t | 1.0.0 (2026-12-12) เขียนจากโค้ดที่ `df99d6c` ใน DSF-263 รออนุมัติใน PR ที่เพิ่มไฟล์นี้ | CF-01 และ CF-03 ยังไม่มี test, test ของ CF-02 ฝั่ง `.sh` ล้มเพราะ `install-mcp.sh` ไม่มีสิทธิ์ execute และยังไม่มี SLO | เพิ่มหรือเปลี่ยนตัวติดตั้ง, วิธีลงทะเบียน MCP, path ของ bundle หรือกลุ่มของ skill |
