# AI 应用与后端实习项目集

面向 **AI 应用开发 / 大模型应用开发 / 后端开发** 实习准备的两个核心工程项目。

---

## 1. 多工具企业办公 AI Agent 助手（[`ai-agent/`](./ai-agent)）

**技术栈**：Python · LangGraph · Function Calling · OpenAI / Gemini / DeepSeek API · Antigravity / Codex

* 基于 **LangGraph 显式 `StateGraph`** 与 Function Calling（JSON Schema）构建企业办公多工具 Agent，兼容 OpenAI / Gemini / DeepSeek 接口，集成**内部文档检索（`search_kb`）、日程创建与提醒（`schedule_task`）、文档摘要（`summarize_doc`）及工单状态查询（`query_ticket`）** 4 类工具。
* 在状态机中增设 **`validate_params` 参数校验节点与条件边**，缺参或模型输出占位参数时强制路由至反问补全分支（`clarify`），并设置 `recursion_limit` 与连续异常兜底（`fallback`）防止死循环。
* 配套 30 条多场景办公指令评测集（[`eval_30_cases.json`](./ai-agent/eval_30_cases.json)），覆盖多工具调度与缺参拦截回归验证。
* 快速自测：`cd ai-agent && python office_agent.py --selftest`

---

## 2. 校园场地预约后端服务（[`java-backend/`](./java-backend)）

**技术栈**：Java 17 · Spring Boot 3 · MySQL · Redis

* 设计 `Court`（场地）与 `Booking`（预约）双实体及 Flyway 迁移脚本，提供场地查询、余量查询、预约提交与取消预约接口。
* 预约提交引入 **Redis 分布式锁（`SET key token NX EX` + Lua 原子释放）+ 数据库唯一约束兜底** 防并发重复预约（超卖），并在无 Redis 环境下自动降级 JVM 本地锁。
* 结合 **Codex 与 Antigravity** 编写完整业务单元测试及 **`CountDownLatch` 30 线程并发抢场防超卖压测**，验证高并发争抢同一时段零超卖。
* 快速测试：`cd java-backend && ./mvnw test`
