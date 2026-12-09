# AI 应用与后端实习项目集

面向 **AI 应用开发 / 大模型应用开发 / 后端开发** 实习准备的两个核心实战项目。

---

## 1. 多工具 AI Agent 任务助手（[`ai-agent/`](./ai-agent)）

**技术栈**：Python · LangGraph · DeepSeek API · Function Calling

* 基于 **LangGraph 显式 `StateGraph`** 编排多工具 Agent，集成场地余量查询（`query_court`）、订单查询、运费估算与退换政策 4 类工具。
* 增设 **`validate_params` 参数校验节点与条件边**，在缺参或模型输出占位符时强制路由至反问补全分支（`clarify`），并设置 `recursion_limit` 与工具异常兜底（`fallback`）防死循环。
* 接入 DeepSeek API（`deepseek-chat`，密钥由环境变量管理），核心逻辑与状态机流转通过自测验证。
* 快速自测：`cd ai-agent && python support_agent.py --selftest`

---

## 2. 校园场地预约后端服务（[`java-backend/`](./java-backend)）

**技术栈**：Java 17 · Spring Boot 3 · MySQL · Redis

* 设计 `Court`（场地）与 `Booking`（预约）双实体及 Flyway 迁移脚本，提供场地查询、余量查询、预约提交与取消预约接口。
* 预约提交引入 **Redis 分布式锁（`SET key token NX EX` + Lua 释放）+ 数据库唯一约束** 防超卖，并在无 Redis 环境下自动降级 JVM 本地锁。
* 编写 `BookingServiceTest`（10 个）与 `BookingLockServiceTest`（2 个）共 12 个单元测试，全部通过。
* 快速测试：`cd java-backend && ./mvnw test`
