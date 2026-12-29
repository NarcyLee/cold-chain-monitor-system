"""企业与邀请码数据访问（FR-23）：t_enterprise / t_enterprise_invite 参数化 CRUD。

分层职责：本模块只做 SQL 与行映射，不做业务规则（企业名称唯一判定、邀请码
过期与一次性消耗的语义在 service 层处理）；全部参数化查询，禁止拼接。
"""

from common.constants import ACCOUNT_SERIAL_COLUMNS
from model.db import close_connection, execute_query, execute_update, get_connection


def get_enterprise_by_name(name):
    """按企业名称查询，判重用。"""
    rows = execute_query(
        "SELECT id, name, contact_person, contact_phone, status, created_at "
        "FROM t_enterprise WHERE name = %s",
        (name,),
    )
    return rows[0] if rows else None


def get_enterprise_by_id(enterprise_id):
    """按主键查询企业。"""
    rows = execute_query(
        "SELECT id, name, contact_person, contact_phone, status, created_at "
        "FROM t_enterprise WHERE id = %s",
        (enterprise_id,),
    )
    return rows[0] if rows else None


def insert_enterprise(data):
    """新增企业，返回受影响行数。"""
    return execute_update(
        "INSERT INTO t_enterprise (name, contact_person, contact_phone, status) "
        "VALUES (%s, %s, %s, %s)",
        (
            data["name"],
            data["contact_person"],
            data["contact_phone"],
            data.get("status", 1),
        ),
    )


def insert_invite(data):
    """新增邀请码记录，返回受影响行数。"""
    return execute_update(
        "INSERT INTO t_enterprise_invite "
        "(enterprise_id, invite_code, target_role, expires_at, consumed, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (
            data["enterprise_id"],
            data["invite_code"],
            data["target_role"],
            data["expires_at"],
            data.get("consumed", 0),
            data.get("created_by"),
        ),
    )


def get_invite_by_code(invite_code):
    """按邀请码精确查询，员工注册校验入口。"""
    rows = execute_query(
        "SELECT id, enterprise_id, invite_code, target_role, expires_at, consumed, "
        "consumed_at, consumed_by, created_by, created_at "
        "FROM t_enterprise_invite WHERE invite_code = %s",
        (invite_code,),
    )
    return rows[0] if rows else None


def list_invites_by_enterprise(enterprise_id):
    """查询某企业生成的邀请码列表，按创建时间倒序。"""
    return execute_query(
        "SELECT id, enterprise_id, invite_code, target_role, expires_at, consumed, "
        "consumed_at, consumed_by, created_by, created_at "
        "FROM t_enterprise_invite WHERE enterprise_id = %s "
        "ORDER BY id DESC",
        (enterprise_id,),
    )


def consume_invite(invite_id, username):
    """原子消耗邀请码：仅 consumed=0 可更新，受影响行数为 0 表示已被使用。"""
    return execute_update(
        "UPDATE t_enterprise_invite SET consumed = 1, consumed_at = NOW(), "
        "consumed_by = %s WHERE id = %s AND consumed = 0",
        (username, invite_id),
    )


def allocate_account_serial(enterprise_id, role_code):
    """按角色原子分配企业成员账号流水号（各角色独立、只增不减、永久不回收）。

    角色标识 ADM / OP / QC 分别对应 t_enterprise.adm_serial / op_serial /
    qc_serial 三个独立计数列，各自从 0001 起算、互不占用；例如企业首个企业
    管理员为 E<ID>_ADM_0001，首个仓库操作员仍为 E<ID>_OP_0001。事务内对
    t_enterprise 当前行加行锁（SELECT ... FOR UPDATE）后递增对应列，保证并发
    注册同一企业同一角色时不会拿到重复流水号。列名取自常量白名单映射，
    不接受外部传入，杜绝 SQL 注入。

    返回分配到的整数流水号（1 起）；企业不存在或角色标识非法时返回 None。
    负责人账号自定义不占用任何角色流水号，禁用/角色互转/邀请码作废均不回收。
    """
    column = ACCOUNT_SERIAL_COLUMNS.get(role_code)
    if not column:
        return None
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT %s FROM t_enterprise WHERE id = %%s FOR UPDATE" % column,
                (enterprise_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            serial = int(row[column]) + 1
            cursor.execute(
                "UPDATE t_enterprise SET %s = %%s WHERE id = %%s" % column,
                (serial, enterprise_id),
            )
        conn.commit()
        return serial
    except Exception:
        conn.rollback()
        raise
    finally:
        close_connection(conn)
