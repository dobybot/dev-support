---
status: baseline
owner: tanin-t
baseline_version: 1.0.0
approval: pending
---

# Critical flow ของ dev-support

> **รออนุมัติ:** เจ้าของ (tanin-t) ยังไม่ได้อนุมัติฉบับ 1.0.0 ใช้เป็นข้อมูลได้ แต่ยังไม่ใช่ authority ดูสถานะใน [ทะเบียน Baseline](../BASELINE_REGISTER.md)

repo นี้ไม่มี service ที่รันบน server ลูกค้าคือคนในทีมที่ติดตั้ง skill และ MCP ลงเครื่องตัวเอง ถ้า flow ข้างล่างพัง ทั้งทีมจะได้ skill หรือ MCP ที่ผิดรุ่น หรือใช้ไม่ได้เลย

| ID | flow | test ที่คุม |
|---|---|---|
| CF-01 | ติดตั้งและอัปเดต skill | ยังไม่มี |
| CF-02 | ติดตั้ง MCP server artemis | `tests/install-mcp-target-selection.sh`, `tests/install-mcp-powershell.ps1` |
| CF-03 | refresh bundle ของ MCP artemis | ยังไม่มี |

scenario ของแต่ละ flow อยู่ใน [Feature map](../../feature-map/dev-support.yaml) และรายละเอียดของ test อยู่ใน [test ใน tests/](../reference/tests.md)

### CF-01 ติดตั้งและอัปเดต skill

**เส้นทาง:** คนรัน `./install.sh` (Windows ใช้ `install.ps1`) แล้วเลือกปลายทางเป็น Claude Code, Codex หรือทั้งสอง จากนั้นเลือก skill ตัวติดตั้งจะสร้าง symlink (บน Windows เป็น junction) จากโฟลเดอร์ skill ของ agent ชี้เข้า `skills/<group>/<ชื่อ>/` ของ clone เมื่อทำ `git pull` ครั้งถัดไป skill ที่ติดตั้งไว้จะเปลี่ยนตามทันที

**ห้ามพังตรงไหน**
- ตัวติดตั้งต้องเจอทุก skill ที่มี `SKILL.md` ใน `skills/<group>/<ชื่อ>/`
- link ต้องชี้เข้า clone ไม่ใช่สำเนาของโฟลเดอร์ ถ้าเป็นสำเนา `git pull` จะไม่อัปเดต skill อีกต่อไป
- ฝั่ง Git Bash ต้องส่งงานต่อให้ `install.ps1`
- ถ้าย้ายหรือเปลี่ยนชื่อโฟลเดอร์ skill link ของทั้งทีมจะขาด ต้องแจ้งทีมให้รันตัวติดตั้งใหม่

**จุดเริ่มอ่านโค้ด**
- `install.sh` ส่วน discover, install/update และ prune broken links
- `install.ps1` ฟังก์ชัน `New-SkillLink`

**ทดสอบบน:** macOS หรือ Linux และ Windows PowerShell 5.1 เพราะ `.ps1` ต้องเป็น UTF-8 with BOM

**test:** ยังไม่มี อยู่ในช่องว่างที่รู้แล้วของ DSF-263

### CF-02 ติดตั้ง MCP server artemis

**เส้นทาง:** คนรัน `bash install-mcp.sh` (Windows ใช้ `install-mcp.ps1`) แล้วเลือก agent จากนั้นใส่ `ARTEMIS_API_URL` และ token ตัวติดตั้งจะลบการลงทะเบียนเดิม ลงทะเบียนใหม่แบบ global ด้วย `<agent> mcp add` ที่ชี้ไปยัง `mcp/artemis/artemis-mcp.mjs` ใน clone แล้วทำ smoke-test โดยเปิด server และขอรายชื่อ tool

**ห้ามพังตรงไหน**
- เลือก Codex แล้วต้องไม่ลงทะเบียนให้ Claude Code
- ถ้าการลบรายการเดิมล้มเพราะไม่มีรายการอยู่ ต้องลงทะเบียนต่อได้
- ถ้า `mcp add` ล้ม ตัวติดตั้งต้องจบด้วย error
- `install-mcp.ps1` ต้องคง UTF-8 BOM

**จุดเริ่มอ่านโค้ด:** `install-mcp.sh` และ `install-mcp.ps1` ฟังก์ชัน `Remove-McpRegistration` ส่วน smoke-test อยู่ที่หัวข้อ "smoke-test" ของทั้งสองไฟล์

**ทดสอบบน:** macOS และ Windows

**test:** `tests/install-mcp-target-selection.sh` และ `tests/install-mcp-powershell.ps1`

**ช่องว่างที่รู้แล้ว**
- ตั้งแต่ commit `0607c2b` (2026-08-16) `install-mcp.sh` ถูก commit เป็นโหมด `100644` จึงรันด้วย `./install-mcp.sh` ไม่ได้ (Permission denied) และ `tests/install-mcp-target-selection.sh` ล้มด้วย exit 126 ระหว่างนี้ให้รันด้วย `bash install-mcp.sh`
- smoke-test แค่นับจำนวน tool ไม่ได้เทียบกับจำนวนที่ควรเป็น

### CF-03 refresh bundle ของ MCP artemis

**เส้นทาง**
1. maintainer build bundle ใหม่ใน repo `dobybot/artemis`
2. คัดลอกไฟล์ทับ `mcp/artemis/artemis-mcp.mjs`
3. อัปเดตตาราง "เวอร์ชัน bundle" ใน `mcp/artemis/README.md`
4. อัปเดตจำนวน tool ใน README และคอมเมนต์หัวไฟล์ของ `install-mcp.sh` และ `install-mcp.ps1`
5. ติด tag MINOR ของ repo
6. ทีมได้ bundle ใหม่เมื่อ `git pull` แล้ว restart agent โดยไม่ต้องรันตัวติดตั้งซ้ำ

**ห้ามพังตรงไหน**
- bundle ต้องรันด้วย `node` ได้โดยไม่ต้องมี `node_modules`
- path ของไฟล์ต้องไม่เปลี่ยน เพราะทุกเครื่องลงทะเบียนชี้ไปที่ path นี้

**จุดเริ่มอ่านโค้ด:** หัวข้อ "refresh bundle (สำหรับ maintainer)" ใน [`mcp/artemis/README.md`](../../mcp/artemis/README.md)

**test:** ยังไม่มี ตอนนี้มีแค่ smoke-test ตอนติดตั้งของ CF-02 ที่พิสูจน์ว่า bundle เปิดได้ อยู่ในช่องว่างที่รู้แล้วของ DSF-263

## SLO

ยังไม่มี SLO เพราะ repo นี้ไม่มีระบบที่รันต่อเนื่องให้วัด และไม่มี monitor ถ้าต่อไปมีตัววัด เช่นจำนวนเครื่องที่ติดตั้งสำเร็จ ให้เพิ่มเป็นหัวข้อ SLO ระดับ 3 ตามด้วยเลขสองหลักในไฟล์นี้
