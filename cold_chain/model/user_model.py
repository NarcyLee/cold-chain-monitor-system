"""用户账号数据访问：只封装 t_user 的读写，不实现业务规则。"""

from model.db import execute_query, execute_update


def get_user_by_username(username):
    """按账号查询，不存在返回 None。"""
    rows = execute_query(
        "SELECT id, username, password_hash, role, status FROM t_user WHERE username = %s",
        (username,),
    )
    return rows[0] if rows else None


def get_user_by_id(user_id):
    """按主键查询。"""
    rows = execute_query(
        "SELECT id, username, password_hash, role, status FROM t_user WHERE id = %s",
        (user_id,),
    )
    return rows[0] if rows else None


def list_users(filters, page, page_size):
    """分页查询账号列表，不返回 password_hash。"""
    # TODO: 按 filters 拼接参数化 WHERE 条件与 LIMIT 分页
    return []


def insert_user(data):
    """新增账号，密码哈希由 service 层生成后传入。"""
    return execute_update(
        "INSERT INTO t_user (username, password_hash, role, status) VALUES (%s, %s, %s, %s)",
        (data["username"], data["password_hash"], data["role"], data.get("status", 1)),
    )


def update_user(user_id, fields):
    """修改启用状态或角色，禁止改自身角色的规则在 service 层判定。"""
    # TODO: 按 fields 动态构造参数化 SET 子句
    return 0
