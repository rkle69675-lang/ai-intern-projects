# 实习项目

为找 AI / 算法实习准备的两个项目。

## 1. 多工具 AI Agent 任务助手（ai-agent/）

Python · LangGraph · DeepSeek API · Function Calling

- 接入 DeepSeek API（deepseek-chat，密钥仅从环境变量读取）替换原 OpenAI 调用
- 新增 query_court 场地余量查询工具，与查订单、估运费、退换政策工具一同注册，共 4 个工具（场地余量为内存模拟数据）
- 自测 18/18 通过，经真实 LangGraph 运行验证
- 运行：`pip install -r requirements.txt`，设置 `DEEPSEEK_API_KEY` 后 `python support_agent.py`
- 参考：thejenilsoni/master-ai-agents（langgraph/beginner/ai-customer-support-agent）

## 2. 校园场地预约后端服务（java-backend/）

Java · Spring Boot · MySQL · Redis

- 新增场地与预约两个实体及余量查询、预约提交、取消预约三个接口
- 预约提交加 Redis 分布式锁防重复预约，无 Redis 时退回本地锁
- 新写 12 个测试全部通过
- 运行：`mvn test`（需 MySQL 与 Redis，见 docker-compose.yml）
- 参考：ahmedmmordi/store-app
