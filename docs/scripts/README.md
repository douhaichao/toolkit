# 数据库初始化与核对

## Web 服务 · MySQL 8.0

只在已核对身份的全新隔离空库操作，已有业务库禁止执行。脚本不创建数据库、不切换数据库、不删除旧表。先由管理员在本机新实例创建 utf8mb4 空库并选中。核对当前数据库、服务端进程和数据目录属于自己的新实例，确认表数为 0。任何一步不符都停止。

| 顺序 | 文件 | 作用 |
|---|---|---|
| 1 | [01-mysql.sql](01-mysql.sql) | 创建 116 张表，然后用 10 个 ALTER TABLE 添加外键，保持外键检查 |
| 2 | [01b-public.sql](01b-public.sql) | 只写入一行公开模型名称。重复执行会触发唯一约束 |
| 3 | 服务首次启动 | 由 init_db 生成必要初始内容与管理员。请先准备独立账号和密钥 |

以仓库根目录为当前目录，在已选中空库的 MySQL 客户端内顺序执行。客户端 SOURCE 指令不属于 SQL 标准，可由驱动逐条执行文件替代。

```sql
SOURCE docs/scripts/01-mysql.sql
SOURCE docs/scripts/01b-public.sql
SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE();
SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE();
SELECT constraint_type, COUNT(*) FROM information_schema.table_constraints
 WHERE table_schema = DATABASE() GROUP BY constraint_type;
SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema = DATABASE();
SELECT COUNT(*) FROM setting WHERE is_secret = 0 AND `key` = 'wb_default_chat_model';
```

2026-12-31 使用已配置的 MySQL 8.0 只读事务，按当前账号可见的 information_schema 重建对象。开发连接超时，无法核实差异。此处没有使用历史备份中的数据。视图、触发器、事件、例程和 CHECK 约束各返回 0 项。可确认库级 SELECT、SHOW VIEW、TRIGGER、EVENT、EXECUTE 和 ALTER ROUTINE，未独立确认 SHOW_ROUTINE 及全部定义可见性。无权访问的对象、跨库依赖、账号授权和服务端插件不在覆盖承诺中。

| 核对项 | 预期 |
|---|---:|
| InnoDB 基表 / 列 | 116 / 1334 |
| 主键 / 唯一约束 / 外键 | 116 / 75 / 10 |
| 普通索引 / 全部索引列条目 | 289 / 541 |
| AUTO_INCREMENT 列 / 当前时间默认值 | 110 / 19 |
| 空串或中性数值 / 已核对的状态枚举默认值 | 109 / 30 |
| 第一步后的所有表行数 | 0 |
| 第二步后 setting 行数 / 其余表行数 | 1 / 0 |

保留列序、类型、可空性、排序规则、索引列序及外键动作。省略原库名、注释、定义者、生产自增游标和套餐折扣默认值。`plan.annual_discount` 仍为必填，应用模型有自己的初始化值，手动插入必须显式给出审核后的折扣。没有导入套餐、账户、订单、回调、业务日志或任意配置快照。

**唯一 Web 数据白名单**　只允许 setting 的 key、value、group、is_secret 四列。只读端使用精确匹配计数核实值和分组与仓库声明一致且非密，脚本从代码常量重建，不取原始行。id 和时间由新库生成。表中已存在此行时，环境改写需按配置优先级处理。

## 互动侧服务 · SQLite

[02-engagement.sql](02-engagement.sql) 独立执行，不要导入 MySQL。以 Desktop 互动服务的 `backend/migrations.py` 版本 1 至 10 和 `backend/repositories/engagement_context.py` 的结构为依据，在全新内存库合并迁移并重建最终结构，未访问用户 SQLite。保留本地状态机默认值和操作审计触发器，扩展动作约束。初始化只为 schema_migrations 写入版本、公开迁移名称与当前时间，共 10 行。15 表、16 个显式索引、6 个触发器，其余表为空。通常由完整桌面端自动执行原生迁移，手工初始化仅供新库验证。

在项目根执行 `node --disable-warning=ExperimentalWarning docs/scripts/verify.mjs`。该命令实跑空 SQLite 和模拟接口，同时检查 MySQL 文本。MySQL 完整验收须按前文顺序在独立空实例实际导入，核对 116 张表、1,334 列、289 个索引和 10 个外键。

## 模型与数据库的边界

当前 Web 静态 SQLModel 映射为 96 张表，覆盖的表共有 1,014 列。另有下列 20 张表共 320 列。按同一只读元数据快照保留结构，未给其导入数据。历史代码检索用于辨认模块，未携带旧实现或历史。历史关联无法证明当前启用，也不能替代权属审查。旧调度锁及热点模块在本版未启动。未确定其他消费者前不要删表。10 个外键均在下表范围，建齐全部表后再按脚本末尾顺序创建。本版本未附带旧运维 SQL。

| 表名 | 列数 | 外键指向 | 来源证据 |
|---|---:|---|---|
| cookiehealthstatus | 7 | 无 | 仅核实结构，原使用方待确认 |
| hs_anchor | 10 | 无 | 旧热点模块源码有引用 |
| hs_broadcast | 20 | 无 | 旧热点模块源码有引用 |
| hs_content | 42 | 无 | 旧热点模块源码有引用 |
| hs_content_ai_analysis | 22 | hs_content | 旧热点模块源码有引用 |
| hs_content_metric_snapshot | 15 | hs_content | 旧热点模块源码有引用 |
| hs_content_score_snapshot | 12 | hs_content | 旧热点模块源码有引用 |
| hs_content_text | 14 | hs_content | 旧热点模块源码有引用 |
| hs_job_item | 15 | hs_job_run | 旧热点模块源码有引用 |
| hs_job_run | 21 | 无 | 旧热点模块源码有引用 |
| hs_keyword | 10 | 无 | 旧热点模块源码有引用 |
| hs_platform_source | 18 | 无 | 旧热点模块源码有引用 |
| hs_rewrite_result | 14 | hs_rewrite_task | 旧热点模块源码有引用 |
| hs_rewrite_task | 18 | 无 | 旧热点模块源码有引用 |
| hs_seed_author | 10 | 无 | 旧热点模块源码有引用 |
| hs_topic | 20 | 无 | 旧热点模块源码有引用 |
| hs_topic_ai_analysis | 25 | hs_topic | 旧热点模块源码有引用 |
| hs_topic_content | 11 | hs_topic、hs_content | 旧热点模块源码有引用 |
| hs_topic_metric_snapshot | 12 | hs_topic | 旧热点模块源码有引用 |
| shedlock | 4 | 无 | 旧热点模块源码有引用 |

各类对象以当时连接可见范围为限。本次只复核既有脱敏结构与本机新实例，未再次连接来源库。导入时保持外键检查，确认首步全表空、第二步只有白名单行。改动脚本后重建独立实例再比较列、默认、约束及索引，勿在现有实例覆盖执行。
