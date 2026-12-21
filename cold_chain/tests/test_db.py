"""数据库封装单元测试：参数化查询、写入、事务回滚与连接关闭。

用假的 pymysql 连接/游标替换真实数据库，验证 db.py 的连接管理与事务语义。
"""

import pytest

from model import db


class FakeCursor:
    """最小游标替身：记录 SQL 与参数，返回预设行集。"""

    def __init__(self, rows=None):
        self.rows = rows or []
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=()):
        self.executed.append((sql, params))
        return 1

    def fetchall(self):
        return self.rows


class FakeConnection:
    """最小连接替身：记录 commit/rollback/close 调用。"""

    def __init__(self, rows=None, fail_on_commit=False):
        self.fake_cursor = FakeCursor(rows)
        self.committed = False
        self.rolled_back = False
        self.closed = False
        self.fail_on_commit = fail_on_commit

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        if self.fail_on_commit:
            raise RuntimeError("write failed")
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


@pytest.fixture
def fake_db(monkeypatch):
    """替换配置读取与 pymysql.connect，返回连接容器。"""
    holder = {"conn": None, "rows": []}
    monkeypatch.setattr(
        db,
        "get_database_config",
        lambda: {
            "host": "localhost",
            "port": 3306,
            "user": "root",
            "password": "p",
            "database": "demo",
            "charset": "utf8mb4",
        },
    )

    def fake_connect(**kwargs):
        holder["conn"] = FakeConnection(holder["rows"])
        return holder["conn"]

    monkeypatch.setattr(db.pymysql, "connect", fake_connect)
    return holder


def test_execute_query_uses_params_and_closes(fake_db):
    """查询使用参数化，返回行集并关闭连接。"""
    fake_db["rows"] = [{"id": 1}]
    result = db.execute_query("SELECT * FROM t WHERE id = %s", (1,))
    assert result == [{"id": 1}]
    assert fake_db["conn"].fake_cursor.executed[0] == (
        "SELECT * FROM t WHERE id = %s",
        (1,),
    )
    assert fake_db["conn"].closed is True


def test_execute_update_commits(fake_db):
    """写入提交事务并返回受影响行数。"""
    affected = db.execute_update("UPDATE t SET a = %s", (2,))
    assert affected == 1
    assert fake_db["conn"].committed is True
    assert fake_db["conn"].closed is True


def test_execute_update_rolls_back_on_error(monkeypatch):
    """写入失败回滚且连接关闭。"""
    conn = FakeConnection(fail_on_commit=True)
    monkeypatch.setattr(db, "get_connection", lambda: conn)

    with pytest.raises(RuntimeError):
        db.execute_update("UPDATE t SET a = %s", (1,))

    assert conn.rolled_back is True
    assert conn.closed is True


def test_transaction_commits_all(fake_db):
    """事务：多条语句全部执行后提交。"""
    ops = [
        ("UPDATE t SET a = %s", (1,)),
        ("INSERT INTO t (a) VALUES (%s)", (2,)),
    ]
    assert db.transaction(ops) is True
    assert len(fake_db["conn"].fake_cursor.executed) == 2
    assert fake_db["conn"].committed is True


def test_transaction_rolls_back_on_second_failure(monkeypatch):
    """事务中任一条失败即回滚。"""
    conn = FakeConnection()

    def fake_execute(sql, params=()):
        if "INSERT" in sql:
            raise RuntimeError("insert failed")
        return 1

    conn.fake_cursor.execute = fake_execute
    monkeypatch.setattr(db, "get_connection", lambda: conn)

    with pytest.raises(RuntimeError):
        db.transaction(
            [("UPDATE t SET a = %s", (1,)), ("INSERT INTO t (a) VALUES (%s)", (2,))]
        )

    assert conn.rolled_back is True
    assert conn.committed is False


def test_close_connection_handles_none():
    """关闭空连接不报错。"""
    assert db.close_connection(None) is None
