"""温湿度时序数据访问：原始只读，仅仿真脚本写入。"""

from model.db import execute_query, execute_update


def insert_env_records(records):
    """批量写入仿真数据；(batch_no, recorded_at) 唯一索引兜底幂等。"""
    count = 0
    for record in records:
        # TODO: 重复键时忽略并记运行日志，继续后续记录；不写入操作日志表
        count += execute_update(
            "INSERT INTO t_env_data (batch_no, temperature, humidity, recorded_at, source) "
            "VALUES (%s, %s, %s, %s, %s)",
            (record["batch_no"], record["temperature"], record["humidity"],
             record["recorded_at"], record["source"]),
        )
    return count


def query_env_data(batch_no, start_time, end_time, page, page_size):
    """按批次与时间段查询，强制时间筛选避免全表扫描。"""
    # TODO: 按 start_time / end_time 与 LIMIT 构造参数化查询
    return []


def get_latest_env(batch_no):
    """最新一条采集值，供实时看板使用。"""
    rows = execute_query(
        "SELECT * FROM t_env_data WHERE batch_no = %s ORDER BY recorded_at DESC LIMIT 1",
        (batch_no,),
    )
    return rows[0] if rows else None


def get_recent_env(batch_no, limit):
    """最近若干条采集值，条数由配置传入。"""
    return execute_query(
        "SELECT * FROM t_env_data WHERE batch_no = %s ORDER BY recorded_at DESC LIMIT %s",
        (batch_no, limit),
    )
