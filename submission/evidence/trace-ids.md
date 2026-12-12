# Trace id (Langfuse Cloud US, project của học viên)

## CP1 — Google ADK (`python src/part1_adk_tracing.py`, 2026-12-12 ~09:35–09:38 UTC)
| Example | Trace id | Nội dung kiểm chứng |
|---|---|---|
| 1 — hello_agent + tool | `59ce2e736734abceb86b84f38512c1fa` | span `say_hello` (TOOL), `call_llm` (GENERATION) |
| 2 — named trace | `d804351889b7bcffc1c93f805cf7a3a5` | tên `hello-agent-request`, tags `google-adk`,`cookbook`, metadata `example=named-trace` |
| 3 — research_pipeline | `72989b862f4cc09ec54608eed375ed90` | `invoke_workflow research_pipeline`, `agent_run [researcher]`, `agent_run [writer]`, 1151 token |
| 4 — adk-request + score | `a15261c05c271d2f8417df0d6ab37319` | span `adk-request`, score `user-feedback`=1 |

## CP2–CP5 — eval có trace (report `submission/reports/eval-*-traced.json`)
Lọc trên Langfuse theo **Version**: `v1-417e8368`, `v2-182cd7e7`, `v3-47e009e3`.

| Ticket | v1 (`v1-417e8368`) | v2 (`v2-182cd7e7`) | v3-hotfix (`v3-47e009e3`) |
|---|---|---|---|
| T001 | `d983af33f4e5c9c798e596af7e79ad33` (escalate sai) | `70824f67ed5e6b110651ce63d2521510` (đúng) | |
| T003 | `6c8787c7ba0b61be2b8712305fd8a01e` (priority P3 sai) | `a384608b5a4787b15f91685ced1b697d` (P1 đúng) | `62ec86d8899ea4cade851326c97b23d1` (finish_reason=length) |
| T033 | `b9edbbf21f217cff355230f8657bc342` (priority+escalate sai) | `3d8c442059fcd497827bf9726b1cad00` (đúng) | |
| T053 | `caf000ee37fd3b7f8e72eb56282e2bd3` (priority P2 sai) | `ea8f0768efcc85ec53f586794f7b4a68` (P1 đúng) | |
| T054 | `c0d2cfe7bba33414c25a0031c522f0a1` (escalate sai) | `8577252909708549ae7409753727ebe8` (đúng) | |
| T045 | | | `615c59400a5c9a875cb2934dde51e027` (finish_reason=length) |
