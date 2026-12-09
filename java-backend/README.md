# 校园场地预约后端服务（Spring Boot 3 + MySQL + Redis）

基于 **Java 17** 与 **Spring Boot 3.5** 构建的校园体育场地预约后端服务，围绕高并发抢场场景实现了**余量查询、预约提交、取消预约**等核心接口，并通过 **Redis 分布式锁 + MySQL 唯一约束 + 本地锁自动降级** 保障数据一致性与本地可测性。

---

## 核心功能与技术亮点

### 1. 校园场地与预约核心模块
* **数据模型与 Flyway 迁移**：新增 `Court`（场地）与 `Booking`（预约）双实体及迁移脚本 `V7__init_courts_bookings.sql`（内置 3 个种子场地），预约表添加唯一约束 `uk_booking_slot (court_id, booking_date, start_time, end_time)` 作为数据库最终防线。
* **核心 REST 接口**：
  * `GET /api/v1/courts`：场地列表查询
  * `GET /api/v1/bookings/availability`：按日期与场地查询各时段剩余可约名额
  * `POST /api/v1/bookings`：提交场地预约（含时间合法性校验及取消记录复用）
  * `POST /api/v1/bookings/{id}/cancel`：取消预约并释放时段名额

### 2. 高并发防超卖与本地无 Redis 降级策略
* **分布式锁防重抢（`BookingLockService`）**：预约提交时对 `courtId + date + startTime` 加锁，使用 Redis `SET key token NX EX`（TTL 10 秒）防止并发重复读到余量后超卖，并通过 Lua 脚本校验 `token` 安全释放锁，避免误删他人锁。
* **无 Redis 自动降级**：当本地开发环境或 CI 未启动 Redis 时自动降级为 JVM 本地锁，确保服务启动与单元测试零障碍运行。

### 3. 完整单元测试与并发防超卖压测
* `BookingServiceTest`（10 个用例）：覆盖正常预约、并发重复预约拦截、锁竞争失败拒绝、取消后重新激活复用、非法时间段校验、取消状态流转及不同容量下的余量统计。
* `BookingLockServiceTest`（3 个用例）：覆盖加锁/安全解锁校验、无 Redis 自动降级本地锁，以及 **`CountDownLatch` 30 线程同时争抢同一场地时段的多线程并发压测（实测仅 1 笔成功、29 笔拦截、0 超卖）**。

---

## 技术栈

* **语言与框架**：Java 17、Spring Boot 3.5（Web、WebFlux、Data JPA、Data Redis Reactive、AOP）
* **数据库与缓存**：MySQL 8.0（HikariCP + Flyway）、Redis
* **工程化工具**：Lombok、MapStruct、Jakarta Validation、Springdoc OpenAPI（Swagger UI）、JUnit 5 + Mockito

---

## 本地运行与测试

### 1. 环境准备
* JDK 17+、Maven 3.9+（或直接使用项目自带 `./mvnw`）
* 可选：Docker Compose（一键启动 MySQL 与 Redis），或使用本地 MySQL 8.0 + Redis

### 2. 运行单元测试（无需提前启动外部 Redis/MySQL）
```bash
cd java-backend
./mvnw test
# Windows PowerShell / CMD：
mvnw.cmd test
```

### 3. 启动完整服务（需 MySQL 与 Redis）
```bash
cp .env.example .env
docker compose up -d
./mvnw spring-boot:run
```
启动后可访问 Swagger 接口文档：`http://localhost:8080/swagger`

### 4. 代码格式校验
```bash
./mvnw formatter:validate
```

---

> 说明：工程脚手架基于开源项目 `ahmedmmordi/store-app` 扩展开发，在此基础上独立设计并实现了校园场地预约模块、Redis/本地降级分布式锁及全部业务单元测试。
