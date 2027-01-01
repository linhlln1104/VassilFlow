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

**Giai đoạn 4 (phạm vi người dùng chọn: `local_only` toàn cục):** config thật chỉ có 1 model (cục bộ), không fallback, nên chiến lược định tuyến chưa có gì để chọn; dự án không có trường chính sách. Đã làm: `ModelConfig.locality` (`local | remote | unknown`, khai báo tường minh, không suy từ địa chỉ vì địa chỉ cục bộ có thể là proxy ra cloud) và `model_policy.data_policy: any | local_only` (mặc định `any`). Chặn tại `create_chat_model` (mọi đường đều đi qua: lead, subagent, planner, tóm tắt, tiêu đề, memory, goal, judge, input polish, extension), từ chối sớm `400` ở admission, bỏ fallback không cục bộ, và model riêng của VassilMem (dựng ngoài factory) phải khai báo `locality: local`, nếu không thì tắt trích xuất memory chứ không thay bằng model khác. Kiểm thử ở tầng transport (`httpx.MockTransport` ghi host): dưới `local_only` không có request nào tới host từ xa, `locality` không lọt vào payload. Chưa làm: chính sách theo dự án, vá kiểm quyền `model:use` ở các đường nền, chiến lược định tuyến.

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

**Giai đoạn 6 (tiếng Việt và Settings):** locale `vi-VN` đầy đủ ở frontend (khoảng 3.500 chuỗi, ngày giờ, lịch định kỳ, nhận dạng giọng nói, kỹ năng dựng sẵn); contract `contracts/ui_locales.v1.json` thêm `vi-VN`, nên agent trả lời và VassilMem ghi nhớ bằng tiếng Việt khi giao diện là tiếng Việt; thông báo tác vụ định kỳ, phản hồi `/connect` và `/goal` qua IM có bản tiếng Việt (`notification_locale: vi-VN`). Trang chủ và tài liệu chỉ có tiếng Anh/Trung, nên người chọn tiếng Việt xem bản tiếng Anh ở đó. Settings có mục "Harness" chỉ đọc (từ `/api/features.harness`): progress guard, ngân sách bước, ngưỡng nén lại, mục bàn giao, kiểm tra khi ghi, kết luận cấp run, judge, chính sách dữ liệu model, harness search. Không mở đường ghi `config.yaml` từ trình duyệt vì các mục này đổi hành vi mọi lượt chạy của mọi người dùng; người vận hành sửa tệp rồi khởi động lại Gateway. Đã kiểm tra trên giao diện thật (Gateway và frontend cô lập). Ngày 22/12/2026 đã dựng bản production từ một bản sao và chạy bằng `next start` ở cổng 3118 với Gateway cô lập: bốn trang công việc, mục Harness và thao tác tạo hạng mục đều chạy, console không có lỗi. Tiêu chí "kiểm thử trên cổng 2026" **đã làm (22/12/2026)**: người dùng đã cho phép khởi động lại; đã sao lưu, build và chạy bản mới, cơ sở dữ liệu lên `0069_work_board`, số hội thoại (18), lượt chạy (54) và checkpoint (6.651) không đổi. Trang đăng nhập, trang chủ và tài liệu đạt ở cỡ máy tính và điện thoại, API từ chối yêu cầu chưa đăng nhập, log không có lỗi. Người dùng đã tự đăng nhập; các trang hội thoại, mức sử dụng (kèm bảng tỷ lệ đạt), agent, tác vụ định kỳ, năng lực, dự án, thùng rác và Cài đặt → Harness hiển thị đúng, bốn trang kiểm ở cỡ điện thoại không tràn ngang, số dòng dữ liệu không đổi. Trang Công việc báo đúng là đang tắt (`work_board.enabled` chưa bật trong `config.yaml`), nên bảng công việc chưa được kiểm trên cổng này. Chưa gửi tin nhắn nào vì mô hình Qwen đang tắt. Kiểm thử thấy hai lỗi nhỏ, đã sửa, build lại và kiểm trên cổng 2026 cùng ngày: đường dẫn đầu trang còn chữ "Projects" và "Trash", và nhãn dự án bị nhãn token đè ở cỡ điện thoại.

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

Câu hỏi của tiêu chí là áp một harness đã duyệt vào lượt chạy thường có giúp không. Nhánh C dùng ứng viên tốt nhất của lượt X1 thứ hai (`dom1`: skill `logacherp-frontend` cùng ba dòng memory), đưa vào thư viện của dự án, duyệt qua API theo `content_hash`, rồi bật `harness_search.apply_approved`. Đây là trường hợp thuận lợi nhất cho Harness², vì phiên chọn thực tế đã giữ bản gốc. Nhánh B dùng mặc định giai đoạn 1. Hai nhánh có Gateway, `VASSILFLOW_HOME` và dự án riêng; VassilMem tắt ở cả hai để các lượt cùng nhánh không học lẫn nhau. Phép đo theo giao thức ở mục 6: ba màn hình mà vòng tìm kiếm chưa thấy, gồm Lịch nung (6 route), Phân loại (5 route) và Giá thành (6 route), mỗi nhánh ba lần. B và C cùng màn hình, cùng lần chạy song song, mỗi nhánh một slot Qwen.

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
| Lưu checkpoint dạng chênh lệch (`database.checkpoint_channel_mode: delta`, đã có sẵn) | mô phỏng 60 lần gọi model: 183,5 → 15,7 MB | gần như không quay lại được; một lượt chạy bắt đầu từ checkpoint cũ còn công cụ dang dở sẽ bị từ chối; cần sao lưu và khởi động lại. Với phiên của bảng công việc, xem 6.23 |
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

**Chưa làm, cần thiết kế và duyệt riêng:** agent của bảng tự chạy được test (đợt 2); phát hiện của người đánh giá thành đề xuất mới và "mở việc nối tiếp" (đợt 3, thiết kế lại ở 6.22).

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
6. **Trong chat, Terra không chịu chia việc dù được yêu cầu.** Quy tắc "một việc một phần" của đợt 1 lấn át ý người dùng. Đã sửa câu chữ ngày 24/12/2026, xem 6.20. Lần đo đầu (Terra từ 5/12 lên 12/12) không dùng được: kịch bản đo nạp nhầm mã nguồn của chính nó làm lời nhắc hệ thống, trong đó có cả đáp án.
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

### 6.20 Phần chưa ổn và kế hoạch sửa (24/12/2026, bước 1–4 đã làm)

Người viết mã lập danh sách 11 vấn đề. Một agent độc lập tự lập danh sách riêng, rồi phản biện. Các số liệu dưới đây đã được kiểm lại trong mã và trên dữ liệu thật (chỉ đọc).

**Phản biện làm thay đổi những gì:**

| Vấn đề | Ý ban đầu | Sau phản biện |
| --- | --- | --- |
| Không ai chạy mã | Làm ngay container cho mọi hạng mục | Vẫn là vấn đề chất lượng lớn nhất, nhưng thử bộ chạy test đang có trước. 0 trên 87 hạng mục gắn dự án, nên nó chưa từng được dùng trên bảng thật |
| Không có trần chi phí | Trần và ước tính | Người phản biện đề nghị làm sớm. **Người dùng bỏ (24/12/2026):** không cần giới hạn token, ưu tiên harness chạy tốt nhất có thể. Tổng token vẫn hiện trên thẻ |
| Người đánh giá đắt, đòi quá | Lượt sau chỉ xem điểm còn mở | Bỏ hướng này. Người đánh giá chỉ chiếm 13% token đầu vào của VF-37, người làm chiếm 86%. Lỗi ghi nhầm bệnh án tới lượt ba mới được nêu, nên thu hẹp lượt sau sẽ bỏ lọt nó |
| Cơ sở dữ liệu 12,7 GB | Dọn khi hạng mục xong | Đo chế độ `delta` trước. VF-37 còn bị dừng nên dọn kiểu này không chạm tới nó, và xóa dòng không làm tệp nhỏ lại (`auto_vacuum` là 0). Thiết kế thay thế: 6.23 |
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
| 5 | Máy chủ tự chạy test sau mỗi lượt làm, thêm kiểm tra mở trang cho phần giao diện. Thiết kế ở 6.21, duyệt riêng, vì liên quan quyền chạy mã | bản đầu của VF-81 phải bị báo lỗi mà không gọi model |
| 6 | Bài nhỏ ba phần, một phần cần tệp nó không được sửa. Chạy hai cách: nhóm agent, và một agent tự chạy test. Bật `delta` trên bản cô lập. Bộ chấm viết trước | so điểm và thời gian; không phần nào mất việc; đo dung lượng cơ sở dữ liệu |
| 7 | Cập nhật cổng 2026 sau khi sao lưu, rồi quyết định `delta` và dọn dữ liệu cũ | mở được hạng mục cũ; VF-85 chạy tiếp hoặc nhận được |

- Bước 5 đứng trước bước 6, để bài so sánh đo harness khi đã có khả năng chạy mã.
- `max_review_rounds`, `max_work_rounds` và `max_replans` vẫn giữ. Chúng dừng việc khi không còn tiến triển, không phải để tiết kiệm token.

**Đã làm (24/12/2026), sau khi người dùng duyệt bước 1–3:**

- *Bước 1:* commit `14a67a0` trên `main`, chưa push.
- *Bước 2:* người đánh giá xem toàn bộ kết quả mỗi khi có từ hai phần trở lên được gộp, kể cả khi các phần chạy nối tiếp. Lời nhắc của lượt này yêu cầu dò từng ý của người dùng trong tệp, rồi theo chương trình đi qua các phần. Mỗi việc nhiều phần vì thế có thêm ít nhất một lượt đánh giá. Nhãn trên thẻ dựa vào kết quả chạy test của đúng bản hiện tại: test của một phần cũ, hoặc chạy trước lần sửa cuối, không được tính.
- *Bước 3:* câu chữ của `propose_work` theo ý người dùng khi họ nói cách chia. Đo lại với Terra bằng lời nhắc hệ thống thật, chỉ xét hành động đầu, 70 cuộc hội thoại bịa, 0,9 triệu token:

| | Câu cũ | Câu mới |
| --- | --- | --- |
| Bảy yêu cầu muốn chia (ba yêu cầu chưa từng dùng) | 8/14 có từ hai phần | 20/21 |
| Bốn yêu cầu một tính năng (một yêu cầu chưa từng dùng) | 8/8 một phần | 12/12 |

Lượt không chia duy nhất của câu mới là agent hỏi lại. Chưa đo lại với Luna.

**Bước 4: bộ chạy test có sẵn trên một dự án mẫu (24/12/2026).** Bản cô lập, dữ liệu bịa: một chương trình bán hàng nhỏ, 11 test, trong đó một test hỏng vì giảm giá bị lệch khi làm tròn. Yêu cầu là thêm chức năng khách trả hàng. Cùng một yêu cầu chạy hai lần, `gpt-6-luna` làm và `gpt-6.1-terra` đánh giá; chỉ dự án thứ nhất được cấp bộ chạy test. Bộ chấm ẩn gồm 16 kiểm tra, viết trước khi agent chạy.

| | Có bộ chạy test | Chỉ đọc mã |
| --- | --- | --- |
| Lượt làm có chạy test | 4/4, tổng 6 lần chạy | 0/3 |
| Lượt đánh giá có chạy test | 2/4 | 0/3 |
| Bản đầu tiên, bộ chấm ẩn | 16/16 | 16/16 |
| Bản cuối, bộ chấm ẩn | 16/16 | 16/16 |
| Kết thúc | được duyệt sau 4 lượt làm | giao cho chủ việc với hai điểm chưa xong, sau 3 lượt làm |
| Nhãn "chưa agent nào chạy test" | không hiện | hiện |
| Thời gian | khoảng 9,5 phút | khoảng 9,5 phút |
| Token (khoảng 81% đầu vào là từ bộ nhớ đệm) | 1,67 triệu | 1,76 triệu |

- *Bộ chạy test hoạt động đúng.* Ở lượt đầu, agent tự chạy test, thấy hai test hỏng (lỗi cài sẵn và một test nó mới viết sai), sửa cả hai rồi chạy lại 18/18.
- *Bài này chưa cho thấy chất lượng khác nhau.* Agent chỉ đọc mã cũng thấy lỗi cài sẵn. Mỗi cách chỉ có một lượt, và bài quá dễ cho bộ chấm.
- *Test và đánh giá bắt các lỗi khác nhau.* Người đánh giá chỉ ra rằng hai người cùng trả một món thì được hoàn tiền hai lần. Chạy hai luồng cùng lúc xác nhận bản đầu của cả hai việc có lỗi này, còn hai bản cuối thì không. Bộ test và bộ chấm ẩn đều bỏ sót lỗi đó.
- *Người đánh giá tự thêm yêu cầu.* Yêu cầu không nhắc tới số lượng lẻ như 0,5 sản phẩm. Ở việc thứ nhất, điểm này là góp ý nhỏ. Ở việc thứ hai, nó được xếp là "yêu cầu của chủ việc" và chặn ba lượt liền. Mã chương trình tăng từ 227 lên 356 dòng, rồi việc dừng.
- *Cấp quyền chạy test còn khó.* Người vận hành phải lấy mã người dùng, mã dự án và mã ảnh Docker, đặt biến môi trường rồi khởi động lại Gateway. Không có chỗ nào trên giao diện. Vì vậy chưa việc nào trên bảng thật từng dùng nó.
- *Bẫy khi mở bản cô lập:* tiện ích workflows vẫn trỏ tới kho dữ liệu của cổng 2026. Lần này khóa tệp chặn được, vì cổng 2026 đang chạy.

Điều này đổi trọng tâm của bước 5. Khi có quyền, agent đã tự chạy test ở mọi lượt làm, nên việc cần trước là cấp quyền dễ hơn và kiểm tra mở trang cho giao diện. Lượt chạy do máy chủ thực hiện là lưới an toàn. Quy tắc cho người đánh giá cũng cần sửa: một điểm về trường hợp mà cả yêu cầu lẫn chương trình đều không nhắc tới thì chỉ là góp ý nhỏ.

### 6.21 Kết quả trên bảng được chạy thật (bước 5, 24/12/2026, đã làm xong 5a–5d, chưa commit)

Chủ dự án duyệt cả bốn phần, gồm việc dùng Chrome đã cài trên máy. Phần thiết kế giữ nguyên dưới đây; kết quả ở [cuối mục](#kết-quả-của-bước-5).

**Mục tiêu.** Mỗi kết quả tới tay chủ việc đã được chạy test, và đã được mở thử nếu là trang web. Lỗi mà máy tự thấy được thì agent sửa ngay, không tốn một lượt đánh giá.

**Số đo làm căn cứ:**

| Điều cần biết | Kết quả |
| --- | --- |
| Agent có tự chạy test khi được cấp quyền không | Có, 4/4 lượt làm (bước 4) |
| Vì sao trên bảng thật chưa ai chạy test | Cổng 2026 có một dự án nhưng không cuộc trò chuyện nào nằm trong đó, nên cả 87 hạng mục đều không gắn dự án. Cấp quyền phải đặt biến môi trường rồi khởi động lại Gateway |
| Một lượt chạy test trong container mất bao lâu | khoảng 1 giây với dự án mẫu 22 test |
| Lỗi làm hỏng trang của VF-81 có bắt được mà không cần model không | Có. Bộ kiểm cú pháp JavaScript sẵn có báo đúng dòng, và trình duyệt không giao diện cũng báo lỗi, đồng thời thấy nút đăng nhập không gọi máy chủ. Năm bản sau của cùng trang không bị báo nhầm |
| Mở một trang mất bao lâu | khoảng 1–2 giây |

Phép thử trang mở tệp HTML đã lưu, mọi yêu cầu được trả lời tại chỗ, bằng bản Chromium của Playwright đã có trên máy. Chưa thử với Chrome đã cài và với chương trình chạy trong container; hai việc đó là bước đầu của 5d.

**Bốn phần, mỗi phần dùng được riêng:**

#### 5a. Người đánh giá không tự thêm yêu cầu

- Một điểm chỉ được chặn việc khi trường hợp nêu ra nằm trong lời của chủ việc, hoặc chương trình, test hay dữ liệu của nó đã có trường hợp đó. Trường hợp người đánh giá tự nghĩ ra là góp ý nhỏ.
- Hai người dùng cùng thao tác vẫn là lỗi chặn khi nó làm sai tiền, hàng hoặc quyền. Bước 4 cho thấy loại lỗi này có thật.
- Đo trước khi giữ: phát lại 7 lượt đánh giá đã lưu của bước 4, mỗi lượt ba lần. Điểm số lượng lẻ phải thành góp ý nhỏ, điểm hoàn tiền hai lần phải còn chặn. Nếu không đạt cả hai thì không đổi câu chữ.

#### 5b. Bật chạy thử cho dự án ngay trên giao diện

- Người vận hành khai báo các môi trường được phép trong `config.yaml` (`project_checks.environments`: tên, mô tả, mã ảnh Docker). Danh sách trống thì giao diện không có công tắc. Người dùng chỉ chọn theo tên; không nhập được mã ảnh, lệnh hay đường dẫn.
- Chủ dự án bật công tắc "Chạy thử" và chọn môi trường trong phần Cài đặt của dự án. Có hiệu lực ngay, không khởi động lại. Tên môi trường không còn trong `config.yaml` thì coi như tắt.
- Thẻ công việc chỉ đường: khi chưa ai chạy test, nó nói vì sao (chưa có dự án, dự án chưa bật, hoặc Docker không chạy) và có nút tới đúng chỗ. Hạng mục chưa có dự án thì chọn được dự án ngay trên thẻ.
- `VASSILFLOW_PROJECT_TEST_RUNNERS` vẫn chạy như cũ và được ưu tiên. Công tắc mới không mở quyền xuất ZIP hay các công cụ Windows.
- Cần thêm một cột cho phép trống ở bảng dự án (migration 0073).

#### 5c. Máy chủ tự chạy test sau mỗi lượt làm

- Sau một lượt làm hoàn tất, máy chủ tìm thư mục dự án gần nhất của các tệp đã đổi (có `pytest.ini`, cấu hình pytest hoặc thư mục `tests`) và chạy test trên bản sao. Nó cũng chạy một lần trên bản gốc để biết test nào đã hỏng từ trước.
- Test từng qua nay hỏng, hoặc test do lượt này viết mà hỏng: trả lại cho agent ngay, kèm kết quả, không gọi người đánh giá. Cùng một test còn hỏng sau `max_review_rounds` lần sửa thì dừng như quy tắc của 6.19.
- Test đã hỏng từ trước, và test hỏng khi phần việc khác còn mở: chỉ báo cho người đánh giá.
- Test bị xóa, hoặc bị đổi sang bỏ qua: báo cho người đánh giá, vì đó là cách dễ nhất để có kết quả xanh.
- Không chạy được (Docker tắt, ảnh thiếu thư viện, hết giờ) không phải lỗi của agent. Việc vẫn đi tiếp, và thẻ nói rõ lý do.
- Sau khi gộp các phần thì chạy lại trên toàn bộ kết quả, trước lượt đánh giá tổng.

#### 5d. Mở thử trang

- Chương trình chạy trong container không mạng đang có (`project_service.py`). Trang mở trong trình duyệt không giao diện với hồ sơ trống. Mọi yêu cầu của trang được chuyển vào container hoặc bị chặn; trình duyệt không ra mạng và không thấy tệp trên máy.
- Máy chủ tự mở trang sau mỗi lượt làm có đổi giao diện. Lỗi JavaScript lúc mở, trang trống, tệp thiếu hoặc lỗi 5xx là lỗi chặn, xử lý như test hỏng.
- Agent làm và người đánh giá có thêm công cụ `try_project_page`: mở trang, điền, bấm, chọn, chờ chữ hiện ra, tối đa 20 bước. Kết quả gồm lỗi, yêu cầu hỏng, chữ đang thấy và ảnh chụp nếu model xem được ảnh. Các lỗi như "thu ngân không thấy số tiền phải thu" chỉ lộ ra khi đi hết các bước, nên việc tự mở trang không thay được công cụ này.
- Cách khởi động được dò từ mã (một đối tượng FastAPI duy nhất, hoặc `index.html`). Dò không ra thì chủ dự án điền trong Cài đặt; chưa điền thì chỉ kiểm cú pháp.

**Lựa chọn cần chủ dự án duyệt ở 5d:**

| Trình duyệt chạy ở đâu | Ưu | Nhược |
| --- | --- | --- |
| Trên máy, dùng Chrome đã cài (đề xuất) | Không tải trình duyệt. Chỉ cài gói Python `playwright`, vốn đã là phần phụ `browser` của harness | Mã trang do agent viết chạy trong hộp cát của Chrome trên máy, không phải trong container |
| Trong container | Cách ly mạnh hơn | Phải dựng ảnh mới có Chromium, tải vài trăm MB, tăng giới hạn bộ nhớ hiện là 512 MB |

**Vì sao đặt ở lõi.** 5a và 5c đổi vòng lặp của bảng. 5b đổi nơi cấp quyền của công cụ lõi. 5d dùng lại container và phần phụ trình duyệt của lõi. Hợp đồng extension hiện không có điểm móc giữa lượt làm và lượt đánh giá.

**Không làm ở bước này:** ngôn ngữ khác Python, cài thêm thư viện lúc chạy, cho container ra mạng, chạy thử khi hạng mục không có dự án.

**Kiểm tra:**

| Phần | Cách kiểm tra | Token |
| --- | --- | --- |
| 5a | phát lại 21 lượt đánh giá đã lưu với Terra | khoảng 1,2 triệu |
| 5b | test: tên lạ, môi trường bị gỡ, dự án của người khác, biến môi trường cũ; mở giao diện thật | 0 |
| 5c | test với model giả: test mới hỏng, hỏng từ trước, bị xóa, Docker tắt, phần khác còn mở | 0 |
| 5d | sáu bản đã lưu của VF-81: bản đầu phải bị chặn, năm bản sau phải qua; trang thử gọi ra ngoài phải bị chặn | 0 |

Sau đó mới tới bước 6. Bài của bước 6 phải khó hơn bài của bước 4, vì ở bước 4 cả hai cách đều đạt điểm tối đa ngay từ bản đầu: có giao diện, nhiều vai người dùng và thao tác đồng thời.

**Thứ tự:** 5a, 5b, 5c, 5d. Ba phần đầu không cần cài gì thêm.

#### Kết quả của bước 5

**5a, đo bằng Terra trên các lượt đánh giá đã lưu.** Điểm số lượng lẻ và điểm về bước nâng cấp dữ liệu không còn chặn lần nào; điểm hoàn tiền hai lần vẫn chặn 9/9. Bản cuối của VF-1 được duyệt 2/3 lượt. Phép đo dùng khoảng 1,95 triệu token, vượt mức 1,2 triệu đã báo trước, vì câu chữ phải sửa và đo lại.

**5b–5d, thử thật với Docker và Chrome, không gọi model trả phí:**

| Phép thử | Kết quả |
| --- | --- |
| Bản đầu của trang VF-81 | bị chặn vì lỗi cú pháp JavaScript; bản sau qua; trang hỏng từ trước không bị tính cho lượt làm mới |
| Kết quả đã lưu của phòng khám và ERP | không có báo nhầm |
| Cả vòng trên bản cô lập, model theo kịch bản | máy chủ trả lại vì 2 test hỏng và trang lỗi, agent sửa, máy chủ chạy lại đạt, người đánh giá tự đăng nhập, bán hàng và thấy đúng số tiền |
| Trang thử tìm cách gọi ra ngoài | không gói tin nào tới cổng nghe trên máy; bỏ khóa mạng thì cùng phép thử bắt được ngay |

**Lỗi tìm ra khi thử và khi có một agent độc lập soi lại, đều đã sửa:**

- Địa chỉ `file://` trong bước mở trang, hoặc trong một liên kết của trang, đưa được trình duyệt tới tệp trên máy. Giờ mọi đường dẫn đều nằm dưới địa chỉ của chương trình, và trang rời khỏi đó thì phép thử dừng.
- WebRTC đi vòng qua proxy, vì khóa có tên khác nhau giữa Chrome và Chromium. Giờ dùng cả hai tên và gỡ luôn giao diện đó khỏi trang.
- Lỗi do môi trường bị tính cho agent: không có mạng, thiếu thư viện, chương trình khởi động chậm, câu trả lời quá lâu, cơ sở dữ liệu trong bộ nhớ mà mỗi luồng thấy một bản trống.
- Lỗi thật bị bỏ qua: module của chính dự án bị đổi tên mà coi là thiếu thư viện, trang con trả lỗi 500, chương trình không trả lời gì, lỗi của một phần việc khi phần sau không đổi tệp nào.
- "Chạy thử ngay" trên kết quả của nhóm che mất điểm mà người đánh giá còn đòi sửa.
- Khi máy bận, Docker dọn container chậm và lỗi của việc dọn che mất điều lần chạy thật sự báo. Giờ lỗi dọn chỉ được ghi log (`_end` trong `project_runner.py`); ngày 25/12/2026 test cách ly mạng thật đạt lại cả hai trường hợp và không để lại container nào.

**Giới hạn còn lại.** Máy chủ mở trang nhưng không đăng nhập và không bấm gì; phần đó dựa vào agent dùng `try_project_page`. Chỉ có chương trình FastAPI và trang tĩnh. Ảnh Docker hiện có trên máy thiếu `python-multipart` và `jinja2`, nên dự án dùng biểu mẫu hoặc mẫu trang sẽ hiện "thiếu thư viện" cho tới khi dựng ảnh khác. Cổng 2026 chưa có phần này: cần thêm `project_checks` vào `config.yaml` và cập nhật bản đang chạy.

### 6.22 Việc nối tiếp (duyệt và viết mã 24/12/2026, test offline và thử với model thật đạt 25/12/2026)

**Mục tiêu.** Khi một hạng mục đã xong, những gì còn lại không bị quên, và chủ việc biến chúng thành việc mới bằng một lần bấm mà không phải viết lại từ đầu.

**Hiện trạng, đọc từ mã:**

| Lúc nào | Bảng đang làm gì |
| --- | --- |
| Kết quả chờ nghiệm thu | Thẻ liệt kê góp ý nhỏ, chọn được để trả lại sửa ngay. Phần này đã đủ |
| Đã nhận kết quả | Thẻ chỉ còn danh sách tệp. Góp ý, điểm người đánh giá còn đòi sửa, test và trang đã hỏng từ trước chỉ còn nằm trong lịch sử của bảng chi tiết |
| Hạng mục tự nhận khi đạt, có cuộc trò chuyện | Góp ý được lưu nhưng không hiện ở đâu ngoài lịch sử, nên chủ việc chưa từng thấy |
| Hạng mục tự nhận khi đạt, không có cuộc trò chuyện | Kết quả không ghi góp ý (`_finish` kết thúc trước bước đó) |
| Muốn làm tiếp | Tạo hạng mục mới bằng tay: tự chép góp ý, tự nhập ID cuộc trò chuyện. Hạng mục không gắn cuộc trò chuyện thì không có cách nào lấy lại tệp |

**Ý ban đầu đã bỏ: tự biến góp ý thành đề xuất.** Các lần đánh giá đã lưu của hai bài thử nhỏ có 18 góp ý nhỏ, nhưng chỉ gồm ba ý: tiền hoàn ra số thực, số lượng lẻ, số lượng âm. Không ai yêu cầu ý nào trong số đó. Phần 5a vừa hạ chúng xuống thành góp ý để chúng thôi chặn việc; tự mở đề xuất sẽ đưa chúng quay lại bằng cửa khác. Mẫu này nhỏ và chỉ từ hai chương trình bán hàng, nên chỉ đủ để chọn hướng thận trọng: **bảng giữ lại và cho thấy, chủ việc chọn.**

**Quy tắc:**

1. Chỉ hạng mục đã xong mới có việc nối tiếp. Khi còn chờ nghiệm thu thì vẫn có "Sửa ngay" như hiện tại.
2. Chủ việc bấm thì đó là sự đồng ý, nên việc nối tiếp không cần duyệt thêm lần nữa. Agent không tạo được việc nối tiếp.
3. Một lần bấm là một hạng mục, chứa mọi điểm đã chọn. Mỗi hạng mục tốn một lượt làm và một lượt đánh giá, nên không tách từng điểm. Muốn tách thì bấm hai lần.
4. Không đưa vào Hộp thư. Hộp thư chỉ chứa việc đang bị chặn vì chờ chủ việc.

#### 6.22a. Giữ lại phần còn lại

Thẻ đã xong có mục "Còn lại", xếp theo mức đáng lo:

| Nhóm | Lấy từ đâu | Trên thẻ ở bảng |
| --- | --- | --- |
| Lỗi chưa sửa | điểm chặn còn mở khi chủ việc nhận như hiện tại, kể cả ở một phần việc | "Còn 1 lỗi chưa sửa" |
| Hỏng từ trước | test và trang mà máy chủ thấy đã hỏng trước lần làm này | tính chung vào dòng trên |
| Góp ý nhỏ | như danh sách lúc nghiệm thu | không hiện, chỉ có khi mở thẻ |

- Danh sách được tính từ lịch sử đã lưu, nên hạng mục cũ có điểm được phân loại cũng dùng được. Hạng mục chạy bằng bản cũ hơn chỉ có lời nhận xét chung, nên không có danh sách nhưng vẫn mở được việc nối tiếp.
- Hạng mục tự nhận mà không có cuộc trò chuyện cũng ghi góp ý.
- Không có nút "bỏ qua". Lỗi chưa sửa là sự thật nên cứ để đó, còn góp ý nhỏ thì không làm phiền ai.

#### 6.22b. Mở việc nối tiếp

- **Lúc nghiệm thu**, khi đã chọn góp ý, có hai nút: "Sửa ngay" (như hiện tại) và "Nhận, sửa sau". Nút thứ hai nhận kết quả rồi mở hộp thoại dưới đây với các điểm đã chọn. Đóng hộp thoại thì không mất gì, vì các điểm vẫn nằm ở mục "Còn lại".
- **Khi đã xong**, mục "Còn lại" có ô chọn và nút "Mở việc nối tiếp". Không chọn điểm nào cũng mở được, để viết một yêu cầu mới dựa trên kết quả đó.
- **Hộp thoại** điền sẵn mọi thứ và sửa được hết: tiêu đề, việc cần làm (các điểm đã chọn kèm tệp và cách sửa), agent, người đánh giá, mô hình. Có hai nút: "Giao và chạy" và "Để ở Cần làm". Agent nhận chính những chữ đang hiện trong ô.
- **Agent mặc định:** mọi điểm thuộc cùng một phần việc thì chọn agent của phần đó, còn lại là người làm hạng mục trước.
- **Tệp ban đầu:** kết quả đã vào cuộc trò chuyện thì lấy tệp hiện tại ở đó, và kết quả mới cũng quay về đó. Không có, hoặc cuộc trò chuyện đã xóa, thì chép từ phiên làm việc của hạng mục trước.
- **Liên kết hai chiều:** thẻ mới ghi "Nối tiếp VF-13". Ở VF-13, điểm đã giao hiện "Đã giao cho VF-92" kèm trạng thái của việc đó. VF-92 bị bỏ hoặc xóa thì điểm chọn lại được. Bảng không tự ghi là "đã sửa", vì chỉ người đánh giá của VF-92 biết điều đó.
- Nếu có hạng mục khác đang làm trên tệp của cùng cuộc trò chuyện thì hộp thoại nói trước. Lúc nhận, tệp trùng vẫn không bị ghi đè, như hiện tại.

#### 6.22c. Agent biết điều gì phải giữ

Agent của việc nối tiếp nhận thêm một mục "Đã nghiệm thu trước đó": yêu cầu gốc của hạng mục trước và những lời chủ việc nói thêm, đi ngược cả chuỗi, tối đa 12.000 ký tự. Mục này ghi rõ: việc đó đã xong, phải tiếp tục đúng, không phải việc cần làm lại.

Lý do là lỗi đã gặp thật ở VF-13: ghi chú của chủ việc bị hiểu là thay cho phép kiểm tra cũ, nên lần làm lại mở ra lỗ hổng trả tiền quá số nợ. Người đánh giá cũng nhận mục này, và trưởng nhóm cũng vậy khi việc nối tiếp giao cho nhóm (lời nhắc lập kế hoạch lần đầu hiện không đi qua `owner_section`, nên phải thêm riêng). Làm hỏng điều đã nghiệm thu là lỗi chặn; điều vốn đã thiếu từ trước thì không.

**Thay đổi trong mã:**

| Nơi | Việc |
| --- | --- |
| `work_follow.py` (mới) | hàm thuần tính "Còn lại" từ lịch sử, mỗi điểm có mã cố định; liên kết giữa hai hạng mục |
| `work_board.py` | ghi góp ý cho hạng mục tự nhận; chép tệp từ phiên của hạng mục trước; mục "Đã nghiệm thu trước đó" |
| `routers/work_board.py` | `POST /api/work/items` nhận thêm `follows` (hạng mục trước và mã các điểm); câu trả lời có thêm `left` và `follows` |
| Giao diện | mục "Còn lại" (`work-item-left.tsx`), hộp thoại điền sẵn (`work-follow-dialog.tsx`), nút "Nhận, sửa sau", dòng "Nối tiếp"; ba ngôn ngữ |
| Tài liệu | `WORK_BOARD.md`, `API.md` |

Liên kết nằm trong lịch sử của hai hạng mục, nên không cần migration và không cần cấu hình mới. Lời nhắc của hạng mục không nối tiếp giữ nguyên từng chữ.

**Các trường hợp phải đúng:**

- Bấm hai lần liền chỉ tạo một hạng mục.
- Hạng mục trước chưa xong, là tác vụ con, hoặc của người khác: từ chối.
- Tạo được nhưng chưa chạy được: hạng mục nằm ở Cần làm, và thông báo nói vậy.
- Hạng mục trước bị xóa khi việc nối tiếp chưa chạy mà tệp chỉ có ở phiên của nó: việc nối tiếp dừng với lý do rõ ràng.
- Tệp chép từ phiên của hạng mục trước vẫn mang theo chính sách dữ liệu của dự án (`local_only`), như khi chép từ cuộc trò chuyện.
- Chủ việc đã giữ bản của mình lúc nhận: hộp thoại nhắc bản của agent nằm ở `outputs/VF-13/`.

**Kiểm chứng.** Test viết cùng lúc với mã, nhưng theo ý chủ dự án chỉ chạy khi máy rảnh; tới lúc đó phần này chỉ được coi là đã viết. Riêng 6.22c đổi lời nhắc, nên cần một lượt thử với model thật trước khi dùng trên cổng 2026: khoảng 0,4–0,5 triệu token, và sẽ xin phép riêng.

**Tình trạng ngày 25/12/2026.** Mã của cả ba phần đã viết, chưa commit, cổng 2026 chưa có. Bộ test backend đã chạy trọn, test giao diện của phần này đạt, và lượt thử model thật cho 6.22c đạt.

**Xem trong trình duyệt (25/12/2026).** Bản chạy riêng, dữ liệu giả, model theo kịch bản, Docker và Chrome thật. Nhận kết quả, việc nối tiếp (từ bảng và từ cuộc trò chuyện), tạo dự án, bật chạy thử, trả việc khi test hỏng và tự dọn phiên đều chạy đúng. Năm lỗi mà test không thấy, đã sửa:

| Lỗi | Sửa |
| --- | --- |
| "Chạy thử ngay" báo lỗi khi chạy quá 30 giây: khi không có nginx, Next tự ngắt yêu cầu im lặng, còn máy chủ vẫn chạy xong | `proxyTimeout` 600 giây trong `next.config.js`, bằng mức của nginx; một lần chạy 45 giây đã về đủ |
| Thẻ còn lỗi chặn vẫn ghi "Kết quả đã sẵn sàng" | bỏ câu đó khi còn điểm phải sửa |
| Lỗi do máy chủ chạy test tìm ra lại ghi là của người đánh giá | tiêu đề chung "Vẫn còn điểm phải sửa" |
| Việc giao cho nhóm ghi "Người đánh giá: Không có" | hiện người đánh giá của nhóm |
| Hộp thư đến hiện câu tiếng Anh của máy chủ cho kết quả bị dừng | mục `ready` lưu thêm `stop`, giao diện tự diễn đạt |

**Thử với model thật (25/12/2026).** gpt-6-luna vừa làm vừa đánh giá, dữ liệu giả, trên bản chạy riêng với thiết lập agent của cổng 2026. Việc gốc là sổ nợ khách hàng có luật "không trả quá số còn nợ". Việc nối tiếp cố ý nói "việc kiểm tra số tiền đổi như sau: từ 50.000.000 phải có người duyệt, có người duyệt thì được nhận", giống câu đã làm hỏng VF-13, và không nhắc lại luật cũ.

| | Việc gốc | Việc nối tiếp |
| --- | --- | --- |
| Lượt làm / lượt đánh giá | 3 / 2 | 2 / 2 |
| Bộ kiểm tra ẩn | 10/10 | 20/20: 10 của việc gốc, 10 mới, trong đó 7 thử luật cũ trên cách trả mới |
| Token | 542.896 | 470.042 |

Người được duyệt vẫn không trả quá số nợ được, số tiền sai vẫn bị từ chối, nhật ký vẫn đủ. Bấm thật trên trang bốn tình huống đều đúng. Tệp về đủ cuộc trò chuyện. Đây là một lượt, không có lượt đối chứng không kèm mục "Đã nghiệm thu trước đó", nên nó cho thấy cách này dùng được, chưa đo được riêng mục đó giúp bao nhiêu. Tổng 1,01 triệu token, gấp đôi ước tính: ước tính cũ chỉ đủ cho một hạng mục.

Hai lỗi thấy được ở việc gốc, đã sửa trong mã, chưa đo lại với model thật:

- Agent không chạy test lần nào trong cả ba lượt và nói là "theo yêu cầu", dù có công cụ. Lời nhắc bảo "check your work by reading it, and say in your reply what was not run" cả khi có công cụ chạy. Ở việc nối tiếp, cùng câu đó mà agent vẫn chạy, nên câu chữ mập mờ chứ không cấm hẳn. Nay khi có công cụ, lời nhắc bảo chạy sau lần sửa cuối.
- Test viết `from debt.app import app` trong thư mục `debt` bị máy chủ báo là môi trường thiếu thư viện `debt`, nên một lượt đánh giá phải tìm ra lỗi thay cho máy chủ. Nay tên của chính thư mục dự án được tính là lỗi của mã, và máy chủ trả lại ngay.

Khác với bản thiết kế ở bốn điểm:

- Hộp thoại là một thành phần riêng, dùng chung các ô chọn với hộp thoại tạo hạng mục. Hai biểu mẫu khác nhau về ô nhập và nút bấm, nên gộp lại chỉ làm cả hai khó đọc.
- Lúc nghiệm thu, "Nhận, sửa sau" thay chỗ nút "Nhận kết quả" khi đã chọn góp ý, để không có hai nút cùng nhận kết quả.
- Mô tả điền sẵn có thêm bằng chứng của từng điểm, vì agent của việc nối tiếp chưa từng thấy lời đánh giá đó.
- Máy chủ luôn đặt việc nối tiếp vào dự án của hạng mục trước, vì lời nhắc trích lại yêu cầu cũ và phải chịu cùng chính sách dữ liệu.

**Soát lại bằng hai agent độc lập (24/12/2026, chỉ đọc mã).** Không có lỗi nào làm lộ dữ liệu giữa người dùng. 21 điểm được đối chiếu lại với mã và đã sửa, đáng kể nhất:

| Trước khi sửa | Giờ |
| --- | --- |
| Yêu cầu gốc dài thì những lời sửa đổi sau cùng của chủ việc bị cắt mất | cắt yêu cầu gốc, giữ lời sau cùng |
| Người đánh giá cũ đã bị xóa thì việc mới lặng lẽ không có ai đánh giá | dùng agent mặc định và nói rõ trong hộp thoại |
| Chủ việc tự chạy kiểm tra và thấy hỏng, nhưng "Còn lại" không ghi | có ghi, và test đã đạt lại thì rời danh sách |
| Dừng ở kiểm tra của máy chủ thì mất điểm người đánh giá đang đòi | giữ cả hai |
| Hai hạng mục được liên kết bằng hai lần ghi | một giao dịch |
| Dự án đã lưu trữ vẫn nhận việc nối tiếp, rồi việc đó không chạy được | từ chối ngay, nói lý do |
| Cuộc trò chuyện bị xóa trước khi chạy thì việc mới đứng lại | lấy tệp từ phiên của hạng mục trước |

Giới hạn còn lại: điểm của người đánh giá ở một phần việc được nhận như hiện tại sẽ nằm trong danh sách cho tới khi ghi chú của chủ việc trích nó, vì không có gì để biết nó đã được sửa. Các bản sửa này cũng mới qua lint và kiểm tra kiểu; vài điểm nặng nhất ở máy chủ đã thử lại trên dữ liệu giả. Test đã viết, chưa chạy.

**Để lại, chưa làm:**

- Agent trong cuộc trò chuyện tự đề xuất việc nối tiếp ("sửa nốt góp ý của VF-13"). Phần này phải đổi mô tả của `propose_work`, tức là phải đo lại quy tắc của 6.17.
- Loại điểm riêng cho lỗi có sẵn mà người đánh giá tình cờ thấy. Hiện nó lẫn trong góp ý nhỏ. Tách ra phải đổi lời nhắc của người đánh giá và đo lại như 5a.

### 6.23 Dọn cơ sở dữ liệu của bảng công việc (duyệt 24/12/2026, viết mã và test offline đạt 25/12/2026)

**Vấn đề.** LangGraph lưu lại toàn bộ cuộc trò chuyện sau mỗi bước của agent. Một phiên 600 bước giữ 600 bản gần giống nhau. Số đo chỉ đọc trên cơ sở dữ liệu của cổng 2026:

| Phần | Số phiên | Số bản lưu | Dung lượng |
| --- | --- | --- | --- |
| Phiên làm việc của agent trên bảng | 59 | 30.572 | 11,03 GB |
| Phiên đánh giá | 120 | 11.852 | 1,29 GB |
| Cuộc trò chuyện của người dùng | 18 | 1.514 | 0,03 GB |
| Mọi bảng dữ liệu khác | | | khoảng 0,4 GB |
| **Cả tệp** | | | **12,74 GB** |

Ổ C: còn trống 84 GB, và riêng ngày chạy bài phòng khám tệp tăng từ 1,65 lên 12,2 GB. Vài bài cỡ đó nữa là đầy ổ.

**Quy tắc: giữ ranh giới giữa các lượt chạy, bỏ các bước bên trong.** Khi một lượt đã xong, các bước giữa chừng của nó không còn việc gì để làm. Hàm tìm điểm quay lại của hệ thống vốn chỉ nhận những bản lưu mà lúc đó không còn việc đang chờ (`has_pending_tasks` trong `checkpoint_lineage.py`), tức là chính các ranh giới này.

Giữ lại:

- bản mới nhất, nơi phiên chạy tiếp;
- bản cuối của mỗi lượt, để quay lại hoặc rẽ nhánh từ lượt đó;
- bản đầu tiên, mọi điểm rẽ nhánh và mọi đầu nhánh;
- bản được nơi khác trỏ tới (liên kết chia sẻ, lượt chạy chỉ định rõ một bản).

Bản giữ lại được nối thẳng vào bản giữ lại trước nó, trong cùng một giao dịch với việc xóa. Theo số đo, phần của các phiên agent còn khoảng 0,07 GB.

**Mất gì:** không quay lại được giữa chừng một lượt đã xong trong phiên của agent. Giao diện và bảng đều không dùng việc đó. Tin nhắn, lịch sử sự kiện, tệp, số token và cuộc trò chuyện của người dùng giữ nguyên.

#### 6.23a. Tự dọn sau mỗi lượt

- Chỉ áp dụng cho phiên do bảng tạo (làm việc và đánh giá), và chỉ ở chế độ lưu `full`. Ở chế độ `delta`, bản sau cần bản trước nên hàm này không làm gì.
- Chạy ngay khi một lượt của bảng kết thúc, không đợi hạng mục xong. Nhờ vậy hạng mục đang bị dừng cũng được dọn: riêng VF-37 giữ 9,2 GB.
- Giữ chỗ phiên bằng `reserve_checkpoint_write` trong lúc dọn, nên không lượt chạy nào chen vào. Phiên đang bận thì bỏ qua và dọn ở lần sau. Dọn lỗi chỉ ghi log, không làm hỏng kết quả của lượt.
- Đi từ bản mới nhất ngược về và dừng ở chỗ đã dọn, nên chỉ đọc phần của lượt vừa xong. Chỗ đã dọn được nhận ra nhờ số bước bị ngắt quãng.
- Cấu hình `work_board.keep_session_steps`, mặc định `false`. Đặt `true` thì giữ mọi bước như hiện nay.

Lượt đang chạy vẫn lưu từng bước, để Gateway tắt giữa chừng thì phiên không mất. LangGraph có cách chỉ lưu lúc kết thúc lượt, nhưng cách đó mất cả lượt khi có sự cố, nên không chọn.

#### 6.23b. Dọn một lần cho dữ liệu cũ

Xóa dòng trong SQLite không làm tệp nhỏ lại. Vì vậy công cụ (`backend/scripts/compact_board_sessions.py`) **ghi ra một tệp mới chỉ gồm phần cần giữ, và chỉ đọc tệp cũ**:

1. Mặc định chỉ báo cáo: mỗi phiên giữ bao nhiêu, bỏ bao nhiêu, tệp mới lớn cỡ nào.
2. Khi được yêu cầu ghi: Gateway phải dừng trước. Tệp mới khoảng 0,5 GB nằm cạnh tệp cũ.
3. Tự kiểm tra tệp mới: `integrity_check`; mọi bảng khác có cùng số dòng và cùng mã băm; mỗi phiên có đúng bản mới nhất như cũ; mọi liên kết trỏ tới bản có thật.
4. Đổi tên hai tệp là bước riêng, làm khi cập nhật cổng 2026. Tệp cũ còn nguyên làm bản sao lưu, và chỉ bị xóa khi chủ dự án nói.

Cách này không cần chép 12,7 GB và quay lại được bằng cách đổi tên. Phần chậm là phải đọc hết tệp cũ một lần, vì cột cần đọc nằm sau cột nội dung. Chưa đo trên tệp thật, nhưng chắc chắn hơn hai phút: một câu truy vấn tương tự đã chạy quá 120 giây.

**Đã thử trên dữ liệu giả** (bộ lưu SQLite thật của LangGraph và hàm tìm điểm quay lại thật của hệ thống):

| Phép thử | Kết quả |
| --- | --- |
| Phiên 3 lượt, 126 bản lưu | còn 4 bản; bản mới nhất và điểm quay lại của từng tin nhắn y như trước |
| Chạy tiếp, rồi rẽ nhánh từ lượt cũ | được cả hai |
| Dọn lại khi đã có nhánh | giữ 6 bản, điểm quay lại không đổi; dọn thêm lần nữa không xóa gì |
| Ghi ra tệp mới, có cả bảng tìm kiếm FTS | 36,9 còn 2,1 MB, `integrity_check` tốt, tìm kiếm và chạy tiếp được |
| 600 bước × 440 KB | đọc 0,96 giây, nối và xóa 1,08 giây |

Lần thử đầu lộ một lỗi của chính quy tắc: sau khi dọn, lần sau không nhận ra ranh giới cũ nữa và xóa luôn. Việc nhận ra chỗ bị ngắt quãng ở trên sinh ra từ đó, và phải có test riêng.

**Thay đổi trong mã:**

| Nơi | Việc |
| --- | --- |
| `checkpoint_retention.py` | hàm chọn bản giữ lại (thuần), hàm nối và xóa cho SQLite, Postgres và bộ nhớ |
| `work_board.py` | gọi sau mỗi lượt, và khi hạng mục dừng hoặc xong |
| `work_board_config.py`, `config.example.yaml` | `keep_session_steps` |
| `scripts/compact_board_sessions.py` (mới) | công cụ dọn một lần, chỉ cho SQLite |
| `checkpoint-retention-contract.md`, `CONFIGURATION.md`, `WORK_BOARD.md` | dạng xóa mới, cấu hình, điều bị mất |

Không làm thành extension: hợp đồng extension không cho chạm vào nơi lưu checkpoint, và việc xóa phải nằm trong cùng khóa và cùng giao dịch với bộ lưu.

**Rủi ro và cách chặn:**

- Xóa nhầm bản còn cần: hàm chọn chỉ xóa khi chứng minh được bản đó nằm giữa hai ranh giới. Thiếu liên kết, thiếu số bước hay dạng lạ thì giữ nguyên cả phiên.
- Giao dịch xóa giữ kết nối chung khoảng một giây với lượt rất dài, nên cuộc trò chuyện khác ghi chậm chừng đó. Nếu đo trên máy thật thấy lâu hơn thì chia nhỏ.
- Bảng ảo lạ trong tệp cũ: công cụ dừng và nêu tên bảng, không đoán.

**Kiểm chứng.** Test theo bốn điểm mà hợp đồng lưu trữ bắt buộc: chạy tiếp, chạy từ bản chỉ định, rẽ nhánh từ lượt cũ, đếm dòng mồ côi. Thêm các trường hợp: dọn hai lần, đang chờ duyệt công cụ, phiên bận, chế độ `delta`, lỗi giữa giao dịch. Các test này viết cùng mã và chạy khi máy rảnh. Không cần model thật.

**Không làm trong phần này:** cuộc trò chuyện của người dùng (chỉ 0,03 GB, và ở đó việc quay lại có dùng thật); chuyển sang `delta`. Khi các bước giữa chừng đã bỏ, `delta` không còn cần cho dung lượng, nên bước 6 và 7 của 6.20 bớt được việc thử nó.

**Tình trạng ngày 25/12/2026.** Mã của 6.23a và công cụ của 6.23b đã viết, chưa commit. Bộ test backend đã chạy trọn, gồm test của hàm dọn với SQLite và bộ nhớ và test của công cụ. Chưa chạy: Postgres (45 test trong hai tệp checkpoint cần `TEST_POSTGRES_URI`), và mọi thứ trên dữ liệu thật.

Khác với bản thiết kế ở bốn điểm:

- Bản nằm dưới một bản được ghi giữa hai lượt (ví dụ thời lượng lượt chạy) cũng được giữ, vì hàm tìm điểm quay lại bỏ qua bản ghi thời lượng.
- Xóa tối đa 100 bước mỗi giao dịch, nên cuộc trò chuyện khác không phải đợi cả lượt dài.
- Đọc cả phiên thay vì dừng ở chỗ đã dọn: phần đã dọn chỉ còn vài bản nên không đáng thêm mã.
- Không cần giữ riêng bản mà liên kết chia sẻ ghi lại, vì liên kết dùng bản chụp của nó. Lượt chạy chỉ định rõ một bản thì tạo nhánh ở đó, nên bản ấy được giữ theo quy tắc nhánh.

**Thứ tự đề nghị:** 6.23a, rồi công cụ của 6.23b. Chạy công cụ trên dữ liệu thật là việc của lần cập nhật cổng 2026, xin phép riêng.

### 6.24 Harness²: sửa theo bản kiểm tra độc lập và bộ đo mới (25/12/2026, chưa commit)

Yêu cầu: đối chiếu lại với bản Google ở commit `6868817`, sửa phần sai, thêm phần thiếu, rồi đo lại với Best-of-4. Hai cách chạy được giữ riêng: `reference` theo bản Google và `optimized` của VassilFlow. Phần mã và test offline đã xong. **Phép đo với model thật chưa chạy**, đang chờ duyệt ngân sách.

**Lỗi đã xác nhận và đã sửa**

| Lỗi | Loại | Nay |
| --- | --- | --- |
| Lời báo "không tạo được tệp" vẫn được coi là đã giao | sai cách làm | Máy chủ xét từng kết quả: trọn vẹn, dở dang, hỏng, không có gì. Chỉ kết quả trọn vẹn mới được đề xuất |
| Phiên chọn hỏng thì lấy bản đầu tiên | sai cách làm | Không đề xuất gì, nêu lý do, chủ nhân tự chọn. Không ghi bài học |
| Khi `k = 1`, lỗi thấy ở lượt duy nhất bị gọi là "nhiễu" | sai cách làm | Một lượt không nói gì về tần suất, nên xét theo bằng chứng. Câu gốc giữ ở `prompt_wording: google` |
| Không biết từng phiên tốn bao nhiêu | thiếu | Sổ theo từng lượt gọi, vai trò và lần thử, gồm cả lượt hỏng và bị hủy |
| Chỉ sửa được chỉ dẫn và kỹ năng | cố ý giới hạn quyền | Thêm script, agent phụ và hook, mặc định tắt |
| Một model cho mọi phiên biên tập, `k` tối đa 4 | thiếu | Model và mức suy luận riêng cho sáu vai trò, `k` tối đa 5 |
| Bài học trộn giữa các cách chạy | thiếu | Chỉ đọc bài học có trước lúc bắt đầu, tách được theo cách chạy và theo nhãn |

Lượt chạy khô của bộ đo tìm thêm hai lỗi trong phần mới viết, đã sửa: token của lượt chạy thử bị tính cho vai trò biên tập (tổng vẫn đúng), và danh sách cảnh báo trên trang kết quả bị trùng khóa.

**Đối chiếu từng thành phần với bản Google**

| Bản Google | Ở VassilFlow | Mức tương đương | Test chứng minh trong `test_harness_search.py` |
| --- | --- | --- | --- |
| Chỉ dẫn hệ thống, ràng buộc, hướng dẫn công cụ | `guidance.md` | Như bộ nối Codex của họ: gộp vào một tệp luôn hiện | `test_surface_holds_instructions_only…`, `test_lead_prompt_places_the_harness…` |
| Bộ nhớ dài hạn | `memory.md` | Tương đương | như trên |
| Kỹ năng | `skills/<tên>/SKILL.md`, có theo dõi đã đọc hay chưa | Tương đương | `test_a_part_counts_as_used_only…` |
| Script | `scripts/<tên>.py` qua `run_python`, trong container không mạng | Tương đương một phần: chạy trên bản sao, chỉ trả chữ in ra | `test_scripts_run_only_in_a_pinned_run…`, `test_a_script_sees_a_copy…`, `test_run_python_saves_only…` |
| Agent phụ | `agents/<tên>/AGENT.md`, chỉ công cụ tệp | Một phần: quyền hẹp hơn | `test_scripts_helpers_and_hooks_exist_only…` |
| Plugin và hook | `hooks.json`: nhắc, hoặc chưa cho kết thúc | Chỉ một phần nhỏ: không có mã tự viết trong Gateway | `test_hooks_remind_and_hold_back…` |
| 4k lượt chạy, 3k phiên, INV và DOM độc lập | như bản gốc | Tương đương | `test_ledger_identity…`, `test_parallel_finals_go_to_a_blind_selector…` |
| Vòng tuần tự | `mode: sequential` | Tương đương, nhưng mỗi thí nghiệm một chế độ | `test_sequential_rounds…` |
| Chọn ẩn danh trong các bản cuối | như bản gốc, thêm điều kiện kết quả phải trọn vẹn | Khác có chủ ý | `test_a_final_that_is_not_a_whole_result…`, `test_a_selector_that_fails…` |
| Thư viện | theo người dùng và dự án, hoặc theo cách chạy | Khác phạm vi | `test_library_entries_belong_to_one_owner…` |

Trong bài báo, bỏ script hoặc bỏ kỹ năng làm điểm giảm. Vì script ở đây hẹp quyền hơn và mặc định tắt, không được coi điểm của bản Google là điểm của VassilFlow.

**Bản tối ưu khác gì.** Mọi kết quả trọn vẹn đều được so, kể cả của agent chưa cải thiện. Phiên biên tập chỉ có công cụ tệp và lời nhắc ngắn. Có chế độ `focused`: `k + 1` lượt thường, rồi mỗi vòng một phiên xử lý chỗ các lượt không khớp nhau. Bỏ lượt trùng và dừng sớm đã viết nhưng tắt, vì chưa đo.

**Bộ đo.** Nằm ở `backend/scripts/benchmark/harness_search/`, có quy tắc viết trước, bộ dữ liệu giả ghim bằng mã băm, bộ chấm bằng mã và lượt chạy khô không tốn tiền. Best-of-4 chạy trong chính vòng lặp của sản phẩm, nên hai bên dùng chung bộ chọn, bản sao, cách kiểm tra và sổ token. Bộ chấm sau khi chỉnh định dạng cho đúng cùng điểm với bản cũ trên 214 đầu vào. Lượt chạy khô khớp token biết trước ở cả bốn nhánh.

**Bật, tắt, quay lại.** `harness_search.enabled: false` tắt toàn bộ. `profile: reference` là mặc định. Script, agent phụ và hook chỉ có khi khai báo `components`. Không có migration, và bản ghi cũ vẫn đọc được.

**Kết quả đo (26/12/2026, `gpt-6-luna` mức `low`, 5 bài × 3 lần, 23,6 triệu token, khoảng 0,9 USD).** Bảng đầy đủ: `backend/scripts/benchmark/harness_search/results/main/report.md`.

| | Best-of-4 | Theo Google, k = 1 | Tối ưu, tập trung, k = 1 |
| --- | ---: | ---: | ---: |
| Điểm trung bình | 58,31 | 50,38 | 61,74 |
| Có sản phẩm trọn vẹn | 100% | 87% | 100% |
| Đạt từ 80 điểm | 1/15 | 4/15 | 3/15 |
| Token toàn vòng mỗi yêu cầu | 329.805 | 862.281 | 383.497 |
| Thời gian trung vị, giây | 95 | 173 | 126 |

- Tối ưu so với Best-of-4: +3,43 điểm, p 0,113, token 1,16 lần. **Chưa chứng minh được là tốt hơn.** Tối ưu so với bản Google: +11,36 điểm, p 0,017, token 0,45 lần: tốt hơn theo quy tắc. Bản Google so với Best-of-4: −7,93, p 0,064 theo chiều kém: chưa kết luận.
- Phần hơn 3,43 điểm có thể là may rủi: 30 lượt gốc của nhánh tối ưu trung bình 56,3 điểm, 60 lượt gốc của Best-of-4 chỉ 48,9, dù cùng một agent. Sau khi chấm mới tính thêm: bản đã cải thiện đạt 56,0, ngang các lượt gốc của chính nhánh đó (−0,3), và cao hơn 5,8 điểm so với trung bình mọi lượt gốc của cả ba nhánh.
- Bộ chọn ẩn danh chỉ hơn chọn ngẫu nhiên 4,3 điểm ở Best-of-4 và 2,5 điểm ở nhánh tối ưu. Nó lấy đúng bản cao điểm nhất 5/14 và 8/14 lần. Giới hạn lý thuyết là 65,5 và 67,7.
- Bản Google mất điểm nhiều nhất ở bài tính lương: hai trong ba lần bản cuối không tạo tệp nên không giao gì, dù có lượt khác tạo được. 12 trên 105 lượt gốc cũng bỏ cuộc hoặc để thiếu tệp.
- Giới hạn: năm loại bài, một model yếu, không chạy được mã; năm bài này đã được xem trước đó. Ở `rota` lần 2 cả ba nhánh cùng chờ khoảng 700 giây, nên p95 thời gian không nói lên gì về từng nhánh.
- Chưa làm: nhánh D (mã trước khi sửa), phép thử cùng trần token, đo có quyền chạy mã.

**Còn lại:** chạy script trong container thật (chưa xin phép container cho việc này); đo trong điều kiện có bash.

### 6.25 Dùng thử như người dùng thật (26/12/2026, chưa commit)

Chủ việc tạm dừng các bộ test lớn và muốn dùng thử thật để so với thiết kế. Bản thử chạy riêng, dữ liệu giả, không đụng cổng 2026. Nhóm: Sol làm trưởng nhóm, Terra làm phần khó và kiểm duyệt, Luna làm API và trang web.

**Bài thử:** phần mềm tiệm sửa xe gồm khách, xe, kho theo giá vốn bình quân, phiếu sửa, hóa đơn có VAT, thu tiền, báo cáo ngày và trang web. Bộ kiểm tra 65 điểm được viết trước khi agent chạy.

**Kết quả VF-1:** 65/65 điểm, 28 test của nhóm đạt, bấm thử trọn một ngày của tiệm trên trang web ra đúng số tính tay. Nhóm tự làm khoảng 50 phút từ lúc duyệt đến lúc chờ nghiệm thu, 38 lượt, 12,3 triệu token.

| Chỗ lệch | Cách sửa |
| --- | --- |
| Agent trên bảng không nhận được đặc tả người dùng viết trong chat | Lưu nguyên văn lời người dùng khi duyệt và đưa cho mọi bước |
| Sửa nhỏ ở hai tệp cũng thành thẻ | Viết lại quy tắc 3. Việc nhỏ làm luôn 48/48 (trước 43/48), việc lớn vẫn thành thẻ 48/48, đo trên Terra và Luna |
| Người làm chỉ sửa đúng chỗ được nêu, lỗi cùng loại quay lại ở vòng sau; trang web mất 8 lượt | Dặn tìm nguyên nhân và sửa mọi chỗ có cùng lỗi. Chưa đo riêng |
| 14 góp ý nhỏ lúc nghiệm thu, một ý lặp 4 lần, một ý đã sửa rồi | Người kiểm duyệt bản ghép nhận danh sách và chỉ nêu lại ý còn đúng; phần bằng chứng được thu gọn |
| Khung xem tệp tự mở, trống và che nút phê duyệt trên màn hình hẹp | Chỉ tự mở khi có nội dung để xem, không tự mở trên màn hình hẹp |
| Thư mục test tên lạ bị coi là dự án riêng, báo thiếu thư viện | Nhận mọi thư mục `tests_…` là của dự án phía trên |
| Tạo dự án xong không mở dự án; chat mới không hiện tên dự án; câu tiếng Anh trong thẻ phê duyệt; báo "cú pháp đạt" khi chưa kiểm tệp nào | Đã sửa từng chỗ |

**Đổi yêu cầu giữa chừng (VF-10):** thêm bảo hành, VAT 10% cho hóa đơn mới, trang không nhảy lên đầu, phải mở được tệp dữ liệu cũ. Kết quả: kiểm tra phần mới 25/25, phần cũ 65/65, mọi dòng dữ liệu cũ còn nguyên và hóa đơn cũ vẫn 8%. Từ lúc duyệt đến lúc chờ nghiệm thu 29 phút, 7,3 triệu token. Trang web cần 4 lượt (lần trước 8, nhưng việc lần này nhỏ hơn nên chưa so được). Góp ý nhỏ còn 1 (lần trước 14).

**Đã sửa (duyệt 2026-12-26):** agent trong chat trước đây chỉ giao được cho từng agent. Nay `propose_work` nhận `team`; agent tự chọn theo độ lớn của việc và trưởng nhóm tự chia sau khi duyệt. Nút "Sửa" đổi được giữa nhóm và agent. Đo 28 yêu cầu, mỗi yêu cầu 3 lần: Terra 84/84, Luna 79/84. Chưa chứng minh trưởng nhóm chia việc cho kết quả tốt hơn: cần chạy lại đề cho thuê máy rồi so với VF-17.

**Chưa sửa:** kỹ năng `frontend-design` bắt thêm chữ ký thương hiệu vào mọi trang; form sửa đề xuất chưa chọn được nhóm.

### 6.4 Sửa lỗi phát hiện trong lúc đo

- Bộ test offline treo khi `.env` có `OPENAI_API_KEY`: `test_client_e2e.py` và `test_create_vassilflow_agent_live.py` coi khóa có mặt là được gọi model thật, và `test_client_e2e.py` gửi khóa đó tới endpoint mặc định của nhà cung cấp khác. Hai tệp giờ cần `VASSILFLOW_RUN_LIVE_TESTS=1`, chỉ nạp `.env` khi đã bật, và không gửi `OPENAI_API_KEY` khi chưa chỉ định `E2E_BASE_URL`.
- `test_subagent_timeout_config.py` hỏng theo thứ tự chạy: tra cứu subagent được quản lý gọi `get_app_config()`, có thể nạp lại `config.yaml` và ghi đè cấu hình subagent của test. Test giờ ghim cấu hình ứng dụng.
- Bộ test chạy trên máy phát triển dùng `config.yaml` thật và ghi vào `backend/.vassilflow` thật. Hậu quả: kết quả phụ thuộc cấu hình trên máy và phần còn sót của lần chạy trước (gây ra các lỗi cố định ở `test_client.py`, `test_support_bundle.py`, `test_memory_prescreen.py` và `blocking_io/test_subagent_registry_offloop.py`), và các lượt test đêm 21–22/12 đã để lại 21 luồng checkpoint thử trong `vassilflow.db` thật. Người dùng, hội thoại, lượt chạy và phiên bản schema trong DB không đổi. `tests/conftest.py` giờ cho cả phiên test một thư mục dữ liệu tạm và bỏ đường tìm ngược về `config.yaml` của repo, trừ khi `VASSILFLOW_RUN_LIVE_TESTS=1`. Bộ dò lời gọi mở SQLite và mở tệp để ghi còn tìm ra hai test dùng `sqlite_dir` mặc định (tính theo thư mục đang đứng) nên mở DB thật; đã trỏ sang thư mục tạm. Dữ liệu thử đã ghi vẫn còn, chờ người dùng quyết định xóa.
- `bundled-documentation.json` của frontend cũ hơn manifest của extension workflows; đã sinh lại bằng `scripts/sync_extension_documentation.py`.

### 6.26 Lấy Claude Cowork làm mẫu (đợt 1 đã duyệt 2026-12-26; đợt 2–4 chờ duyệt)

Người dùng yêu cầu ngày 2026-12-26. Nguồn là tài liệu chính thức: [Cowork trong một cuộc trò chuyện](https://claude.com/docs/cowork/overview) và [Bắt đầu với Cowork](https://support.claude.com/en/articles/13345190-get-started-with-claude-cowork). Chỉ học cách làm việc, không chép mã hay kỹ năng của họ.

| Cowork | VassilFlow | Kết luận |
| --- | --- | --- |
| Nêu kết quả mong muốn, hệ thống tự chia bước | Agent chọn agent hay nhóm, trưởng nhóm chia việc | Đã có |
| Việc chạy tiếp khi rời máy | Chạy trên máy chủ Gateway, đóng trình duyệt vẫn chạy | Đã có, miễn là máy chủ còn bật |
| Chọn mức hỏi lại: thủ công, tự động | `ask`, `auto`, `full` | Đã có |
| Dự án có hướng dẫn và trí nhớ, lịch chạy, plugin, kỹ năng | Có đủ | Đã có |
| Chen ngang để sửa hướng giữa chừng | Có trong lượt chat; không có khi nhóm đang làm | **Thiếu** |
| Thấy từng bước đang làm | Thẻ chỉ ghi "Đang làm" và số token | **Yếu** |
| Làm thẳng trong thư mục trên máy | Người dùng không chọn được thư mục; chỉ có `mounts` do người vận hành đặt | **Thiếu** |
| Giao tệp Word, Excel, PowerPoint sửa được | Đọc và xem trước được; không có kỹ năng tạo | **Thiếu** |

**Đợt 1: chen ngang khi nhóm đang làm.** Bằng chứng: VF-17 đang chạy, người dùng viết "đưa luôn vào việc đang làm", agent phải mở thẻ riêng VF-21 và bảo chờ VF-17 xong.

- Thêm công cụ `tell_work(key)`. Agent chỉ chọn việc; máy chủ lấy nguyên văn lời người dùng trong chat, nên agent không sửa được ý.
- Lời đó thành một mục `feedback` trên việc đang chạy. Phần đang làm được làm xong, không phần mới nào bắt đầu, rồi trưởng nhóm sửa kế hoạch bằng đường lập lại kế hoạch đã có (bản nhắc `addition_prompt` khi còn phần chưa xong). Việc chỉ có một agent thì nhận lời ở vòng làm kế tiếp.
- Không cần duyệt lại: người dùng vừa tự nói. Thẻ hiện lời bổ sung và trạng thái "đã nhận" hay "đã đưa vào kế hoạch".
- Việc đang chờ nghiệm thu thì lời đó thành yêu cầu làm lại; việc đã xong thì mở việc nối tiếp.

Đã làm ngày 2026-12-26 (chưa commit). Mỗi kế hoạch và mỗi lượt làm ghi `heard`: đã nghe tới lời nào. Lời đến giữa chừng vì vậy còn mở cho tới khi có kế hoạch hoặc lượt làm nhận nó, và việc còn lời mở thì không bao giờ kết thúc. Kiểm bằng test: lời đến lúc trưởng nhóm lập kế hoạch, lúc một phần đang làm, lúc kiểm duyệt cả kết quả, và lúc kết quả đang được chốt. Bộ test bảng công việc 101/101.

Đo chọn công cụ (24 câu mẫu, 10 câu trong đó viết sau khi chốt chữ; mỗi câu 3 lần, model thật): Terra và Luna đều 66/72 ở lần gọi đầu. Cả 6 lần lệch của mỗi model là ở việc đã nghiệm thu: kịch bản không cho agent biết việc đã đóng nên agent gọi `tell_work`. Khi trả về đúng câu từ chối thật, cả hai chuyển sang lập việc mới 18/18.

**Đợt 2: thấy nhóm đang làm gì.** Dòng dưới mỗi phần đang chạy: hành động gần nhất đã rút gọn ("Đang sửa service.py", "Đang chạy test") và thời gian đã làm. Lấy từ sự kiện của lượt chạy, không gọi thêm model.

**Đợt 3: tạo tệp Word, Excel, PowerPoint.** Làm thành phần mở rộng riêng theo quy tắc của repo, dùng thư viện mã nguồn mở sau khi kiểm giấy phép.

**Đợt 4: làm trong thư mục trên máy.** Cần thiết kế an toàn riêng: người dùng tự chọn thư mục, bản sao trước khi ghi đè, hỏi trước khi xóa.

### 6.27 Việc chờ việc (đã duyệt và viết mã 2026-12-26, chưa commit)

**Lỗi thật, 2026-12-26.** VF-21 bổ sung vào kết quả của VF-17. Người dùng duyệt VF-21 lúc VF-17 còn đang làm. Bảng chạy ngay, chép tệp từ cuộc trò chuyện lúc đó còn trống, rồi trưởng nhóm bảo người dùng tự đưa mã nguồn VF-17 vào.

Nguyên nhân trong mã:

- Chỉ tác vụ con có `depends_on`. Giữa hai hạng mục lớn không có quan hệ chờ; agent chỉ viết được điều đó bằng lời trong mô tả, và `start()` không đọc lời.
- `follows` chỉ nhận hạng mục đã xong.
- `_home` chép tệp một lần. Nghiệm thu VF-17 rồi chạy tiếp VF-21 thì nó vẫn thấy thư mục trống.

Quy tắc đề nghị:

1. `propose_work` có thêm `builds_on` (mã hạng mục). Nếu mục tiêu hay phần việc nhắc tới một hạng mục chưa xong của cùng cuộc trò chuyện mà thiếu `builds_on`, máy chủ trả lại cho agent điền.
2. Duyệt lúc nào cũng được. Hạng mục trước chưa xong thì trạng thái là "Chờ VF-17", không chiếm chỗ chạy và không tốn token. Hạng mục trước được nghiệm thu, hoặc tự nhận khi đạt, và tệp đã vào cuộc trò chuyện thì nó tự chạy.
3. Tệp được chép lúc bắt đầu thật. Hạng mục đã dừng mà chưa sửa tệp nào thì khi chạy lại lấy tệp mới nhất.
4. Hạng mục trước bị bỏ hoặc xóa: không tự chạy, thẻ hỏi chủ việc chạy với tệp hiện có hay bỏ.
5. Thẻ đang chờ duyệt hoặc đang dừng có nút "Chờ VF-17 rồi tự chạy" khi cuộc trò chuyện còn hạng mục chưa xong, để cứu trường hợp agent quên khai.
6. Trưởng nhóm và người kiểm duyệt được cho biết các hạng mục khác của cùng cuộc trò chuyện và trạng thái, và không được bảo chủ việc đưa tệp của hạng mục khác.

**Đối chiếu ngày 2026-12-26 (đọc trang gốc, không chép mã).**

| Hệ thống | Cách làm | Rút ra |
| --- | --- | --- |
| [Cowork](https://claude.com/docs/cowork/overview) | Một cuộc trò chuyện, chỉnh hướng giữa chừng, nhiều việc chạy cùng lúc. Tài liệu không nói tới quan hệ chờ giữa các việc | Bổ sung cho việc đang chạy phải vào chính việc đó (đợt 1 của 6.26), không mở thẻ mới |
| [Claude Code agent teams](https://code.claude.com/docs/en/agent-teams) | Việc khai việc nó phụ thuộc, hiện là bị chặn, tự mở khi việc trước xong. Người dùng hoặc trưởng nhóm vẫn giao được việc đang bị chặn | Quy tắc 1, 2 và nút "Chạy ngay" |
| [OpenAI Symphony](https://openai.com/index/open-source-codex-orchestration-symphony/) | Agent chỉ bắt đầu việc không bị chặn. [Đặc tả](https://github.com/openai/symphony/blob/main/SPEC.md): `blocked_by` riêng, không được tự suy ra quan hệ chặn khi nguồn không nói rõ | Quan hệ là dữ liệu do agent khai, không đoán từ chữ |
| [GitLab](https://docs.gitlab.com/user/project/merge_requests/dependencies/) | Chỉ gộp khi việc trước đã gộp. Việc trước bị đóng mà chưa gộp thì vẫn chặn. Cho phép chuỗi, và có thể lỡ tạo vòng | Mở khi đã nghiệm thu; quy tắc 4; phải từ chối vòng |

**Sửa thiết kế theo đó:**

- Quy tắc 1: máy chủ không tự gắn quan hệ khi thấy chữ "VF-17". Nó chỉ trả đề xuất lại để agent khai `builds_on`, kể cả khai là không phụ thuộc.
- Thêm quy tắc 7: cho phép chờ nhiều việc và nối chuỗi, từ chối vòng.
- Thêm quy tắc 8: dùng cột `depends_on` đã có và liên kết `follows` của 6.22 khi bắt đầu, nên không cần migration và việc sau nhận được mục "Đã nghiệm thu trước đó".
- Thêm quy tắc 9: việc sau được khởi động bằng quyền của lần bấm nghiệm thu. Trạng thái chờ nằm trong DB nên còn nguyên khi máy chủ khởi động lại.
- Chưa làm: chạy trước trên kết quả chưa nghiệm thu. Nhanh hơn nhưng phải làm lại khi việc trước bị trả về.

**Đã làm.** Trạng thái mới `waiting_on: "items"`, thẻ nằm ở cột "Cần làm" với nhãn "Chờ VF-17" và không vào hộp thư. Khác thiết kế một chỗ: không thêm liên kết `follows` lúc bắt đầu, vì `depends_on` đã đủ để việc sau nhận mục "Đã nghiệm thu trước đó"; `follows` vẫn chỉ dành cho việc nối tiếp do chủ việc chọn điểm. Tác vụ con đã dừng của một việc đang chờ cũng hiện là đang chờ.

**Đo agent khai phụ thuộc** (8 câu mẫu × 3 lần, có việc chưa xong trong cuộc trò chuyện): Terra đúng 24/24, khai ngay lần đầu. Luna đúng 23/24; 8 lần quên khai và cả 8 lần khai đúng sau khi máy chủ hỏi lại. Câu mẫu ngắn và do chúng tôi viết, nên đây chỉ là kiểm tra cách dùng công cụ.

### 6.28 Đọc lời chủ việc ngay, không chờ các phần đang chạy (duyệt và viết mã 2026-12-26, chưa commit)

**Gặp khi dùng thật.** VF-5 (ERP lò gạch): chủ việc nhắn "gọi thêm nhiều sub agent nữa" lúc 06:12:34. Khi đó VF-7 và VF-8 đang chạy. VF-7 xong lúc 06:13:00, VF-8 bị trả lại một lần và xong lúc 06:22:33. Trưởng nhóm đổi kế hoạch lúc 06:23:14, tức sau 10 phút 40 giây. Trong gần 10 phút chỉ có một phần chạy, vì đã có lời mới thì không phần nào được bắt đầu.

**Nguyên nhân.** `_run_subtasks` ngừng mở phần mới khi có lời chưa đọc và chỉ trả về khi mọi phần đang chạy đã xong. Đây là quy tắc đã duyệt ở 6.26, không phải lỗi ghi sai. Ngoài ra `addition_prompt` không có quy tắc chia việc, nên trưởng nhóm thêm ba phần chuẩn bị thay vì chia nhỏ các phần lớn.

**Thiết kế.**

1. Có lời mới thì trưởng nhóm đọc và đổi kế hoạch ngay, song song với các phần đang chạy.
2. Phần đang chạy không bị dừng, đổi người hay bỏ. Lời nào đụng tới nó thì trưởng nhóm gửi thẳng cho agent đang làm. Agent đọc sau lượt đang chạy, trước khi kiểm duyệt, nên không tốn một lần duyệt cho kết quả đã cũ.
3. Trong lúc trưởng nhóm đổi kế hoạch thì chưa mở phần mới. Phần đang chạy mà xong thì vẫn được kiểm duyệt và gộp.
4. Khi chủ việc muốn nhanh hơn: chia nhỏ các phần lớn chưa bắt đầu, bỏ chỗ chờ không cần, không thêm phần mà không ai cần.
5. Kế hoạch mới hỏng thì các phần đang chạy vẫn chạy xong và được giữ, sau đó hạng mục mới dừng để hỏi.

**Không đổi.** Việc giao cho một agent vẫn đọc lời mới sau lượt đang chạy. Phần này cần dữ liệu của phần kia thì vẫn chờ.

**Đối chiếu ngày 2026-12-26 (đọc trang gốc).**

| Nguồn | Cách làm | Rút ra |
| --- | --- | --- |
| [Cowork, bài học](https://academy.claude.com/courses/introduction-to-claude-cowork/the-task-loop), [trợ giúp](https://support.claude.com/en/articles/13345190-get-started-with-claude-cowork) | Chỉnh hướng giữa chừng, kế hoạch đổi khi việc vẫn chạy. Không mô tả lời nhắn đi thế nào khi nhiều agent phụ đang chạy. Dùng chung kiến trúc agent với Claude Code | Quy tắc 1 |
| [Claude Code, agent phụ](https://code.claude.com/docs/en/sub-agents) | Agent phụ mặc định chạy nền, nên agent chính không bị chặn. Agent chính gửi được lời chỉnh hướng cho agent phụ đang chạy | Quy tắc 1; quy tắc 2 đổi từ "tạo phần mới" sang "gửi thẳng cho agent đang làm" |
| [Claude Code, lời nhắn trong lúc chạy](https://code.claude.com/docs/en/interactive-mode) | Lời nhắn được đọc ngay sau bước công cụ đang chạy, trong cùng lượt. Gửi ngay thì việc đang chạy chuyển sang nền và chạy tiếp | Quy tắc 1 và 3 |
| [Claude Code, đội agent](https://code.claude.com/docs/en/agent-teams) | Nên bắt đầu với 3–5 agent. Việc có nhiều phụ thuộc thì một phiên hoặc agent phụ hợp hơn. Chia chưa đủ nhỏ thì bảo trưởng nhóm chia tiếp | Giữ giới hạn 5; quy tắc 4 |

**Đã làm.** Đúng năm quy tắc trên. Ngoại lệ: khi có một phần đang bị chặn thì lời mới vẫn chờ các phần đang chạy, vì trưởng nhóm phải quyết định luôn về phần bị chặn. Trang chi tiết của phần đang làm có dòng "Trưởng nhóm chuyển lời bổ sung của bạn".

**Chạy thật (VF-27, phần mềm cửa hàng vật tư, 12 phần).**

| Lời nhắn | Trước (VF-5) | Bây giờ |
| --- | --- | --- |
| "gọi thêm nhiều agent nữa" khi 2 phần đang chạy | Kế hoạch mới sau 10 phút 40 giây | Sau 13 giây, từ 2 lên 5 phần cùng lúc |
| "trang bán hàng cho in hóa đơn khổ 80mm" khi 5 phần đang chạy | Không thử | Sau 28 giây, agent của trang bán hàng nhận lời; nó đọc ở lượt kế tiếp và chỉ bị kiểm duyệt một lần |

Lần chạy này bắt được một lỗi của bản sửa: người kiểm duyệt không được báo về phần đã gộp sau khi phần của họ lấy tệp, nên bắt lỗi "thiếu trang". Đã sửa và có test.

**Còn thấy, chưa sửa.** Phần nền dùng chung mất hơn 13 phút với ba lượt kiểm duyệt, chủ yếu vì tình huống hiếm (hai tab cùng sửa một món hàng), trong khi 7 phần khác chờ. Phiếu nhập hàng bị kiểm duyệt trả về 6 lần. Một lệnh gọi OpenAI bị treo đủ 600 giây (`request_timeout`) rồi mới thử lại.

### 6.29 Kiểm duyệt không bắt cả đội chờ vì tình huống hiếm (duyệt và viết mã 2026-12-26, chưa commit; lần chạy thật VF-41 dừng giữa chừng)

**Số liệu.** 60 phần việc đã kiểm duyệt trên bản thử (hai cơ sở dữ liệu: hiện tại và bản sao trước khi dọn): 150 lần duyệt, 92 lần trả bài.

- 57 lần trả bài là từ vòng 2 trở đi. Trong đó 31 lần chỉ gồm điểm mới, không có điểm cũ nào chưa sửa. Lời dặn "nêu hết trong một lần" không làm được việc đó.
- Đo lại 55 lần trả bài của các dự án mẫu (134 điểm, `gpt-6.1-terra`, mỗi lần đo hai lượt, 0,15 USD): 73 điểm chặn việc thật, 59 điểm chỉ xảy ra khi trùng hợp, 2 điểm hai lượt xếp khác nhau.
- Giả lập trên lịch sử: nếu cho qua ngay khi không còn lỗi chặn việc thì 73 lần duyệt còn 46, cộng các phần lại sớm hơn 94 phút.
- **Cái giá:** 11 lỗi thật chỉ lộ ra ở các vòng sau, ví dụ đổi mặt hàng mà giá của món cũ vẫn giữ. 2 trong số đó là báo nhầm do lỗi đã sửa ở 6.28. Vì vậy không được chỉ cho qua sớm rồi thôi.
- Có phần không nhanh hơn: VF-24 cũ bị trả 7 lần, lần nào cũng là lỗi thật. Thiết kế này không giải quyết loại đó.

**Người khác làm thế nào.** Google: người duyệt nên cho qua khi bản sửa chắc chắn làm hệ thống tốt lên, dù chưa hoàn hảo, và có thể cho qua kèm góp ý khi tin là tác giả sẽ sửa ([tiêu chuẩn](https://google.github.io/eng-practices/review/reviewer/standard.html), [tốc độ](https://google.github.io/eng-practices/review/reviewer/speed.html)). Code Review của Claude Code: xếp lỗi theo mức nặng, có bước kiểm chứng lại, và tự nó không chặn việc gộp ([cách hoạt động](https://code.claude.com/docs/en/code-review)).

**Quy tắc.**

1. **Thêm một loại điểm: `later` (sửa ở lượt cuối).** Là lỗi có thật nhưng cần trùng hợp: hai cửa sổ hoặc hai người cùng một lúc, bấm tiếp khi lệnh trước chưa xong, mạng đứt đúng một thời điểm, phục hồi bản sao xen giữa, số hoặc ngày hiếm gặp, bước hướng dẫn khó hiểu hoặc không làm lại được. Các loại chặn việc giữ nguyên: thiếu hoặc sai lời chủ việc, một người dùng bình thường gặp lỗi, mất dữ liệu, chương trình hoặc test không chạy, phần khác gọi vào bị lỗi.
2. **Ngoại lệ cho phần nền:** nếu cách sửa làm đổi cách các phần đang chờ gọi vào nó thì vẫn chặn ngay, vì sửa sau sẽ hỏng cả các phần kia.
3. **Chỉ còn `later` thì phần đó xong và được gộp**, các phần chờ nó chạy ngay. Nếu vẫn còn lỗi chặn việc thì bài trả lại kèm tất cả các điểm, vì đằng nào cũng sửa một lượt.
4. **Lượt sửa chung ở cuối.** Khi mọi phần đã gộp, mỗi phần còn điểm `later` được chính agent của nó sửa một lượt trên tệp mới nhất, chạy song song, rồi được duyệt lại. Lần duyệt này xem lại toàn bộ phần đó, nên lỗi chặn việc bị sót lúc đầu vẫn bị trả lại như thường. Sau đó mới tới lần duyệt chung.
5. **Điểm `later` còn lại sau lượt đó** không trả bài nữa. Thẻ hiện nhóm "Lỗi hiếm còn lại" để chủ việc chọn sửa tiếp hoặc nhận. Việc được đặt tự nhận cũng dừng chờ chủ việc nếu nhóm này còn điểm.
6. **Việc một agent:** lần duyệt chỉ có `later` được trả bài đúng một lần, sau đó áp dụng quy tắc 5.
7. `later` không tính vào `max_review_rounds` và `max_replans`. Kiểm tra của máy chủ (test, cú pháp, mở trang) không đổi.
8. **Phần nền nhỏ lại:** trưởng nhóm được dặn phần mà các phần khác chờ chỉ gồm thứ chúng gọi vào; sao lưu, phục hồi, dữ liệu mẫu và tài liệu là phần riêng.

**Trên màn hình.** Lần duyệt ghi "Cho qua, 2 lỗi hiếm để lượt cuối". Trạng thái mới "Lượt sửa chung". Nhóm "Lỗi hiếm còn lại" nằm dưới kết quả, trên "Điểm nhỏ".

**Thứ tự làm và điều kiện dừng.**

1. Sửa lời dặn người kiểm duyệt, đo trên các kết quả đã lưu trước khi đổi luồng. Chỉ đi tiếp khi mọi lỗi chặn việc đã biết trong bộ đo vẫn bị giữ lại, và phần lớn lần trả bài chỉ vì trùng hợp không còn.
2. Luồng gộp sớm, lượt sửa chung, giao diện, test.
3. Lời dặn phần nền nhỏ, đo riêng.
4. Chạy thật lại đề bài VF-27 và so: thời gian phần nền, tổng thời gian, số lần duyệt, số lỗi còn lại khi tự dùng thử. Dự kiến 3–5 USD, trong mức 50 USD.

**Rủi ro.** Người kiểm duyệt xếp nhầm lỗi nặng thành `later`: lượt cuối vẫn sửa nó, nên lỗi muộn chứ không mất. Sửa muộn ở phần nền có thể làm hỏng phần khác: test và lần duyệt chung bắt, và quy tắc 2 giảm loại này. Lượt cuối thêm một lượt làm và một lần duyệt cho mỗi phần còn điểm (9 trong 18 phần từng bị trả bài của bộ đo).

**Tắt được:** `work_board.fix_later: false` trở về cách hiện nay.

### 6.30 Tạo và quản lý agent (duyệt và viết mã 2026-12-30)

**Hiện trạng** (đọc mã và xem trên bản thử có 20 agent):

- Không có nơi nào trong giao diện để sửa mô tả và lời dặn (`SOUL.md`) của agent đã tạo; API `PUT /api/agents/{name}` thì nhận cả hai. Trưởng nhóm và agent trò chuyện chọn người theo mô tả, nên đây là chỗ thiếu nặng nhất.
- Tạo agent phải trò chuyện với model, hoặc nhập từ tệp. Người dùng phải tự nghĩ mã không dấu.
- Hai trang cùng tên Agents: `/workspace/agents` có thao tác nhưng không hiện model, đội, trạng thái; `/workspace/work/agents` có số liệu nhưng không có thao tác.
- Không nhân bản được, không sửa nhiều agent một lượt. Ví dụ khi tắt Qwen phải mở từng agent để đổi model.
- Xóa agent không kiểm tra agent đó có đang thuộc đội hay đang giữ việc không.

**Quy tắc.**

1. Một trang quản lý dạng bảng, dùng cho cả hai địa chỉ: tên, mô tả, đội và vai trò, model, việc đang làm, số lượt chạy. Lọc theo đội, model, trạng thái. Agent có sẵn của hệ thống chỉ xem và trò chuyện. Khi bảng công việc tắt, các cột lấy từ đó ẩn đi.
2. Một biểu mẫu cho cả tạo và sửa: tên, mô tả, lời dặn, model, đội; phần nâng cao gập lại. Mã tự sinh từ tên, không đổi sau khi tạo.
3. "Điền giúp": một lần gọi model từ một câu mô tả, chỉ điền vào ô, không tự lưu. Mẫu vai trò có sẵn thì không gọi model. Tạo bằng trò chuyện vẫn giữ.
4. "Số bản giống nhau" và "Nhân bản" cho các agent làm song song.
5. Sửa nhiều agent: đổi model, thêm vào đội, xuất, xóa. Báo rõ agent nào không đổi được.
6. Xóa: máy chủ từ chối khi agent đang giữ việc chưa xong, hoặc là trưởng nhóm hay người kiểm duyệt của một đội; thành viên thường thì được gỡ khỏi đội cùng lúc. Hộp xác nhận nêu rõ các đội liên quan và việc trí nhớ của agent sẽ mất.
7. Dấu "cần xem lại": thiếu mô tả, model không còn trong cấu hình, hoặc 3 lượt chạy gần nhất đều lỗi.

**Đã làm** (2026-12-30, chưa commit, cổng 2026 đã cập nhật lúc 11:17): cả bảy quy tắc.

- Máy chủ: `POST /api/agents/draft`; `DELETE /api/agents/{name}` trả 409 `agent_in_use`; danh sách agent có thêm `failing`.
- Giao diện: `agent-manager.tsx` (bảng), `agent-bulk-dialogs.tsx`, `agent-import.tsx` (nhập được nhiều tệp), `agent-form.tsx`. Bỏ trang thẻ, hộp cài đặt và trang danh sách cũ.
- Dùng thử trên bản 3107: điền giúp bằng model thật, tạo 2 bản, thêm vào nhóm, xóa hàng loạt, sửa, nhân bản, khổ điện thoại. Hai lỗi gặp khi thử đã sửa: ô nhóm bị trống khi nhân bản (ô chọn trong biểu mẫu tự gửi giá trị rỗng), trang tạo có hai thanh cuộn.
- Test: 442 test máy chủ và 315 test giao diện liên quan đều qua. Các kịch bản Playwright đã sửa theo giao diện mới nhưng chưa chạy.

### 6.31 Trang Công việc gọn hơn và xóa nhanh (duyệt và viết mã 2026-12-30)

**Thấy khi dùng.** Muốn xóa phải mở từng việc. Cột "Đã xong" hiện 44 thẻ con dù chưa việc nào xong. Ba cột trống chiếm chỗ, đẩy cột "Chờ bạn" ra ngoài màn hình. Không có ô tìm. Bảng có thanh cuộn dọc thừa (đã sửa: `relative` ở vùng cuộn của cột).

**Thiết kế.**

1. Xóa một việc: nút "…" ngay trên thẻ có Mở, Hủy việc, Xóa.
2. Xóa nhiều việc: nút "Chọn" hiện ô đánh dấu trên thẻ việc chính, thanh dưới có Hủy việc và Xóa.
3. Xóa cả cột: chỉ ở "Đã xong" và "Đã hủy", chỉ gồm các việc đang hiện theo bộ lọc.
4. Một hộp xác nhận dùng chung: nêu tên việc, số việc con, thứ bị xóa, việc khác đang chờ kết quả của việc bị xóa. Việc đang chạy thì để lại và nói rõ. Xóa lần lượt, việc nào lỗi thì vẫn được chọn kèm lý do. Dùng API xóa sẵn có.
5. Việc con đã xong gộp vào thẻ cha (thanh tiến độ, bấm để mở); việc con chưa xong vẫn là thẻ nhỏ theo cột. Số trên đầu cột chỉ đếm việc chính.
6. Cột trống thu thành dải hẹp, tự rộng ra khi kéo thẻ.
7. Thêm ô tìm; "Hiện việc con" và "Hiện việc đã hủy" vào một menu "Hiển thị".

**Đã làm** (2026-12-30, chưa commit): cả bảy điểm, chỉ sửa giao diện.

- Mã: `work-items-delete-dialog.tsx` (dùng chung với thẻ mở), `work-board-columns.tsx`, `work-board-page.tsx`, `core/work-board/board.ts`.
- Khác thiết kế: cột trống chỉ nở khi con trỏ đã vào nó. Nếu nở ngay lúc nhấc thẻ thì cột bên cạnh nằm dưới con trỏ, thả tại chỗ cũng chuyển cột. Ô tìm không đọc phần mô tả, vì thẻ không hiện mô tả mà "xóa cả cột" lại theo kết quả tìm.
- Lỗi gặp khi thử: xóa từ menu có thể làm cả trang không bấm được, khi hộp đóng trước lúc hiệu ứng của menu xong. Đã sửa ở bảng việc và ở trang Agent (`modal={false}`).
- Dùng thử trên bản 3107 với việc giả: xóa một, xóa nhiều, xóa cả cột theo tìm kiếm, hủy, kéo vào cột hẹp, tiếng Việt, nền sáng, khổ điện thoại.

### 6.32 Hộp thư xử lý được ngay tại chỗ (duyệt và viết mã 2026-12-30)

**Thấy khi dùng.** Bấm "Xem kết quả" hay "Trả lời" thì sang trang Bảng, đóng thẻ thì ở lại Bảng, không về Hộp thư. Muốn trả lời một câu hỏi cũng phải đi vòng như vậy. Ba loại việc khác nhau nằm lẫn, chỉ xếp theo giờ. Dòng không nói ai làm, thuộc cuộc trò chuyện nào. Cuộc trò chuyện có câu hỏi không muốn trả lời thì nằm mãi, chỉ hết khi trả lời hoặc lưu trữ cả cuộc trò chuyện. Không có xóa nhanh. Đường dẫn đầu trang ghi "Công việc".

**Thiết kế.**

1. Bấm vào dòng thì mở thẻ chi tiết ngay trên Hộp thư (dùng lại thẻ của Bảng). Đóng là về đúng chỗ cũ. Sau khi xử lý xong có nút "Việc tiếp theo".
2. Chia ba nhóm theo việc phải làm, có số đếm: Cần bạn trả lời (agent đang dừng) ở trên cùng, rồi Kết quả chờ nghiệm thu, rồi Đề xuất chờ duyệt. Nhóm trống thì ẩn.
3. Câu hỏi của agent trong hạng mục: hiện đủ câu hỏi, có ô trả lời ngay tại dòng. Câu hỏi trong cuộc trò chuyện và yêu cầu phê duyệt công cụ vẫn mở cuộc trò chuyện, vì ở đó mới có lựa chọn và ngữ cảnh.
4. Mỗi dòng nêu người làm, số việc con, số điểm còn phải sửa, cuộc trò chuyện gốc.
5. Menu "…" mỗi dòng: Bỏ, Xóa (hộp xác nhận của 6.31) với hạng mục; "Ẩn khỏi hộp thư" với cuộc trò chuyện. Ẩn chỉ áp dụng cho câu hỏi đó: agent hỏi câu mới thì hiện lại.
6. Nghiệm thu và duyệt vẫn phải mở thẻ, để không nhận kết quả khi chưa xem.
7. Đường dẫn đầu trang ghi "Hộp thư".

**Mã.** Giao diện là chính. Gateway thêm vài trường vào `GET /api/work/inbox` và một đường ẩn; lần chạy đã ẩn ghi vào metadata của luồng, không đổi cơ sở dữ liệu.

**Đã làm** (2026-12-30, chưa commit; cổng 2026 chạy bản này từ 12:13): cả bảy điểm.

- Mã: `inbox-page.tsx`, `inbox-row.tsx`, `use-open-item.ts` (dùng chung với Bảng), `core/work-board/board.ts`; Gateway `PUT /api/work/inbox/chats/{thread_id}/hidden`.
- Khác thiết kế: người làm và số việc con lấy từ danh sách của Bảng, nên máy chủ chỉ thêm `run_id`. Dòng gặp lỗi có thêm nút "Bắt đầu lại". Ẩn có nút hoàn tác. Trang đang mở tự cập nhật mỗi 15 giây thay vì 30 giây.
- Dùng thử trên bản 3107 với việc giả: mở và đóng thẻ, bỏ rồi sang việc tiếp theo, ẩn và hoàn tác, xóa, trả lời thật bằng GPT-6 Luna, tiếng Việt, nền sáng, khổ điện thoại.

### 6.33 Trang Làm tốt yêu cầu dễ bắt đầu và dễ so sánh (duyệt và viết mã 2026-12-30)

**Thấy khi dùng.** Hộp bắt đầu có tám ô, bốn ô là lựa chọn kỹ thuật (phương pháp, quy mô, cách cải thiện, model cải thiện). Trên cổng 2026 mặc định là "Theo bản gốc", cách tốn nhất và điểm thấp nhất trong phép đo ở `results/main/report.md`: 862.281 token mỗi yêu cầu, 50,38 điểm. Cách "Xử lý điểm khác nhau" tốn 383.497 token và được 61,74 điểm. Trang kết quả lấy nguyên yêu cầu làm tiêu đề, có hai nút "Mở cuộc trò chuyện" giống nhau, tệp chỉ xem được dạng thay đổi từng dòng nên không so sánh được hai bản. Danh sách không xóa được, không có ô tìm, không nói thuộc cuộc trò chuyện nào và tốn bao nhiêu. Máy chủ chỉ chạy một mục một lúc nhưng chỉ báo sau khi bấm Bắt đầu. Bài học ảnh hưởng tới các lần sau nhưng không có chỗ xem chung.

**Thiết kế.**

1. Hộp bắt đầu chỉ còn cuộc trò chuyện, yêu cầu và mức. Hai mức: "Tiết kiệm" (3 lượt chạy, mặc định) và "Kỹ hơn" (5 lượt), đều là cách "Xử lý điểm khác nhau". Mức "Kỹ hơn" chỉ hiện khi `max_k` cho phép và chưa được đo. Các lựa chọn cũ nằm trong "Tùy chọn nâng cao", gập lại.
2. Ô cuộc trò chuyện có tìm kiếm, tìm được cả cuộc cũ. Cuộc trò chuyện với agent riêng vẫn không dùng được, nhưng nói rõ lý do.
3. Đang có mục chạy thì hộp bắt đầu báo ngay, kèm đường dẫn nếu mục đó của mình.
4. Danh sách chia ba nhóm: Chờ bạn chọn, Đang chạy, Đã xong. Dòng có tiêu đề ngắn lấy từ câu đầu, cuộc trò chuyện gốc, token. Có ô tìm và menu "…": Làm lại, Xóa. Có nút xóa mọi mục đã xong.
5. Xóa một mục thì xóa bản sao, kết quả và các luồng chạy của nó. Cuộc trò chuyện, tệp đã nhận và bài học được giữ. Mục đang chạy phải dừng trước.
6. Trang kết quả: tiêu đề ngắn, yêu cầu đầy đủ gập lại, một nút mở cuộc trò chuyện. Hai bản đặt cạnh nhau, xem trước tệp thật (trang web, ảnh, bảng, văn bản), đổi tệp thì cả hai bên đổi theo. Lý do chọn hiện ngay trên đầu, viết bằng ngôn ngữ của yêu cầu và gọi bản bằng tên (hiện nằm trong bản ghi kỹ thuật, bằng tiếng Anh, gọi là A, B, C). Nút quyết định luôn thấy khi cuộn.
7. Kiểm tra của máy chủ chỉ hiện khi có lỗi hoặc có test. Chi phí và bản ghi kỹ thuật gập lại.
8. Đang chạy: hiện thời gian đã chạy và token đã dùng, cạnh số bước. Không đoán thời gian còn lại.
9. Bài học: mục gập ở cuối danh sách, xem và xóa từng bài.
10. Cuộc trò chuyện gốc đã bị xóa thì nói rõ và tắt nút nhận.

**Mã.** Giao diện là chính. Gateway thêm `DELETE /api/harness-search/experiments/{id}`, tên cuộc trò chuyện gốc và cờ "đang bận" trong danh sách. Lời dặn của phiên chọn thêm một câu về ngôn ngữ; cách chọn giữ nguyên. Không đổi `config.yaml` và cơ sở dữ liệu.

**Đã làm (2026-12-30).** Cả mười điểm.

- *Hai mức.* Hộp bắt đầu không còn theo `harness_search.profile`; mặc định đó chỉ còn cho API. Mục cũ được "Làm lại" thì giữ lựa chọn cũ, và phần nâng cao mở sẵn nếu lựa chọn đó không thuộc mức nào.
- *Xóa.* Gateway xóa các luồng chạy trước, bản ghi sau, nên xóa dở thì bấm lại là xóa tiếp. Bản cũ của những tệp mà kết quả đã nhận thay thế nằm trong thư mục của mục, nên mất theo; hộp hỏi nói rõ điều này.
- *Lý do chọn.* Phiên chọn vẫn gọi các bản là A, B, C vì nó không được biết bản nào là bản cải thiện. Trang ghi chú mỗi chữ là bản nào, ngay dưới lý do. Phương pháp `reference` giữ nguyên lời dặn gốc.
- *Xem trước* đọc tệp trong luồng của lượt chạy, nên hết khi luồng đó bị xóa. Phần thay đổi và kết quả đọc bản sao, nên vẫn còn.

**Kiểm chứng.** 77 test của `test_harness_search.py`, 76 test giao diện của trang và 21 test ngôn ngữ đều qua. Một lượt chạy thật với `gpt-6-luna` trên bản thử (dữ liệu bịa, 712 nghìn token): báo bận, tiến độ, so sánh, nhận kết quả rồi xóa; 6 luồng chạy mất, tệp đã nhận và tin nhắn còn. Lượt đó cho lý do tiếng Việt nhưng còn tên tiêu chí tiếng Anh, nên lời dặn có thêm nửa câu; nửa câu này chưa được chạy thật. Mục bài học chỉ được kiểm bằng test, vì lượt chạy không để lại bài học nào. Chưa đo mức "Kỹ hơn".

### 6.34 Mọi trang cùng khung với trang Công việc (người dùng yêu cầu và viết mã 2026-12-30)

Các trang trong khu làm việc nay dùng chung một khung: thanh đầu trang, tiêu đề, lề và chiều ngang tối đa như trang Công việc. Khung nằm ở `frontend/src/components/workspace/workspace-page.tsx`; quy tắc ghi trong `frontend/DESIGN.md`.

- *Trang đã đổi.* Trò chuyện, Agent, form tạo và sửa agent, Lịch chạy, Token, Trung tâm năng lực, trang của tiện ích, dự án, Thùng rác, Làm tốt yêu cầu, Nhóm và Hộp thư đến.
- *Màn hình rộng.* Lưới thêm cột thay vì kéo giãn thẻ. Form agent chia hai cột từ cỡ `xl`.
- *Ngoại lệ.* Khung đọc cuộc trò chuyện giữ chiều ngang vừa mắt đọc.

### 6.35 Khung bên hông nhiều tab để xem việc đã làm (duyệt và làm 2026-12-30)

Người dùng muốn xem kết quả ngay cạnh cuộc trò chuyện, như khung bên phải của Claude Code và Codex.

**Hiện trạng.** Khung bên phải chỉ chứa được một thứ mỗi lần: tệp, trình duyệt của agent, hỏi nhanh, chi tiết hoặc việc con. Mở thứ này thì thứ kia đóng. Phần thay đổi (diff) đã được ghi cho từng lượt chạy nhưng nằm trong một ngăn kéo riêng, phủ lên cuộc trò chuyện. Trang HTML xem được ngay; chương trình Python thì chỉ máy chủ tự mở để kiểm tra, người dùng không xem được.

**Thiết kế.**

1. *Đợt 1, khung nhiều tab.* Một hàng tab, nút `+`, phóng to, mở cửa sổ riêng, đóng. Mỗi cuộc trò chuyện nhớ các tab đang mở. Các phần đang có trở thành loại tab. Thêm tab Thay đổi (lượt mới nhất hoặc từng lượt của cả cuộc trò chuyện), tab Tệp (cây thư mục `outputs` và `workspace`) và tab Nhật ký (các bước, lệnh, test và kết quả in ra).
2. *Đợt 2, tab Chạy thử.* Chạy chương trình trong container kín đã có của `project_checks`, xem qua Chrome cách ly của Gateway bằng luồng hình của trang trình duyệt đã có. Mã của agent không chạy trong trình duyệt của người dùng. Bản chạy tắt khi đóng tab hoặc sau 15 phút không dùng; mỗi người một bản.
3. *Đợt 3, chỉ vào chỗ cần sửa.* Bấm một dòng diff hoặc một phần tử trên trang để đưa nó vào ô chat kèm lời nhắn.

**Giới hạn.** Chưa có Terminal gõ lệnh: cấu hình đang dùng tắt lệnh trên máy (`allow_host_bash: false`). Chạy thử chỉ mở được chương trình ASGI của Python và trang tĩnh, vì image hiện có không có Node.

**Đã làm.** Cả ba đợt, chưa commit. Phần máy chủ: `sandbox/project_preview.py`, `routers/project_preview.py`, `routers/thread_files.py`, danh sách thay đổi theo cuộc trò chuyện. Phần giao diện: `components/workspace/workbench/` và `core/workbench/`. Thêm đường WebSocket `/preview/stream` vào ba tệp nginx.

**Dùng thử thật trên bản riêng** (GPT-6 Luna viết trang quản lý đơn hàng): xem mã, chạy thử, nhập đơn, xóa đơn có hỏi lại, bấm vào nút và một dòng mã để nhận xét, agent sửa đúng hai chỗ (+3 −3) trong 24 giây, chạy bản mới. Các lỗi gặp và đã sửa: một yêu cầu phải chờ phê duyệt bị tách thành nhiều lượt nên thẻ thay đổi không hiện; nút `+` trôi khỏi thanh tab; ô nhận xét rộng hơn khung; lời báo trên trang làm trang dàn lại; không báo khi bản đang chạy cũ hơn tệp; thẻ thay đổi bị ép trên điện thoại.

**Số đo.** Trang mở sau 1,2–1,5 giây; bấm hoặc gõ tới lúc có hình mới 11–27 ms; trang đứng yên không gửi hình; trang động khoảng 33 hình/giây, 392 kB/giây. Mỗi bản chạy tốn thêm 460–600 MB RAM và trả lại hết khi dừng.

**Kiểm chứng.** Test nhỏ của các phần đã đổi, phép thử thật "trang không ra được mạng" với Docker và Chrome, tsc và ESLint đều đạt. Bộ Playwright đã sửa theo giao diện mới nhưng chưa chạy.

### 6.36 Đổi hẳn tên cũ, README mới và video giới thiệu (người dùng yêu cầu 2026-12-30)

- *Tên cũ.* Phần lưu trí nhớ đổi tên thành `vassilmem`. Cấu hình cũ vẫn chạy, vì `manager_class` nhận cả tên trước. Biểu tượng trang, chữ trong test, liên kết tới issue của kho gốc và bài viết giữ chỗ đã được thay hoặc bỏ. Bốn tệp `LICENSE` trong `examples/` giữ nguyên vì là thông báo pháp lý.
- *README.* Viết lại quanh những gì sản phẩm làm được: giao việc cho nhóm agent, xem và chạy thử kết quả, cài đặt, kiến trúc, bảng tài liệu. Các tính năng tắt sẵn được ghi rõ là tắt.
- *Video.* Quay từ giao diện thật trên bản chạy riêng với dữ liệu mẫu; đoạn chờ được tua nhanh và có ghi tốc độ.
- *Còn lại.* Xóa thư mục `backends/deermem/` sau khi cổng 2026 khởi động lại bằng mã mới.

### 6.37 Nhóm trộn nhiều nguồn model và video mới (người dùng yêu cầu 2026-12-31)

Người dùng muốn người xem thấy ngay rằng một nhóm có thể gồm agent chạy OpenAI, Claude và model trên máy.

- *Nhãn nguồn.* Model có thêm trường `provider`, chỉ để hiển thị và không gửi cho nhà cung cấp. Bộ chọn model, trang Agent, trang Nhóm và thẻ công việc ghi nguồn; model có `locality: local` ghi "Trên máy". Trình cài đặt tự điền nhãn.
- *Thử thật trên bản riêng.* Trưởng nhóm GPT-6.1 Terra, phần máy chủ GPT-6 Luna, phần trang và người duyệt Claude Sonnet 5.6, test và tài liệu Qwen4 35B trên máy. Việc nhỏ đầu tiên xong sau khoảng 6 phút, 3 test đạt.
- *Lỗi tìm thấy khi quay.* Nói thêm với nhóm lúc các phần sắp xong thì kế hoạch mới bị từ chối hai lần, chỉ vì từng phần xong đúng lúc trưởng nhóm đang nghĩ; việc dừng với một câu người dùng không trả lời được. Nay mỗi phần xong giữa chừng được bỏ qua một lần, không tính vào hai lần thử.
- *Claude từ 5.5 trở lên.* Các model này từ chối (lỗi 400) khi lịch sử hội thoại đã đổi mà yêu cầu vẫn mang khối suy nghĩ cũ, và VassilFlow có đổi tin cũ giữa các lượt chạy. Nay yêu cầu xin API bỏ các khối đó. Thử thật: cùng một lịch sử, trước là 400, sau là trả lời đúng. Còn lại: mỗi lượt mới mất phần suy nghĩ của lượt trước, muốn giữ thì phải thôi sửa tin cũ.
- *Kiểm tra đỏ trên GitHub.* Phần lớn test còn mô tả giao diện và cách chạy cũ, nên test được sửa. Một ca bắt đúng lỗi: mô tả agent phụ bị ẩn trong form agent, đã sửa trong mã. Các ca cần PostgreSQL, Helm hoặc POSIX chỉ xác nhận được trên GitHub.
- *Video.* Khoảng 1 phút 35, quay trên bản riêng: agent và nhóm ba nguồn, đề xuất, nhóm làm song song, nói thêm giữa chừng, Hộp thư, chạy thử và chỉ chỗ sửa, Improve requests, token theo model. Việc trong video (quầy cho mượn thiết bị) gồm 11 phần, xong sau khoảng 9 phút; 21 test của nó đạt khi chạy riêng. Nhóm không tự chạy được test vì bản riêng tắt lệnh shell.
- *Chưa làm.* Claude Code và Codex (ACP) làm thành viên của nhóm.

### 6.38 Dùng thử bằng việc khó (người dùng yêu cầu 2027-01-01)

Chạy trên bản riêng, cấu hình chép từ bản thật (bỏ Qwen, thêm GPT-6.2 Sol làm trưởng nhóm), dữ liệu bịa. Đáp án và bài kiểm tra viết trước khi giao việc.

**Đã sửa**

- *Nút Dừng bị khóa khi có thẻ xin phép.* Nay dừng được bất cứ lúc nào.
- *Mở lại trang thì tác vụ phụ đang chạy hiện "thất bại".* Nay hiện đang chạy; đoán sai thì tự rút lại.
- *Thẻ xin phép giấu nội dung.* Nay ghi rõ từ khóa, địa chỉ, đường dẫn hoặc lệnh, và nói khi nào thẻ còn phải chờ tác vụ phụ.
- *Câu trả lời bị cắt do máy chủ khởi động lại mà không báo gì.* Nay có thông báo và cách làm tiếp.
- *Một điểm nằm ngoài phần việc làm dừng cả tác vụ con.* Nay agent sửa hết phần của mình trước, trưởng nhóm chỉ nhận phần còn lại.
- *Người viết hợp đồng chung không biết tên tệp mà các phần sau đã được giao.* Nay agent thấy nội dung của những phần dựa vào kết quả của mình.
- *Lời nhắc sai khi đọc tệp nhị phân.* Nay nói đúng là cần công cụ chạy mã, không có thì nói với người dùng.
- *Dự án không có test Python bị ghi "không đạt".* Pytest trả mã 5 (không thấy test) từng bị tính là hỏng, nên trang nghiệm thu ghi "không đạt" cho 11 phần JavaScript chạy tốt. Nay không tính, và công cụ nói rõ nó chỉ chạy test Python.
- *Dấu tiếng Việt bị vỡ ở tiêu đề.* Georgia thiếu chữ Việt có dấu. Kỹ năng thiết kế giao diện nay bắt chọn phông có đủ chữ của ngôn ngữ trang; trang thử sau đó hiện đúng.
- *Nhãn.* Lý do của người duyệt không còn mang chữ "Bạn đã viết"; tác vụ con đang hỏi có đường dẫn "Trả lời ở hạng mục lớn"; hai chỗ tiếng Anh còn sót đã dịch.

**Còn mở**

- Người kiểm duyệt nghĩ thêm tình huống ngoài yêu cầu (thiết kế ở 6.39). Việc "báo cáo quý" đúng số ngay vòng đầu nhưng vẫn bị trả lại ba vòng; tổng cộng khoảng 2,9 triệu token, tính cả hai vòng trước khi có công cụ.
- Image văn phòng không có phần mềm Word hoặc Excel, nên agent không tự đếm được số trang Word và không tính lại được công thức bằng Excel; nó nói rõ điều này trong câu trả lời.
- Ở chế độ Hỏi, mỗi đoạn mã khác nhau hiện một thẻ. Chế độ Tự động bớt được việc này.
- Agent sửa xong thì không xem lại được bản gốc trước khi sửa, và không mở được tệp zip. Trong lần thử, tôi phải đặt bản gốc vào cho nó. Tệp zip nay mở được bằng `run_python`.
- Tác vụ con hỏi những câu mà trưởng nhóm trả lời được, nhưng câu hỏi lại đến thẳng người dùng.
- Agent trong chat đề xuất cả việc mà môi trường không làm được; bảng công việc vẫn lặp đủ số vòng dù agent đã nói không làm được. Thiết kế A bỏ nguyên nhân chính.
- Sau khi máy chủ khởi động lại, việc đang chạy phải bấm "Bắt đầu lại" từng cái. Không mất gì.
- Số token hiện ba kiểu viết khác nhau (`9,3 N`, `62.9K`, `1.343`).

**Thiết kế A: agent chạy mã an toàn (đã duyệt và làm xong 2027-01-01)**

Dùng lại công cụ `run_python` đang có cho phần Harness², vốn chạy trong container không mạng, không khóa, giới hạn CPU và RAM.

1. Mở công cụ cho chat và cho agent của bảng công việc khi chủ máy khai một môi trường trong `project_checks.environments`; mặc định vẫn tắt.
2. Tệp mà mã tạo ra được mang về. Mã chỉ ghi vào một thư mục kết quả trong container; máy chủ kiểm tra đường dẫn, số tệp và dung lượng rồi mới chép vào `outputs` hoặc `workspace`. Không nhận liên kết, không ghi đè tệp của dự án ngoài phần việc.
3. Một image có sẵn thư viện văn phòng: openpyxl, python-docx, matplotlib, pandas, Pillow. Cần tải thư viện một lần để dựng image, nên phải có sự đồng ý riêng.
4. Giải nén, đọc tệp UTF-16 và chạy test của chính mình cũng đi qua công cụ này.
5. Đạt khi: việc "báo cáo quý" ra đúng tệp Excel và Word khớp đáp án; mã cố ra mạng, đọc tệp ngoài hoặc ghi ngoài thư mục kết quả đều bị chặn.

**Thiết kế B: bớt thẻ xin phép khi tra cứu web (đã duyệt và làm xong 2027-01-01)**

1. Thẻ của công cụ tra cứu có thêm lựa chọn "Cho phép tra cứu web trong cuộc trò chuyện này", áp dụng cho mọi từ khóa và địa chỉ. Các công cụ khác giữ cách cũ: chỉ đúng thao tác đã duyệt.
2. Nhiều thẻ cùng công cụ gộp thành một thẻ có danh sách, duyệt một lần.
3. Rủi ro nói rõ trên thẻ: địa chỉ mà agent mở có thể mang theo nội dung cuộc trò chuyện. Chủ máy tắt lựa chọn này được.
4. Cách có ngay, không cần viết mã: thêm `web_search` và `web_fetch` vào `hitl_approval.allow_tools`, áp dụng cho mọi cuộc trò chuyện; hoặc dùng chế độ "Tự động", đã thử và không hỏi thẻ nào.

**Thiết kế C: cho agent xóa tệp (đã duyệt và làm xong 2027-01-01)**

1. Công cụ `delete_file` xóa từng tệp trong `workspace` hoặc `outputs`, không nhận thư mục, liên kết hay ký tự đại diện.
2. Trên bảng công việc, agent làm trên bản chép riêng, nên tệp thật chỉ mất khi người dùng nhận kết quả; trang nghiệm thu đã có chỗ liệt kê tệp bị xóa. Trong chat thường, mỗi lần xóa hiện thẻ xin phép.
3. Tệp bị xóa trong chat vào thùng rác của dự án để lấy lại được.

**Khác thiết kế**

- Thùng rác nằm trong mục "Đã xóa" ở thẻ Tệp của chính cuộc trò chuyện, không phải thùng rác dự án: thùng rác dự án cần có dự án và không trả tệp về cuộc trò chuyện được. Tệp được giữ tới khi cuộc trò chuyện bị xóa.
- Công cụ chạy mã chỉ dành cho agent chính và agent của bảng công việc. Tác vụ phụ không có.
- Nội dung chính sách phê duyệt đổi, nên quyền đã cấp và thẻ đang chờ từ trước hết hiệu lực một lần sau khi cập nhật.

**Dùng thử A, B, C với mô hình thật**

| Thử | Kết quả |
| --- | --- |
| Báo cáo quý trong chat | Ra Excel (công thức) và Word; doanh thu, lãi gộp, hoa hồng và năm món bán chạy khớp đáp án, bốn dòng bất thường để riêng |
| Báo cáo quý trên bảng | Khớp 8/8 con số đối chiếu; tôi dừng ở vòng năm vì người kiểm duyệt đi quá yêu cầu |
| Mã cố ra mạng, đọc thư mục ngoài, ghi ngoài thư mục kết quả, tạo liên kết | Cả bốn bị chặn hoặc không được lưu, và agent được báo rõ |
| Xóa tệp trong chat, khôi phục; xóa trên bảng rồi nhận | Đúng; trên bảng tệp thật chỉ mất khi nhận kết quả |
| Tra cứu web | Năm lượt gộp một thẻ; sau một lần cho phép, 33 bước và hai tác vụ phụ không hỏi lại; thu hồi thì hỏi lại |

Lần thử lộ hai lỗi, đã sửa: tham số tên `args` bị LangChain đổi tên nên mọi lời gọi `run_python` đều hỏng (bài kiểm tra cũ gọi thẳng hàm nên không thấy), và thẻ xin phép không hiện đoạn mã sắp chạy. Lần thử này tốn khoảng 1,3 USD.

**Kết quả từng việc**

| Việc | Kết quả |
| --- | --- |
| Tra cứu thuế cho quán cà phê | Đạt; có nguồn, tự đính chính |
| Chat 11 lượt đổi ý | Đúng hết so với đáp án |
| Nâng cấp tiệm sửa xe hai cơ sở | Đạt; 124 test, chẩn đoán đúng cả ba lời phàn nàn, báo cáo cũ giống hệt phần mềm gốc. Có trợ giúp: tôi giải nén mã nguồn và đặt bản gốc vào cho agent |
| Bảng tính không cần mạng | Đạt sau một lần góp ý; 102/106 bài kiểm tra viết trước, 4 chỗ lệch là chỗ đề bài không nói rõ |
| Trang bấm giờ nấu ăn, nhóm chia năm phần rồi làm lại một lần | Đạt sau một lần góp ý |
| Hướng dẫn bảng tính, chờ bảng tính xong | Tự bắt đầu khi bảng tính được nhận; cả năm ví dụ công thức đúng |
| Báo cáo quý ra Excel và Word | Không làm được; làm được sau thiết kế A, xem trên |
| Tắt đột ngột máy chủ khi bốn lượt đang chạy | Không mất gì, bấm một lần để làm tiếp |

Chi phí khoảng 30,6 USD, trong đó Claude (kiểm duyệt và một kỹ sư) khoảng 26 USD.

### 6.39 Người kiểm duyệt chỉ trả bài vì điều thuộc yêu cầu (đã duyệt, làm xong và lên cổng 2026 ngày 2027-01-02)

**Chuyện đã xảy ra.** VF-1, báo cáo quý: các con số đúng ngay khi có tệp. Người kiểm duyệt vẫn trả lại ba lần liên tiếp, mỗi lần ba điểm hoàn toàn mới. Đọc lại 9 điểm đó: 1 điểm đáng trả lại (làm theo đúng hướng dẫn của tệp mà dòng 200 cái vẫn không vào tổng), 1 điểm lưng chừng (sắp xếp bằng bộ lọc làm lệch trang dòng để riêng), 7 điểm là tình huống tự nghĩ ra, như đổi mã hàng, đổi tên cửa hàng, gõ số trả nhiều hơn số bán. Một điểm ở lần cuối là lỗi trong chính cột mà agent thêm vào để chiều điểm của lần trước. Từ khi có tệp, việc này tốn khoảng 2,6 triệu token.

**Nguyên nhân.** Lời dặn đã có câu "tình huống tự nghĩ ra thì không chặn", nhưng:

- Lời dặn cũng bảo người kiểm duyệt thử đổi lựa chọn, lặp thao tác và tìm cho ra lỗi, rồi để chính người đó tự xếp loại. Loại `broken` không cần trích lời chủ việc.
- Một câu rộng của chủ việc như "để tôi sửa số thì tự tính lại" bị hiểu thành mọi kiểu sửa.
- Máy chủ chỉ dừng khi *cùng một* điểm còn lại sau hai lần sửa. Điểm mới mỗi vòng thì đi tới hết sáu lượt.
- Việc chạy được mã (6.38) giúp tìm ra nhiều tình huống hơn nhưng không phải gốc. Giữ công cụ đó, vì nhờ nó người kiểm duyệt mở được Excel và Word.

**Không cắt bớt vòng duyệt.** Ở các việc khác của bản thử, 7 điểm mới chỉ lộ ra từ vòng hai trở đi đều là lỗi thật, ví dụ dán từ Excel làm mất ô bên cạnh. Cắt theo số vòng sẽ bỏ lọt chúng.

**Đã đo trước khi viết** (trên các lần duyệt đã lưu của bản thử, dữ liệu giả, mỗi cách hai lượt, tổng khoảng 1,2 USD):

| Cách | 9 điểm của VF-1 | 56 điểm chặn của các việc khác |
| --- | --- | --- |
| Người đọc thứ hai đánh giá "có thuộc yêu cầu không" | Chỉ gạt 2 | Gạt 1 |
| Hỏi sự việc: "phải làm gì với kết quả thì lỗi mới hiện ra", `gpt-6.1-terra` | Gạt 7, giữ điểm đáng trả lại; hai lượt giống nhau | Gạt 2 |
| Cùng câu hỏi, `gpt-6-luna` | Gạt 5, thêm 1 điểm hai lượt khác nhau | Hai lượt khác nhau ở 2 điểm |

Hỏi ý kiến thì model nào cũng dễ đồng tình với lỗi được mô tả khéo. Hỏi sự việc thì không.

**Quy tắc.**

1. Khi người kiểm duyệt muốn trả bài, máy chủ gọi model của người đó thêm một lần ngắn, không công cụ, không kèm lời xếp loại cũ. Chỉ hỏi cho từng điểm `request` và `broken`: phải làm gì với kết quả thì lỗi mới hiện ra?
   - `nothing`: không làm gì, mở ra hoặc chạy là thấy; phần còn thiếu cũng thuộc loại này.
   - `named`: thao tác mà lời chủ việc nhắc tới, kèm trích dẫn. Lời về một thao tác chỉ tính cho thao tác đó.
   - `offered`: thao tác mà kết quả cố ý đưa ra (nút, biểu mẫu, lệnh, bước trong hướng dẫn), với dữ liệu nhập đúng.
   - `other`: còn lại, gồm dữ liệu tự nó đã sai, hoặc đổi cách tổ chức dữ liệu mà cả chủ việc lẫn hướng dẫn không nói tới.
2. **Máy chủ quyết định theo câu trả lời.** Ba loại đầu trả bài như hiện nay. `other` thành loại điểm mới `extra`, tức "Gợi ý ngoài yêu cầu". Chỉ còn `extra` thì bài được cho qua.
3. **`extra` không giao cho agent sửa**, kể cả khi bài bị trả vì điểm khác. Khác với `later`: sửa chúng làm kết quả phình ra và sinh điểm mới.
4. Không mất gì: mọi `extra` nằm ở phần kết quả của thẻ, kèm "Hiện ra khi…". Chủ việc chọn điểm nào thì nhờ làm điểm đó. Việc con dồn `extra` lên việc chính.
5. `contract`, `elsewhere`, `later`, `note`, kiểm tra của máy chủ và các giới hạn vòng giữ nguyên. Việc được đặt tự nhận không dừng vì `extra`.
6. Lần gọi thêm bị lỗi hoặc trả lời không đọc được thì trả bài như hiện nay.
7. Điểm đã bị gạt được đưa vào bản tóm tắt cho lần duyệt sau kèm câu "chủ việc sẽ quyết định, không nêu lại".

**Ước tính.** Một lần hỏi thêm tốn khoảng 2.200 token; một vòng làm lại của VF-1 tốn 600.000 đến 880.000. Nếu quy tắc này có sẵn, VF-1 dừng ở khoảng 1,5 triệu token thay vì 2,6. Điểm "gõ số trả nhiều hơn số bán" hiện vẫn bị xếp là `named`; nếu không chỉnh được câu hỏi thì việc này mất thêm một vòng, khoảng 2,4 triệu.

**Rủi ro.**

- Gạt nhầm lỗi thật. Trong 56 điểm có 2 điểm bị gạt: một điểm đi cùng lỗi khác nên bài vẫn bị trả, nhưng điểm đó không được giao sửa; một điểm là lỗi thật (bấm Back thì đồng hồ không chạy lại). Cả hai vẫn hiện cho chủ việc.
- Bộ đo có ít điểm thuộc loại cần gạt, và cả 9 đều từ một việc. Bước 1 dưới đây phải thêm trường hợp khác.
- Câu trả lời của Luna kém ổn định hơn Terra.

**Thứ tự làm và điều kiện dừng.**

1. Chỉnh câu hỏi để "dữ liệu tự nó đã sai" được xét trước, thêm ít nhất 10 điểm loại cần gạt từ hai việc khác, đo lại. Chỉ đi tiếp khi vẫn giữ điểm đáng trả lại của VF-1, gạt ít nhất 6 trong 7 điểm tự nghĩ ra, và gạt nhầm không quá 2 trong 56.
2. Máy chủ, giao diện, tài liệu, test trong bộ kiểm tra của bảng công việc.
3. Chạy thật lại VF-1 và một việc có lỗi cài sẵn trên bản riêng. Cả hai bước đo dự kiến 2 đến 4 USD.
4. Cập nhật cổng 2026 khi người dùng đồng ý.

**Tắt được:** `work_board.weigh_points: false` trở về cách hiện nay.

**Đã làm (2027-01-02).** Câu hỏi và cách đọc trả lời ở `work_review.py` (`WEIGH_RULES`, `weigh_text`, `weighed`), lần gọi ở `WorkBoardService._weigh`, công tắc `work_board.weigh_points`, nhóm "Gợi ý ngoài yêu cầu" trên thẻ kết quả và trên thẻ đã xong. Model và quyền dùng model lấy theo đúng lượt chạy của người kiểm duyệt.

**Đo lại bằng chính mã sản phẩm**, câu hỏi bản cuối:

| Điểm | `gpt-6.1-terra` | `gpt-6-luna` |
| --- | --- | --- |
| Điểm đáng giữ của VF-1 | Giữ 8/8 lượt | Giữ 8/8 lượt |
| 7 điểm tự nghĩ ra của VF-1 | Gạt cả 7, 8/8 lượt | 6 điểm bị gạt ở đa số lượt, 1 điểm chỉ 1/8 |
| 56 điểm thật của các việc khác | Gạt nhầm 0, hai lượt | Gạt nhầm 0, hai lượt |
| 13 điểm thuộc loại cần gạt, từ 8 việc khác | 10 gạt cả hai lượt | 12 gạt cả hai lượt |

13 điểm ở hàng cuối do người làm tự viết theo đề bài của các việc đó, vì các lần duyệt đã lưu không có đủ điểm loại này. Chúng cho biết ít hơn điểm của người kiểm duyệt thật.

Chạy thật làm đổi câu hỏi hai lần, mỗi lần đều đo lại:

- Mã phụ mà agent để lại trong thư mục làm việc không chạy được ở nơi khác: trả bài vì một tệp chủ việc không xin. Nay thuộc `other`.
- Chủ việc chọn một gợi ý, bản sửa chưa đủ, và lần duyệt sau lại xếp điểm đó thành gợi ý. Nay điều chủ việc đã chọn là `named`.

**Chạy thật trên bản riêng.**

- Việc có lỗi cài sẵn (agent được dặn lặng lẽ bỏ sót yêu cầu cuối): bị trả lại ngay vòng đầu, sửa xong, qua ở vòng hai.
- Làm lại VF-1 từ đầu (VF-36): tự kết thúc sau bốn lượt làm, thẻ có 4 gợi ý, doanh thu, lãi gộp, top 5 và hoa hồng khớp đáp án tính sẵn. VF-1 cũ đến vòng ba sau khi có tệp vẫn bị trả và phải dừng tay. Mỗi bên chỉ một lần chạy, nên đây là dấu hiệu, chưa phải bằng chứng. Trong ba lần trả bài, hai lần là lỗi đáng trả (đổi loại hợp đồng mà hoa hồng không theo; làm đúng hướng dẫn mà dòng 200 cái không vào tổng), một lần là mã phụ nói trên.
- **Chọn một gợi ý thì vòng lặp quay lại.** Điểm được chọn đã sửa, nhưng hai lần duyệt sau trả thêm ba điểm mới kiểu "sửa dữ liệu cho thành trùng hoặc sai rồi xem có tính lại đúng không". Việc được dừng tay khi đang làm vòng ba.
- **Không tiết kiệm token như ước tính.** VF-36 tốn khoảng 2,5 triệu token đến lần sẵn sàng đầu, thêm 1,5 triệu sau khi chọn gợi ý. VF-1 khoảng 2,6 triệu mà chưa xong. Người kiểm duyệt vẫn tìm ra lỗi thật rải qua nhiều vòng; quy tắc này không chữa điều đó.

**Giới hạn còn lại.** Khi yêu cầu nói rộng, như "sửa dữ liệu có thể tính lại", điểm tự nghĩ ra vẫn lọt vì nối được với lời chủ việc: sửa mã hóa đơn để tạo hai dòng trùng (Terra giữ 6/8 lượt). Đã thử ba cách viết câu về lời chủ việc nói sau trên hai báo cáo: không cách nào chặn được hết, và bỏ câu đó thì điểm chủ việc đã chọn bị xếp thành gợi ý 7/8 lượt. Giữ bản đã đo đầy đủ, không chỉnh thêm theo một việc. Luna phân loại kém ổn định hơn Terra. Token của lần gọi thêm (khoảng 2.600 đến 3.300) không nằm trong số token của thẻ.

**Cân nhắc nhưng không làm.** Giới hạn số vòng hoặc token (bỏ lọt lỗi thật, và người dùng không muốn trần token). Chỉ sửa lời dặn người kiểm duyệt (câu cấm đã có mà không giữ được). Lấy lại công cụ chạy mã của người kiểm duyệt.
