"""数据库连接封装：基于 pymysql，统一连接管理与事务。"""

import pymysql
from pymysql.cursors import DictCursor

from config.config import get_database_config


def get_connection():
    """从配置读取连接参数，返回字典游标连接。"""
    cfg = get_database_config()
    return pymysql.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        database=cfg["database"],
        charset=cfg["charset"],
        cursorclass=DictCursor,
    )


def close_connection(conn):
    """关闭连接。"""
    if conn:
        conn.close()


def execute_query(sql, params=()):
    """查询：全部使用参数化，禁止字符串拼接。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()
    finally:
        close_connection(conn)


def execute_update(sql, params=()):
    """写入：返回受影响行数。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            affected = cursor.execute(sql, params)
        conn.commit()
        return affected
    except Exception:
        conn.rollback()
        raise
    finally:
        close_connection(conn)


def transaction(operations):
    """事务：operations 为若干 (sql, params) 元组，任一失败回滚。"""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            for sql, params in operations:
                cursor.execute(sql, params)
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        close_connection(conn)
