# 多工具 AI Agent 任务助手（LangGraph StateGraph + DeepSeek API）

基于 **LangGraph `StateGraph`** 与 **Function Calling（JSON Schema）** 构建的多工具协同智能体，接入 **DeepSeek API（`deepseek-chat`）**，支持多轮上下文记忆、参数缺省校验反问与步数/异常兜底。

---

## 核心架构与状态流转

```text
START ──▶ agent（DeepSeek 工具调度）
            │
            ├── 无 tool_calls ──────────────────────────▶ END
            │
            └── 有 tool_calls ──▶ validate_params（参数校验节点）
                                    │
                                    ├── 缺参 / 幻觉占位 / 日期非法 ──▶ clarify（反问补全）──▶ END
                                    │
                                    └── 校验通过 ──▶ tools（执行工具 + 异常捕获）
                                                       │
                                                       ├── 连续异常达上限 ──▶ fallback ──▶ END
                                                       └── 正常返回 ──▶ agent
```

### 关键设计
* **防“脑补幻觉参数”**：`validate_params` 节点在工具执行前拦截空值、占位符（如 `未知`、`待确认`、`场地`）及非法日期格式（非 `YYYY-MM-DD`），自动补齐协议所需的取消 `ToolMessage` 后强制路由至 `clarify` 反问分支，由用户多轮补充后继续。
* **防死循环与异常兜底**：通过 `recursion_limit`（默认 `8`）限制单轮最大推理步数，并在工具调用层捕获异常、统计连续错误次数（超过上限触发 `fallback` 节点优雅降级）。
* **多轮会话状态持久化**：集成 LangGraph `MemorySaver` Checkpointer 按 `thread_id` 保存上下文。

---

## 集成工具列表

| 工具名 | 功能说明 | 关键参数与校验规则 |
| --- | --- | --- |
| `query_court` | 查询校园体育场地余量（羽毛球/篮球/网球/乒乓球） | `venue`（必填，自动兼容“场/馆”后缀）、`day`（可选，校验 `YYYY-MM-DD`） |
| `lookup_order` | 查询订单详情与状态（示例单号 `A1001`~`A1003`） | `order_id`（必填，去空格转大写，拦截占位符） |
| `estimate_shipping` | 估算已发货订单预计送达日期 | `order_id`（必填，区分 `processing`/`delivered` 状态） |
| `refund_policy` | 返回退换货与退款时效规则 | 无参数 |

---

## 快速开始

### 1. 安装依赖
```bash
cd ai-agent
pip install -r requirements.txt
# 或使用 uv：
uv venv && uv pip install -r requirements.txt
```

### 2. 配置密钥（仅从环境变量读取）
```bash
cp .env.example .env
# 在 .env 中填入你的密钥：
# DEEPSEEK_API_KEY=sk-...
```

### 3. 运行自测（无需 API Key）
```bash
python support_agent.py --selftest
```
自测覆盖 4 个工具的边界条件、参数校验拦截逻辑，以及真实 `StateGraph` 编排分支（缺参反问路由、正常工具执行、`recursion_limit` 兜底）。

### 4. 启动多轮交互对话
```bash
python support_agent.py
```

---

> 说明：项目最初参考 `thejenilsoni/master-ai-agents` 中的 LangGraph 基础示例重构扩展，替换为 DeepSeek API 接入、校园场地查询工具、显式 `StateGraph` 参数校验路由与异常/步数兜底机制。
