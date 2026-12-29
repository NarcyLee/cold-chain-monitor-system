# Alembic 数据迁移（路线 B-3）

本目录为数据库版本管理基线，**只建立版本管理能力，不修改现有 21 张业务表结构**。迁移工具为独立命令行操作，不接入应用启动流程（fail-open），不影响正常业务运行。

## 一、目录结构

```
cold_chain/
├── alembic.ini                      # alembic 配置（脚本位置、版本表名，无连接串）
└── migrations/
    ├── env.py                       # 动态读取 config.ini 数据库配置；只管理 alembic_version
    ├── script.py.mako               # 迁移脚本模板
    ├── versions/
    │   └── 000000000001_baseline.py # 基线 revision（no-op，不执行 DDL）
    └── README.md                    # 本文档
```

## 二、设计约束

1. **不改表结构**：基线 revision 的 `upgrade()`/`downgrade()` 均为空操作，不创建/修改/删除任何业务表；不导入业务模型（`target_metadata = None`），避免 `autogenerate` 误生成改动业务表的迁移。
2. **不硬编码连接串**：`env.py` 从 `config.get_database_config()` 动态读取，敏感信息仍走 `config.ini`。
3. **fail-open**：迁移工具仅在显式运行 alembic 命令时执行，不接入 `app.py` 启动；配置缺失时报清晰错误，不静默连错库。
4. **版本表独立**：只用 `alembic_version` 记录版本，不触碰任何业务表。

## 三、工作流

工作目录切到 `cold_chain/`（alembic.ini 所在目录）：

```bash
cd cold_chain
# 查看当前版本（需 config.ini 与数据库可用）
alembic current

# 已有库：直接把当前结构标记为基线（推荐，不执行任何 DDL）
alembic stamp head

# 全新库：仍用项目初始化脚本建表，再标记基线
python init_env.py --init-db
alembic stamp head

# 生成新迁移（人工授权后，用于未来 schema 变更）
alembic revision -m "变更说明"

# 应用/回滚迁移（人工审核脚本后）
alembic upgrade head
alembic downgrade -1
```

> 注意：`alembic upgrade head` 会执行 revision 中的 DDL。基线 revision 为空操作，因此执行它不会改变现有表；后续新增 revision 须人工审核其 DDL 后才可执行。

## 四、依赖

`alembic==1.14.1`（精确版本，写入 `cold_chain/requirements.txt`），随附 SQLAlchemy 2.x。安装：`pip install -r requirements.txt`。

## 五、与现有初始化的关系

- `init_env.py` 仍是项目推荐的**初始化入口**（建库 + 建表 + 预置数据），基于 `db/schema.sql`；
- alembic 只负责**版本追踪与增量迁移**，两者互补、不冲突；
- 已有库启用版本管理：先 `alembic stamp head` 标记基线，之后的新变更走 alembic 增量迁移。

## 六、项目规约（工程规范）

**加载时机**：涉及数据库版本管理、迁移脚本或 schema 变更流程时加载本节。

- **基线唯一**：`versions/` 仅保留基线 revision `000000000001`（head 唯一，`test_alembic.py` 锁定）；新增表通过 `schema.sql` 落地，不新增 revision（当前 22 张表口径）。
- **no-op 基线**：`upgrade()`/`downgrade()` 不执行 DDL，`target_metadata = None`，避免 autogenerate 误改业务表。
- **连接串安全**：不硬编码数据库连接串，`env.py` 动态读取 `config.get_database_config()`；配置缺失报清晰错误、不静默连错库。
- **fail-open**：迁移命令不接入 `app.py` 启动流程，仅人工显式执行；新 revision 的 DDL 须人工审核后再执行。
- **评审与安全**：按需加载 `review/code-review.md` L2（文档同步）与 `review/security-review-checklist.md` S-11；提交前 `python check_all.py` 6/6（1119 项 pytest）。
