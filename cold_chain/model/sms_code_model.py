"""模拟短信验证码数据访问（FR-24）：t_sms_code 参数化 CRUD。

分层职责：本模块只做 SQL 与行映射，不做业务规则（有效期、一次性消耗、场景
匹配等语义由 sms_service 负责）；全部参数化查询，禁止拼接 SQL。
"""

from model.db import execute_query, execute_update

_CODE_COLUMNS = "id, phone, code, scene, expires_at, used, created_at"


def insert_code(data):
    """写入一条验证码记录，返回受影响行数。"""
    return execute_update(
        "INSERT INTO t_sms_code (phone, code, scene, expires_at, used) "
        "VALUES (%s, %s, %s, %s, %s)",
        (
            data["phone"],
            data["code"],
            data["scene"],
            data["expires_at"],
            data.get("used", 0),
        ),
    )


def get_latest_code(phone, scene):
    """查询某手机号某场景最近一条验证码（按主键倒序），不存在返回 None。"""
    rows = execute_query(
        "SELECT "
        + _CODE_COLUMNS
        + " FROM t_sms_code WHERE phone = %s AND scene = %s "
        + "ORDER BY id DESC LIMIT 1",
        (phone, scene),
    )
    return rows[0] if rows else None


def mark_code_used(code_id):
    """原子将验证码标记为已使用：仅 used=0 可更新，返回受影响行数。"""
    return execute_update(
        "UPDATE t_sms_code SET used = 1 WHERE id = %s AND used = 0",
        (code_id,),
    )


def count_recent_codes(phone, since_text):
    """统计某手机号在指定时间之后发送的验证码条数，用于发送频率限制。"""
    rows = execute_query(
        "SELECT COUNT(*) AS cnt FROM t_sms_code "
        "WHERE phone = %s AND created_at >= %s",
        (phone, since_text),
    )
    return rows[0]["cnt"] if rows else 0
