# 多工具企业办公 AI Agent 助手（LangGraph StateGraph + 多模型兼容 API）

基于 **LangGraph 显式 `StateGraph`** 与 **Function Calling（JSON Schema）** 构建的企业办公多工具协同 Agent，原生兼容 **OpenAI / Gemini / DeepSeek** 等模型接口，集成**内部文档检索（`search_kb`）、日程创建与提醒（`schedule_task`）、文档摘要（`summarize_doc`）及工单状态查询（`query_ticket`）** 4 类办公工具，支持多轮上下文状态流转、缺参反问拦截与步数/异常兜底。

---

## 核心架构与状态机设计

```text
START ──▶ agent（DeepSeek 意图路由与工具调度）
            │
            ├── 无 tool_calls ──────────────────────────────▶ END
            │
            └── 有 tool_calls ──▶ validate_params（参数校验节点）
                                    │
                                    ├── 缺参 / 幻觉占位 / 时间格式非法 ──▶ clarify（反问补全）──▶ END
                                    │
                                    └── 校验通过 ──▶ tools（执行工具 + 异常捕获）
                                                       │
                                                       ├── 连续异常达上限 ──▶ fallback ──▶ END
                                                       └── 正常返回 ──▶ agent
```

### 解决的核心工程问题
1. **拦截多轮对话“脑补幻觉参数”**：当用户只说“帮我查下工单”或“定个明天下午的周会”而缺少工单号/精确时间戳时，模型容易填入 `"未知"`、`"待确认"` 等占位参数。`validate_params` 节点在工具执行前进行强校验（正则校验 `TK-\d+`、`DOC-\d+` 及 `YYYY-MM-DD HH:MM` 时间格式），拦截后配对补齐 `ToolMessage` 并强制路由至 `clarify` 分支主动反问。
2. **防止工具异常引发死循环**：显式设置 `recursion_limit=8`，并在 `tools` 节点对工具异常统一捕获计数，连续失败达阈值自动跳转 `fallback` 节点优雅降级。
3. **30 条多场景办公评测基准集（[`eval_30_cases.json`](./eval_30_cases.json)）**：结合 **Antigravity 与 Codex** 构建覆盖 4 类办公工具调用（22 条）与缺参反问拦截（8 条）的 30 条真实办公指令，支持一键切换 OpenAI / Gemini / DeepSeek 接口做结构化抽取稳定性对比与回归验证。

---

## 工具列表（JSON Schema）

| 工具函数 | 办公场景说明 | 参数与校验规则 |
| --- | --- | --- |
| `search_kb` | 内部制度与 SOP 文档检索（差旅报销、VPN、考勤年假、发布 SOP） | `query`（必填，拦截泛化空值/占位符）、`category`（可选分类过滤） |
| `schedule_task` | 创建办公日程与事项提醒 | `title`（必填）、`due_time`（必填，强校验 `YYYY-MM-DD HH:MM`）、`assignee`（可选） |
| `summarize_doc` | 按文档编号提取结构化核心要点摘要 | `doc_id`（必填，校验 `DOC-xxx` 编号规范）、`max_points`（默认 3 条） |
| `query_ticket` | 查询 IT 运维 / 财务报销 / 权限申请工单进度 | `ticket_id`（必填，校验 `TK-xxxx` 编号规范，自动大小写/空白清洗） |

---

## 快速运行与验证

### 1. 安装依赖
```bash
cd ai-agent
pip install -r requirements.txt
# 或使用 uv：
uv venv && uv pip install -r requirements.txt
```

### 2. 离线自测（无需 API Key，验证 4 类工具 + 参数拦截 + StateGraph 多轮流转 + 评测集校验）
```bash
python office_agent.py --selftest
```

### 3. 运行 30 条办公指令集评测 / 交互式对话
```bash
cp .env.example .env
# 在 .env 中任选配置 OPENAI_API_KEY / GEMINI_API_KEY / DEEPSEEK_API_KEY

python office_agent.py --eval   # 运行 30 条多场景办公指令评测
python office_agent.py          # 启动多轮终端交互助手
```
