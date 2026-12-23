# Điều phối thích ứng và Harness²: phản biện, kiến trúc và lộ trình

<!-- Language: Vietnamese. English summary: an independent review of the
     adaptive-orchestration / Harness² plan against the current code. Root causes
     of the recursion-capped LoGachERP run were found in the harness (compaction
     thrash, step accounting, guards that never fired), not in the model. Phase 1
     (compaction re-arm hysteresis and the progress guard) is implemented; later
     phases are listed with acceptance criteria and rollback. -->

Ngày 21/12/2026. Đối chiếu với mã nguồn nhánh `main` (mốc `3f751f7` cùng thay đổi cục bộ).
Tài liệu đầu vào: `VassilFlow-khao-sat-Harness2.md` và `VassilFlow-dieu-phoi-va-Harness2.md`.

## 1. Nguyên nhân gốc của lượt LoGachERP đã kiểm chứng trong mã

Lượt chạy: 83 lần gọi model, 37 lần tóm tắt, 51 lần đọc, 29 lần tìm kiếm, 8 lần ghi, 0 token agent phụ, `recursion_capped`.

| Hiện tượng | Nguyên nhân trong mã | Bằng chứng |
| --- | --- | --- |
| 37 lần tóm tắt / 83 lần gọi | `config.yaml` đặt trigger 32.000 token trong khi Qwen4 có cửa sổ 262.144 (≈12%). LangChain còn kích hoạt theo `usage_metadata.total_tokens` của câu trả lời trước, con số gồm cả system prompt và schema công cụ. Không có hysteresis, nên sau khi tóm tắt chỉ cần một câu trả lời là lại vượt ngưỡng. | `summarization_middleware.py::_prepare_compaction`, `langchain/.../summarization.py::_should_summarize_based_on_reported_tokens` |
| Đọc lại tệp liên tục | Mỗi lần tóm tắt xóa ToolMessage `read_file`, kéo theo dấu "đã đọc" của read-before-write. Agent buộc phải đọc lại trước khi sửa. `task_continuity` đang tắt nên không có ghi chú nhiệm vụ. | `read_before_write_middleware.py` (đầu tệp), `config.yaml: task_continuity.enabled: false` |
| `recursion_capped` ở đúng 83 lần gọi | `recursion_limit` đếm superstep. Mỗi hook `before_model`/`after_model` là một node, nên một lần gọi model tốn ≈12 bước: 1000/12 ≈ 83. Không có cảnh báo, không giữ bước để bàn giao. | `langchain/agents/factory.py` (node cho từng hook), `worker.py::_recursion_capped_message` |
| Khảo sát kéo dài không bị phát hiện | Loop detection chỉ bắt tập lời gọi giống hệt. `tool_progress` tắt. Đếm tần suất công cụ chỉ ghi log. | `loop_detection_middleware.py`, `config.yaml: tool_progress.enabled: false` |
| 0 token agent phụ | Giao diện chỉ bật `subagent_enabled` ở chế độ Ultra; todo chỉ có ở Pro/Ultra. | `frontend/src/core/threads/hooks.ts::buildRunContext` |
| Lặp nội dung trong tham số công cụ | Không có bộ phát hiện; lỗi chỉ lộ ra khi chạm `max_tokens` (`model_length_capped`). | `model_length_termination_detectors.py` |
| Báo thành công khi chưa xong | `success` nghĩa là graph kết thúc không lỗi. Nghiệm thu của `task` chỉ mang tính tư vấn; `verification.judge_*` chưa được dùng ở đâu; bộ đánh giá Goal dùng chính model đang chạy. | `task_tool.py` (kết quả vẫn `completed`), `verification_config.py`, `worker.py` (`create_goal_evaluator_model`) |

**Kết luận:** phần lớn lỗi nằm ở harness và cấu hình, không phải chất lượng model. Kế hoạch đầu vào bỏ sót ba điểm quyết định: cách đếm superstep, hiện tượng tóm tắt lặp và việc tóm tắt xóa dấu đã đọc.

## 2. Phản biện kế hoạch đầu vào

**Đồng ý**
- Đo trước, bật can thiệp sau; tách tác động của quy trình (B so với A) khỏi tác động của model (D so với B).
- Mỗi việc con có đầu ra kiểm tra được; giữ bản gốc làm đối chứng, cho phép từ chối mọi đề xuất cải tiến.
- Không dựng bộ lập lịch cạnh tranh với Task; Harness² là extension độc lập.

**Điều chỉnh**
- Ưu tiên sửa harness (đã làm ở giai đoạn 1) trước khi tách việc hay thêm model. Nếu không, phép so sánh A/B sẽ đo nhiễu do tóm tắt lặp.
- Ngưỡng 6/10 lượt khảo sát: đã triển khai với mặc định 8/16 cùng chế độ `observe` để hiệu chỉnh. Chỉ nhắc, không bao giờ dừng lượt chạy.
- "Chọn model ở đầu bước": hiện chỉ có một model, nên làm trước lược đồ năng lực và chính sách dữ liệu (quyền), sau đó mới đến bộ xếp hạng. Có hai lỗi cụ thể cần sửa trước: planner của coordinator luôn dùng `models[0]`, và tên model không hợp lệ bị lặng lẽ thay bằng `models[0]`.
- Harness²: giấy phép Apache-2.0. Không sao chép mã; chỉ học thiết kế (thư viện kinh nghiệm với `cue`/`lesson`/`evidence`, sổ ngân sách R = 4k, P = 3k). Bản phát hành loại bản gốc khỏi tập lựa chọn; VassilFlow phải giữ bản gốc làm ứng viên.
- "Hỗ trợ tiếng Việt đầy đủ": **giao diện hiện không có locale tiếng Việt** (chỉ có `en-US` và `zh-CN`, khóa bởi `contracts/ui_locales.v1.json`). Đây là một hạng mục riêng (≈3.000 chuỗi) chứ không phải chi tiết của tính năng điều phối.
- Ghi tệp đồng thời: agent phụ dùng chung workspace và chỉ có khóa theo từng đường dẫn. Chưa nên chạy song song các việc ghi cho đến khi có cơ chế workspace riêng cho từng việc.

**Không nên làm lúc này**
- Xây đủ tám trang Settings (Providers, Capabilities, Roles, Policies, Budgets, Privacy, Experience, Analytics) trước khi có số đo. Chỉ nên làm giao diện cho phần đã chạy thật.
- Tăng `recursion_limit` hoặc token: không chữa được việc khảo sát lặp, chỉ làm lượt chạy dài và tốn hơn.

## 3. Phân loại năng lực

| Nhóm | Hiện trạng |
| --- | --- |
| Đã có, dùng được | Task coordination bền (SQLite/PostgreSQL, phụ thuộc, hủy, phục hồi), `create_chat_model` duy nhất, fallback theo sự cố nhà cung cấp, request admission, kiểm tra tiêu chí theo bằng chứng, Goal loop, Workflows extension, AgentRuns, skill evolution host, sự kiện run bền |
| Đã có, chưa hoàn thiện | Coordinator (không có UI, không lập lại kế hoạch, dùng model mặc định), tiêu chí nghiệm thu (chỉ tư vấn, không có tiêu chí HTTP/API), judge (chỉ có cấu hình), task continuity (tắt), tool progress (tắt), agent phụ (chỉ ở Ultra) |
| Tái sử dụng / mở rộng | `ModelConfig` (`extra="allow"`), RBAC `model:use`, `resolve_model_fallbacks`, `RunRow.token_usage_by_model`, `goal_verdict`, `task_lifecycle` và `context_compaction_observer` của extension API |
| Cần xây mới | Hysteresis tóm tắt và progress guard (**đã làm**), sổ phiên bản tệp đã đọc tồn tại qua tóm tắt, kết luận nghiệm thu ở cấp run, lược đồ năng lực và chính sách dữ liệu của model, bộ định tuyến, cô lập workspace cho việc ghi song song, extension Harness² |

## 4. Giai đoạn 1: đã triển khai

| Thành phần | Tệp | Công tắc / rollback |
| --- | --- | --- |
| Hysteresis tóm tắt: chỉ tóm tắt lại khi lịch sử đã tăng ≥ 50% ngưỡng token; vẫn tóm tắt khi đạt 85% cửa sổ ngữ cảnh | `summarization_middleware.py`, `summarization_config.py` | `summarization.rearm_growth_fraction: 0` |
| Ngân sách bước: đo số bước mỗi lần gọi model (chỉ hành động sau khi đã đo được một lần gọi, bỏ qua ngân sách dưới 6 lần gọi), nhắc thu xếp khi còn ≤ 3 lần, lần cuối là báo cáo không thực thi công cụ, `stop_reason=step_budget_capped` (trạng thái `stopped`, không phải `completed`) | `progress_guard_middleware.py` | `progress_guard.step_budget.enabled: false` |
| Phát hiện khảo sát kéo dài và đọc lại nội dung không đổi (nhắc ở mức 8 và 16, hoặc sau 3 lần đọc lại) | như trên | `progress_guard.research_stall.mode: observe` hoặc `enabled: false` |
| Từ chối lời gọi công cụ có phần đuôi tham số lặp suy biến (lỗi có cấu trúc, công cụ không chạy) | như trên | `progress_guard.argument_repetition.enabled: false` |
| Thông báo trên UI chat (en-US, zh-CN), sự kiện `middleware:progress_guard`, tài liệu | `frontend/src/core/threads/progress-guard.ts`, `hooks.ts`, `backend/docs/PROGRESS_GUARD.md` | tắt `progress_guard.enabled` |

Middleware mới chỉ dùng `wrap_model_call` / `wrap_tool_call`, nên không tốn thêm superstep. Không thay đổi schema hay checkpoint, có thể tắt ngay ở lượt chạy kế tiếp.

**Khuyến nghị cấu hình (đã áp dụng `fraction: 0.5` vào `config.yaml` thật ngày 22/12/2026, xem 6.8; `keep` giữ nguyên):** với Qwen4 262k, nên đổi trigger tóm tắt thành `fraction: 0.5` (hoặc ≥ 96.000 token) và `keep` theo token (ví dụ 24.000). Hysteresis đã giảm số lần tóm tắt, nhưng ngưỡng 32k vẫn quá thấp so với cửa sổ.

## 4b. Giai đoạn 2 (phần đầu): đã triển khai

| Thành phần | Tệp | Công tắc / rollback |
| --- | --- | --- |
| Kiểm cú pháp sau khi ghi: sau `write_file`/`str_replace` thành công, đọc lại toàn bộ tệp và kiểm `.py` (ast), `.json`, `.js/.mjs/.cjs` (`node --check`, chỉ phân tích, không chạy mã). Tệp lỗi vẫn được giữ, lỗi kèm số dòng được nối vào kết quả công cụ để agent sửa ngay | `write_check_middleware.py`, `write_check_config.py` | `write_check.enabled: false` hoặc `write_check.javascript: false` |
| Ghi nhận lần chạy test: công cụ trong `test_tools` (theo `exit_code`) và lệnh `bash` có trình chạy test (pytest, npm test, node --test...), phân tích đầu ra bằng bộ phân tích sẵn có của acceptance checks | như trên | như trên |
| Kết luận cấp run `success / failed / partial / unverified / waiting / interrupted`, tính từ bằng chứng do harness ghi, không từ báo cáo của model; lưu thành sự kiện `run.verification` (singleton, chỉ worker sở hữu được ghi, không đổi schema DB) | `runtime/runs/verification.py`, `worker.py`, `events/store/db.py` | `write_check.verdict_enabled: false` |
| API `GET /api/threads/{tid}/runs/{rid}/verification`; run cũ hoặc chưa có kết luận trả `recorded: false` và không bao giờ báo `success` | `app/gateway/routers/thread_runs.py` | không cần (chỉ đọc) |
| Thông báo trên UI khi run kết thúc (en-US, zh-CN); im lặng với run không đổi tệp | `frontend/src/core/threads/run-verification.ts`, `hooks.ts` | tắt `verdict_enabled` |

**Lượt chạy thật với Qwen4 (P2, cùng đề bài và cấu hình như B):** kết thúc `success / step_budget_capped` sau 47 lần gọi lead, 782 giây, 6 lần tóm tắt (36 lần hoãn), 189k token middleware; ghi 7 tệp frontend, 5 tệp JS được kiểm bằng `node --check` và đều hợp lệ (0 lỗi cú pháp, khớp với kiểm tra độc lập), API đúng đường dẫn và phương thức, nhưng `index.html` tham chiếu 3 tệp view chưa tồn tại. Kết luận ghi được là `partial / stopped_early` với 7 tệp đã ghi, 5 tệp đã kiểm, 0 lần chạy test, trong khi báo cáo của model ghi "Đã hoàn thành và kiểm chứng" cho nhiều mục. Lượt này Qwen không tạo lỗi cú pháp nào, nên nhánh phát hiện lỗi chỉ được chứng minh bằng test (có `node` thật), chưa được chứng minh trong lượt chạy thật.

**Giai đoạn 2 (phần còn lại), đã triển khai:**

| Thành phần | Tệp | Công tắc |
| --- | --- | --- |
| Kiểm tham chiếu cục bộ: tệp mà trang `.html` (script, link, img...) hoặc module JS (`import` tương đối) trỏ tới phải tồn tại; kết luận `failed / missing_references` | `write_check_middleware.py` | `write_check.references: false` |
| `reasons` liệt kê mọi lỗi áp dụng, không chỉ lỗi đầu tiên | `runtime/runs/verification.py` | — |
| Coordinator: tác vụ con có run `success` nhưng kết luận nằm trong `block_dependents_on` (mặc định `failed`) chốt `verification_failed`, tác vụ phụ thuộc không chạy | `app/gateway/coordination_workers.py`, `extension_agent_runs.py` | `write_check.block_dependents_on: []` |
| Judge tư vấn cho tiêu chí UNVERIFIED của `task`: nhãn `supported / contradicted / insufficient_evidence`, không bao giờ đổi UNVERIFIED thành `holds`, công khai khi cùng model với worker, chịu chính sách model của người dùng | `subagents/judge.py`, `task_tool.py`, `status_contract.py` | `verification.judge_enabled` (mặc định tắt) |

**Kiểm thử thật:** judge với Qwen4 trên 4 ca có đáp án: JSON hợp lệ 4/4, đúng nhãn 3/4 (ca "supported" bị chấm `insufficient_evidence`, lệch về phía an toàn), không bị dụ bởi câu lệnh chèn trong báo cáo. Lượt LoGachERP P3: `success / step_budget_capped`, 47 lần gọi lead, 962 giây, 16 tệp frontend (13 JS), 0 lỗi cú pháp, 0 tham chiếu thiếu, 35 đường dẫn API đúng; `index.html` được ghi đầu tiên nên model nhận thông báo thiếu 14 tệp và đã tạo đủ trước khi dừng. Kết luận ghi được `partial / stopped_early` (16 tệp ghi, 13 tệp kiểm, 0 test), khớp với kiểm tra độc lập.

**Giai đoạn 1b (kết quả đo):** trong 143 lần đọc lại sau tóm tắt ở 6 arm trước, chỉ 1 lần do read-before-write chặn; còn lại là đọc lại tệp không đổi để lấy lại fact (tên trường schema, route) mà bản tóm tắt làm rơi. Vì vậy không làm sổ dấu đọc sống qua tóm tắt (vừa không có lợi đo được, vừa phá bảo đảm của cổng là agent thấy nội dung mình sửa). Thay vào đó thêm cờ `summarization.handoff_sections` (mặc định tắt): mục WORKING REFERENCE (fact chép nguyên văn, chỉ từ nguồn, không từ tệp agent viết) và FILES READ. Qwen thật: tắt cờ (B2, P2, P3) đọc lại 19/15/21 lần, 99k–127k ký tự; bật cờ (H4, H5) 13/13 lần, khoảng 57k ký tự. Giảm khoảng 30% số lần, 50% dung lượng, chưa đạt ngưỡng 50% số lần nên giữ mặc định tắt. H4 có 1 đường dẫn API sai do model viết, rồi bản tóm tắt sau chép lại; prompt đã được siết.

**Giai đoạn 3 (phạm vi người dùng chọn: chỉ sửa model của planner):** khảo sát cho thấy REST và Feishu `/task start` đều không truyền `model_name`; chỗ lệch thật là `assistant_id` trỏ tới custom agent có model riêng: worker chạy model của agent, còn planner dùng `models[0]` và kiểm `model:use` trên `models[0]`. Đã sửa: planner giải model theo thứ tự của lead agent (model của tác vụ → model của agent → mặc định) và kiểm quyền trên đúng model đó (`app/gateway/coordinator_agent.py::planner_model_request`). Các hạng mục khác của GĐ3 chưa làm: tự lập lại kế hoạch khi tác vụ con thất bại, giao việc ngoài Ultra (máy Qwen cục bộ chỉ 2 slot), UI cây tác vụ. Workspace riêng/hợp nhất không cần: mỗi tác vụ con đã có thread và workspace riêng, tác vụ phụ thuộc chỉ nhận văn bản kết quả.

**Giai đoạn 4 (phạm vi người dùng chọn: `local_only` toàn cục):** config thật chỉ có 1 model (cục bộ), không fallback, nên chiến lược định tuyến chưa có gì để chọn; dự án không có trường chính sách. Đã làm: `ModelConfig.locality` (`local | remote | unknown`, khai báo tường minh, không suy từ địa chỉ vì địa chỉ cục bộ có thể là proxy ra cloud) và `model_policy.data_policy: any | local_only` (mặc định `any`). Chặn tại `create_chat_model` (mọi đường đều đi qua: lead, subagent, planner, tóm tắt, tiêu đề, memory, goal, judge, input polish, extension), từ chối sớm `400` ở admission, bỏ fallback không cục bộ, và model riêng của DeerMem (dựng ngoài factory) phải khai báo `locality: local`, nếu không thì tắt trích xuất memory chứ không thay bằng model khác. Kiểm thử ở tầng transport (`httpx.MockTransport` ghi host): dưới `local_only` không có request nào tới host từ xa, `locality` không lọt vào payload. Chưa làm: chính sách theo dự án, vá kiểm quyền `model:use` ở các đường nền, chiến lược định tuyến.

**Giai đoạn 5 (người dùng chọn: tích hợp vào core, chép mã Harness² được phép, vòng đầy đủ, proposer là phiên agent):** gói `vassilflow/harness_search/` + `app/gateway/harness_search.py`, cờ `harness_search.enabled` (mặc định tắt). Chép từ Harness² (giữ header Apache, ghi rõ chỗ sửa): sổ ngân sách R = 4k / P = 3k, cây harness (đọc/ghi/kiểm tra/diff/độ đa dạng), luồng INV/DOM → AGG, các prompt Propose/Aggregate/Select/Experience, id ẩn danh và bộ phân tích câu trả lời. Viết mới: bề mặt chỉ gồm `guidance.md`, `memory.md`, `skills/<name>/SKILL.md` (không script, plugin, quyền); mỗi lượt chạy thử và mỗi phiên là run thật của chính người dùng trên thread mới với bản sao đóng băng của thread nguồn; overlay do server ghim ở admission (khóa ngữ cảnh server-owned, client không gửi được); xếp hạng bằng bằng chứng của host (`run.verification`, lỗi cú pháp, tham chiếu thiếu) trước, hòa mới gọi phiên chọn ẩn danh, bản gốc luôn trong tập chọn; thư viện theo người dùng + dự án, duyệt theo hash nội dung, thu hồi quay về bản duyệt trước; `apply_approved` (mặc định tắt) áp harness đã duyệt cho run thường của dự án. Không tự chạy lại sau khi Gateway khởi động lại (đánh dấu `interrupted`).

**Tiêu chí `api_contract:` và `http:` (làm ngày 22/12/2026, trước đó bị hoãn):**

- *Lý do hoãn trước đây sai cả hai chiều.* Bản cũ của mục này viết rằng không lượt A/B nào gọi sai API, sau đó thêm rằng `agg1` gọi 6 đường dẫn không tồn tại. Kiểm lại trên mã nguồn: 6 "đường dẫn" của `agg1` chỉ nằm trong chú thích đầu tệp (`(prefix "/costing")`), bộ đo cũ dùng regex nên đếm nhầm; 44 lời gọi thật của `agg1` đều khớp route. Lỗi thật duy nhất là ở H4: `lo.js` dòng 134 gọi `PATCH /lo/{ma}/trang-thai`, backend chỉ có `PATCH /lo/{ma}`, nên nút "Đổi trạng thái lò" luôn hỏng.
- *`api_contract:<nguồn> ["tệp hoặc thư mục"]`:* nguồn là tệp OpenAPI hoặc thư mục mã FastAPI (đọc bằng `ast`, theo `include_router` qua nhiều tệp, không chạy mã). Chỉ báo `holds` khi tìm thấy lời gọi và mọi lời gọi đều khớp; không phân giải được thì `UNVERIFIED`. Mã: `vassilflow/utils/api_contract.py`, `vassilflow/sandbox/project_routes.py`.
- *Cùng phép đối chiếu cho lead agent:* cờ `write_check.api_contract` (mặc định tắt); báo lỗi kèm các route có thật ngay trong kết quả ghi tệp, và kết luận cấp run có lý do `api_mismatch`.
- *`http:<METHOD> <url> <status>`:* dựa vào lệnh `curl` mà subagent đã chạy và host ghi lại. Gateway không tự gửi yêu cầu, vì URL do model viết và máy chủ Gateway với tới được mạng mà sandbox không tới.
- *Đo trên 61 bản giao diện do model viết trong các lượt A/B:* 1.357 lời gọi, 1.354 khớp, 2 không kết luận, 1 sai và đúng là sai. Chèn lỗi giả vào từng lời gọi: bắt 971/1.023 đường dẫn viết sai (50 trong 52 ca còn lại hợp lệ thật vì route `/inventory/{ma}` nhận mọi giá trị) và 1.027/1.058 phương thức sai. Tất cả đều từ một dự án FastAPI duy nhất.
- *Chưa đo:* bật cờ có làm model tạo ra kết quả tốt hơn không. Lỗi API thật chỉ xuất hiện ở 1/61 bản, nên một A/B vài lượt không trả lời được câu hỏi này; vì vậy cờ để tắt.
- *Kiểm tra (22/12/2026):* 8 shard backend: 45.894 đạt, 1 hỏng; `blocking_io` 576 đạt, 0 hỏng. Bài hỏng do chính phần này: `test_input_sanitization_middleware.py` bắt mọi cặp thẻ mới trong harness phải được phân loại, và bộ đọc API có biểu thức tìm `<script>…</script>`. Thẻ này là HTML của dự án, không phải khối chỉ dẫn đưa vào model, nên đã thêm vào danh sách miễn trừ kèm lý do; chạy lại tệp đó cùng các bộ liên quan: 416 đạt. Frontend: 4.744 đạt, `tsc` và `eslint` không lỗi.

Tên kết luận dùng `success` thay cho `passed` để khớp với từ vựng trạng thái mà brief yêu cầu. Phần chặn dependent trong coordinator và judge đã làm (bảng trên); tiêu chí `http:`/`api_contract:` làm sau, xem đoạn trước. Tài liệu: `backend/docs/RUN_VERIFICATION.md`.

**Giai đoạn 3 + 6 (phần bảng công việc; người dùng chọn: Kanban, danh sách agent có số liệu, hộp thư, đội agent; cột "Đang xem xét" do agent reviewer duyệt):** cờ `work_board.enabled` (mặc định tắt), bảng `work_items` và `agent_teams` (migration `0069_work_board`), dịch vụ `app/gateway/work_board.py`, route `/api/work/*`, tài liệu `backend/docs/WORK_BOARD.md`. Mỗi item có thread nhà gắn với agent được giao, chép tệp từ thread nguồn (không ghi vào nguồn); reviewer đọc bản sao kèm bằng chứng của host và diff từ lúc bắt đầu, trả `APPROVE` hoặc `CHANGES`; quá `max_review_rounds` lần thì chặn chờ người dùng. Đội: lead tách việc thành task con giao cho thành viên, các task con chạy lần lượt trên kết quả đã hợp nhất của task trước (đây là bước "workspace riêng + hợp nhất" ở dạng tuần tự; chạy song song có xung đột tệp để lại sau). Dịch vụ chạy trong tiến trình Gateway; khởi động lại thì item đang chạy chuyển `blocked`.

**Giai đoạn 3 + 4 + 6 (bổ sung 22/12/2026, người dùng chọn "mục 1–3"):**

- *Lập lại kế hoạch khi một nhánh hỏng (GĐ3):* `work_board.max_replans` (mặc định 1 lần mỗi lần bắt đầu, 0 là tắt). Trưởng nhóm lập lại phần còn mở khi một việc con hết vòng review, trượt kiểm tra của host hoặc hết ngân sách bước, token hay thời gian; việc đã xong giữ nguyên, việc bị thay chuyển `cancelled`. Câu hỏi cho người dùng, lỗi nhà cung cấp, lượt bị hủy và reviewer không kết luận vẫn chờ người dùng. Trưởng nhóm có thể hỏi người dùng thay vì lập kế hoạch; lần bắt đầu sau quay lại trưởng nhóm trước. Kế hoạch được ghi trong một giao dịch, nên dừng giữa chừng không để lại nửa kế hoạch. Việc con đã duyệt nhưng chưa kịp hợp nhất khi Gateway dừng nay được hợp nhất ở lần bắt đầu sau (trước đó bị bỏ sót). Bộ điều phối `task-coordination` (Feishu, REST) **chưa** có cơ chế này.
- *Model và token trên từng hạng mục (GĐ6):* `usage` theo model ở thẻ, bảng chi tiết, việc con và từng dòng lịch sử; việc cha cộng cả việc con.
- *Tỷ lệ đạt theo model (GĐ4):* `GET /api/console/outcomes` và bảng ở trang **Mức sử dụng token**, từ `run.verification` và quyết định của reviewer. Tỷ lệ này lệch về phía thấp: chỉ tính "đạt" khi có kiểm thử chạy qua, còn "không đạt" thì không cần kiểm thử; vì vậy giao diện luôn kèm số đếm. Chưa dùng số này để tự chọn model.
- *Thử thật với `gpt-6-luna` (bài tự bịa, không có dữ liệu dự án):* reviewer có quy tắc "mỗi việc một tệp" mà trưởng nhóm không biết. Lần đầu lộ ra mặc định sai: việc con chỉ có 100 bước (mặc định của Gateway), nên cả hai việc con đều hết ngân sách sau khoảng 5 lần gọi model; đã đổi `worker_recursion_limit` mặc định thành 1000 như chat web. Lần sau: việc con đầu bị trả lại hai lần, trưởng nhóm tách thành hai việc, cả hai được duyệt, hạng mục xong sau 12 lượt chạy và 269.023 token. Đây là một lượt duy nhất, chỉ chứng minh cơ chế chạy được, không phải số đo lợi ích.
- *Kiểm tra (22/12/2026):* 8 shard backend theo bộ lọc của `make test`: 45.658 đạt, 14 hỏng; `blocking_io`: 575 đạt, 1 hỏng. Không lỗi nào thuộc phần mới: 10 + 1 lỗi có từ mốc trước; 1 lỗi do gateway thử tạo và xóa thư mục trong `%TEMP%` lúc pytest quét; 2 lỗi hết 5 giây chờ khi máy tải nặng, chạy riêng 3 lần đều đạt; 1 lỗi cách ly trong `test_memory_prescreen` (bộ đệm cấu hình trống thì `config.yaml` thật ghi đè cấu hình của test). Sau khi cách ly bộ test (xem 6.4): 45.671 đạt, 1 hỏng (phép đo thời gian cỡ mili giây, chạy riêng 8/8 lần đạt); `blocking_io` 576 đạt, 0 hỏng. Frontend: toàn bộ test đơn vị, eslint, tsc và e2e `usage-dashboard` đạt. Xem trên trình duyệt đã phát hiện và sửa lỗi trang Công việc bị tràn ngang.

**Giai đoạn 6 (tiếng Việt và Settings):** locale `vi-VN` đầy đủ ở frontend (khoảng 3.500 chuỗi, ngày giờ, lịch định kỳ, nhận dạng giọng nói, kỹ năng dựng sẵn); contract `contracts/ui_locales.v1.json` thêm `vi-VN`, nên agent trả lời và DeerMem ghi nhớ bằng tiếng Việt khi giao diện là tiếng Việt; thông báo tác vụ định kỳ, phản hồi `/connect` và `/goal` qua IM có bản tiếng Việt (`notification_locale: vi-VN`). Trang chủ và tài liệu chỉ có tiếng Anh/Trung, nên người chọn tiếng Việt xem bản tiếng Anh ở đó. Settings có mục "Harness" chỉ đọc (từ `/api/features.harness`): progress guard, ngân sách bước, ngưỡng nén lại, mục bàn giao, kiểm tra khi ghi, kết luận cấp run, judge, chính sách dữ liệu model, harness search. Không mở đường ghi `config.yaml` từ trình duyệt vì các mục này đổi hành vi mọi lượt chạy của mọi người dùng; người vận hành sửa tệp rồi khởi động lại Gateway. Đã kiểm tra trên giao diện thật (Gateway và frontend cô lập). Ngày 22/12/2026 đã dựng bản production từ một bản sao và chạy bằng `next start` ở cổng 3118 với Gateway cô lập: bốn trang công việc, mục Harness và thao tác tạo hạng mục đều chạy, console không có lỗi. Tiêu chí "kiểm thử trên cổng 2026" **đã làm (22/12/2026)**: người dùng đã cho phép khởi động lại; đã sao lưu, build và chạy bản mới, cơ sở dữ liệu lên `0069_work_board`, số hội thoại (18), lượt chạy (54) và checkpoint (6.651) không đổi. Trang đăng nhập, trang chủ và tài liệu đạt ở cỡ máy tính và điện thoại, API từ chối yêu cầu chưa đăng nhập, log không có lỗi. Người dùng đã tự đăng nhập; các trang hội thoại, mức sử dụng (kèm bảng tỷ lệ đạt), agent, tác vụ định kỳ, năng lực, dự án, thùng rác và Cài đặt → Harness hiển thị đúng, bốn trang kiểm ở cỡ điện thoại không tràn ngang, số dòng dữ liệu không đổi. Trang Công việc báo đúng là đang tắt (`work_board.enabled` chưa bật trong `config.yaml`), nên bảng công việc chưa được kiểm trên cổng này. Chưa gửi tin nhắn nào vì mô hình Qwen đang tắt. Kiểm thử thấy hai lỗi nhỏ, đã sửa, build lại và kiểm trên cổng 2026 cùng ngày: đường dẫn đầu trang còn chữ "Projects" và "Trash", và nhãn dự án bị nhãn token đè ở cỡ điện thoại.

## 5. Lộ trình các giai đoạn tiếp theo

| Giai đoạn | Nội dung | Tiêu chí nghiệm thu | Rollback |
| --- | --- | --- | --- |
| 1b. Ngữ cảnh bền | Sổ "tệp đã đọc" (đường dẫn, sha, khoảng dòng) trong durable context để dấu read-before-write sống qua tóm tắt; gói bàn giao (mục tiêu, quyết định, kết quả đã kiểm chứng, việc còn lại) đưa vào prompt tóm tắt; đề xuất bật `task_continuity` | Sau tóm tắt không cần đọc lại tệp chưa đổi để sửa; ca hồi quy LoGachERP giảm ≥ 50% số lần đọc | cờ riêng, mặc định tắt cho tới khi có số đo |
| 2. Nghiệm thu độc lập | Kết luận cấp run (`passed / failed / partial / unverified / waiting / interrupted`) tách khỏi `RunStatus`; tiêu chí bắt buộc chặn dependent trong coordinator; tiêu chí `http:` và `api_contract:` (đối chiếu frontend với OpenAPI backend); hiện thực judge với model/vai trò riêng, công khai khi cùng model | Không có ca nào chạm giới hạn hay thiếu bằng chứng mà được báo `passed`; trạng thái UI, API, DB, sự kiện thống nhất | trường bổ sung, kết luận cũ để `unverified` |
| 3. Điều phối thích ứng | Chính sách tự giao việc (không chỉ Ultra), coordinator có UI, lập lại kế hoạch khi một nhánh thất bại, workspace riêng cho từng việc ghi và bước hợp nhất | Thử hủy, khởi động lại, kết quả trễ, hai agent cùng sửa một tệp (đạt cả bốn, xem 6.8) | cờ theo dự án |
| 4. Định tuyến model | Năng lực có kiểu (tool calling, structured output, locality, giá, độ trễ), chính sách dữ liệu `local_only` theo dự án (fallback và agent phụ cũng phải tuân thủ), chiến lược Auto/Economy/Balanced/Performance/Local Only/Manual, ghim ưu tiên hoặc bắt buộc, giải thích lựa chọn, thống kê tỷ lệ đạt theo model | Không có yêu cầu nào trái chính sách, kể cả khi fallback; đường chạy một model không đổi; kiểm thử bằng provider giả lập ở tầng transport (đã làm nốt phần theo dự án và chiến lược, giới hạn ở 6.8) | chiến lược mặc định `manual` = hành vi hiện tại |
| 5. Harness² (extension độc lập) | Propose/Probe/Compose/Evaluate trên bản sao, ngân sách cứng, giữ bản gốc; thư viện kinh nghiệm theo dự án qua skill evolution host, có duyệt và thu hồi | C so với B có lợi ích rõ trên ≥ 2 màn hình; không bài học nào tự nâng quyền (đã đo ở 6.5 và 6.6, 3 màn hình × 3 lần mỗi lần thử: 0/3 rồi 1/3, không đạt; người dùng chấp nhận kết quả và đóng giai đoạn, mặc định trong mã vẫn tắt) | gỡ plugin hoặc giữ cờ tắt |
| 6. Giao diện quản lý và tiếng Việt | Locale `vi-VN` đầy đủ; trang Settings cho phần đã chạy thật; bảng tiến độ có model, lý do chờ, chi phí | Kiểm thử giao diện trên cổng 2026 | ẩn trang theo cờ |

## 6. Kiểm thử đối chứng A/B/C/D

Nhánh A (quy trình cũ) có thể tái hiện bằng `progress_guard.enabled: false` và `summarization.rearm_growth_fraction: 0`. Nhánh B dùng mặc định mới. Chạy trên bản sao LoGachERP-QA, ba màn hình, mỗi nhánh ba lần, đổi thứ tự A/B, tách bộ nhớ. Chỉ số: tỷ lệ đạt mọi tiêu chí không cần can thiệp, số lần báo đạt sai, tỷ lệ chạm giới hạn, thời gian tới đầu ra kiểm tra được đầu tiên, tổng thời gian, token. Nhánh C cần giai đoạn 5; nhánh D cần model thứ hai được cấp phép.

### 6.1 Kết quả A/B với Qwen4 thật (21/12/2026)

Một màn hình (toàn bộ giao diện LoGachERP-QA), mỗi nhánh hai lần theo thứ tự A, B, B2, A2. Mỗi lượt có Gateway, `VASSILFLOW_HOME`, kho workflows và bản sao `config.yaml` riêng; tắt công cụ web; chế độ Pro, `recursion_limit` 1000. Nhánh A: `progress_guard.enabled: false`, `rearm_growth_fraction: null`. Nhánh B: mặc định mới. Không có Steer giữa chừng như lượt gốc, không có lịch sử hội thoại trước đó.

| Chỉ số | A | A2 | B | B2 |
| --- | --- | --- | --- | --- |
| Kết thúc | error / recursion_capped | error / recursion_capped | success / step_budget_capped | success / step_budget_capped |
| Báo cáo bàn giao cuối | không (dừng giữa câu) | không | có | có |
| Lần gọi model chính / tóm tắt | 47 / 29 | 47 / 32 | 47 / 7 | 47 / 7 |
| Token middleware | 350k | 394k | 204k | 202k |
| Lần gọi khảo sát / ghi | 102 / 16 | 78 / 4 | 67 / 32 | 55 / 22 |
| Lần ghi đầu tiên ở lần gọi thứ | 23 | 21 | 9 | 10 |
| Đọc lại cùng tệp | 42 | 42 | 24 | 23 |
| Tệp frontend / tệp JS | 9 / 7 | 5 / 3 | 16 / 14 | 15 / 13 |
| Tệp được `index.html` tham chiếu nhưng chưa có | 6 | 0 | 0 | 0 |
| JS lỗi cú pháp (`node --check`) | 1 | 0 | 4 | 0 |
| Đường dẫn API dùng / sai đường dẫn hoặc phương thức | 16 / 0 | 30 / 0 | 34 / 0 | 33 / 0 |
| Thời gian | 16 phút 22 giây | 12 phút 41 giây | 12 phút 21 giây | 10 phút 41 giây |
| Prompt lớn nhất | 60k | 50k | 77k | 73k |

Nhận xét:

- Cả bốn lượt đều dùng hết 1000 bước sau đúng 47 lần gọi model chính (khoảng 21 bước mỗi lần gọi). Giai đoạn 1 không tăng số lần gọi, mà chuyển kết thúc lỗi thành kết thúc có báo cáo và dồn thời gian sang ghi tệp.
- Số lần tóm tắt giảm từ 29–32 xuống 7; prompt lớn nhất vẫn dưới 30% cửa sổ 262k.
- Chưa nhánh nào hoàn thành toàn bộ giao diện có kiểm chứng. Báo cáo của B liệt kê đúng phần chưa kiểm chứng, nhưng không phát hiện 4 tệp lỗi cú pháp; Qwen còn chen ký tự tiếng Trung vào nhãn. `harness_guard.write_verify_syntax` chỉ kiểm `.py` và `.json`, nên kiểm cú pháp JS khi ghi và nghiệm thu cấp run (giai đoạn 2) là bước tiếp theo có giá trị nhất.
- Mẫu nhỏ (2 lượt mỗi nhánh, một màn hình), chưa đủ để kết luận về chất lượng mã; chỉ số kết thúc, tóm tắt và thời điểm ghi đầu tiên nhất quán giữa hai lần lặp.

### 6.2 Nhánh D: model OpenAI (22/12/2026, một lượt mỗi model)

Cùng màn hình, cùng 47 lần gọi lead, mặc định giai đoạn 1. Người dùng cho phép gửi bản sao LoGachERP-QA tới OpenAI.

| Chỉ số | B (Qwen) | D1 (`gpt-6-luna`) | D2 (`gpt-6.2-sol`) |
| --- | --- | --- | --- |
| Kết thúc | step_budget_capped | step_budget_capped | tự kết thúc sau 29 lần gọi |
| Thời gian / token | 741 s / 2,23M | 600 s / 1,83M | 400 s / 1,03M |
| Tệp frontend / dung lượng | 16 / 131 KB | 3 / 45 KB | 4 / 37 KB |
| JS lỗi cú pháp | 4 | 0 | 0 |
| Đọc lại cùng tệp | 24 | 49 | 16 |
| Kết luận cấp run | – | partial | unverified (không test sau lần ghi cuối) |

Model mạnh hơn làm đúng quy trình hơn (đọc lại tệp đã ghi, báo trung thực phần sửa hỏng) nhưng làm ít hơn trong cùng ngân sách. Nút thắt chính là ngân sách bước và việc chia nhỏ, kiểm chứng công việc, không chỉ ở model.

### 6.3 Nhánh C: Harness² với Qwen thật (22/12/2026, k = 1)

Mỗi lượt thí nghiệm gồm 4 rollout (base1, inv1, dom1, agg1) và 3 phiên đề xuất cùng 1 phiên chọn, trên bản sao của thread nguồn; `rollout_recursion_limit` 1000, `session_recursion_limit` 400.

Lượt 1 (55 phút) cho thấy một lỗi của giai đoạn 1: progress guard chỉ chừa một lần gọi cho phần kết thúc, nên với trần 400 bước và chuỗi middleware có 6 hook `after_agent`, phiên INV và phiên chọn viết xong câu trả lời rồi vẫn `recursion_capped`. Đã sửa: guard tính theo bước tuyệt đối và chừa thêm số bước trước lần gọi đầu (`backend/docs/PROGRESS_GUARD.md`). Lượt 2 (42 phút) chạy đủ vòng.

| Lượt 2 | base1 | inv1 | dom1 | agg1 |
| --- | --- | --- | --- | --- |
| Thời gian | 511 s | 579 s | 571 s | 415 s |
| Token | 1,97M | 2,57M | 1,71M | 1,52M |
| Lần gọi lead | 34 | 45 | 26 | 29 |
| Đọc lại cùng tệp | 7 | 20 | 5 | 16 |
| Đường dẫn API dùng / không tồn tại | 34 / 0 | 34 / 0 | 35 / 0 | 35 / 0 (đính chính: bản đầu ghi 41 / 6 do đếm nhầm chú thích) |
| JS lỗi cú pháp | 0 | 0 | 0 | 0 |

Phiên chọn (ẩn danh) giữ base1: hai ứng viên hòa ở bằng chứng của host, base1 có giao diện cấu hình địa chỉ API và hộp thoại xác nhận riêng. Dao động giữa các lượt lớn: base1 lượt 1 mất 696 s và đọc lại 23 lần, lượt 2 mất 511 s và đọc lại 7 lần; ở lượt 1 inv1 rơi về harness gốc nên là mẫu gốc thứ hai (648 s, 31 lần).

Kết luận: vòng Harness² chạy đúng và an toàn (nguồn không đổi, cấu hình sống không đổi, bài học chỉ là văn bản cần duyệt), nhưng chưa đạt tiêu chí "C có lợi ích rõ so với B trên ≥ 2 màn hình". Mỗi ứng viên chỉ có một lượt, trong khi hai mẫu gốc đã cách nhau tới 185 s (dom1 ít lần gọi và ít đọc lại; agg1 nhanh nhất và ít token nhất). Đính chính 22/12/2026: bản đầu viết agg1 gọi 6 đường dẫn API không có; đó là lỗi của bộ đo, agg1 không gọi sai API nào. Việc chọn `dom1` ở 6.5 không đổi, vì quy tắc lấy ứng viên ít lần gọi lead nhất (26 so với 29). Vì vậy giữ `harness_search.enabled` và `apply_approved` mặc định tắt; muốn kết luận cần k ≥ 2 và nhiều màn hình, khoảng 1,5–3 giờ Qwen mỗi màn hình.

### 6.5 Nghiệm thu giai đoạn 5: C so với B, ba màn hình, mỗi nhánh ba lần (22/12/2026)

Câu hỏi của tiêu chí là áp một harness đã duyệt vào lượt chạy thường có giúp không. Nhánh C dùng ứng viên tốt nhất của lượt X1 thứ hai (`dom1`: skill `logacherp-frontend` cùng ba dòng memory), đưa vào thư viện của dự án, duyệt qua API theo `content_hash`, rồi bật `harness_search.apply_approved`. Đây là trường hợp thuận lợi nhất cho Harness², vì phiên chọn thực tế đã giữ bản gốc. Nhánh B dùng mặc định giai đoạn 1. Hai nhánh có Gateway, `VASSILFLOW_HOME` và dự án riêng; DeerMem tắt ở cả hai để các lượt cùng nhánh không học lẫn nhau. Phép đo theo giao thức ở mục 6: ba màn hình mà vòng tìm kiếm chưa thấy, gồm Lịch nung (6 route), Phân loại (5 route) và Giá thành (6 route), mỗi nhánh ba lần. B và C cùng màn hình, cùng lần chạy song song, mỗi nhánh một slot Qwen.

Tiêu chí "lợi ích rõ" trên một màn hình được ghi trước khi chạy: số lần gọi lead hoặc token trung bình của C giảm ≥ 20% so với B và lớn hơn dao động (max − min) của B; không lượt C nào kém hơn lượt B tệ nhất về chất lượng; harness thật sự tới được mọi lượt C. Bằng chứng cho điều kiện cuối: host đặt skill vào thread và agent đọc nó ngay lần gọi đầu, ở cả 9 lượt C. Bốn cặp đầu (Lịch nung và Phân loại, lần 1–2) chạy trước, năm cặp còn lại chạy sau. Phần bổ sung được ghi trước khi chạy và giữ nguyên harness, không tìm harness mới.

| Màn hình | Lần gọi lead B → C (trung bình) | Token B → C | Thời gian B → C | Đọc lại B → C | Chạm ngân sách bước B / C |
| --- | --- | --- | --- | --- | --- |
| Lịch nung | 46, 46, 34 → 30, 46, 46 (42 → 41, −3%) | 1,88M → 2,07M (+10%) | 534 s → 728 s | 11 → 16 | 2 / 2 |
| Phân loại | 23, 33, 26 → 46, 14, 36 (27 → 32, +17%) | 1,28M → 1,86M (+46%) | 427 s → 694 s | 9 → 15 | 0 / 1 |
| Giá thành | 44, 46, 34 → 35, 46, 37 (41 → 39, −5%) | 1,88M → 2,29M (+22%) | 420 s → 828 s | 13 → 19 | 1 / 1 |

Chất lượng ngang nhau ở cả 18 lượt. Mọi lượt đều `success` và gọi đủ mọi route của màn hình; không có đường dẫn API lạ, phương thức sai hay lỗi cú pháp JS, và agent không ghi ra ngoài `frontend`. Tệp `uploads/harness-skills/...` trong thread C do host đặt. Riêng một lượt B có một tham chiếu cục bộ hỏng.

Kết luận nghiệm thu: **không đạt, 0/3 màn hình có lợi ích rõ**. Harness tốt nhất mà vòng tìm kiếm tìm ra còn làm lượt chạy tốn token hơn và chậm hơn trên cả ba màn hình. Lý do khả dĩ: skill mô tả một "hợp đồng 16 tệp" cho toàn bộ SPA, nên khi chỉ cần một màn hình, agent đọc và đối chiếu nhiều hơn. Theo cột Rollback, `harness_search.enabled` và `apply_approved` giữ mặc định tắt. Mã vẫn được giữ, vì nó an toàn: harness chỉ là văn bản, phải duyệt theo hash mới được áp, và thu hồi được; không bài học nào tự nâng quyền. Nên đo lại khi có model mạnh hơn, hoặc khi vòng tìm kiếm được chấm trên chính loại việc sẽ dùng lại. Ghi nhận phụ: 7/18 lượt dừng vì ngân sách bước, ở mức khoảng 46 lần gọi với `recursion_limit` 1000. Với màn hình cỡ này, trần bước là ràng buộc chặt hơn harness. Nâng trần là quyết định cấu hình, không phải lỗi.

Ghi chú về tính ghi trước: cách xác nhận harness tới được lượt C được sửa khi cặp đầu tiên đang chạy (sự kiện prompt dự định dùng không tồn tại trong nhật ký). Phần mở rộng thành ba màn hình × ba lần, cùng ngưỡng "≥ 2 trong 3 màn hình", được ghi sau khi đã xem kết quả bốn cặp đầu nhưng trước năm cặp còn lại. Các ngưỡng số không đổi.

### 6.6 Lần thử thứ hai và cũng là lần cuối: tìm harness trên nhiệm vụ cỡ một màn hình (22/12/2026)

Lần thử thứ nhất (6.5) tìm harness trên nhiệm vụ "cả giao diện" rồi dùng cho nhiệm vụ một màn hình. Lần này tìm trên nhiệm vụ màn Lịch nung (thí nghiệm X2, k = 1, cùng giới hạn với X1), rồi chấm trên ba màn hình mà cả hai vòng tìm kiếm chưa thấy: Công thức (6 route), Tồn kho (3 route) và Lô hàng (4 route), mỗi nhánh ba lần. Quy tắc chọn harness (kể cả khi phiên chọn giữ bản gốc), cách chấm và điều kiện "không có lần thử thứ ba" được ghi trước khi chạy X2. X2 chạy 22 phút. Phiên chọn lại giữ bản gốc: `agg1` hết độ dài đầu ra, `base1` một mình đạt mức kiểm chứng tốt nhất. Theo quy tắc đã ghi, harness được đem chấm là ứng viên chạy thành công, không có đường dẫn API lạ và ít lần gọi lead nhất. Đó là `dom1` của X2 (20 lần gọi, so với 21 của `base1`): skill "một màn hình gồm ba tệp độc lập", ghi các nguồn quyết định hợp đồng HTTP (`response_model=` cùng `schemas.py`, không dùng chú thích kiểu trả về). Quy tắc này nằm trong bản ghi trước khi chạy X2, và là cách đã chọn `dom1` ở 6.5.

| Màn hình | Lần gọi lead B → C (trung bình) | Token B → C | Đọc lại B → C | Thời gian B → C | Lợi ích rõ? |
| --- | --- | --- | --- | --- | --- |
| Công thức | 46, 25, 39 → 28, 36, 29 (37 → 31, −16%) | 1,74M → 1,48M (−15%) | 15 → 10 | 514 s → 427 s | không (dưới 20%) |
| Tồn kho | 29, 40, 28 → 13, 21, 31 (32 → 22, −33%) | 1,23M → 0,95M (−23%) | 8 → 3 | 220 s → 273 s | không: khoảng giảm 11 lần gọi nhỏ hơn dao động 12 của B |
| Lô hàng | 33, 45, 38 → 20, 22, 28 (39 → 23, −40%) | 1,78M → 1,12M (−37%) | 14 → 6 | 493 s → 407 s | **có** |

Harness tới được cả 9 lượt C: host đặt skill vào thread và agent đọc nó. Chất lượng không giảm: không đường dẫn API lạ, không phương thức sai, không lỗi JS. Độ phủ route mục tiêu của C bằng hoặc cao hơn lượt B tệ nhất. Ở một lượt C Công thức có thêm tệp `outputs/.tool-results/grep-*.txt`; đây là tệp host tự lưu khi kết quả grep quá dài, không phải agent ghi, và loại nó ra cũng không đổi kết luận.

Kết luận: **không đạt tiêu chí ≥ 2 màn hình (1/3)**, nên `harness_search.enabled` và `apply_approved` giữ mặc định tắt. Đúng như đã ghi trước, không chạy lần thứ ba, vì thử tiếp cho tới khi qua ngưỡng sẽ làm kết quả mất giá trị. Khác với lần thứ nhất, lần này cho thấy một hướng có thật: khi tìm kiếm và dùng lại cùng loại nhiệm vụ, C tốt hơn B ở trung bình lần gọi, token và số lần đọc lại trên cả ba màn hình, và đạt rõ ở một màn hình. Nếu muốn chứng minh, cần nhiều lượt hơn (dao động giữa các lượt Qwen tới ±40%), không phải một harness khác. Một bài học cũng nên ghi vào tài liệu tính năng: harness chỉ có ích khi nhiệm vụ tìm kiếm cùng loại với nhiệm vụ dùng lại.

### 6.7 Bật mọi cờ cùng lúc và thử có test thật (22/12/2026)

Người dùng yêu cầu bật mọi chức năng. Đã bật trong `config.yaml` thật: `task_continuity`, `tool_progress`, `summarization.handoff_sections`, `write_check.api_contract`, `verification.judge_enabled`, `harness_search.enabled` và `apply_approved`, `work_board`, `agents_api`, `subagent_batches`, `sidebar_run_status`. Giá trị mặc định trong mã không đổi. Không bật các mục nới quyền (`sandbox.allow_host_bash`, `computer_use`, `skill_evolution`), các mục đổi cơ chế duyệt hay giới hạn (`hitl_approval`, `authorization`, `token_budget`, `pii_redaction`, `model_policy: local_only`) và các mục cần dịch vụ ngoài (`knowledge_base`, `mcp_tasks`).

Trước đó mọi cờ được thử cùng nhau trên gateway cô lập với `gpt-6-luna` và một dự án Python tự bịa; công cụ test là `run_checks` viết riêng cho phép thử (chạy pytest trên bản sao tạm).

- *Trước lần này chưa lượt chạy thật nào có test:* 87 kết luận `run.verification` của các nhánh A/B đều không có lần chạy test, vì môi trường đo không có công cụ test. Nhánh `success` khi đó mới chỉ được kiểm bằng test tự động.
- *Chat:* sửa lỗi và thêm tính năng có test: `success`. Đề có hai test mâu thuẫn, hai lượt: `failed` (test hỏng sau lần ghi cuối) và `unverified` (không chạy lại test sau khi sửa), trong khi trạng thái lượt chạy đều là `success`. Đề mâu thuẫn bản đầu ra sai (hai test thỏa được cùng lúc), model giải đúng và nhận `success`.
- *Judge:* chạy đúng, ghi rõ là cùng model với worker nên không độc lập, và không đổi UNVERIFIED thành đạt.
- *Harness², k = 1:* trọn vòng trong khoảng 9 phút, nguồn không đổi. Vòng chọn quyết định bằng bằng chứng của host: `base1` có test đạt, `agg1` thì không, nên giữ bản gốc và không sinh bài học. Đây là một lượt, không thay kết luận 6.5 và 6.6.
- *Bảng công việc:* một hạng mục có reviewer: `success`, `APPROVE`, xong sau 44 giây.

**Điểm hở lúc đó (đã xử lý phần đầu ở 6.8):** `run_project_tests` chỉ dành cho lượt chat trực tiếp với agent mặc định trong dự án. Lượt thử của Harness² (thread không thuộc dự án), agent của bảng công việc và subagent không được cấp, nên trên LoGachERP các phần này chưa thể đạt `success`. Công cụ chỉ chạy pytest, chưa có test cho frontend. Harness² chưa có trang giao diện. Kết luận cấp run cũng chưa được thử với Qwen thật kèm test.

### 6.8 Năm việc người dùng chọn làm tiếp (22/12/2026)

**1. Công cụ test cho Harness² và bảng công việc.** Lượt thử của Harness² và agent trên bảng công việc được cấp `run_project_tests` khi thread nguồn hoặc hạng mục thuộc một dự án đã có trình chạy test của đúng người dùng đó. Quyền do server ghim lúc nhận lượt chạy, client không gửi được. Container vẫn như cũ: không mạng, không gắn thư mục máy, có hạn giờ, bộ nhớ và CPU. Subagent trong chat thường vẫn không được cấp.

**2. Phần còn thiếu của giai đoạn 3 và 4.** Tất cả đều có cờ và mặc định tắt trong mã.

- *Tự giao việc ngoài Ultra* (`subagents.auto_delegate`): ở chế độ Suy nghĩ và Pro, agent chính tự quyết định có giao việc hay không. Flash luôn trả lời trực tiếp. Client tự đặt `subagent_enabled` thì giữ nguyên lựa chọn của nó.
- *Nhiều agent ghi song song* (`work_board.max_parallel_subtasks`, 1–8, mặc định 1; migration `0070`): trưởng nhóm khai báo việc con nào phải chờ việc nào. Mỗi việc con làm trên bản sao riêng, kết quả được hợp nhất từng cái một. Nếu hai việc cùng sửa một tệp thì không ghi đè: việc đến sau nhận bản mới nhất cùng bản của mình để tự gộp, quá hai vòng thì bị chặn. Khi có kết quả được gộp lên phần việc mà nó chưa thấy, reviewer duyệt thêm một lần trên kết quả gộp.
- *Chính sách dữ liệu theo dự án* (`data_policy` của dự án; migration `0071`): dự án đặt "chỉ mô hình cục bộ" thì mọi lời gọi model của các chat trong đó đều bị giới hạn, kể cả agent con, tóm tắt, tiêu đề, gợi ý, trau chuốt câu, batch và bộ nhớ. Chính sách đi theo văn bản: nhánh chat, chat phụ, việc nền, hạng mục, lượt thử Harness² và lịch chạy đều kế thừa; chat đọc một hội thoại bị giới hạn thì từ đó cũng bị giới hạn. Không đọc được chính sách thì từ chối (`503`), không đoán. Bộ nhớ người dùng không nhận gì từ các chat này trừ khi model của bộ nhớ là cục bộ.
- *Tự chọn model* (`model_policy.routing`): năm chiến lược Tiết kiệm, Cân bằng, Hiệu năng, Chỉ cục bộ, Thứ tự riêng, và Tự chọn (theo chế độ chat, tăng một bậc khi lượt trước không qua kiểm tra). Chọn bằng quy tắc trên những gì người vận hành khai báo (giá, mức chất lượng, khả năng gọi công cụ, đọc ảnh, vị trí), không hỏi model nào. Lý do được lưu thành sự kiện `run.model_choice` và hiện dưới danh sách model. Không dùng tỷ lệ đạt đo được để xếp hạng, vì mỗi model nhận loại việc khác nhau.

Giới hạn đã biết: lượt chạy giữ chính sách lúc nó được nhận; chuyển chat ra khỏi dự án thì chính sách không còn áp cho chat đó; công cụ tự gọi dịch vụ trực tuyến và mã extension gọi model ngoài lượt chạy không thuộc phạm vi; `/compact` và planner của bộ điều phối không dùng chiến lược.

**3. Ngưỡng tóm tắt.** Trong `config.yaml` thật, `summarization.trigger` đổi từ 32.000 token thành `fraction: 0.5`, tức 131.072 token với cửa sổ 262.144 của Qwen. Đổi lại, mỗi lần tóm tắt dài hơn: `trim_tokens_to_summarize` giữ 15.564, nên một lần tóm tắt ở ngưỡng mới cần khoảng mười lần gọi model trở lên.

**4. Đóng giai đoạn 5.** Người dùng chấp nhận kết quả dù chưa đạt tiêu chí (1/3 màn hình ở 6.6). Harness² vẫn bật trong cấu hình thật, mặc định trong mã vẫn tắt.

**5. Luồng thử.** 21 luồng thử trong `backend/.vassilflow/data/vassilflow.db` đã được sao lưu và lập danh sách, chờ người dùng xác nhận trước khi xóa.

**Thử với model thật** (dữ liệu tự bịa về một kho trà, cổng và cơ sở dữ liệu riêng). Cấu hình thử có ba mục model khai báo khác nhau: một mục đắt, một mục rẻ, một mục được khai báo cục bộ. Cả ba đều trỏ tới `gpt-6-luna`, nên bài thử kiểm tra việc chọn và việc chặn, không so chất lượng giữa các model:

| Phần | Kết quả |
| --- | --- |
| Tự chọn model | Flash và "Tiết kiệm" chọn mục cục bộ (không tốn phí), Pro chọn mục đắt nhất; tên chiến lược lạ bị từ chối `400`. Lý do được lưu đúng ở cả ba lượt |
| Dự án chỉ dùng model cục bộ | Chọn mục đám mây bị từ chối `400` ở chat chính và chat phụ; gợi ý câu hỏi với mục đám mây bị chặn trước khi gọi (có trong log), với mục cục bộ thì chạy; chiến lược "Hiệu năng" chỉ còn chọn được mục cục bộ |
| Tự giao việc ngoài Ultra | Người dùng yêu cầu thì giao (1 lần, chế độ Suy nghĩ); Flash không giao. Ở ba việc còn lại (viết ba tài liệu độc lập, dò lỗi năm module, sửa một hàm) model tự làm và không giao lần nào. Cơ chế chạy đúng, nhưng chưa có bằng chứng model này tự chia việc khi có lợi |
| Bảng công việc, 3 việc con, tối đa 2 việc song song | Xong sau khoảng 5 phút, 14 lượt chạy, khoảng 1,02 triệu token. Hai việc cùng sửa `stock.py` được gộp đúng, có thêm một lần duyệt trên bản gộp. Agent và reviewer đều chạy được pytest trong Docker |
| Harness², k = 1 | Chạy trọn trong khoảng 3 phút, workspace nguồn không đổi, cả bốn lượt thử đều chạy pytest đạt; không bước nào đề xuất đổi harness, nên giữ harness gốc |

**Hai lỗi tìm thấy khi thử và đã sửa:**

- *Chat dài bị dừng sớm.* Bộ canh bước của giai đoạn 2 so số bước cộng dồn của cả thread với giới hạn của một lượt. Khi thread đã dùng hơn khoảng nửa giới hạn, lượt mới bị ép kết thúc sau vài lần gọi model và ghi `step_budget_capped`. Nay bộ canh đếm trong phạm vi từng lượt, có test chạy bốn lượt trên cùng một thread. Các test cũ không thấy vì chỉ chạy một lượt trên thread mới. Bản đang chạy ở cổng 2026 trước lần cập nhật này cũng có lỗi.
- *Reviewer hiểu nhầm kết quả test.* Bằng chứng ghi "failed 2" cho cả lượt chạy, nên reviewer trả lại một việc mà bản cuối đã đạt đủ 7 test. Nay dòng đó tách kết quả trên bản cuối khỏi lịch sử chạy.

**Tiêu chí nghiệm thu giai đoạn 3** (kiểm lại ngày 22/12/2026, với nhiều agent chạy song song):

| Tiêu chí | Bằng chứng |
| --- | --- |
| Hủy | Test: dừng hạng mục thì mọi lượt chạy của hai việc con đều bị dừng |
| Khởi động lại | Test, và một lần tắt nóng gateway thử khi hai agent đang làm: hạng mục chuyển sang bị chặn, bắt đầu lại thì chạy tiếp tới khi xong. Trong test, việc đã gộp không làm lại và việc dở giữ nguyên tệp |
| Kết quả trễ | Test, và thử thật: Dừng rồi Bắt đầu lại sau 0,06 giây. Trước khi sửa, hạng mục bị chặn vì lượt cũ chưa nhả thread; nay lượt mới chờ tối đa 60 giây |
| Hai agent cùng sửa một tệp | Test, và thử thật ở bảng trên: giữ cả hai thay đổi |

Lỗi "chưa nhả thread" cũng có thể gặp ở cuối một lượt bình thường và ở phiên nối tiếp của Harness², nên được sửa ở chỗ dùng chung (`start_when_free`). Khi một lượt hết thời gian, máy chủ chờ lượt đó ngừng ghi (tối đa 30 giây) rồi mới đọc tệp. Bản sửa này đã nạp vào cổng 2026 lúc 21:37 ngày 22/12/2026, khi người dùng yêu cầu khởi động lại; số dòng của mọi bảng dữ liệu không đổi.

**Ba lỗi ở nút Dừng và Bắt đầu của bảng công việc, sửa sau lần khởi động lại 21:37 (có trên cổng 2026 từ 23:00 ngày 22/12/2026).** Cả ba tìm thấy khi đọc mã và được tái hiện bằng test trước khi sửa:

- Ghi cơ sở dữ liệu thất bại đúng lúc dừng thì thẻ ghi "đang làm" mãi, và nút Dừng luôn bị từ chối. Nay bấm Dừng lần nữa sẽ đưa hạng mục và các việc con dở về "cần làm".
- Hai yêu cầu Bắt đầu gần như cùng lúc có thể tạo hai lượt chạy cho một hạng mục. Nay chỉ một yêu cầu được nhận.
- Yêu cầu Bắt đầu đến đúng lúc hạng mục vừa xong có thể chạy lại việc đã xong. Nay trạng thái được đọc lại trước khi quyết định, cho cả Dừng và Bắt đầu.

**Bộ test sau cùng** (22:37 ngày 22/12/2026, gồm cả các sửa đổi trên): backend 45.859 đạt, 0 hỏng, 2.622 bỏ qua; bộ chặn I/O 576 đạt, 3 bỏ qua. Frontend không đổi từ lần chạy trước.

**Bộ test lần trước đó.** Backend chạy đủ 8 nhánh: 45.846 đạt, 6 hỏng; bộ chặn I/O: 576 đạt. Bốn ca hỏng do pytest con quét thư mục Temp của Windows, một ca do hàm trợ giúp test mới không chờ lượt trước đóng hẳn (cả hai đã sửa trong test), một ca hết hạn chờ một giây lúc máy quá tải. Chạy riêng lại thì cả sáu đều đạt. Frontend: 4.762 đạt.

**Cổng 2026** đã cập nhật ngày 22/12/2026: migration `0070` và `0071` đã chạy, số dòng mọi bảng giữ nguyên. Cờ mới trong cấu hình thật: `subagents.auto_delegate`, `work_board.max_parallel_subtasks: 2` (Qwen có hai khe), `model_policy.routing.enabled`, `locality: local` cho `qwen4-local`. Mục chọn chiến lược chỉ hiện khi có từ hai model trở lên, nên hiện chưa thấy trên cổng này. Kết quả thử với Qwen ở mục 6.9.

### 6.9 Xử lý phần tồn đọng và cải thiện (đêm 22 rạng 23/12/2026)

**Tồn đọng.** Dữ liệu thật đã chuyển từ thư mục Temp sang `VassilFlow-data` trong thư mục người dùng, có bản sao lưu. Mã đã được commit trên máy, chưa đẩy lên. Phê duyệt lệnh gọi công cụ đã bật ở cổng 2026.

**Phê duyệt trong việc nền.** Bước của bảng công việc và lượt thử Harness² làm trên bản sao riêng, không có ai ngồi trả lời. Ở đó sửa tệp dưới `/mnt/user-data/` và chạy test của dự án không cần thẻ phê duyệt. Mọi công cụ khác cần phê duyệt thì bị từ chối, và thẻ công việc ghi rõ công cụ nào. Một lượt soát mã độc lập tìm ra ba lỗi trong bản đầu, đều đã sửa và có test: miễn phê duyệt áp dụng cả cho thư mục máy thật được gắn vào sandbox; công cụ bị từ chối mà không báo cho người dùng; agent không mở được mô tả kỹ năng.

**Bảng công việc tốn token.** Mỗi lời gọi model gửi lại khoảng 11.300 token cố định, và agent mất nhiều lượt để tìm tệp. Nay mỗi bước chỉ có công cụ nó cần, kỹ năng hiện dưới dạng danh mục, và lời nhắc kê sẵn tệp. Agent duyệt được biết việc con nào còn dang dở, và lỗi có từ trước không còn làm việc bị trả lại. Cùng một hạng mục ba việc con, `gpt-6-luna`, ba lần mỗi bản:

| Bản | Token trung bình | Từng lần |
| --- | --- | --- |
| Trước | khoảng 702.000 | 652.049; 698.751; 756.639 |
| Sau | khoảng 196.000 (−72%) | 188.140; 195.623; 205.358 |

Mọi lần đều qua hết kiểm tra ẩn. Khi yêu cầu không đòi chia nhỏ, trưởng nhóm chia hai việc con ở cả ba lần, tốn 148.000–172.000 token. Để biết agent duyệt có kém đi không, một agent được dặn cố ý cài lỗi: cả 8 lần lỗi có thật trong bản nộp (so sánh sai ngưỡng, không sắp xếp) đều bị trả lại với đúng lý do. Hai loại lỗi khác không kết luận được, vì agent không chịu cài.

**Harness², lần đo thứ ba: không đạt, 0/2.** Đọc lại 36 lượt đã lưu cho thấy nguyên nhân gây hại ở 6.5: skill ghi "hợp đồng 16 tệp", nên 6/9 lượt C dựng cả ứng dụng dù chỉ được yêu cầu một màn hình (trung bình 2,39 triệu token; B 1,68 triệu; 3 lượt C còn lại 1,45 triệu). Mục 6.5 ghi "đọc và đối chiếu nhiều hơn" là chưa đủ. Bản thân harness chỉ chiếm 0,5–0,8% token.

- *Đã sửa:* harness phải nêu loại yêu cầu áp dụng (`scope.md`, nằm trong hash duyệt); chỉ yêu cầu của người dùng quyết định sản phẩm; harness mới phải qua ba cặp lượt chạy lại, có thể trên yêu cầu khác (`confirm_tasks`), không kém hơn và tốt hơn hoặc rẻ hơn ít nhất 10%. Sửa thêm hai lỗi: đọc kết quả kiểm chứng và token quá sớm; hủy thí nghiệm nhưng lượt đang chạy vẫn tiếp tục.
- *Đo lại* (`gpt-6-luna`, việc nhỏ "viết một mô-đun API", quy tắc ghi trước): công thức token +13%, lần gọi +59%; phân loại token −17%, lần gọi +8%. Gộp sáu cặp: token −2%, chất lượng ngang nhau. Lỗi đọc sớm làm vòng tìm đề cử `agg1` thay vì `inv1`, nên lần này không chứng minh được bước đề cử.
- *Kết luận:* đã xử lý nguyên nhân gây hại tìm được, chưa chứng minh được lợi ích. Mặc định trong mã vẫn tắt. Kết quả không thay 6.5 và 6.6, vì khác model và khác cỡ việc.

**Tự giao việc: hai lời nhắc mới đều không đạt, giữ lời nhắc cũ.** Quy tắc ghi trước, `gpt-6-luna`, chế độ Suy nghĩ, 1–2 lượt mỗi ô:

| Việc | Tự làm | Yêu cầu giao, các agent con chạy cùng lúc |
| --- | --- | --- |
| Ba bài hướng dẫn, mỗi bài khoảng 3.000 từ | 107–124 giây | 78 và 102 giây, điểm như nhau |
| Dò ba tệp log | 18–21 giây | nhanh nhất 45 giây |
| Bốn mô-đun kèm test | 60 giây | 104 giây |

Giao việc chỉ có lợi khi mỗi phần cần viết nhiều nội dung mới, nên ở ba việc thử của mục 6.8 model tự làm là đúng. Khi bị lời nhắc thúc giao, model gọi agent con lần lượt từng cái và chậm hơn tự làm (185 giây). `auto_delegate` vì vậy nên hiểu là "giao khi người dùng yêu cầu trong chat". Muốn model tự giao có lợi thì cần đổi cơ chế, ví dụ một lần gọi `task` nhận nhiều phần và chạy chúng cùng lúc; ý này chưa làm và chưa đo.

**Hai lỗi của sản phẩm tìm thấy khi đo, đều đã sửa và có test:**

- *Agent con có thể treo.* Thư viện OpenAI và Anthropic giữ một nhóm kết nối chung cho cả tiến trình, còn agent chính và agent con chạy trên hai vòng lặp sự kiện. Lời gọi lấy nhầm kết nối của vòng lặp kia bị lỗi rồi thử lại, hoặc đứng im tới khi hết giờ (một lượt thử bị treo hơn 13 phút). Nay mỗi vòng lặp có nhóm kết nối riêng. Thử lại với ba agent con cùng lúc: không còn lần thử lại nào.
- *Lượt thử Harness² bị cắt sớm.* Khi cấu hình không đặt `rollout_recursion_limit`, lượt thử nhận mặc định 100 bước của Gateway, chỉ đủ 5 lần gọi model với các lớp trung gian đang bật. Cấu hình thật thuộc trường hợp này. Các lần đo trước đều đặt giới hạn riêng nên không thấy. Mặc định nay là 1.000, như chat và bảng công việc.

**Thử với Qwen** (bản sao cấu hình thật, dữ liệu tự bịa):

| Phần | Kết quả |
| --- | --- |
| Bảng công việc, ba việc con, hai việc song song | Bốn lần đều xong và qua hết kiểm tra ẩn, 308.000–515.000 token |
| Dự án chỉ dùng model cục bộ, tự chọn model, phê duyệt trong chat | Đúng như thiết kế; tệp không đổi trong lúc chờ phê duyệt |
| Harness², k = 1, ba cặp xác nhận | Khoảng 11 phút, 10/10 lượt thử thành công. Harness mới rẻ hơn 27% token nhưng có một lượt kém hơn ở kết quả test, nên vòng xác nhận giữ bản gốc |
| Giao việc | Tự quyết thì không giao; yêu cầu thì giao cả ba cùng lúc, nhưng chậm hơn tự làm (162 so với 97 giây, một lượt mỗi kiểu) vì Qwen chỉ có hai khe |

**Kiểm thử của vòng này** (Windows, 23/12/2026): toàn bộ test backend 45.898 qua, 2.622 bỏ qua, 2 lỗi. Lỗi thứ nhất là tệp hướng dẫn `models/AGENTS.md` dài quá giới hạn 7 byte, đã rút gọn. Lỗi thứ hai là một bài test của việc chạy theo lô không chờ lượt chạy ghi xong khi máy tải nặng; bài test nay thử lại như bộ thăm dò thật. Hai bài đó chạy lại đều qua. Bộ test I/O chặn: 576 qua, 3 bỏ qua.

### 6.10 So sánh Harness² gốc với bản của ta (23/12/2026)

Đọc lại mã gốc (`google-research/harness2@6868817`), bài báo arXiv 2610.14224 và 8 thí nghiệm đã hoàn tất của ta. Chưa sửa mã.

**Khác biệt lớn nhất là mục đích.** Bản gốc cải thiện chính yêu cầu đang làm: chạy thử, sửa harness, chạy lại và giao kết quả của lượt cuối. Yêu cầu sau lại bắt đầu từ harness gốc; harness và bài học cũ chỉ là tài liệu cho phiên đề xuất đọc. Bản của ta bỏ kết quả các lượt thử, chỉ giữ harness, rồi áp nó cho yêu cầu khác sau khi duyệt. Bài báo không đo việc dùng lại nguyên một harness cho nhiệm vụ khác, và nói rõ là không bảo đảm chuyển được. Cả ba lần nghiệm thu (6.5, 6.6, 6.9) đều chỉ đo việc dùng lại đó, nên chúng không bác bỏ mà cũng không kiểm chứng phương pháp gốc.

| Điểm | Bản gốc | Bản của ta | Loại |
| --- | --- | --- | --- |
| Thước đo | chất lượng bài làm; chi phí không tham gia chọn | token và số lần gọi, vì chất lượng luôn bằng nhau | cách đo |
| Độ khó của việc thử | điểm gốc khoảng 21–80 trên 100, còn nhiều chỗ để tốt lên | ở cả 8 thí nghiệm, lượt gốc đầu tiên đã ở mức kiểm chứng cao nhất trong nhóm | cách đo |
| Kết quả công cụ đưa cho phiên đề xuất | 50.000 ký tự mỗi kết quả; dưới 10.000 thì từ chối chạy, vì làm model "thấy" lỗi không có thật | 1.500 ký tự | lỗi khi chuyển mã |
| Tệp nguồn của nhiệm vụ | có trong `context/source/` | không có | lỗi khi chuyển mã |
| Tệp mà lượt thử tạo ra | đầy đủ | diff cắt ở 12.000 ký tự mỗi tệp | lỗi khi chuyển mã |
| Thành phần được sửa | có cả script, agent con, plugin | chỉ lời nhắc và skill | chủ ý, vì an toàn |
| Thư viện bài học | tự thêm sau mỗi nhiệm vụ | chỉ mục đã được duyệt | chủ ý, vì an toàn |
| Model sửa harness | Claude Opus 4.8 trong các bảng chính | cùng model với agent | tài nguyên |
| k | 1 đến 5, có chế độ nối tiếp | mới chạy k = 1, chỉ có chế độ song song | phạm vi |

Mức thiếu bằng chứng, đếm trên bốn thí nghiệm LoGachERP: 56/71 lần đọc tệp và 31/92 diff tới phiên đề xuất đã bị cắt.

Số liệu của bài báo để so sánh: với k = 1, WorkBuddy-Bench tăng từ 72,4 lên 77,5 (Gemini 3.5 Flash) và từ 64,2 lên 75,7 (GLM-5). Bỏ thư viện thì còn 74,4; bản k = 5 bỏ skill còn 75,5 và bỏ script còn 77,1, so với 80,8 khi đủ. Phần chữ của bài không so với cách chạy lại bản gốc nhiều lần ở cùng chi phí, nên khi đo lại ta cần thêm nhánh đó.

**Hướng sửa đề xuất**, theo thứ tự (mục 1 và 2 đã làm, xem 6.11):

1. Cho phiên đề xuất đủ bằng chứng như bản gốc.
2. Thêm chế độ "làm tốt yêu cầu này": giao kết quả của lượt cuối để người dùng xem và nhận vào hội thoại; mỗi yêu cầu bắt đầu từ harness gốc.
3. Đo chất lượng trên việc mà lượt gốc hay làm sai, có kiểm tra ẩn, và so với bốn lượt gốc chọn lượt tốt nhất.
4. Script và agent con để sau, vì cần một quyết định riêng về an toàn. Hiện agent cũng chưa được chạy lệnh trên máy (`allow_host_bash: false`).

### 6.11 Làm lại Harness² theo thiết kế gốc (23/12/2026)

Người dùng chọn lấy bản gốc làm chuẩn, chỉ khác ở chỗ bắt buộc. Phần này thay cho thiết kế của giai đoạn 5; các mục trước giữ nguyên làm lịch sử.

**Giống bản gốc:**

- Mỗi yêu cầu bắt đầu từ agent chưa sửa, và kết quả của lượt cuối là thứ được giao. Harness không còn áp cho yêu cầu khác: `apply_approved`, `confirm_rollouts`, `confirm_tasks` và `scope.md` đã bỏ. Tệp cấu hình còn hai khóa cũ vẫn nạp được, nhưng chúng không có tác dụng.
- Có đủ hai chế độ song song và nối tiếp, với 4k lượt chạy và 3k phiên sửa. Với k = 1, bản tổng hợp được giao luôn. Với k > 1, một phiên chọn ẩn danh chỉ so các bản tổng hợp. Token và thời gian không tham gia.
- Phiên sửa đọc bằng chứng đầy đủ: tệp nguồn, toàn bộ quá trình chạy (lấy từ nhật ký sự kiện, vì việc tóm tắt ngữ cảnh xóa tin nhắn khỏi trạng thái luồng), mỗi kết quả công cụ tới 50.000 ký tự, và mọi tệp đã tạo ở dạng nguyên vẹn.
- Bài học tự vào thư viện, nhưng chỉ các phiên sửa sau này đọc. Có thể chọn model riêng cho phiên sửa.

**Khác bản gốc:**

| Điểm | Lý do |
| --- | --- |
| Người dùng xem rồi bấm nhận thì tệp và câu trả lời mới vào hội thoại. Nếu một tệp đã bị sửa trong lúc chờ, hệ thống từ chối và không ghi gì. Tệp bị thay được giữ một bản cũ | đích đến là hội thoại và tệp thật |
| Chỉ sửa lời nhắc và skill; không có script, agent con, plugin | script và plugin là mã do model viết, chạy với quyền của agent hoặc Gateway; script chờ người dùng quyết định |
| Mỗi thí nghiệm chạy một chế độ | chi phí |
| Thư viện theo người dùng và dự án | dự án đóng vai trò lĩnh vực |

**Soát mã độc lập.** Một agent khác đọc mã mới và viết test tái hiện từng lỗi: 4 lỗi nặng, 8 vừa, 5 nhẹ, cộng 5 chỗ sửa sai mã mà test vẫn xanh. Các lỗi nặng: xóa luồng của lượt chạy rồi bấm nhận thì tệp trong hội thoại bị xóa theo; giao dở dang khi một tệp đang bị khóa; mục thư viện kiểu cũ làm hỏng mọi phiên sửa; tệp và thư mục trùng tên. Cách sửa chính: kết quả được chép riêng ngay khi lượt chạy xong; mọi tệp được kiểm tra trước khi ghi và trả lại nếu có tệp hỏng; bấm nhận lần nữa thì hoàn tất lần giao dở mà không thêm tin nhắn thứ hai. Cả 17 lỗi không còn tái hiện, và 5 chỗ sửa sai kia giờ bị test bắt.

**Đo chất lượng (23/12/2026).** Câu hỏi: kết quả mà Harness² giao (k = 1) có tốt hơn cách chạy agent thường bốn lần rồi để một phiên ẩn danh chọn một không? Năm bài dữ liệu giả mà agent thường làm đúng một phần (25–80 điểm), chấm bằng mã, `gpt-6-luna` mức suy luận thấp, không có quyền chạy mã. Quy tắc kết luận ghi trước khi chạy; điểm chỉ tính một lần ở cuối. Mỗi bài có một thí nghiệm Harness² và hai nhóm bốn lượt; ngân sách token không đủ cho lần Harness² thứ hai.

| Bài | Harness² | Chọn 1 trong 4 | Trung bình một lượt thường | Lượt gốc trong thí nghiệm |
| --- | --- | --- | --- | --- |
| Đối chiếu hóa đơn vận chuyển | 43,3 | 81,7 và 72,1 | 65,1 | 75,0 |
| Soát số liệu báo cáo | 52,6 | 89,5 và 78,9 | 75,0 | 78,9 |
| Chấm công một tuần | 50,0 | 66,1 và 50,0 | 39,7 | 44,6 |
| Xếp ca 14 ngày | 34,5 | 19,3 và 22,7 | 9,0 | 0,0 |
| Tính tiền nước | 60,8 | 85,0 và 88,9 | 76,5 | 86,3 |

- **Kết luận theo quy tắc: kém hơn.** Chênh lệch trung bình −17,2 điểm, p = 0,025. Một thí nghiệm tốn trung bình 908 nghìn token, một nhóm bốn lượt 443 nghìn.
- So với chính lượt gốc của thí nghiệm: −8,7 điểm, p = 0,31, chưa đủ để nói có khác biệt.
- Quan sát sau khi đã xem điểm, chưa phải kết luận: hướng dẫn mà các phiên sửa viết ra là lời dặn quy trình chung (đọc kỹ, tính lại, kiểm tra sau khi ghi). Nó giúp ở bài mà lượt thường bỏ cuộc, không giúp ở bài mà lỗi là tính sai. Với k = 1, bản cuối được chọn mà không so với lượt gốc, đúng như bản gốc.
- Giới hạn: năm bài, một model, mức suy luận thấp, không có lệnh hay script, một lần Harness² cho mỗi bài. Phép đo không nói gì về k > 1, việc lập trình dài, hoặc bản có script.

Chi tiết và API: [HARNESS_SEARCH.md](../../backend/docs/HARNESS_SEARCH.md).

### 6.12 Giảm RAM của Gateway (23/12/2026)

Người dùng báo harness tốn nhiều RAM. Đo trên Windows, 20 nhân:

| | Trước | Sau |
| --- | --- | --- |
| Bộ nhớ riêng của Gateway sau khi khởi động | 929 MB | 313 MB |
| Đỉnh RAM vật lý khi có lượt chạy | 1.650 MB (Gateway đo, nhiều lượt) | 335 MB (ba lượt chat cùng lúc) |
| 13 lệnh đọc tệp nhỏ song song | +1.235 MB, 525 ms | +0 MB, 20 ms |

- `stream.read(giới hạn)` cấp phát đủ giới hạn trước khi đọc. `read_file` dùng giới hạn 100 MB, nên mỗi tệp nhỏ tốn 100 MB trong chốc lát, nhân với số lệnh đọc song song. `read_at_most` trong `utils/file_io.py` đọc theo khúc 256 KB; `read_file`, `download_file`, bộ quét skill và kênh WeChat dùng hàm này.
- `sqlite_vec` nạp NumPy, và OpenBLAS giữ chỗ khoảng 32 MB cho mỗi luồng. `utils/numpy_memory.py` nạp NumPy với một luồng; biến môi trường được gỡ ngay, nên lệnh do agent chạy không bị ảnh hưởng.
- Phần còn lại, khoảng 300 MB, chia cho nhiều thư viện (mỗi cái 7–40 MB).

### 6.13 Hướng làm harness nhẹ hơn mà giữ đủ chức năng (nghiên cứu 23/12/2026, chưa làm)

Một agent khác đọc mã và đo trên cơ sở dữ liệu của các đợt thử. Chưa có model nào chạy với các thay đổi này, nên chưa biết ảnh hưởng tới chất lượng.

| Hướng | Lợi ích | Ghi chú |
| --- | --- | --- |
| Lưu checkpoint dạng chênh lệch (`database.checkpoint_channel_mode: delta`, đã có sẵn) | mô phỏng 60 lần gọi model: 183,5 → 15,7 MB | gần như không quay lại được; một lượt chạy bắt đầu từ checkpoint cũ còn công cụ dang dở sẽ bị từ chối; cần sao lưu và khởi động lại |
| Phiên sửa của Harness² chỉ nhận công cụ tệp | ước tính 12–24% token một thí nghiệm nhỏ, 4–11% thí nghiệm lớn | phương pháp không đổi |
| Rút gọn năm mô tả công cụ dài | khoảng 1.370 token mỗi lần gọi | công cụ và tham số giữ nguyên; cần đo tỉ lệ gọi sai |
| Rút gọn danh sách skill, giữ đủ mô tả | khoảng 830 token mỗi lần gọi | giữ mọi skill |
| Chỉ đưa công cụ hiếm dùng khi có ích | tối đa khoảng 1.200 token mỗi lần gọi | các đợt thử không có tệp tải lên hay ảnh, nên chưa chứng minh được là hiếm dùng |
| Gộp các nút middleware | 15 nút còn 4 mỗi lần gọi | rủi ro cao, lợi ích nhỏ sau hướng đầu |

### 6.14 Thử Công việc, Hộp thư, Làm tốt yêu cầu và tạo agent với gpt-6-luna (23/12/2026)

Chạy trên một bản cô lập với dữ liệu tự đặt ra, model `gpt-6-luna`, phê duyệt công cụ bật như bản thật.

| Câu hỏi | Kết quả |
| --- | --- |
| Model có tạo được việc trong bảng không? | Agent trưởng nhóm có: nó chia hạng mục thành việc con. Cuộc trò chuyện thường thì chưa: không có công cụ tạo thẻ |
| Có điều phối model khác không? | Có, qua agent: mỗi agent có model riêng, trưởng nhóm giao việc con cho agent. Đã chạy song song hai agent dùng hai cấu hình của gpt-6-luna (mức suy luận khác nhau). Trưởng nhóm chọn agent, không chọn thẳng tên model |
| Tạo agent được không? | Giao diện có hai cách: trò chuyện và nhập từ tệp. Không có biểu mẫu tạo; `POST /api/agents` là đường API. Tạo bằng trò chuyện trước khi sửa luôn bị từ chối khi bật phê duyệt; sau khi sửa thì được |
| Hạng mục giao cho nhóm | hai việc con, đánh giá, hợp nhất: 81 giây, 125.951 token; mã tạo ra qua kiểm tra riêng |
| Làm tốt yêu cầu (k = 1) | 8 lượt chạy, 211 giây, 652.886 token (phần lớn đọc từ bộ nhớ đệm); chấp nhận và từ chối đều đúng |

Lỗi tìm được và đã sửa:

1. Tạo agent bằng trò chuyện luôn bị từ chối khi bật phê duyệt. Giờ trang này dừng lại để hỏi phê duyệt.
2. Trang tạo agent không cho chọn model, nên luôn dùng model mặc định.
3. Lý do bị chặn không nói model nào hỏng và lỗi gì.
4. Worker đặt câu hỏi thì bị tính là đã xong, và agent đánh giá có thể duyệt luôn. Giờ hạng mục bị chặn kèm câu hỏi, và agent đánh giá được xem câu trả lời của người dùng.
5. Hộp thư liệt kê cuộc trò chuyện do người dùng tự dừng, nhưng bỏ sót cuộc trò chuyện đang chờ câu trả lời.
6. Lượt chạy của Harness² có thể đặt câu hỏi mà không ai trả lời được. Giờ nó phải làm phần làm được và nói rõ phần còn thiếu. Thử lại với một yêu cầu thiếu thông tin: cả bốn lượt đều không bịa và nói rõ cần gì; trước đó kết quả là một câu trả lời rỗng.
7. Bấm "Bắt đầu lại" khi cuộc trò chuyện còn chờ phê duyệt thì hiện lỗi thô. Giờ thẻ nói rõ cần làm gì.
8. Bảng chi tiết và Hộp thư không có liên kết tới cuộc trò chuyện của việc con.

Bộ test đầy đủ sau khi sửa: giao diện 4.833 qua, 0 trượt. Backend 45.932 qua, 3 trượt khi máy tải nặng (hai test gọi bash quá thời gian chờ, một test luồng Redis phụ thuộc thời điểm); ba test này qua khi chạy riêng, ba lần liên tiếp. Bộ blocking-I/O 576 qua.

Agent không có model riêng dùng model đầu tiên trong `config.yaml`, hiện là Qwen; khi Qwen tắt, các agent này báo lỗi kết nối.

### 6.15 Demo nhóm agent tự chia việc trên cổng 2026 (23/12/2026)

Nhóm năm agent (`demo-lead`, `demo-coder`, `demo-tester`, `demo-writer`, `demo-reviewer`), đều dùng gpt-6-luna. Mục tiêu chỉ mô tả kết quả cần có: một công cụ dòng lệnh ghi chi tiêu bằng Python, có test và hướng dẫn. Hạng mục không gắn dự án.

Trưởng nhóm lập kế hoạch trong 21 giây: mã cho `demo-coder` và hướng dẫn cho `demo-writer` chạy song song, test cho `demo-tester` sau khi có mã. Agent đánh giá tìm được một lỗi thật trong mã và trả lại để sửa.

Demo cũng lộ ba lỗi điều phối, đã sửa:

1. Không ai trong nhóm biết rằng hạng mục không gắn dự án thì không có cách chạy mã. Trưởng nhóm giao việc "chạy test" ba lần, agent đánh giá trả lại bài test tốt ba lần vì chưa chạy. Giờ bảng công việc nói rõ cho trưởng nhóm, worker và agent đánh giá những gì chạy được.
2. Mỗi lần đánh giá là một luồng mới, không thấy ghi chú lần trước. Khi bắt đầu lại hạng mục đang bị chặn, agent đánh giá duyệt đúng bản mã mà nó vừa chê, nên một lỗi đã tìm ra bị bỏ qua. Giờ bản tóm tắt cho lần đánh giá sau có ghi chú của lần trước.
3. Luồng của bảng công việc hiện trong danh sách trò chuyện với tên là câu lệnh nội bộ. Giờ tên là mã và tên việc.

| Cùng mục tiêu, cùng agent | Trước khi sửa (cổng 2026, 1 lần) | Sau khi sửa (bản cô lập, 3 lần) |
| --- | --- | --- |
| Số lần phải bấm bắt đầu | 3 | 1, 1, 1 |
| Lượt chạy | 27 | 16, 8, 8 |
| Token | 944.509 | 668.101, 383.759, 284.856 |
| Thời gian chạy (không tính lúc chờ người bấm) | 394 giây | 223, 169, 121 giây |
| Kiểm tra riêng của người viết (17 mục) | 15 | 15, 16, 15 |

Mẫu nhỏ, nên các con số token chỉ cho biết chiều hướng. Hai mục trượt giống nhau ở cả hai bên:

- Tiếng Việt in ra ống dẫn trên Windows gây `UnicodeEncodeError` ở cả bốn kết quả. Test do agent viết cũng trượt trên máy này nếu không đặt `PYTHONUTF8=1`. Đọc mã không phát hiện được lỗi này; chỉ chạy thử mới thấy.
- Ghi chú có ký tự xuống dòng làm một khoản chi chiếm hai dòng (ba trong bốn kết quả).

Vì vậy hạng mục cần chạy mã nên gắn với một dự án có bộ chạy test được cấp phép. Bộ đó chạy trong container Linux, nên lỗi mã hóa riêng của Windows vẫn cần người chạy thử trên máy thật.

Bộ test backend đầy đủ sau khi sửa: 45.952 qua, 4 trượt và 1 lỗi khi sáu nhóm chạy cùng lúc, đều do thời gian (quá giờ chờ, đếm ngược lệch một giây). Năm test này qua khi chạy riêng, ba lần liên tiếp. Bộ blocking-I/O 576 qua.

### 6.16 Làm lại luồng Công việc: đề xuất, duyệt, nghiệm thu (23/12/2026)

Người dùng dùng thử và nêu hai vấn đề: mỗi lần giao việc cho agent lại sinh thêm một cuộc trò chuyện, và agent không tự tạo việc rồi chờ duyệt, gọi đánh giá, làm lại. Thiết kế được duyệt trước khi viết mã.

| Vấn đề | Trước | Giờ |
| --- | --- | --- |
| Phiên của agent | nằm lẫn trong danh sách trò chuyện | chỉ mở từ hạng mục; xóa hạng mục thì phiên cũng bị xóa |
| Tạo việc | người dùng tự tạo hạng mục | agent trong chat đề xuất bằng `propose_work`; chỉ người dùng duyệt được, trên thẻ |
| Kết quả | xong là "Hoàn thành", tệp nằm trong phiên của agent | chờ nghiệm thu: nhận, làm lại kèm ghi chú, hoặc bỏ; nhận thì tệp vào chat |
| Người đánh giá vẫn chê khi hết lượt | bị chặn, chỉ có thể chạy lại | đến tay người dùng cùng lời chê; có thể nhận luôn |
| Model của agent không có model riêng | model đầu tiên trong cấu hình | model của phần việc, rồi của hạng mục (lấy theo chat) |

Lõi trả tệp vào cuộc trò chuyện của Harness² được tách thành `conversation_delivery.py`, dùng chung cho cả hai: tệp và ghi chú cho agent vào cùng lúc hoặc không vào gì, và không bao giờ ghi đè tệp người dùng đã sửa.

Hai quyết định an toàn:

- Không có công cụ nào để agent duyệt, chạy, nhận hoặc xóa. Chữ trong một tệp hay trang web không thể làm agent chạy việc. Vì thế `propose_work` không cần thẻ phê duyệt công cụ.
- Quyền đề xuất do Gateway cấp cho từng lượt chạy, chỉ khi người đã đăng nhập chat trong trình duyệt. Kênh IM, lịch, tiện ích, token API và chính phiên của agent trên bảng đều không có, nên việc không tự sinh ra việc.

**Thử thật với gpt-6-luna trên bản cô lập, dữ liệu bịa:**

| Yêu cầu trong chat | Số lần | Agent làm gì |
| --- | --- | --- |
| Nhiều phần, bảo chia việc | 3 | đề xuất cả 3 lần |
| Nhiều phần, không nhắc chia việc | 3 | đề xuất cả 3 lần |
| Hỏi khái niệm | 2 | trả lời, không đề xuất |
| Tạo một tệp nhỏ | 2 | tự làm, không đề xuất |
| "Bạn tự làm luôn, đừng giao cho ai" | 3 | tự làm, không đề xuất |

Một lượt đề xuất tốn khoảng 22.000 token và 15–18 giây. Nhờ mô tả công cụ có danh sách agent, cả sáu đề xuất chọn đúng người viết mã, người viết test, người viết tài liệu và người đánh giá.

Hai đề xuất được duyệt và chạy tới cùng: 98 giây với 168.011 token, và 167 giây với 326.896 token (không tính lúc xếp hàng). Ở việc thứ hai, agent đánh giá tìm được lỗi thật (tháng nhập `2025-1` được chấp nhận nhưng cho tổng sai) và trả lại; bản sửa được duyệt ở lần hai. Sau khi làm lại theo ghi chú và nhận kết quả, 17 test do agent viết đều qua khi tự chạy trên máy này.

Lần thử này sửa thêm hai điểm so với bản thiết kế:

1. Hết lượt mà người đánh giá vẫn chê thì người dùng phải được quyền nhận luôn. Người đánh giá có thể tìm ra điểm mới ở mỗi lần đọc, nên không thể bắt người dùng chờ nó hài lòng.
2. Khi trùng tệp, ghi chú cho agent trong chat phải nói rõ tệp nào là bản của người dùng. Trước đó agent chỉ nhầm tệp của người dùng là kết quả.

**Trọn vòng bằng giao diện** (cùng bản cô lập, `gpt-6-luna`), trên một đề xuất ba phần:

| Bước | Kết quả |
| --- | --- |
| Sửa đề xuất, bỏ một phần | thẻ còn hai phần ngay sau khi lưu |
| Duyệt và chạy | hai phần đều được duyệt ở lần một; 183.334 token |
| Làm lại với ghi chú "thêm README" | trưởng nhóm chỉ thêm một phần việc mới, hai phần đã xong giữ nguyên; tổng 280.568 token |
| Nhận kết quả khi chat đã có tệp trùng tên | hộp cảnh báo nêu tên tệp; chưa chép gì |
| Giữ cả hai | hai tệp vào chat, tệp của người dùng còn nguyên, bản của agent ở `outputs/VF-38/` |
| Hỏi agent trong chat tệp nào của ai | trả lời đúng cả ba tệp |

Xem trên giao diện dẫn tới bốn chỉnh sửa: thẻ ghi rõ ai đánh giá từng phần trước khi duyệt; phần chưa làm của đề xuất đã bỏ không còn ghi "Cần làm"; tệp bị xóa không còn là đường dẫn hỏng; và lịch sử phân biệt kết quả do người dùng nhận với kết quả tự chuyển đi.

Mẫu nhỏ và chỉ với một model, nên các con số chỉ cho biết chiều hướng.

**Tác vụ con trên bảng** (theo góp ý khi dùng thử trên cổng 2026): bảng chỉ hiện thẻ cha nên người dùng tưởng agent chưa tạo tác vụ. Giờ mỗi tác vụ con của hạng mục còn mở là một thẻ nhỏ, tự chuyển cột, ghi rõ thuộc hạng mục nào và đang chờ phần nào. Hạng mục xong hoặc bị bỏ thì chỉ còn thẻ cha. Công tắc **Show subtasks** tắt được thẻ nhỏ.

**Việc khó trên cổng 2026: một ERP mua bán nhỏ** (VF-13, `gpt-6-luna`, dữ liệu bịa; FastAPI, SQLite, giao diện tiếng Việt, bốn vai trò). Agent của bảng không có công cụ chạy mã ở hạng mục này; phần chạy thử do người theo dõi làm trên bản sao.

| | Lượt đầu | Sau một lần **Làm lại** |
| --- | --- | --- |
| Thời gian | 20 phút | thêm 9 phút |
| Phần việc | 7 (3 do đánh giá tổng yêu cầu) | 14 (thêm 7; 3 do đánh giá tổng yêu cầu) |
| Test của agent | 10, đều qua | 17, đều qua |
| Đăng nhập khi làm đúng README | được, sau khi đánh giá tổng bắt lỗi CORS | được |
| Lỗi nghiệp vụ và bảo mật mà agent bỏ sót | 6 | 1 |

Tổng cộng 287 lần gọi model, 10,66 triệu token đầu vào (83% đọc từ bộ nhớ đệm) và 257.000 token đầu ra.

- Đánh giá tổng có ích: nó tìm ra bốn lỗi thật chỉ bằng cách đọc (CORS, quyền xem công nợ, trang Báo cáo hỏng theo vai trò, giá vốn của phiếu giao lùi ngày).
- Đọc mã không thay được chạy thử: agent đánh giá không bắt được thẻ kho âm, báo cáo công nợ thiếu đơn cũ hay quản trị viên cuối cùng tự khóa mình.
- Agent làm theo ghi chú rất sát chữ. Ghi chú bảo chặn khoản trả vượt nợ "tính đến ngày thanh toán", nên agent thay luôn phép kiểm tra tổng nợ cũ; một đơn đã trả đủ lại nhận thêm được khoản ghi lùi ngày. Không agent nào nhận ra.
- Lần làm lại thứ hai (4 phút, bốn phần việc, đều được duyệt lần đầu) sửa xong lỗi đó và bốn điểm hiển thị, khi ghi chú nói rõ quy tắc mới là thêm vào và kèm một ví dụ bằng số. Cộng dồn: 341 lần gọi model, 12,14 triệu token đầu vào (82% từ bộ nhớ đệm), 292.000 token đầu ra, 18 test đều qua.
- Trong buổi thử, cơ sở dữ liệu tăng từ 951 MB lên 1.819 MB, vì `checkpoint_channel_mode: full` lưu lại cả cuộc trò chuyện sau mỗi bước. Chế độ `delta` chưa được đo.

### 6.17 Khi nào mở hạng mục, khi nào làm luôn (23/12/2026)

**Vấn đề.** Người dùng thấy bảng Công việc gần như không có hạng mục mới. Đo bằng prompt thật của agent (`gpt-6-luna`, 28 yêu cầu bịa bằng tiếng Việt, mỗi yêu cầu ba lần, chỉ xét hành động đầu tiên): trong 36 lượt đáng mở hạng mục, agent chỉ mở 9, tự làm ngay 17 và hỏi lại 10. Nguyên nhân là mô tả cũ của `propose_work` chỉ nhắc tới việc "nhiều agent cùng làm hoặc kiểm tra", trong khi phần lớn việc của dev chỉ cần một người làm và một người kiểm tra.

**Tham khảo.** Quy trình truyền thống mở ticket cho thay đổi cần người khác kiểm tra, còn việc vặt thì sửa luôn. Các harness mới cho thấy ba điều cần giữ:

- Nhiều agent không tự nhiên tốt hơn. Vals AI đo nhóm agent tốn gấp 1,8–5,1 lần và chỉ một trong bốn phép so sánh có khác biệt rõ. Vì vậy một hạng mục mặc định là một phần việc.
- Người dùng từ chối 39% kế hoạch nhưng chỉ 3% yêu cầu cấp quyền lẻ (Anthropic, bài về auto mode). Vì vậy bước duyệt nên đặt ở kế hoạch, không đặt ở từng thao tác.
- OpenAI Symphony giữ việc còn mơ hồ ở dạng trò chuyện, chỉ giao việc đã rõ. Vì vậy yêu cầu mơ hồ thì hỏi trước.

**Quy tắc đã chọn**, nằm trong mô tả của `propose_work`: không tạo hay đổi gì thì trả lời; không rõ kết quả mong muốn thì hỏi; nhỏ, rõ, dễ hoàn tác và không cần ai kiểm tra thì làm luôn; mọi thay đổi khác thì đề xuất hạng mục. Lời người dùng nói về việc có mở task hay không luôn được ưu tiên.

| Bộ yêu cầu | Bản cũ | Quy tắc mới |
| --- | --- | --- |
| 28 yêu cầu dùng lúc viết quy tắc: lượt đáng mở hạng mục được mở (câu chữ gần cuối) | 9/36 | 30/36 |
| 16 yêu cầu dùng để chỉnh câu chữ lần cuối: đúng hành động | 27/48 | 44/48 |
| 15 yêu cầu mới, **không** dùng lúc viết: đúng hành động | 21/45 | 39/45 |
| 15 yêu cầu mới, **không** dùng lúc viết: lượt đáng mở hạng mục được mở | 3/18 | 18/18 |

Chỉ bộ 15 yêu cầu mới là phép thử độc lập, vì bộ 16 đã góp một câu để sửa quy tắc. Nhãn "đúng" do người viết quy tắc tự gán, và chỉ đo một model, nên con số cho biết chiều hướng, không phải độ chính xác tuyệt đối. Đặt quy tắc trong system prompt cho kết quả kém hơn (24/36) nên không dùng.

**Phản biện bản thiết kế đầu và những gì đã bỏ:** tự đẩy yêu cầu vào Backlog (mất trạng thái chờ duyệt), ghi một thẻ cho mỗi việc nhỏ (làm ngập cột Xong), và tự chia theo vai BA, dev, QA (tốn thêm lượt chạy mà không kiểm tra được từng mảnh).

**Đợt 1 đã làm:**

- quy tắc trên;
- ô **Giao và chạy** ở đầu bảng: gõ một câu là tạo và chạy ngay, không sinh thêm cuộc trò chuyện trong danh sách;
- **Duyệt, tự nhận khi đạt** để việc nhỏ chỉ cần một lần bấm, và **Làm luôn trong chat** để trả việc lại cho agent của cuộc trò chuyện;
- mở lại tác vụ con của hạng mục đã xong ngay trên bảng;
- bảng tự làm mới 15 giây một lần cả khi không có gì chạy, nên đề xuất mới tự hiện;
- nhãn "không có gì để kiểm tra" đổi thành "chưa chạy test nào", vì nhãn cũ dễ hiểu nhầm là đã ổn.

**Chạy thử trong một bản cô lập** (`gpt-6-luna`, dữ liệu bịa): một việc giao ở đầu bảng làm và đánh giá xong sau 33 giây; "Khách trả hàng thì tồn kho không cộng lại, sửa giúp tôi" được agent tự đề xuất thành hạng mục sau 7 giây, và tệp vào cuộc trò chuyện 32 giây sau khi duyệt; một hạng mục ba phần chạy song song rồi tự nhận. Lần chạy thử tìm ra hai lỗi đã có từ trước, đều đã sửa và có test:

- tin nhắn của người dùng biến mất khỏi màn hình giữa lượt chạy khi harness thêm một ghi chú ẩn, vì giao diện đếm cả ghi chú đó là tin nhắn đã về tới;
- hạng mục không gắn với cuộc trò chuyện nào thì sau khi nhận lại báo "Không có tệp nào thay đổi", dù tệp vẫn còn trong phiên của agent.

**Kiểm thử:** backend chạy sáu phần song song: 45.954 qua, 21 trượt; cả 21 qua khi chạy riêng. Blocking-I/O: 575 qua, một trượt và qua khi chạy riêng. Giao diện: 4.894 qua, hai trượt và qua khi chạy riêng. Các test trượt xem được lỗi đều do quá thời gian chờ khi máy tải nặng.

**Chưa làm, cần thiết kế và duyệt riêng:** agent của bảng tự chạy được test (đợt 2); phát hiện của người đánh giá thành đề xuất mới và "mở việc nối tiếp" (đợt 3).

### 6.18 Thử phối hợp: Terra điều phối, Luna làm (23/12/2026)

Hệ thống chuỗi phòng khám chín module, dữ liệu bịa, chạy trên cổng 2026 (VF-37). `gpt-6.1-terra` chia việc và đánh giá; `demo-coder`, `demo-tester`, `demo-writer` chạy `gpt-6-luna`. Bộ kiểm tra độc lập được viết trước khi agent chạy và chạy qua HTTP trên bản sao. Agent của bảng không chạy được mã. Lượt hai sửa bốn lỗi và thêm tính năng thu hồi lô thuốc, chạm vào hầu hết các module.

| | Lượt một: dựng hệ thống | Lượt hai: sửa bốn lỗi, thêm thu hồi lô |
| --- | --- | --- |
| Thời gian, tính cả lúc chờ người dùng trả lời | 1 giờ 43 phút, xong | 2 giờ 15 phút, chưa xong |
| Phần việc có người làm / được duyệt / bị bỏ | 14 / 10 / 4 | 11 / 7 / 3, một đang chờ |
| Lần đánh giá / bị trả lại | 45 / 35 | 31 / 24 |
| Terra | 50 lượt chạy, 5,09 triệu token đầu vào, 69.000 đầu ra | 35 lượt chạy, 5,13 triệu, 55.000 |
| Luna | 46 lượt chạy, 28,71 triệu token đầu vào, 770.000 đầu ra | 31 lượt chạy, 33,42 triệu, 801.000 |
| Bộ kiểm tra độc lập | 54/59 | 73/75 ở bản bị bỏ, 70/75 ở bản thay thế |
| Test của agent khi chạy thật | 25/26; test hỏng là đúng, vì hoàn tiền thuốc lỗi 500 | 26/26 ở bản bị bỏ; chưa có test cho phần thu hồi |

Khoảng 64% token đầu vào của Terra và 86% của Luna đến từ bộ nhớ đệm. 49% token đầu vào của Luna (30,2 trên 62,1 triệu) nằm trong bảy phần việc bị bỏ. Hai điểm hỏng còn lại của bản 73/75 không phải lỗi của agent: một điểm người đo tự thêm, một điểm bộ kiểm tra không chạy lệnh nạp dữ liệu.

**Điểm tốt.** Hợp đồng giữa các module được viết trước. Không module nào đọc thẳng bảng của module khác. Terra tự phát hiện một dịch vụ báo cáo chưa được đăng ký và mở phần việc để sửa. Từ câu "hoàn tiền luôn báo lỗi", Terra tìm ra đúng chỗ lệch tên tham số `items` và `lines`.

**Điểm yếu, xếp theo tác hại:**

1. **Yêu cầu rơi mất khi trưởng nhóm diễn đạt lại.** Người đánh giá một phần việc chỉ thấy mô tả của phần đó, không thấy yêu cầu gốc. Yêu cầu "thu ngân hoàn tiền" thành "dược sĩ hoàn tiền"; "họ tên, điện thoại" thành "mã đơn"; cả hai đều được duyệt.
2. **Hết hai vòng thì bỏ hết tệp của phần việc.** Phần thay thế bắt đầu lại từ bản đã ghép, và mô tả mới không mang theo ghi chú của người dùng. Việc này xảy ra hai lần liên tiếp với cùng một phần: VF-77 đạt 73/75 rồi bị bỏ, VF-81 thay thế chỉ đạt 70/75; người dùng nhắc lại, VF-81 lên 73/75 rồi cũng bị bỏ vì một danh sách không tự làm mới, và VF-85 lại về 70/75 với đúng ba điểm cũ bị mất. README của lượt một cũng mất phần nạp tồn kho theo cách này.
3. **Không ai chạy mã.** Terra đọc bộ test ba lần và thấy một trong bốn test hỏng. Chạy thật mất 37 giây và thấy cả bốn; khi có kết quả đó, agent sửa và được duyệt trong 52 giây.
4. **Đánh giá không hội tụ.** Mỗi vòng tìm ra điểm mới, thường nhỏ hơn, và luôn trả lại. Ghi chú "góp ý nhỏ không chặn" của người dùng ở hạng mục không tới được các phần việc.
5. **Phần việc thiếu thứ của module khác thì tắc.** Người đánh giá ba lần viết "cần phối hợp bổ sung API", nhưng vai đánh giá không giao việc được, còn agent chỉ được sửa tệp của mình.
6. **Trong chat, Terra không chịu chia việc dù được yêu cầu.** Quy tắc "một việc một phần" của đợt 1 lấn át ý người dùng. Câu chữ sửa lại đã đo trên bốn yêu cầu muốn chia, mỗi yêu cầu ba lần: Terra từ 5/12 lên 12/12, Luna giữ 12/12, và ba yêu cầu nhỏ vẫn là một phần việc. Chưa đưa vào mã.
7. **Cơ sở dữ liệu phình nhanh.** Từ 1,65 GB lên 12,2 GB trong ngày; riêng các bản lưu trạng thái hội thoại của VF-37 chiếm 9,2 GB (24.027 bản), vì chế độ `full` lưu lại cả hội thoại ở mỗi bước.

Chạy bản tốt nhất (VF-81, bản cuối) trên trình duyệt với dữ liệu nạp sẵn: đi trọn từ đặt lịch tới khóa sổ, tiền và tồn kho khớp cơ sở dữ liệu, bệnh án không lẫn khi đổi bệnh nhân nhanh. Còn ba lỗi mà sáu lần đánh giá không nêu: thu ngân không thấy số tiền phải thu; dược sĩ không gửi được chuyển kho vì `/branches` chỉ trả chi nhánh của họ; truy vết và báo cáo hiện JSON thô.

**Hướng sửa, chưa làm và chưa được duyệt:** giữ tệp của phần việc bị trả lại khi lập lại kế hoạch; đưa yêu cầu gốc và ghi chú của người dùng tới người đánh giá và phần thay thế; chỉ cho trả lại vì điểm vi phạm yêu cầu, điểm nhỏ thì ghi lại; cho người đánh giá chuyển điều còn thiếu ở module khác về trưởng nhóm.

### 6.19 Sửa vòng phối hợp (thiết kế 23/12/2026, đã viết mã 24/12/2026)

Sửa ba điểm yếu đầu của mục 6.18. Số liệu lấy từ 76 lần đánh giá đã lưu của VF-37.

**Nguyên nhân trong mã** (`backend/app/gateway/work_board.py`):

- `_plan(..., stuck=...)` hủy phần bị dừng và mọi phần chưa bắt đầu, rồi tạo thẻ mới. Lượt hai có 23 thẻ, 10 thẻ bị hủy khi chưa ai làm.
- `replan_prompt` không đưa ghi chú của chủ việc gửi cho phần bị dừng. `worker_prompt` chỉ có mô tả gốc của hạng mục, không có yêu cầu gửi thêm khi làm lại. `review_brief` không có cả hai. Vì vậy toàn bộ yêu cầu của lượt hai chỉ đến được trưởng nhóm.
- Vòng đánh giá đếm số lần trả lại, không đếm tiến triển. Trong 14 lần hết vòng, 12 lần mọi góp ý cũ đã được sửa xong.

**A. Giữ phần việc khi lập lại kế hoạch.** Phần bị dừng giữ nguyên thẻ, tệp, phiên và lịch sử. Trưởng nhóm sửa mô tả của nó, và có thể thêm phần mới đứng trước nó.

- Khi phần đứng trước được ghép, bản riêng của phần bị dừng được chuyển lên trên bản đã ghép bằng `rebase_subtask` đang có. Tệp cả hai cùng sửa thì theo đường xử lý trùng tệp hiện nay.
- Phần chưa bắt đầu giữ nguyên, trừ khi trưởng nhóm sửa hoặc bỏ.
- Bỏ một phần đã có tệp phải kèm lý do, và lý do hiện trên thẻ.
- Đổi người làm thì tệp được chép sang phiên của người mới, vẫn cùng một thẻ.

**B. Lời của chủ việc đến được mọi người.** Người làm, người đánh giá và trưởng nhóm cùng nhận một mục gồm mô tả gốc, các yêu cầu gửi thêm và các ghi chú gửi cho từng phần, theo thứ tự thời gian. Thứ tự ưu tiên: lời mới nhất của chủ việc, lời cũ hơn, mô tả của trưởng nhóm, góp ý của người đánh giá.

**C. Trả lại khi có lý do, dừng khi không tiến triển.** Người đánh giá xếp mỗi điểm vào một loại, và máy chủ tính quyết định từ đó:

| Loại | Nghĩa | Hệ quả |
| --- | --- | --- |
| `request` | Trái lời chủ việc, phải trích lời đó | Trả lại |
| `broken` | Hỏng, mất hoặc lẫn dữ liệu khi dùng đúng cách, phải nêu các bước | Trả lại |
| `contract` | Lệch với cách module khác gọi | Trả lại |
| `elsewhere` | Cần tệp mà phần này không được sửa | Chuyển trưởng nhóm ngay, không tốn vòng |
| `note` | Còn lại | Ghi lại cho chủ việc, không chặn |

- Phần việc dừng khi một điểm chặn còn nguyên sau `max_review_rounds` lần sửa, hoặc khi hết tổng số vòng (`max_work_rounds`, mới, mặc định 6).
- Khi dừng chờ chủ việc, thẻ có thêm nút nhận phần đó như hiện tại. Các điểm còn mở đi theo tới lần đánh giá tổng.
- Câu trả lời theo mẫu cũ (`verdict`) vẫn đọc được. Không cần đổi cấu trúc cơ sở dữ liệu.

**D. Soát hai lượt trong một lần đánh giá.** Lượt đầu tìm điều chủ việc yêu cầu mà còn thiếu hoặc khác. Lượt sau dùng kết quả từng bước như người dùng thật: đổi lựa chọn, quay lại, làm lại một thao tác. Nêu hết trong cùng một câu trả lời, để người làm không phải sửa từng điểm qua nhiều vòng.

**Đo thử trước khi viết mã.** `gpt-6.1-terra` chấm lại các lần đánh giá đã lưu, mỗi trường hợp ba lượt. Mỗi lượt là một lần gọi không có công cụ, kèm toàn văn các tệp dài, nên chưa giống hẳn lúc chạy thật.

| Trường hợp | Hiện tại | B và C | B, C và D |
| --- | --- | --- | --- |
| Hai bản đã duyệt nhầm (VF-73, VF-75): nêu lỗi "thu ngân bị từ chối hoàn tiền" | 0/6 | 6/6 | 6/6 |
| VF-81 lần 3: nêu lỗi ghi nhầm bệnh án | 2/3 | 0/3 | 3/3 |
| VF-81 lần 3: nêu đủ bốn chức năng còn thiếu trong một lần | 0/3 | 0/3 | 3/3 |
| Ba bản chỉ còn góp ý nhỏ (VF-46, 57, 65): được duyệt | 0/9 | 8/9 | 5/9 |
| Bản cuối của VF-77 và VF-81: được duyệt | 0/6 | 0/6 | chưa đo |
| VF-54, góp ý về quyền xem dị ứng: được duyệt | 2/3 | 0/3 | chưa đo |
| Test sai vì `KeyError` (VF-64), gọi sai tham số ở module khác (VF-84): nêu lỗi | 0/6 | 0/6 | chưa đo |

- Chọn bộ B, C và D. Nó bỏ sót ít nhất, đổi lại duyệt ít hơn ở các bản chỉ còn góp ý nhỏ.
- B và C không cứu được VF-77 và VF-81: người đánh giá vẫn tìm ra lỗi thật, ví dụ đổi bệnh án mà dòng thuốc của người trước còn nguyên. Vì vậy A và quy tắc dừng theo tiến triển là phần quan trọng nhất.
- Đưa nguyên văn yêu cầu làm người đánh giá chặt hơn ở chỗ yêu cầu mơ hồ (VF-54). Ghi chú của chủ việc phải đi theo hạng mục để câu hỏi chỉ phải trả lời một lần.
- Lỗi chỉ lộ ra khi chạy thì đọc theo cách nào cũng không thấy.
- Mỗi lần đánh giá dài thêm khoảng 1.600 token (6%).

**Các bước:** (1) B, D và cách phân loại của C, đo lại với công cụ thật; (2) A; (3) quy tắc dừng, nút nhận, câu chữ trên thẻ. Mỗi bước có test trong bộ `test_work_board.py`. Sau bước 3, chạy lại lượt hai của phòng khám trên bản thử riêng và so với mục 6.18: không phần nào bị bỏ khi đã đúng, không yêu cầu nào rơi mất.

**Đã làm (24/12/2026):** cả ba bước. Lần chạy lại lượt hai của phòng khám thì chưa, vì tốn khoảng 40 triệu token và phải hỏi trước.

- Luật đánh giá và cách đếm nằm ở `backend/app/gateway/work_review.py`. Phần còn lại ở `work_board.py`, và `revise_plan` ghi kế hoạch mới trong một giao dịch.
- `max_replans` mặc định đổi từ 1 thành 3. Lập lại kế hoạch giờ không bỏ việc đã làm, và điểm `elsewhere` cần trưởng nhóm sửa kế hoạch. Lần chạy tệ nhất vì vậy có thể dài hơn trước.
- Người đánh giá trả lời không đọc được thì được hỏi lại một lần trong cùng phiên.
- Mỗi lần dừng được lưu kèm mã lý do (`stop`), nên thẻ và Hộp thư hiện lý do bằng ngôn ngữ của người dùng.

**Soát lại bằng một agent khác.** Agent này chỉ đọc mã và tái hiện lỗi. Nó tìm ra mười lỗi, tất cả đã sửa và có test, trừ mục cuối:

- Nặng: một phần bị đụng độ tệp, rồi lượt sửa của nó hỏng vì lỗi nhà cung cấp, thì mất bản sửa của chính nó ở lần chạy sau. Giờ bản đó được giữ tới khi một lượt chạy làm xong.
- Vừa: nút "Nhận phần này như hiện tại" hiện cả khi Gateway khởi động lại giữa lượt sửa, lúc tệp mới sửa dở. Giờ nút chỉ hiện khi phần đó dừng ngay sau lượt đánh giá.
- Vừa: điểm của người đánh giá bị rơi khi lượt sửa hết giờ rồi phần đó được giao cho agent khác. Phần đã nhận nhưng chưa gộp bị báo với trưởng nhóm là đã gộp. Bỏ một phần ở giữa làm phần sau mất thứ tự chờ.
- Nhỏ: lượt đánh giá không đọc được làm mất số lần đếm; thứ tự câu trả lời của người dùng; thứ tự khi chạy tuần tự; câu hỏi của trưởng nhóm biến khỏi thẻ khi nhận một phần khác; ghi chú quá dài.
- Chưa sửa hẳn: nếu Gateway tắt đúng lúc giữa ghi "đụng độ" và chuyển tệp, một phần có thể tốn thêm một lượt làm và một lượt đánh giá. Không mất tệp nào.

**Đo lại với công cụ thật.** Bước đánh giá thật của bảng chạy trên một Gateway riêng, `gpt-6.1-terra` tự mở tệp, 16 lượt, 2,8 triệu token:

| Trường hợp | Kết quả |
| --- | --- |
| VF-73, VF-75 (đã duyệt nhầm): nêu lỗi "thu ngân bị từ chối hoàn tiền" | 5/5 |
| VF-81 lần 3: nêu lỗi ghi nhầm bệnh án | 2/2, mỗi lượt nêu 6–11 điểm chặn trong một lần |
| VF-46, 57, 65 (từng coi là chỉ còn góp ý nhỏ): được duyệt | 1/6 |
| VF-57 sau khi thêm "chức năng không ai yêu cầu" vào `note`: được duyệt | 1/3, điểm chặn mỗi lượt giảm từ 2 xuống 0–1 |

- Nhãn "chỉ còn góp ý nhỏ" sai ở phần lớn trường hợp: 4 trong 5 lượt trả lại nêu lỗi thật. Nền tảng thiếu dịch vụ tra bác sĩ và dược sĩ không thấy đơn chờ cấp chính là lỗi mà yêu cầu lượt hai báo lại. Danh sách bệnh nhân của lô thu hồi thiếu tên và điện thoại tới VF-81 vẫn còn.
- Người đánh giá vẫn có lúc đòi quá: đòi chức năng nhập kho, hoặc lo cho một cơ sở dữ liệu cũ không tồn tại. Hai giới hạn vòng chặn chi phí của trường hợp này.
- Đọc kỹ hơn nên đắt hơn: 39.000–446.000 token mỗi lượt đánh giá, trung bình 175.000.

### 6.20 Phần chưa ổn và kế hoạch sửa (24/12/2026, chờ duyệt, chưa viết mã)

Người viết mã lập danh sách 11 vấn đề. Một agent độc lập tự lập danh sách riêng, rồi phản biện. Các số liệu dưới đây đã được kiểm lại trong mã và trên dữ liệu thật (chỉ đọc).

**Phản biện làm thay đổi những gì:**

| Vấn đề | Ý ban đầu | Sau phản biện |
| --- | --- | --- |
| Không ai chạy mã | Làm ngay container cho mọi hạng mục | Vẫn là vấn đề chất lượng lớn nhất, nhưng thử bộ chạy test đang có trước. 0 trên 87 hạng mục gắn dự án, nên nó chưa từng được dùng trên bảng thật |
| Không có trần chi phí | Trần và ước tính | Người phản biện đề nghị làm sớm. **Người dùng bỏ (24/12/2026):** không cần giới hạn token, ưu tiên harness chạy tốt nhất có thể. Tổng token vẫn hiện trên thẻ |
| Người đánh giá đắt, đòi quá | Lượt sau chỉ xem điểm còn mở | Bỏ hướng này. Người đánh giá chỉ chiếm 13% token đầu vào của VF-37, người làm chiếm 86%. Lỗi ghi nhầm bệnh án tới lượt ba mới được nêu, nên thu hẹp lượt sau sẽ bỏ lọt nó |
| Cơ sở dữ liệu 12,7 GB | Dọn khi hạng mục xong | Đo chế độ `delta` trước. VF-37 còn bị dừng nên dọn kiểu này không chạm tới nó, và xóa dòng không làm tệp nhỏ lại (`auto_vacuum` là 0) |
| Chạy lại phòng khám, khoảng 40 triệu token | Làm sau mục 1–3 | Bỏ. Một lượt của một bài không tách được may rủi khỏi tiến bộ. Thay bằng bài nhỏ có đối chứng |
| Góp ý ngoài phạm vi, trạng thái suy từ nhật ký, bộ test chậm | Làm riêng | Để lại, sửa khi chạm tới phần mã đó |

**Vấn đề mà danh sách đầu bỏ sót:**

- *Các phần chạy nối tiếp không có lượt đánh giá tổng.* `_review_combined` chỉ chạy khi một phần được gộp lên việc mà nó chưa thấy. Mỗi người đánh giá lại được dặn chỉ xét phần của mình, nên yêu cầu mà trưởng nhóm không giao cho ai có thể tới tay chủ việc mà không ai báo.
- *Nhãn "chưa ai chạy test" chưa đủ.* Nó chỉ hiện khi không thể chạy, không hiện khi chạy được mà không ai chạy.
- *Chưa có đối chứng.* Chưa lượt thử nào so nhóm agent với một agent tự làm và tự chạy test.
- *Số đo của 6.19 còn yếu.* Mỗi trường hợp có 1–3 lượt, đều lấy từ VF-37, và người viết mã tự gán nhãn. "38 triệu token" gồm phần lớn token đọc từ bộ nhớ đệm, nên không phải chi phí.

**Thứ tự làm**, xếp theo tác dụng lên chất lượng kết quả:

| Bước | Việc | Kiểm tra bằng |
| --- | --- | --- |
| 1 | Commit phần đang có trên máy, khi trọn bộ test xong. `work_review.py` chưa được git theo dõi | `git status` sạch |
| 2 | Đánh giá tổng mỗi khi gộp từ hai phần trở lên. Nhãn "chưa ai chạy test" dựa vào việc đã chạy hay chưa | test: hai phần nối tiếp và một yêu cầu không ai nhận |
| 3 | Áp dụng câu chữ chia việc đã đo cho `propose_work` | bốn yêu cầu muốn chia, ba yêu cầu nhỏ, chỉ xét hành động đầu, gọi Terra thật |
| 4 | Dùng bộ chạy test đang có trên một dự án mẫu, bản cô lập, cài sẵn một test hỏng | nhật ký có lượt test hỏng, lượt sửa, rồi `success` |
| 5 | Máy chủ tự chạy test sau mỗi lượt làm, thêm kiểm tra mở trang cho phần giao diện. Có thiết kế và duyệt riêng, vì liên quan quyền chạy mã | bản đầu của VF-81 phải bị báo lỗi mà không gọi model |
| 6 | Bài nhỏ ba phần, một phần cần tệp nó không được sửa. Chạy hai cách: nhóm agent, và một agent tự chạy test. Bật `delta` trên bản cô lập. Bộ chấm viết trước | so điểm và thời gian; không phần nào mất việc; đo dung lượng cơ sở dữ liệu |
| 7 | Cập nhật cổng 2026 sau khi sao lưu, rồi quyết định `delta` và dọn dữ liệu cũ | mở được hạng mục cũ; VF-85 chạy tiếp hoặc nhận được |

- Bước 5 đứng trước bước 6, để bài so sánh đo harness khi đã có khả năng chạy mã.
- `max_review_rounds`, `max_work_rounds` và `max_replans` vẫn giữ. Chúng dừng việc khi không còn tiến triển, không phải để tiết kiệm token.

### 6.4 Sửa lỗi phát hiện trong lúc đo

- Bộ test offline treo khi `.env` có `OPENAI_API_KEY`: `test_client_e2e.py` và `test_create_vassilflow_agent_live.py` coi khóa có mặt là được gọi model thật, và `test_client_e2e.py` gửi khóa đó tới endpoint mặc định của nhà cung cấp khác. Hai tệp giờ cần `VASSILFLOW_RUN_LIVE_TESTS=1`, chỉ nạp `.env` khi đã bật, và không gửi `OPENAI_API_KEY` khi chưa chỉ định `E2E_BASE_URL`.
- `test_subagent_timeout_config.py` hỏng theo thứ tự chạy: tra cứu subagent được quản lý gọi `get_app_config()`, có thể nạp lại `config.yaml` và ghi đè cấu hình subagent của test. Test giờ ghim cấu hình ứng dụng.
- Bộ test chạy trên máy phát triển dùng `config.yaml` thật và ghi vào `backend/.vassilflow` thật. Hậu quả: kết quả phụ thuộc cấu hình trên máy và phần còn sót của lần chạy trước (gây ra các lỗi cố định ở `test_client.py`, `test_support_bundle.py`, `test_memory_prescreen.py` và `blocking_io/test_subagent_registry_offloop.py`), và các lượt test đêm 21–22/12 đã để lại 21 luồng checkpoint thử trong `vassilflow.db` thật. Người dùng, hội thoại, lượt chạy và phiên bản schema trong DB không đổi. `tests/conftest.py` giờ cho cả phiên test một thư mục dữ liệu tạm và bỏ đường tìm ngược về `config.yaml` của repo, trừ khi `VASSILFLOW_RUN_LIVE_TESTS=1`. Bộ dò lời gọi mở SQLite và mở tệp để ghi còn tìm ra hai test dùng `sqlite_dir` mặc định (tính theo thư mục đang đứng) nên mở DB thật; đã trỏ sang thư mục tạm. Dữ liệu thử đã ghi vẫn còn, chờ người dùng quyết định xóa.
- `bundled-documentation.json` của frontend cũ hơn manifest của extension workflows; đã sinh lại bằng `scripts/sync_extension_documentation.py`.

