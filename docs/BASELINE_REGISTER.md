---
status: reference
owner: tanin-t
---

# ทะเบียน Baseline ของ dev-support

ทะเบียนนี้เป็นรายชื่อเอกสารชั้น Baseline และสถานะการอนุมัติ เอกสารที่ยังรออนุมัติใช้เป็นข้อมูลได้ แต่ยังไม่ใช่ authority จนกว่าเจ้าของจะอนุมัติแล้วแก้ช่อง "สถานะ" ถ้า path, status หรือ version ในเอกสารไม่ตรงกับทะเบียน ให้หยุดใช้เอกสารนั้นเป็น authority จนกว่าจะแก้ให้ตรงกัน

| Path | Version | สถานะ | Scope | Human reviewer | Evidence | Limitation | Re-review trigger |
|---|---:|---|---|---|---|---|---|
| [Critical flow](baseline/critical-flows.md) | 1.0.0 | รออนุมัติ | CF-01 ติดตั้งและอัปเดต skill, CF-02 ติดตั้ง MCP artemis, CF-03 refresh bundle | tanin-t (ยังไม่ได้อนุมัติ) | 1.0.0 (2026-12-12) AI เขียนจากโค้ดที่ `df99d6c` ใน DSF-263 และ AI อีกตัวตรวจเทียบกับโค้ด ยังไม่มีคนอนุมัติ | CF-01 และ CF-03 ยังไม่มี test, test ของ CF-02 ฝั่ง `.sh` ล้มเพราะ `install-mcp.sh` ไม่มีสิทธิ์ execute และยังไม่มี SLO | เพิ่มหรือเปลี่ยนตัวติดตั้ง, วิธีลงทะเบียน MCP, path ของ bundle หรือกลุ่มของ skill |
