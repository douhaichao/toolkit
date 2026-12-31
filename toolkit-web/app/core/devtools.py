"""开发工具：后台『开发工具』面板按需触发，生成可复制的数据库脚本等。

不直接改库：只产出 SQL 文本供管理员复制到 MySQL 手动执行（幂等、可反复生成）。
"""
from __future__ import annotations

from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.core.db import MembershipRecord

# 面板工具清单（顺序即前端展示顺序）
DEVTOOLS = [
    {"key": "membership_sql", "label": "会员开通记录表：DDL + 回填 DML",
     "desc": "生成 membershiprecord 建表语句，以及把现有在订会员回填为历史记录的 DML。"
             "应用启动会幂等自建该表，DDL 仅在需手动建表时使用；回填 DML 用于补齐上线前的老数据。"},
]


def _table_ddl() -> str:
    """由 SQLModel 元数据编译出 MySQL 建表语句（与应用启动 create_all 同源，保证一致）。

    CreateTable 不含二级索引，故按元数据里的 index=True 追加 CREATE INDEX（名称稳定排序）。
    """
    tbl = MembershipRecord.__table__
    ddl = str(CreateTable(tbl, if_not_exists=True).compile(dialect=mysql.dialect())).strip()
    # 补上引擎/字符集，与 docs/scripts/01-mysql.sql 其余表一致
    ddl = ddl.rstrip(";\n ") + \
        "\n  ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci\n  COMMENT='会员开通记录（流水）';"
    idx = [str(CreateIndex(ix).compile(dialect=mysql.dialect())).strip().rstrip(";") + ";"
           for ix in sorted(tbl.indexes, key=lambda i: i.name or "")]
    if idx:
        ddl += "\n\n-- 二级索引（表已存在时若索引重复会报错，可忽略）\n" + "\n".join(idx)
    return ddl


def _backfill_dml() -> str:
    """把现有 entitlement 里在订（非 free）的会员，各补一条历史流水，source=backfill。

    幂等：仅回填『membershiprecord 里尚无该 user+tool 记录』的行，重复执行不会产生重复。
    """
    return (
        "INSERT INTO `membershiprecord`\n"
        "  (`user_id`, `username`, `tool`, `plan_code`, `plan_name`, `period`,\n"
        "   `action`, `source`, `amount`, `order_no`, `start_at`, `expire_at`, `created_at`)\n"
        "SELECT e.`user_id`,\n"
        "       COALESCE(u.`username`, ''),\n"
        "       e.`tool`, e.`plan_code`,\n"
        "       COALESCE(p.`name`, e.`plan_code`),\n"
        "       e.`period`, 'open', 'backfill', 0, '',\n"
        "       e.`cycle_start`, e.`expire_at`, e.`updated_at`\n"
        "FROM `entitlement` e\n"
        "LEFT JOIN `user` u ON u.`id`   = e.`user_id`\n"
        "LEFT JOIN `plan` p ON p.`code` = e.`plan_code`\n"
        "WHERE e.`plan_code` <> 'free'\n"
        "  AND NOT EXISTS (\n"
        "    SELECT 1 FROM `membershiprecord` m\n"
        "    WHERE m.`user_id` = e.`user_id` AND m.`tool` = e.`tool`\n"
        "  );"
    )


def _membership_sql() -> dict:
    return {
        "ddl": _table_ddl(),
        "dml": _backfill_dml(),
        "note": "执行顺序：先 DDL（若表未建）→ 再 DML 回填。应用启动也会自动建表，"
                "故 DDL 仅在需手动建表时使用；建表(IF NOT EXISTS)与 DML 均幂等可重复执行，"
                "末尾的 CREATE INDEX 在表已存在时可能报索引重复，忽略即可。",
    }


_DISPATCH = {
    "membership_sql": _membership_sql,
}


def run(key: str) -> dict:
    fn = _DISPATCH.get(key)
    if not fn:
        raise ValueError(f"未知开发工具: {key}")
    return fn()
