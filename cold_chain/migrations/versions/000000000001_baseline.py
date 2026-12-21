"""基线版本：标记现有 16 张表结构为版本管理起点（no-op）。

路线 B-3 数据迁移基线：
- 本 revision 的 upgrade()/downgrade() 均为空操作，不执行任何 DDL，
  因此不会创建、修改或删除任何业务表，也不会触碰现有 16 张表结构；
- 作用是把当前数据库结构登记为 alembic 版本起点（baseline）；
- 对已部署的库：执行 `alembic stamp head` 直接标记基线，不运行本脚本的 DDL；
- 对全新库：仍用 init_env.py 的 init_database() 按 schema.sql 建表，再用 stamp 标记；
- 后续如需 schema 变更，人工授权后新增 revision，在此基线上叠加。

 Revision ID: 000000000001
 Revises: (none)
 Create Date: 2026-12-19
"""

from typing import Sequence, Union

revision: str = "000000000001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """基线标记：不执行任何操作，保持现有表结构不变。"""
    pass


def downgrade() -> None:
    """基线不可回滚：不执行任何操作，避免误删现有业务表。"""
    pass
