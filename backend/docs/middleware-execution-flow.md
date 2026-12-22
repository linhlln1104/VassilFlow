# Middleware execution and composition

VassilFlow uses LangChain agent middleware within its LangGraph runtime. The declared middleware list and hook execution order are related but not identical: before hooks run forward, after hooks run in reverse, and wrap hooks nest around the handler. A middleware's position must be chosen for the hook it implements.

## Three composition paths

| # | Middleware | `before_agent` | `before_model` | `after_model` | `after_agent` | `wrap_model_call` | `wrap_tool_call` | 主 Agent | Subagent | 来源 |
|---|-----------|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|------|
| 0 | ThreadDataMiddleware | ✓ | | | | | | ✓ | ✓ | `sandbox` |
| 1 | UploadsMiddleware | ✓ | | | | | | ✓ | ✗ | `sandbox` |
| 2 | SandboxMiddleware | ✓ | | | ✓ | | | ✓ | ✓ | `sandbox` |
| 3 | DanglingToolCallMiddleware | | | ✓ | | ✓ | | ✓ | ✓ | 始终开启 |
| 4 | GuardrailMiddleware | | | | | | ✓ | ✓ | ✓ | *Phase 2 纳入* |
| 5 | ToolErrorHandlingMiddleware | | | | | | ✓ | ✓ | ✓ | 始终开启 |
| 6 | SummarizationMiddleware | | ✓ | | | | | ✓ | ✗ | `summarization` |
| 7 | TodoMiddleware | | ✓ | ✓ | | ✓ | | ✓ | ✗ | `plan_mode` 参数 |
| 8 | TitleMiddleware | | | ✓ | | | | ✓ | ✗ | `auto_title` |
| 9 | MemoryMiddleware | | | | ✓ | | | ✓ | ✗ | `memory` |
| 10 | ViewImageMiddleware | | | | | ✓ | | ✓ | ✗ | `vision` |
| 11 | LoopDetectionMiddleware | ✓ | | ✓ | ✓ | ✓ | | ✓ | ✗ | 始终开启 |
| 12 | SubagentLimitMiddleware | | | ✓ | | | | ✓ | ✗ | `subagent` |
| 13 | ClarificationMiddleware | | | | | | ✓ | ✓ | ✗ | 始终最后 |

主代理和子代理的共用中间件由 `build_lead_runtime_middlewares` 和 `build_subagent_runtime_middlewares` 组装，两者都启用 `DanglingToolCallMiddleware`。

主代理和子代理收到只有解析失败的工具调用、没有可见文字的回复时，
`DanglingToolCallMiddleware` 会在本轮结束前给出错误提示，保留原调用供下次请求补齐
`ToolMessage`。启用澄清且模型调用了 `ask_clarification` 时，
`ClarificationMiddleware` 会先移除同批的其他可执行工具。
如果 `ask_clarification` 参数解析失败，且没有可执行的澄清调用和可见文字，
本轮也会返回上述错误提示。

## Full lead-agent declaration order

The current composition starts with the shared runtime chain, optionally prefixed by Agent policy. It then adds:

1. Dynamic context, server-owned capability middleware, skill activation, and durable context.
2. Configured summarization and optional Todo middleware.
3. Enabled token-budget middleware, followed by token-usage middleware when reporting or budget accounting is needed.
4. Title and memory middleware, plus vision middleware when the selected model supports it.
5. Deferred-tool filtering when needed, then system-message coalescing.
6. Optional subagent limit and loop detection, custom middleware, enabled safety-finish handling, and clarification last.

The shared runtime builder owns tool-result sanitization, thread/sandbox setup, upload handling for the lead, dangling-call repair, model/tool error handling, guardrails, sandbox audit, read-before-write checks, and progress reporting. Feature configuration determines which instances exist.

## Ordering constraints

- The lead declares `TokenBudgetMiddleware` before `TokenUsageMiddleware`. Reverse `after_model` execution then aggregates usage before budget enforcement decides whether the next tools may execute.
- Tool-progress wrapping is outside tool-error handling so completion/failure events reflect the handled outcome. The builder checks this relationship.
- Safety-finish handling runs before earlier after-model consumers can act on provider-truncated tool calls.
- Clarification is placed last in the lead chain. Keep its interrupt/resume behavior intact when adding middleware.
- Capability middleware instances are resolved by trusted server adapters; avoid mutable shared instances across unrelated runs.
- Every `before_model` and `after_model` hook becomes its own graph node, so it costs one step of `recursion_limit` on every model call. The lead chain spends about 20 steps per model call (measured with the default chain), which is why a limit of 1000 allows only about 47 calls. Implement guards and observers with `wrap_model_call` or `wrap_tool_call` where possible; the [progress guard](PROGRESS_GUARD.md) does, and it measures the per-call cost to reserve the last call for a report. The [write check](RUN_VERIFICATION.md) also uses only `wrap_tool_call`.

Subagents receive their own configured guards, including independent budget instances. They do not inherit every lead-only feature merely because the parent uses it.

## Custom middleware

For configuration-driven composition, use the lead factory's custom middleware hook or a capability adapter. For direct factory composition, use `extra_middleware` with `Next`/`Prev` anchors, or provide a complete `middleware` list. The latter takes over the chain and cannot be combined with feature-driven assembly.

A synchronous hook that performs file, database, or network I/O can block asynchronous graph execution. Implement the async hook and offload blocking operations where needed; see [blocking I/O validation](BLOCKING_IO_DETECTION.md).

    classDef beforeNode fill:#a0a8b5,stroke:#636b7a,color:#2d3239
    classDef modelNode fill:#b5a8a0,stroke:#7a6b63,color:#2d3239
    classDef wrapModelNode fill:#a8a0b5,stroke:#6b637a,color:#2d3239
    classDef afterModelNode fill:#b5a0a8,stroke:#7a636b,color:#2d3239
    classDef afterAgentNode fill:#a0b5a8,stroke:#637a6b,color:#2d3239
    classDef terminalNode fill:#a8b5a0,stroke:#6b7a63,color:#2d3239

    class TD,UL,SB,LD_BA beforeNode
    class DTC_WM,VI,LD_WM wrapModelNode
    class M modelNode
    class LD,SL,TI afterModelNode
    class LD_CLEAN,SBR,MEM afterAgentNode
    class START,END terminalNode
```

## 时序图

```mermaid
sequenceDiagram
    participant U as User
    participant TD as ThreadDataMiddleware
    participant UL as UploadsMiddleware
    participant SB as SandboxMiddleware
    participant LD as LoopDetectionMiddleware
    participant DTC as DanglingToolCallMiddleware
    participant VI as ViewImageMiddleware
    participant M as MODEL
    participant SL as SubagentLimitMiddleware
    participant TI as TitleMiddleware
    participant MEM as MemoryMiddleware

    U ->> TD: invoke
    activate TD
    Note right of TD: before_agent 创建目录

    TD ->> UL: before_agent
    activate UL
    Note right of UL: before_agent 扫描上传文件

    UL ->> SB: before_agent
    activate SB
    Note right of SB: before_agent 获取沙箱

    SB ->> LD: before_agent
    activate LD
    Note right of LD: before_agent 清理同 thread 旧 run 的 pending warning
    LD ->> DTC: wrap_model_call
    activate DTC
    Note right of DTC: wrap_model_call 补悬空 ToolMessage

    DTC ->> VI: wrap_model_call
    activate VI
    Note right of VI: wrap_model_call 把图片 base64 追加到请求（不写入 state）
    VI ->> LD: wrap_model_call
    Note right of LD: wrap_model_call drain 当前 run warning 并追加到末尾
    LD ->> M: messages + tools
    activate M
    M -->> SL: AI response
    deactivate M

    activate SL
    Note right of SL: after_model 截断多余 task
    SL -->> LD: after_model
    deactivate SL

    Note right of LD: after_model 检测已准入批次；warning 入队，hard-stop 清 tool_calls
    LD -->> TI: after_model
    deactivate LD

    activate TI
    Note right of TI: after_model 生成标题
    TI -->> VI: done
    deactivate TI

    deactivate VI

    DTC -->> SB: done
    deactivate DTC

    Note right of LD: after_agent 清理当前 run 未消费 warning

    Note right of MEM: after_agent 入队记忆

    Note right of SB: after_agent 释放沙箱
    SB -->> UL: done
    deactivate SB

    UL -->> TD: done
    deactivate UL

    TD -->> U: response
    deactivate TD
```

## 洋葱模型

列表位置决定在洋葱中的层级 — 位置 0 最外层，位置 N 最内层：

```
进入 before_*：   [0] → [1] → [2] → ... → [7] → MODEL
进入 wrap_model_call： [3] → [10] → [12] → MODEL（外→内，同样正序）
退出 after_*：    MODEL → [13] → [11] → ... → [6] → [3] → [2] → [0]
                          ↑ 最内层最先执行
```

> [!important] 核心规则
> 列表最后的 middleware，其 `after_model` **最先执行**。
> ClarificationMiddleware 在列表末尾，所以它第一个拦截 model 输出。

## 对比：真正的洋葱 vs VassilFlow 的实际情况

### 真正的洋葱（如 Koa/Express）

每个 middleware 同时负责 before 和 after，形成对称嵌套：

```mermaid
sequenceDiagram
    participant U as User
    participant A as AuthMiddleware
    participant L as LogMiddleware
    participant R as RateLimitMiddleware
    participant H as Handler

    U ->> A: request
    activate A
    Note right of A: before: 校验 token

    A ->> L: next()
    activate L
    Note right of L: before: 记录请求时间

    L ->> R: next()
    activate R
    Note right of R: before: 检查频率

    R ->> H: next()
    activate H
    H -->> R: result
    deactivate H

    Note right of R: after: 更新计数器
    R -->> L: result
    deactivate R

    Note right of L: after: 记录耗时
    L -->> A: result
    deactivate L

    Note right of A: after: 清理上下文
    A -->> U: response
    deactivate A
```

> [!tip] 洋葱特征
> 每个 middleware 都有 before/after 对称操作，`activate` 跨越整个内层执行，形成完美嵌套。

### VassilFlow 的实际情况

不是洋葱，是管道。大部分 middleware 只用一个钩子，不存在对称嵌套。多轮对话时 before_model / after_model 循环执行：

```mermaid
sequenceDiagram
    participant U as User
    participant TD as ThreadData
    participant UL as Uploads
    participant SB as Sandbox
    participant LD as LoopDetection
    participant DTC as DanglingToolCall
    participant VI as ViewImage
    participant M as MODEL
    participant SL as SubagentLimit
    participant TI as Title
    participant MEM as Memory

    U ->> TD: invoke
    Note right of TD: before_agent 创建目录
    TD ->> UL: .
    Note right of UL: before_agent 扫描文件
    UL ->> SB: .
    Note right of SB: before_agent 获取沙箱
    SB ->> LD: .
    Note right of LD: before_agent 清理 stale pending warning

    loop 每轮对话（tool call 循环）
        SB ->> DTC: .
        Note right of DTC: wrap_model_call 补悬空工具结果
        DTC ->> VI: .
        Note right of VI: wrap_model_call 把图片追加到请求
        VI ->> LD: .
        Note right of LD: wrap_model_call 注入当前 run warning
        LD ->> M: messages + tools
        M -->> LD: AI response
        Note right of LD: after_model 检测循环/排队 warning
        LD -->> SL: .
        Note right of SL: after_model 截断多余 task
        SL -->> TI: .
        Note right of TI: after_model 生成标题
    end

    Note right of LD: after_agent 清理当前 run pending warning
    LD -->> MEM: .
    Note right of MEM: after_agent 入队记忆
    MEM -->> SB: .
    Note right of SB: after_agent 释放沙箱
    SB -->> U: response
```

> [!warning] 不是洋葱
> 大部分 middleware 只用一个阶段。SandboxMiddleware 使用 `before_agent`/`after_agent` 做资源获取/释放；LoopDetectionMiddleware 也使用这两个钩子，但用途是清理 run-scoped pending warnings，不是资源生命周期对称。`before_agent` / `after_agent` 只跑一次，`before_model` / `after_model` / `wrap_model_call` 每轮循环都跑。

硬依赖只有 2 处：

1. **ThreadData 在 Sandbox 之前** — sandbox 需要线程目录
2. **Clarification 在列表最后** — `wrap_tool_call` 处理 `ask_clarification` 时优先拦截，并通过 `Command(goto=END)` 中断执行

### 结论

| | 真正的洋葱 | VassilFlow 实际 |
|---|---|---|
| 每个 middleware | before + after 对称 | 大多只用一个钩子 |
| 激活条 | 嵌套（外长内短） | 不嵌套（串行） |
| 反序的意义 | 清理与初始化配对 | 影响 `after_model` / `after_agent` 的执行优先级 |
| 典型例子 | Auth: 校验 token / 清理上下文 | ThreadData: 只创建目录，没有清理 |

## 关键设计点

### ClarificationMiddleware 为什么在列表最后？

位置最后使它在工具调用包装链中优先拦截 `ask_clarification`。如果命中，它返回 `Command(goto=END)`，把格式化后的澄清问题写成 `ToolMessage` 并中断执行。

### SandboxMiddleware 的对称性

`before_agent`（正序第 3 个）获取沙箱，`after_agent`（反序第 1 个）释放沙箱。外层进入 → 外层退出，天然的洋葱对称。

### LoopDetectionMiddleware 为什么同时用多个钩子？

`after_model` 只做检测：重复工具调用达到 warning 阈值时，把 warning 放入 `(thread_id, run_id)` 作用域的 pending 队列。真正注入发生在下一次 `wrap_model_call`：此时上一轮 `AIMessage(tool_calls)` 对应的 `ToolMessage` 已经在请求里，warning 追加在末尾，不会破坏 OpenAI/Moonshot 的 tool-call pairing。`after_agent` 清理当前 run 没被消费的 warning；检测历史保留在同一 run 内，供目标续跑共享预算，新 run 使用独立预算。

重复判定以整批调用的参数和结果指纹为依据，忽略批内执行顺序、调用 ID、回执等临时元数据。每轮先按 AIMessage 的调用实例配对上一批结果，再用同参调用最近的结果估计当前尚未执行的批次；结果返回后修正这次记录。成功结果不同会分别计数，所以正常的读取、修改、重新读取不会仅因参数相同而被拦截。范围读取还使用读写门禁附带的完整文件哈希，能识别未显示部分的版本变化。无效版本标记会被忽略。

相同成功结果仍会累计；结构化错误忽略变化的诊断文本，缺失、无法配对或无法序列化的结果退回调用模式保护。结果循环变化也会在最近窗口内累计各自的重复次数，而不是每次变化都清空历史。结果指纹只保留在有界的进程内历史中，不写入检查点或日志。默认仍在第 3 次重复请求警告、第 5 次强停；当前请求执行前只能依据已有结果判断。结果变化并不保证任务取得实质进展，因此每种工具的独立频率预算仅作为 INFO 指标观测（`action=observe_only`），不会触发 warning 或强停；只有基于参数/结果哈希的重复检测会产生警告并在阈值下硬停。
