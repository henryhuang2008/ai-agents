# 大模型 Agent 容错架构设计指南：重试机制、回退策略与防死循环护栏

在构建基于大语言模型（LLM）的 Agent 系统时，子任务拆解失败或外部工具（Tool）调用报错是高频常态。如果缺乏严谨的工程护栏，Agent 极易陷入**“调用报错 -> 盲目重试 -> 再次报错 -> 上下文溢出”**的死循环，导致 Token 成本失控甚至服务雪崩。

本指南系统阐述生产级 Agent 容错架构的三大核心支柱：**分层重试机制**、**多级回退（Fallback）策略**与**确定性防死循环护栏**，并提供基于 **LangGraph** 的标准架构参考。

---

## 一、 核心设计原则

1. **关注点分离（控制面与业务面解耦）**
   * **基础设施层**负责处理网络抖动、限流等瞬时故障，不消耗 LLM 上下文。
   * **模型语义层**仅处理参数格式错误、查询条件不匹配等需要“推理修正”的异常。
2. **结构化错误反馈（Actionable Error Messages）**
   * 工具返回给模型的报错绝不能只是冰冷的状态码（如 `500 Error`），而必须包含**“错误原因 + 明确修复建议”**，降低模型自愈的推理难度。
3. **确定性状态收口（Deterministic Guardrails）**
   * 永远不要完全依赖 Prompt 约束模型“不要死循环”，必须在编排引擎的代码层设置硬性的**预算上限**与**状态机熔断路径**。

---

## 二、 分层重试机制（Layered Retry Mechanism）

根据异常的性质将错误划分为三个层级，采取截然不同的处理策略：

| 错误层级 | 典型异常场景 | 处理主体 | 执行策略 | 是否消耗 LLM Token |
| :--- | :--- | :--- | :--- | :--- |
| **1. 瞬时基础设施错误**<br>*(Transient Errors)* | 网络超时 (`TimeoutError`)、连接重置、网关 502/503、API 限流 (429) | **代码调度层** | **指数退避（Exponential Backoff）+ 随机抖动（Jitter）**，静默重试 2~3 次 | **否**（对模型透明） |
| **2. 语义与参数错误**<br>*(Semantic Errors)* | 日期格式错误、必填字段缺失、SQL 语法错误、枚举值越界 | **LLM 反思层**<br>*(Reflexion)* | 将包含修复建议的报错信息作为 `ToolMessage` 喂回模型，限制最多修正 2 次 | **是**（引导模型改参重调） |
| **3. 致命与权限错误**<br>*(Fatal Errors)* | 401/403 无权限 (`PermissionError`)、目标资源物理不存在、余额不足 | **状态路由层** | **禁止重试**，立即中断当前工具路径，直接进入 Fallback 或人工介入 | **否**（直接跳转降级） |

### 写操作幂等性（Mutation Idempotency）
只有每个逻辑写操作携带稳定的幂等键，基础设施重试才是安全的。本示例根据工具名和规范化参数生成幂等键：

```python
idempotency_key = f"{config.idempotency_key_prefix}:{action_signature}"
```

声明了 `idempotency_key: str` 参数的工具会自动收到该键。底层服务或数据库必须以此键作为去重身份，并在重复键到达时返回原始结果。Agent 同时会在图状态中保存成功结果，因此在同一个持久化 Thread 中重复调用相同逻辑操作时，会直接返回 `IDEMPOTENCY_HIT`，不会再次发起工具 I/O。

只有在创建新的逻辑写操作时才生成新键，不要在每次重试或每次模型回复时生成。相同参数对应同一个键，不同参数对应不同键。

### 工程最佳实践：上下文自动瘦身（Context Pruning）
当模型在经历 1~2 次语义反思后终于调用成功时，历史对话中会残留大量无用的“错误调用 + 报错堆栈”消息。建议利用状态机的消息删除机制（如 LangGraph 的 `RemoveMessage`），**在重试成功后自动成对清理失败的 `AIMessage` 和 `ToolMessage`**，防止无效日志污染后续推理注意力并大幅压缩 Token 消耗。

---

## 三、 多级回退策略（Multi-Tier Fallback Strategy）

当某条执行路径彻底走不通时，系统应按优先级逐级降级，确保任务“优雅失败（Graceful Degradation）”而非直接崩溃：

1. **第一级：工具级平替（Tool Substitution）**
   * 在工具注册表中预配置主备映射关系（例如：`primary_db_query` -> `backup_cache_query`；`google_search` -> `bing_search`）。
   * 当主工具抛出致命错误时，路由层自动向模型注入提示：`[SYSTEM_HINT] 主工具不可用，请立即切换至备用工具完成查询。`
2. **第二级：动态重规划（Dynamic Re-planning）**
   * 在 Plan-and-Execute（计划-执行）架构中，当某个子任务在 DAG（有向无环图）中标记为不可恢复失败时，将当前已完成的上下文与失败原因交还给 **Planner 节点**，要求其剪枝原路径并生成替代方案。
3. **第三级：人工介入挂起（Human-in-the-Loop, HITL）**
   * 涉及高风险写操作（如数据库变更、资金交易）或无可用平替工具时，利用状态机持久化快照（Checkpointer）与原生中断机制（如 `interrupt()`）暂停任务，向前端抛出审批/补充信息卡片，待用户提供指令后从断点无缝恢复。
4. **第四级：安全熔断兜底（Safe Circuit-Breaker Summary）**
   * 调用**未绑定任何工具（Plain LLM）**的纯文本模型进行最终收口，强制要求其：**仅总结目前已成功获取的阶段性信息，坦诚告知用户哪一步受阻及原因，严禁编造缺失数据。**

---

## 四、 防死循环逻辑（Anti-Loop Guardrails）

大模型最常见的死循环模式是：**“调用工具 A(参数 X) 报错 -> 尝试反思 -> 再次原封不动地调用工具 A(参数 X) -> 再次报错”**。必须通过以下三重硬性护栏进行拦截：

### 1. 动作签名去重（Action Signature Hashing）
* 在状态中维护一个已执行动作的指纹集合 `executed_signatures`。
* 每次工具实际执行前，对工具名和规范化排序后的参数计算哈希：
  ```python
  canonical_args = json.dumps(args, sort_keys=True, ensure_ascii=False)
  signature = hashlib.sha256(f"{tool_name}:{canonical_args}".encode("utf-8")).hexdigest()
  ```
* **拦截机制**：若 `signature` 已存在于历史集合中，**在发起实际 I/O 前直接拦截**，累计连续错误计数，并向模型返回强警告：*“严禁使用完全相同的参数重复调用该工具，请更换参数、切换工具或直接结束。”*

### 2. 多维度预算熔断（Budget Limits）
* **全局最大步数（`max_steps`）**：限制单次会话的总 ReAct 循环上限（通常设为 `10~15` 步），达到上限强制跳入安全兜底节点。
* **连续失败阈值（`max_consecutive_errors`）**：一旦连续报错达到 `3` 次（无论是否为同一工具），立即触发熔断降级；只要有任意一次工具调用成功，则将该计数器清零。
* **耗时与 Token 成本上限**：在网关或回调层监控单次请求的总执行时间（Timeout）与累计 Token 消耗，防止长尾阻塞。

### 3. 确定性有向图状态机（FSM / StateGraph Routing）
摒弃完全自由的 `while True` 循环，使用有限状态机明确约束状态跃迁边界：

```text
                       ┌──────────────────────────┐
                       ▼                          │
[START] ──> [Agent Decision] ──(有工具调用)──> [Safe Tool Node]
                   │                              │
            (步数耗尽 / 无调用)            ┌───────┼───────┐
                   │                      ▼       ▼       ▼
                   ▼                  (成功)  (语义错)  (致命错/熔断)
          [Fallback / END]                │       │       │
                   ▲                      │   (次数<3)    ├──(有平替)──> [Agent]
                   │                      │       │       ├──(需审批)──> [Human Node]
                   └──────────────────────┴───────┴───────┴──(无解)────> [Fallback Node]
```

---

## 五、 可观测性与监控指标（Observability）

为了持续优化 Prompt 与工具稳定性，建议在容错路由节点埋点上报以下核心指标：

* `agent_tool_transient_retry_total`：基础设施层静默重试次数（用于发现不稳定的下游微服务）。
* `agent_semantic_retry_total`：模型参数反思次数（高频触发说明工具的 `description` 或 `args_schema` 描述不够清晰，需优化工具文档）。
* `agent_loop_blocked_total`：触发哈希签名拦截的死循环次数（用于评估模型指令遵循能力）。
* `agent_circuit_break_total`：触发全局熔断或连续失败降级的会话比例（核心 SLA 告警指标）。
