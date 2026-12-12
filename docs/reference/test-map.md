---
status: reference
owner: tanin-t
---

# test ไหนครอบอะไร

ตารางนี้สร้างจาก [Feature map](../../feature-map/dev-support.yaml) และไฟล์ test จริงด้วย `scripts/gen-test-map.py` ห้ามแก้ตารางด้วยมือ ถ้าแก้ `tests:` ใน feature map หรือแก้ไฟล์ test ให้รัน `python scripts/gen-test-map.py --write` แล้ว commit ด้วย CI `docs-gate` ไม่ผ่านเมื่อตารางไม่ตรงกับโค้ด

- test แต่ละตัวคุมอะไรแบบอธิบายเป็นคำ ผลบน macOS และตัวที่ CI ข้าม ดูที่ [test ใน `tests/`](tests.md)
- กรณีที่ชื่อเกี่ยวกับสิทธิ์ token การยืนยันตัวตน หรือ path ที่ชี้ออกนอก clone แสดงแค่ตำแหน่ง
- scenario ที่ยังไม่มี test และไฟล์ test ที่ไม่มี scenario อ้าง ลงแค่จำนวน

<!-- test-map:start (สร้างด้วย python scripts/gen-test-map.py --write ห้ามแก้ด้วยมือ) -->

รวม 5 capability, 15 scenario (มี test 10, ยังไม่มี 5), 9 ไฟล์ test และ 102 กรณี

## ราย capability

feature map `feature-map/dev-support.yaml`: ติดตั้งและแจก skill กับ MCP ของทีม

### `SKILL-INSTALL` ติดตั้งและอัปเดต skill

scenario ที่ยังไม่มี test: 3

### `MCP-INSTALL` ติดตั้ง MCP server artemis

| scenario | CF | ไฟล์ test | รันอย่างไร |
|---|---|---|---|
| `ลงทะเบียนเฉพาะ agent ที่เลือก` | CF-02 | `tests/install-mcp-target-selection.sh` | `bash tests/install-mcp-target-selection.sh` |
| `ลงทะเบียนซ้ำได้และล้มให้เห็นเมื่อ add ไม่สำเร็จ` | CF-02 | `tests/install-mcp-powershell.ps1` | `pwsh -File tests/install-mcp-powershell.ps1` |
| `install-mcp.ps1 คง UTF-8 BOM` | CF-02 | `tests/install-mcp-target-selection.sh` | `bash tests/install-mcp-target-selection.sh` |

scenario ที่ยังไม่มี test: 1

### `MCP-BUNDLE` refresh bundle ของ MCP artemis

scenario ที่ยังไม่มี test: 1

### `SKILL-TESTS` test ของ skill แต่ละตัว

| scenario | CF | ไฟล์ test | รันอย่างไร |
|---|---|---|---|
| `express-datadict รวม ERD ทั้ง project` | - | `tests/express-datadict-d2.sh` | `bash tests/express-datadict-d2.sh` |
| `express-jigsaw-erd รวม fragment ใหม่โดยไม่ทำของเดิมหาย` | - | `tests/express-jigsaw-erd.sh` | `bash tests/express-jigsaw-erd.sh` |
| `express-testcase ออกแบบและ upload test case ตามกติกา` | - | `tests/express-testcase-design.sh` | `bash tests/express-testcase-design.sh` |
| `express-testcase ออกแบบและ upload test case ตามกติกา` | - | `tests/express-testcase-upload.sh` | `bash tests/express-testcase-upload.sh` |
| `docs-eval ให้คะแนนคำตอบได้ถูก` | - | `tests/test_docs_eval.py` | `python3 -m unittest tests/test_docs_eval.py` |

ทุก scenario มี test

### `DOCS-GATE` gate ของเอกสาร

| scenario | CF | ไฟล์ test | รันอย่างไร |
|---|---|---|---|
| `แก้โค้ดของ flow โดยไม่แก้เอกสารแล้ว gate แดง` | - | `tests/test_docs_gate.py` | `python3 -m unittest tests/test_docs_gate.py` |
| `CF ทุกตัวผูกกับ test และ scenario` | - | `tests/test_docs_gate.py` | `python3 -m unittest tests/test_docs_gate.py` |
| `ตาราง test ราย capability ตรงกับโค้ด` | - | `tests/test_gen_test_map.py` | `python3 -m unittest tests/test_gen_test_map.py` |

ทุก scenario มี test

## กรณีในแต่ละไฟล์ test

### `tests/express-datadict-d2.sh`

รัน: `bash tests/express-datadict-d2.sh`

| กรณี | ตำแหน่ง |
|---|---|
| `express-datadict D2 project detection` | `tests/express-datadict-d2.sh:94` |

### `tests/express-jigsaw-erd.sh`

รัน: `bash tests/express-jigsaw-erd.sh`

| กรณี | ตำแหน่ง |
|---|---|
| `express-jigsaw-erd composes Feature fragments` | `tests/express-jigsaw-erd.sh:89` |

### `tests/express-testcase-design.sh`

รัน: `bash tests/express-testcase-design.sh`

| กรณี | ตำแหน่ง |
|---|---|
| `express-testcase produces a reviewable risk-based suite` | `tests/express-testcase-design.sh:34` |

### `tests/express-testcase-upload.sh`

รัน: `bash tests/express-testcase-upload.sh`

| กรณี | ตำแหน่ง |
|---|---|
| `express-testcase preserves XLSX content during Artemis upload` | `tests/express-testcase-upload.sh:26` |

### `tests/install-mcp-powershell.ps1`

รัน: `pwsh -File tests/install-mcp-powershell.ps1`

| กรณี | ตำแหน่ง |
|---|---|
| `PowerShell MCP remove/add behavior` | `tests/install-mcp-powershell.ps1:85` |

### `tests/install-mcp-target-selection.sh`

รัน: `bash tests/install-mcp-target-selection.sh`

| กรณี | ตำแหน่ง |
|---|---|
| `MCP target selection` | `tests/install-mcp-target-selection.sh:149` |

### `tests/test_docs_eval.py`

รัน: `python3 -m unittest tests/test_docs_eval.py`

| กรณี | ตำแหน่ง |
|---|---|
| `GradeAnswerTest.test_correct_when_every_group_matches_case_insensitively` | `tests/test_docs_eval.py:34` |
| `GradeAnswerTest.test_wrong_when_one_group_is_missing` | `tests/test_docs_eval.py:39` |
| `GradeAnswerTest.test_forbidden_phrase_overrides_matching_groups` | `tests/test_docs_eval.py:44` |
| `GradeAnswerTest.test_wrong_but_not_found_is_not_confident_wrong` | `tests/test_docs_eval.py:48` |
| แสดงเฉพาะตำแหน่ง | `tests/test_docs_eval.py:53` |
| `GradeAnswerTest.test_not_found_can_be_correct_in_stale` | `tests/test_docs_eval.py:60` |
| `GradeAnswerTest.test_missing_answer_counts_as_wrong` | `tests/test_docs_eval.py:66` |
| `LoadQuestionsTest.test_rejects_unknown_category` | `tests/test_docs_eval.py:73` |
| `RedactTest.test_redact_drops_answers_of_hidden_set_only` | `tests/test_docs_eval.py:87` |
| `RedactTest.test_regrade_skips_redacted_sessions` | `tests/test_docs_eval.py:101` |
| `SandboxTest.test_sandbox_holds_docs_but_no_source_code` | `tests/test_docs_eval.py:120` |

### `tests/test_docs_gate.py`

รัน: `python3 -m unittest tests/test_docs_gate.py`

| กรณี | ตำแหน่ง |
|---|---|
| `DocChangeTest.test_code_without_docs_fails` | `tests/test_docs_gate.py:105` |
| `DocChangeTest.test_code_with_doc_md_passes` | `tests/test_docs_gate.py:110` |
| `DocChangeTest.test_code_with_feature_map_passes` | `tests/test_docs_gate.py:113` |
| `DocChangeTest.test_non_markdown_in_docs_does_not_count` | `tests/test_docs_gate.py:116` |
| `DocChangeTest.test_docs_history_does_not_count` | `tests/test_docs_gate.py:119` |
| `DocChangeTest.test_nested_feature_map_file_does_not_count` | `tests/test_docs_gate.py:122` |
| `DocChangeTest.test_no_code_passes` | `tests/test_docs_gate.py:125` |
| `DocChangeTest.test_reason_passes` | `tests/test_docs_gate.py:129` |
| `DocChangeTest.test_checked_checkbox_counts` | `tests/test_docs_gate.py:132` |
| แสดงเฉพาะตำแหน่ง | `tests/test_docs_gate.py:135` |
| `DocChangeTest.test_reason_in_blockquote_and_list_counts` | `tests/test_docs_gate.py:193` |
| `DocChangeTest.test_harmless_inline_html_counts` | `tests/test_docs_gate.py:198` |
| `DocChangeTest.test_list_continuation_counts` | `tests/test_docs_gate.py:205` |
| `DocChangeTest.test_long_body_is_fast` | `tests/test_docs_gate.py:209` |
| `DocChangeTest.test_reason_stops_at_next_heading` | `tests/test_docs_gate.py:215` |
| `DocChangeTest.test_real_pr_body` | `tests/test_docs_gate.py:219` |
| `DocChangeTest.test_yaml_comments_are_read` | `tests/test_docs_gate.py:237` |
| `DocChangeTest.test_broken_yaml_exits_2` | `tests/test_docs_gate.py:241` |
| `DocChangeTest.test_broken_yml_exits_2` | `tests/test_docs_gate.py:244` |
| `DocChangeTest.test_bad_structure_exits_2` | `tests/test_docs_gate.py:247` |
| `DocChangeTest.test_bad_paths_exit_2` | `tests/test_docs_gate.py:263` |
| แสดงเฉพาะตำแหน่ง | `tests/test_docs_gate.py:269` |
| `DocChangeTest.test_uppercase_extension_is_read` | `tests/test_docs_gate.py:272` |
| `DocChangeTest.test_directory_without_slash_is_folder` | `tests/test_docs_gate.py:275` |
| `DocChangeTest.test_missing_feature_map_exits_2` | `tests/test_docs_gate.py:281` |
| `DocChangeTest.test_git_diff_mode` | `tests/test_docs_gate.py:286` |
| `DocChangeTest.test_non_ascii_path_is_matched` | `tests/test_docs_gate.py:293` |
| `DocChangeTest.test_rename_out_of_code_counts_old_path` | `tests/test_docs_gate.py:301` |
| `DocChangeTest.test_rename_of_listed_file_fails` | `tests/test_docs_gate.py:310` |
| `DocChangeTest.test_deleted_doc_does_not_count` | `tests/test_docs_gate.py:316` |
| `DocChangeTest.test_empty_new_doc_does_not_count` | `tests/test_docs_gate.py:323` |
| `DocChangeTest.test_history_any_case_does_not_count` | `tests/test_docs_gate.py:330` |
| `DocChangeTest.test_new_feature_map_file_does_not_count` | `tests/test_docs_gate.py:337` |
| `DocChangeTest.test_new_doc_and_edited_feature_map_count` | `tests/test_docs_gate.py:344` |
| แสดงเฉพาะตำแหน่ง | `tests/test_docs_gate.py:355` |
| `DocChangeTest.test_dropping_path_from_feature_map_still_gates` | `tests/test_docs_gate.py:364` |
| `DocChangeTest.test_weak_doc_changes_do_not_count` | `tests/test_docs_gate.py:374` |
| `DocChangeTest.test_doc_edits_without_new_words_do_not_count` | `tests/test_docs_gate.py:392` |
| `DocChangeTest.test_bom_and_crlf_do_not_count` | `tests/test_docs_gate.py:416` |
| `DocChangeTest.test_normal_doc_edits_count` | `tests/test_docs_gate.py:429` |
| `DocChangeTest.test_doc_read_from_pr_head_not_merge_commit` | `tests/test_docs_gate.py:468` |
| แสดงเฉพาะตำแหน่ง | `tests/test_docs_gate.py:488` |
| `DocChangeTest.test_module_in_pr_cannot_shadow_gate` | `tests/test_docs_gate.py:495` |
| `DocChangeTest.test_bad_git_ref_exits_2` | `tests/test_docs_gate.py:509` |
| `IdLinksTest.test_linked_passes` | `tests/test_docs_gate.py:534` |
| `IdLinksTest.test_untagged_test_fails` | `tests/test_docs_gate.py:537` |
| `IdLinksTest.test_fixture_is_not_a_test` | `tests/test_docs_gate.py:543` |
| `IdLinksTest.test_listed_gap_passes_without_base` | `tests/test_docs_gate.py:548` |
| `IdLinksTest.test_new_gap_against_base_fails` | `tests/test_docs_gate.py:553` |
| `IdLinksTest.test_new_gap_with_reason_passes` | `tests/test_docs_gate.py:560` |
| `IdLinksTest.test_existing_gap_against_base_passes` | `tests/test_docs_gate.py:567` |
| `IdLinksTest.test_empty_base_is_rejected` | `tests/test_docs_gate.py:573` |
| `IdLinksTest.test_unknown_base_fails` | `tests/test_docs_gate.py:578` |
| `IdLinksTest.test_gap_already_linked_fails` | `tests/test_docs_gate.py:581` |
| `IdLinksTest.test_cf_heading_in_comment_or_fence_is_not_defined` | `tests/test_docs_gate.py:587` |
| แสดงเฉพาะตำแหน่ง | `tests/test_docs_gate.py:595` |
| `IdLinksTest.test_untested_python_file_does_not_count` | `tests/test_docs_gate.py:600` |
| `IdLinksTest.test_non_test_file_does_not_count` | `tests/test_docs_gate.py:606` |
| `IdLinksTest.test_demoted_heading_still_needs_links` | `tests/test_docs_gate.py:611` |
| `IdLinksTest.test_removed_cf_against_base_fails` | `tests/test_docs_gate.py:616` |
| `IdLinksTest.test_id_without_heading_fails` | `tests/test_docs_gate.py:626` |
| `IdLinksTest.test_scenario_in_block_scalar_is_not_critical` | `tests/test_docs_gate.py:632` |
| `IdLinksTest.test_string_true_is_not_critical` | `tests/test_docs_gate.py:639` |
| `IdLinksTest.test_broken_feature_map_fails` | `tests/test_docs_gate.py:644` |
| `IdLinksTest.test_unknown_id_fails` | `tests/test_docs_gate.py:648` |

### `tests/test_gen_test_map.py`

รัน: `python3 -m unittest tests/test_gen_test_map.py`

| กรณี | ตำแหน่ง |
|---|---|
| `GenTestMapTest.test_write_then_check_passes_and_is_stable` | `tests/test_gen_test_map.py:80` |
| `GenTestMapTest.test_cases_and_locations` | `tests/test_gen_test_map.py:87` |
| `GenTestMapTest.test_sensitive_case_names_show_location_only` | `tests/test_gen_test_map.py:95` |
| `GenTestMapTest.test_untested_scenarios_and_unbound_files_are_counts_only` | `tests/test_gen_test_map.py:101` |
| `GenTestMapTest.test_stale_table_fails` | `tests/test_gen_test_map.py:109` |
| `GenTestMapTest.test_hand_edit_inside_block_fails` | `tests/test_gen_test_map.py:116` |
| `GenTestMapTest.test_missing_test_file_exits_2_with_feature_map_name` | `tests/test_gen_test_map.py:121` |
| `GenTestMapTest.test_untracked_test_file_exits_2` | `tests/test_gen_test_map.py:128` |
| `GenTestMapTest.test_broken_yaml_exits_2` | `tests/test_gen_test_map.py:133` |
| แสดงเฉพาะตำแหน่ง | `tests/test_gen_test_map.py:139` |
| `GenTestMapTest.test_tests_not_a_list_exits_2` | `tests/test_gen_test_map.py:143` |
| `GenTestMapTest.test_missing_doc_or_marker_exits_2` | `tests/test_gen_test_map.py:147` |
| แสดงเฉพาะตำแหน่ง | `tests/test_gen_test_map.py:155` |
| `GenTestMapTest.test_sensitive_capability_and_scenario_names_hidden` | `tests/test_gen_test_map.py:173` |
| `GenTestMapTest.test_unreadable_pass_line_exits_2` | `tests/test_gen_test_map.py:187` |
| `GenTestMapTest.test_uncounted_python_test_exits_2` | `tests/test_gen_test_map.py:193` |
| `GenTestMapTest.test_null_byte_python_exits_2` | `tests/test_gen_test_map.py:199` |
| `GenTestMapTest.test_recursion_and_memory_errors_exit_2` | `tests/test_gen_test_map.py:203` |
| แสดงเฉพาะตำแหน่ง | `tests/test_gen_test_map.py:210` |
| `GenTestMapTest.test_repo_table_matches_code` | `tests/test_gen_test_map.py:218` |

## ไฟล์ test ที่ไม่มี scenario อ้าง

มี 18 ไฟล์ test ที่ไม่มี scenario ใน feature map อ้าง หน้านี้ลงแค่จำนวน นับใหม่ด้วย `python scripts/gen-test-map.py --write`

<!-- test-map:end -->
