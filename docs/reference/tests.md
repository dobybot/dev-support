---
status: reference
owner: tanin-t
---

# test ใน tests/

workflow `docs-gate` (`.github/workflows/docs-gate.yml`) รัน test ทุกตัวที่รันบน Linux ได้ในทุก PR ที่เข้า `main` ตัวที่ CI ข้ามระบุไว้ในคอลัมน์ "ใน CI" ผลบน macOS ด้านล่างได้จากการรันที่ commit `df99d6c` (2026-12-12)

| test | คุมอะไร | CF | รันอย่างไร | ผลบน macOS | ใน CI |
|---|---|---|---|---|---|
| `tests/install-mcp-target-selection.sh` | `install-mcp.sh` ลงทะเบียนเฉพาะ agent ที่เลือก ทั้งผ่านเมนู (1, 2, 3) และผ่าน `--claude`, `--codex`, `--both`, `--target` บน Git Bash จะส่งต่อให้ `install-mcp.ps1` โดยไม่ส่ง `-Target` เมื่อผู้ใช้ไม่ได้เลือก และ `install-mcp.ps1` ต้องขึ้นต้นด้วย UTF-8 BOM ใช้ stub ของ `claude`, `codex` และ `node` จึงไม่แตะเครื่องจริง | CF-02 | `bash tests/install-mcp-target-selection.sh` | ล้ม exit 126 เพราะ `install-mcp.sh` ไม่มีสิทธิ์ execute (ดูช่องว่างของ CF-02 ใน [Critical flow](../baseline/critical-flows.md)) | ข้าม จนกว่าจะแก้โหมดไฟล์ของ `install-mcp.sh` |
| `tests/install-mcp-powershell.ps1` | `install-mcp.ps1` ลงทะเบียนต่อได้เมื่อ `mcp remove` ล้มเพราะไม่มีรายการเดิม และจบด้วย error เมื่อ `mcp add` ล้ม ใช้ stub เหมือนกัน | CF-02 | `pwsh -File tests/install-mcp-powershell.ps1` หรือ `powershell -File tests\install-mcp-powershell.ps1` บน Windows | ยังไม่ได้รัน (เครื่องที่ตรวจไม่มี `pwsh`) | ข้าม เพราะทดสอบพฤติกรรมของ Windows |
| `tests/express-datadict-d2.sh` | `skills/in-development/express-datadict/scripts/d2-erd.sh` หา project จาก Git, รวมทุก table และ feature fragment เข้า `erd.d2`, render SVG ลงใน project เอง, โหมด watch ใช้ input และ output ที่ถูก และปฏิเสธเมื่อรันนอก Git repository ใช้ stub ของ `d2` | — | `bash tests/express-datadict-d2.sh` | ผ่าน | รัน |
| `tests/express-jigsaw-erd.sh` | `skills/in-development/express-jigsaw-erd/scripts/d2-erd.sh` รวม feature fragment ใหม่โดยไม่ทำ fragment เดิมหาย, validate ตัว Master และปฏิเสธเมื่อรันนอก Git repository | — | `bash tests/express-jigsaw-erd.sh` | ผ่าน | รัน |
| `tests/express-testcase-design.sh` | ข้อความใน `skills/in-development/express-testcase/SKILL.md` ยังมีกติกาของ test design ครบ เช่น tag 4 แบบ, งบ 12–20 case, traceability และ gate ของ `P0` กับ `P1` | — | `bash tests/express-testcase-design.sh` | ผ่าน | รัน |
| `tests/express-testcase-upload.sh` | ขั้น upload ใน `skills/in-development/express-testcase/SKILL.md` บังคับ MIME ของ XLSX, ส่ง `mimeType` เอง, เทียบ SHA-256 หลัง upload และไม่ publish เมื่อเทียบไม่ผ่าน | — | `bash tests/express-testcase-upload.sh` | ผ่าน | รัน |
| `tests/test_docs_eval.py` | ตัวให้คะแนนและตัวโหลดคำถามของ `scripts/docs-eval.py` (ตัววัดว่าเอกสารช่วย agent ตอบคำถามได้แค่ไหน ของ DSF-263) | — | `python3 -m unittest tests/test_docs_eval.py` ต้องรันใน git checkout เพราะ `scripts/docs-eval.py` เรียก `git ls-files` และ `git rev-parse` | ผ่าน | รัน |
| `tests/test_docs_gate.py` | ตัวตรวจ `scripts/check-doc-change.py` และ `scripts/check-id-links.py` ที่ระดับ `main()` ยืนยัน exit code รวมทาง bypass ที่ผู้ตรวจอิสระหาเจอสองรอบ: แก้โค้ดของ flow โดยไม่แก้เอกสารแล้วล้ม (ชื่อไฟล์ภาษาไทย, การย้ายไฟล์, ถอด path ออกจาก feature map, symlink), เอกสารที่ไม่ได้เปลี่ยนจริงไม่นับ, เหตุผลที่ซ่อนใน code, HTML, รูป, link definition หรือ checkbox ที่ไม่ติ๊กไม่นับ (ใช้เนื้อ PR จริงใน `tests/fixtures/`), feature map ที่อ่านไม่ได้จบด้วย exit 2, CF ที่ไม่มี test, ช่องว่างที่เพิ่มและ CF ที่ถอดจาก base ไม่ผ่าน และโมดูลชื่อซ้ำใน PR แทนที่ตัวตรวจไม่ได้ | — | ติดตั้ง dependency ด้วย `pip install --require-hashes -r scripts/requirements-docs-gate.txt` แล้ว `python3 -m unittest tests/test_docs_gate.py` | ผ่าน | รัน |
| `tests/test_gen_test_map.py` | `scripts/gen-test-map.py` สร้างตารางเดิมทุกครั้ง, ตารางที่ไม่ตรงกับโค้ดล้มด้วย exit 1, feature map ที่อ่านไม่ได้หรืออ้าง test ที่ไม่มีจบด้วย exit 2, ชื่อกรณีที่เกี่ยวกับสิทธิ์หรือ token แสดงแค่ตำแหน่ง และ scenario ที่ไม่มี test ลงแค่จำนวน | — | ติดตั้ง dependency เหมือน `test_docs_gate.py` แล้ว `python3 -m unittest tests/test_gen_test_map.py` | ผ่าน | รัน |

ตารางราย capability และ scenario พร้อมชื่อกรณีและ `ไฟล์:บรรทัด` อยู่ที่ [test ไหนครอบอะไร](test-map.md) ซึ่งสร้างจากโค้ด หน้านี้อธิบายเป็นคำ

test ของ express-* ไม่ได้คุม Critical flow เพราะเป็น test ของ skill แต่ละตัว ถ้า skill พัง คนที่ใช้ skill นั้นจะได้รับผลกระทบ แต่การติดตั้งของทั้งทีมยังทำได้

## ส่วนที่ยังไม่มี test

- CF-01 การติดตั้ง skill (`install.sh` และ `install.ps1`)
- CF-03 การ refresh bundle
- viewer ของ `learn-diff` มี test ของตัวเองในโฟลเดอร์ app (`skills/in-development/learn-diff/viewer/`) ไม่อยู่ใน `tests/`
