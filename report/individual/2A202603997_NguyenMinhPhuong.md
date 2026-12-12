# Báo cáo cá nhân · Day26 Release gate — NguyenMinhPhuong-2A202603997

> Mọi số liệu dưới đây lấy từ report JSON trong `submission/reports/`, `release/audit_log.jsonl`, `release/registry.json` và log trong `submission/evidence/`.

## 1. Thông tin

- Họ tên: Nguyễn Minh Phương
- MSSV (trùng `student.yaml`): 2A202603997
- Email: (điền khi nộp LMS)
- Link repository: https://github.com/minhphuong150505/K5-Track2-DAY26-NguyenMinhPhuong-2A202603997-LLMOps-AgentOps-Release-Observability
- Dataset version: `ds-3f0d0f5099` (bộ thường, 20 ticket) · `ds-8f5532b8bf` (bộ cao điểm)
- Hệ điều hành / Python: Linux 6.17 / Python 3.11.15

> **Lưu ý về trace:** máy chạy lab chưa có file `.env` (thiếu key Langfuse và Gemini), nên CLI tự tắt tracer (`[trace] Chưa có key Langfuse trong .env -> chạy không gửi trace.`); các report có `"traced": false`, `trace_id: null`. Theo `RULES.md` mục "Lỗi kỹ thuật", CP2–CP5 vẫn chạy offline đầy đủ; bằng chứng thay cho trace là **output từng ticket** trong report JSON (trường `items[].output`, `finish_reason`, `correct`), có thể chạy lại deterministic. Khi có key, chạy lại các lệnh `eval` tương ứng để bổ sung trace id.

## 2. CP1 — Trace agent ADK

- Code TODO 2–7 đã hoàn thành trong `src/part1_adk_tracing.py`:
  - TODO 2: `GoogleADKInstrumentor().instrument()`.
  - TODO 3: `hello_agent` có instruction "Always greet the user by calling the say_hello tool…" và `tools=[say_hello]`.
  - TODO 4: trace `hello-agent-request`, tags `["google-adk", "cookbook"]`, metadata `{"example": "named-trace"}`.
  - TODO 5: `researcher.output_key = "research_findings"`, `writer` dùng placeholder `{research_findings}`; pipeline `START -> researcher -> writer`.
  - TODO 6: `Langfuse.create_trace_id()`; TODO 7: `create_score(name="user-feedback", value=1, data_type="NUMERIC", comment="The answer was helpful.")` gắn vào trace id đã tạo trước.
- Trace id/ảnh: chưa chạy được vì thiếu `GOOGLE_API_KEY` và key Langfuse trong `.env` (xem mục 8).
- Vì sao Example 2 phải dùng `run_async()`: `propagate_attributes(...)` đặt tên/tag/metadata vào **context OTel hiện tại** (contextvars). `run_async()` chạy agent trong cùng event loop và cùng context nên span của ADK kế thừa các attribute đó. `run()` (bản sync) chạy agent trong một thread/event loop mới, context không được truyền sang, nên span sinh ra không có tên trace/tag/metadata.

## 3. CP2 — Release unit và baseline

- Digest của v1: `sha256:417e8368e80dc27a` (`python src/run.py status`: `production -> v1 sha256:417e8368e80dc27a`).
- Trường trong digest: các `PINNED_FIELDS` (`model`, `params`, `prompt`, `tools`), tức mọi thứ ảnh hưởng tới hành vi model. Không nằm trong digest: `name`, `description`, `commit_message`: chỉ là mô tả, đổi chúng không đổi hành vi, nên không được làm đổi định danh. Digest = SHA-256 của JSON chuẩn hóa (`sort_keys`, separators cố định) nên thứ tự key trong YAML không ảnh hưởng.
- Metric baseline v1 (`submission/reports/eval-v1-417e8368.json`): score **68.3%**, category 85%, priority **60%**, escalate **60%**, json_valid 95%, tool_error 0%, p95 1070.8 ms, cost $0.000065/item.
- Field yếu nhất: **priority** và **escalate** (cùng 60%). Prompt v1 chỉ ghi "priority là P1, P2 hoặc P3. escalate là true hoặc false", không có luật. Ticket minh họa (report v1, `items[]`):
  - **T003** (trễ 5 ngày, giao tới Vinh): v1 trả `priority: "P3"` → sai; v2 trả `P1` → đúng.
  - **T053** (chờ quá hạn 8 ngày): v1 trả `priority: "P2"` → sai; v2 trả `P1` → đúng.
  - **T033** (điện thoại bị ướt hỏng mạch, giá trị cao): v1 `P3`, `escalate: false` → sai cả hai.
  - **T001 / T054**: v1 `escalate: true` cho ticket P2 thông thường → sai; v2 `escalate: false` → đúng.
  - (Trace id: không có vì chạy offline; xem lưu ý ở mục 1.)
- Khi sửa `v1.yaml` sau khi đăng ký (thử đổi temperature 0.2→0.3, log `submission/evidence/cp2-tamper-v1.txt`): CLI từ chối: "File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:f749318531a3be89 khác sha256:417e8368e80dc27a trong registry. Version là bất biến". Đã hoàn tác (git diff trống). Đúng như vậy vì version phải bất biến: nếu sửa được thì "v1" không còn chỉ một hành vi duy nhất, baseline và rollback về v1 mất ý nghĩa. Muốn đổi thì tạo bundle mới; nhãn `production` mới là thứ di động.

## 4. CP3 — Eval gate

- Lần INCONCLUSIVE (`submission/evidence/cp3-gate-inconclusive.txt`): `gate --baseline eval-v1-417e8368.json --candidate eval-v1-limit10.json` → **INCONCLUSIVE**, exit 2, lý do "candidate không đủ mẫu: n=10 < min_samples=15". Đáng chú ý: report limit10 có json_valid 100%; nếu chỉ nhìn ngưỡng thì trông "tốt hơn", nhưng 10 mẫu không đủ để kết luận.
- Lần thử bundle `scratch/v1-temp.yaml` (v1 với temperature 0.9; `submission/evidence/cp3-gate-scratch.txt`): **FAIL**, exit 1. json_valid 0.95 ≥ 0.95 OK, tool_error 0 OK, p95 ratio 1.0107 OK, cost ratio 1.0 OK; **score_drop 0.1167 > 0.02 FAIL** (score 68.3% → 56.7%; category 85→65%, priority 60→50%, escalate 60→55%). Temperature cao làm mock LLM sai nhiều hơn mà không hỏng JSON, nên chỉ check tương đối bắt được.
- INCONCLUSIVE khác FAIL: FAIL nghĩa là đã có đủ bằng chứng và bằng chứng cho thấy bản này tệ hơn. INCONCLUSIVE nghĩa là **chưa đủ bằng chứng** (thiếu mẫu, judge chưa chấm đủ, thiếu metric) để kết luận theo hướng nào. Không được coi là PASS vì "không thấy lỗi" ≠ "không có lỗi": ví dụ ở CP4, với judge-timeout 0.3 chỉ 12/20 ticket được chấm, một regression nằm ở 8 ticket còn lại sẽ lọt qua.
- Vì sao `score_drop` so với baseline: ngưỡng tuyệt đối (ví dụ score ≥ 50%) không bắt được "tụt vài điểm nhưng vẫn trên ngưỡng". Bundle temperature 0.9 có score 56.7%, vẫn có thể qua một ngưỡng tuyệt đối lỏng, nhưng tụt 11.7 điểm so với production. So với baseline (bản đang giữ nhãn `production`) đo đúng câu hỏi "bản mới có tệ hơn bản đang chạy không", và tự nâng chuẩn khi production tốt lên (sau CP4 baseline là v2 91.7%).

## 5. CP4 — Candidate và phát hành

- Thay đổi trong `v2.yaml` (nhắm điểm yếu priority/escalate của CP2):
  - Thêm **luật P1/P2/P3** cụ thể (trễ > 5 ngày / hàng giá trị cao hỏng nặng / VIP → P1; trễ 2–5 ngày, sai địa chỉ, hoàn tiền → P2; trễ nhẹ, hỏi chung → P3).
  - Thêm **tiêu chí escalate**: "đặt escalate là true khi ticket thuộc mức P1, khách yêu cầu pháp lý…; ngược lại false".
  - Thêm 1 **ví dụ** input → JSON; giảm temperature 0.2 → 0.1. Giữ model `logix-mini`, giữ nguyên tool schema `lookup_order(order_id)`, max_tokens 256.
- Metric v1 → v2 (`rel-dcb4d1114b-baseline.json` / `rel-dcb4d1114b-candidate.json`):

| Metric | v1 | v2 |
|---|---|---|
| score | 68.3% | **91.7%** (+23.3 điểm) |
| category / priority / escalate | 85% / 60% / 60% | 95% / 90% / 90% |
| json_valid / tool_error | 95% / 0% | 95% / 0% |
| p95 latency | 1070.8 ms | 1152.4 ms |
| cost / item | $0.000065 | $0.000096 |

- Đánh đổi: prompt dài hơn nên **cost ×1.477** (giới hạn policy 2.0) và **p95 ×1.076** (giới hạn 1.3). Còn dư 26% ngân sách cost và 22% ngân sách latency; đổi lại priority +30 điểm, escalate +30 điểm.
- Release `paused`: `release --candidate release/bundles/v2.yaml --judge-timeout 0.3` → release **rel-2253826338**, judge chỉ chấm 12/20 (coverage 60% < 0.9) → INCONCLUSIVE → **PAUSED**, production vẫn v1 (`submission/evidence/cp4-release-paused.txt`).
- Release `promoted`: `release --candidate release/bundles/v2.yaml` → release **rel-dcb4d1114b**, gate PASS → **PROMOTED**, production v2 (`submission/evidence/cp4-release-promoted.txt`).
- PR: https://github.com/minhphuong150505/K5-Track2-DAY26-NguyenMinhPhuong-2A202603997-LLMOps-AgentOps-Release-Observability/pull/1 (đã merge). Workflow `eval-gate` chạy **xanh** trên nhánh PR: https://github.com/minhphuong150505/K5-Track2-DAY26-NguyenMinhPhuong-2A202603997-LLMOps-AgentOps-Release-Observability/actions/runs/48945721070. Trigger `pull_request` không chạy trên repo fork này nên workflow được chạy bằng `workflow_dispatch` với `candidate=release/bundles/v2.yaml` trên cùng nhánh (xem mục 8). Log: `submission/evidence/cp4-github-actions-eval-gate-v2.log`. Lưu ý: lúc CI chạy, `registry.json` trên nhánh PR đã có production = v2 (vì đã promote local trước khi CI kịp chạy), nên CI so v2 với chính nó (score_drop 0.0). Phép so v1 → v2 đầy đủ nằm ở `ci`/`release` local (score_drop −0.2333, PASS).
- So sánh v1/v2 trên cùng ticket: T003 v1 `P3` (sai) → v2 `P1` (đúng); T001 v1 `escalate: true` (sai) → v2 `false` (đúng). Không có trace id vì chạy offline.

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline** (UTC, theo `release/audit_log.jsonl`):
  - 07:22: `make-fault` sinh `release/bundles/v3-hotfix.yaml` (commit message đồng nghiệp: "Giảm chi phí output token theo yêu cầu tài chính", digest `sha256:47e009e3ee2e2498`). Mở PR #2, gate CI **đỏ**.
  - 07:23:07: `rel-07b968b64a`: gate **FAIL** → **blocked**, production giữ v2.
  - 07:23:07: `rel-0439d20725`: Sales ép lên, override `emergency-promotion-v1`, ticket **INC-2612** → **override-promoted**, production v3.
  - 07:23: `eval --label production` → score 0%, json_valid 0% (`submission/reports/eval-v3-hotfix-47e009e3.json`): regression xác nhận trên production.
  - 07:23:12: `rel-11ff400d89`: **rolled-back** về v2, ticket INC-2612.
- **Thay đổi trong hotfix** (`submission/evidence/cp5-diff-v2-v3.txt`): chỉ trường pinned `params` đổi: `max_tokens: 256 → 40`.
- **Nguyên nhân gốc**: JSON output của trợ lý (category, priority, escalate, summary ~70 ký tự) cần khoảng 60–70 token; giới hạn 40 token cắt output giữa chừng → `finish_reason = "length"` → JSON không parse được → mọi field bị chấm sai. Bằng chứng từ output từng ticket trong `eval-v3-hotfix-47e009e3.json`:
  - **T003**: `finish_reason: "length"`, output `{"category": "giao_tre", "priority": "P1", "escalate": true, "summary": "[giao_tre/P1] Đơn LX571497 của tôi đặt giao tới` (thiếu `"}`).
  - **T045**: `finish_reason: "length"`, output `…"summary": "[hang_hong/P1] Đơn LX350930: laptop giao tới b` (bị cắt).
  - Check gate hỏng (`rel-07b968b64a-gate.json`): **json_valid_rate 0.00 < 0.95** và **score_drop 0.9167 > 0.02**. Các check còn lại "đẹp hơn": p95 ratio 0.89, cost ratio 0.86. Đây chính là lý do hotfix trông giống một tối ưu chi phí hợp lý.
- **Nếu policy chỉ có ngưỡng tuyệt đối**: lỗi **này vẫn bị bắt**, vì check tuyệt đối json_valid_rate 0.00 < 0.95 hỏng nặng. Nhưng đó là may mắn của loại lỗi: lỗi temperature ở CP3 (`scratch/v1-temp.yaml`, json_valid 0.95 vẫn đạt, score tụt 11.7 điểm) thì **không bị bắt** nếu chỉ có ngưỡng tuyệt đối. Một hotfix cắt max_tokens nhẹ hơn (vẫn đủ cho JSON nhưng làm tụt chất lượng) cũng sẽ lọt qua.
- **Override:** name `emergency-promotion-v1`, reason "Sales yeu cau len ngay toi nay de giam chi phi output token", ticket INC-2612. Kiểm soát: chỉ cho override có tên trong `allowed_overrides`; bắt buộc reason + ticket (code `decide_and_record` raise `ValueError` nếu thiếu); ghi audit kèm digest; nên thêm người duyệt thứ hai (không phải người tạo hotfix), tự động hết hạn / bắt buộc eval production ngay sau override, và báo động khi production đang chạy bản override.
- **Rollback:** `python src/run.py rollback --to-version 2 --reason "v3-hotfix max_tokens=40 cat JSON, json_valid 0%, score 0%" --ticket INC-2612`, mất **~0.14 s** (`submission/evidence/cp5-rollback.txt`). Chỉ cần biết version đích (v2 còn nguyên trong registry, digest bất biến) và quyền dời nhãn. Nhanh hơn rollback code vì không build, test hay deploy lại gì: chỉ dời nhãn `production` sang một version đã được kiểm chứng, và có ghi audit.
- **Phòng ngừa:** (1) thêm check tuyệt đối `truncation_rate` (tỉ lệ `finish_reason=length`) và kiểm tra tĩnh `max_tokens` ≥ độ dài output tối đa quan sát được; (2) bật branch protection yêu cầu check `eval-gate` trước khi merge; (3) override cần 2 người duyệt và tự động chạy eval production + cảnh báo; (4) không release hotfix ngoài giờ nếu không có on-call.
- PR có check đỏ: https://github.com/minhphuong150505/K5-Track2-DAY26-NguyenMinhPhuong-2A202603997-LLMOps-AgentOps-Release-Observability/pull/2 (không merge). Run `eval-gate` cho v3-hotfix: https://github.com/minhphuong150505/K5-Track2-DAY26-NguyenMinhPhuong-2A202603997-LLMOps-AgentOps-Release-Observability/actions/runs/48946632690.

## 7. Bonus

- **B1 — Canary** (`tests/test_my_canary.py`, 3 test):
  - `test_sticky_assignment_survives_ramp_up_and_ramp_down`: tăng 5% → 25% → 50% rồi giảm; mọi session đã gán giữ nguyên cohort. Test này **fail nếu `assign` bốc thăm lại theo tỉ lệ hiện tại**.
  - `test_abort_drains_canary_sessions_in_order_and_routes_new_to_stable`: abort trả về danh sách session canary đã sắp xếp; session mới sau abort đi stable.
  - `test_end_session_releases_assignment_for_future_reassignment`: đóng ticket thì giải phóng assignment.
  - Vì sao hash ổn định theo session_id chưa đủ: hash cho bucket cố định, nhưng nếu mỗi lượt lại so `bucket < canary_percent` theo **tỉ lệ hiện tại** thì khi đổi tỉ lệ (hoặc abort về 0), session có bucket nằm giữa hai mức sẽ nhảy cohort giữa chừng, ví dụ một ticket đang mở đổi từ bundle canary sang stable giữa hội thoại. Phải **lưu assignment** lần đầu và dùng lại tới khi session kết thúc.
- **B2 — Drift** (`submission/evidence/b2-drift.txt`): PSI = **1.2629 → drift** (phân bố của tôi: giao_tre 40%, hang_hong 30%, sai_dia_chi 25%, hoan_tien 5%, khac 0%; cao điểm: 57.5 / 5 / 17.5 / 10 / 10%). Eval production v2 trên dữ liệu peak (`eval-v2-182cd7e7.json`, `ds-8f5532b8bf`): score vẫn 91.7%, nhưng cơ cấu đổi: category 95% → 90%, priority 90% → 95%, p95 1152 → 1163 ms. Drift đầu vào lớn **không nhất thiết** làm tụt score tổng, nhưng làm đổi metric theo từng field dù bundle không đổi. Vì vậy không nên báo động chỉ theo PSI. Đề xuất: PSI < 0.1 stable; 0.1–0.25 watch (log, không page); > 0.25 **và** kéo dài ≥ 2 cửa sổ liên tiếp → chạy eval production trên mẫu mới; chỉ page khi PSI > 0.25 kèm score hoặc field metric tụt > 2 điểm so với baseline. Cửa sổ ≥ 200 ticket để tránh nhiễu cỡ mẫu nhỏ.

## 8. Khó khăn và cách xử lý

- **Thiếu `.env`** (key Langfuse, Gemini) trên máy chạy: CLI in `[trace] Chưa có key Langfuse trong .env -> chạy không gửi trace.`; CP1 không chạy được. Đã chạy CP2–CP5 offline theo RULES và dùng output từng ticket trong report làm bằng chứng. Việc cần làm tiếp: tạo `.env`, chạy `python src/part1_adk_tracing.py` và các lệnh `eval` để bổ sung trace id và ảnh.
- **Workflow `pull_request` không kích hoạt** trên repo fork (Actions đã bật qua API, nhưng đóng/mở lại PR hay push commit mới đều không tạo run). Đã chạy `eval-gate` bằng `workflow_dispatch` trên đúng nhánh PR với input `candidate`: run 48945721070 (v2, xanh) và 48946632690 (v3-hotfix, đỏ).
- Lỗi khi thử sửa `v1.yaml`: đúng thiết kế (digest mismatch), đã hoàn tác.

## 9. Tự đánh giá

- Tự chấm: C1 4/10 (code xong, thiếu trace/ảnh do không có key), C2 12/15, C3 25/25, C4 17/20, C5 18/20, C6 7/10; bonus B1 5, B2 5.
- Học được nhiều nhất: một hotfix "giảm chi phí" có thể làm metric cost/latency đẹp hơn trong khi chất lượng về 0. Vì vậy gate phải so nhiều chiều với baseline, và rollback bằng dời nhãn chỉ mất dưới 1 giây khi version bất biến.

## 10. Tài liệu tham khảo

- Slide Day26 (LLMOps & AgentOps), README/CHECKPOINTS của đề, tài liệu Langfuse OTel/Google ADK.
- Công cụ AI: Claude Code, dùng để hỗ trợ cài đặt TODO, chạy các lệnh CLI và soạn nháp báo cáo; số liệu lấy từ report do CLI sinh.
