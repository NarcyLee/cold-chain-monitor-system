"""生鲜批次与流转记录数据访问。"""

from model.db import execute_query, execute_update, transaction


def get_batch_by_no(batch_no):
    """按批次编号查询，溯源主入口。"""
    rows = execute_query("SELECT * FROM t_batch WHERE batch_no = %s", (batch_no,))
    return rows[0] if rows else None


def get_batch_by_id(batch_id):
    """按主键查询批次。"""
    rows = execute_query("SELECT * FROM t_batch WHERE id = %s", (batch_id,))
    return rows[0] if rows else None


def list_batches(filters, page, page_size):
    """分页查询批次列表。"""
    # TODO: 按 filters 构造参数化 WHERE 与 LIMIT
    return []


def insert_batch(data):
    """新建批次，初始状态 new。"""
    return execute_update(
        "INSERT INTO t_batch (batch_no, product_name, status, created_by) VALUES (%s, %s, %s, %s)",
        (data["batch_no"], data["product_name"], data["status"], data["created_by"]),
    )


def update_batch_status(batch_id, status):
    """推进批次状态。"""
    return execute_update(
        "UPDATE t_batch SET status = %s WHERE id = %s", (status, batch_id)
    )


def insert_transfer(data):
    """写入流转记录。"""
    return execute_update(
        "INSERT INTO t_transfer_record (batch_no, operation_type, location, vehicle_id, operator) "
        "VALUES (%s, %s, %s, %s, %s)",
        (data["batch_no"], data["operation_type"], data.get("location"),
         data.get("vehicle_id"), data["operator"]),
    )


def list_transfers(batch_no):
    """查询批次全量流转记录。"""
    return execute_query(
        "SELECT * FROM t_transfer_record WHERE batch_no = %s ORDER BY created_at",
        (batch_no,),
    )


def transfer_with_status(batch_id, status, transfer_data):
    """事务：同时更新批次状态并写入流转记录。"""
    return transaction([
        ("UPDATE t_batch SET status = %s WHERE id = %s", (status, batch_id)),
        ("INSERT INTO t_transfer_record (batch_no, operation_type, location, vehicle_id, operator) "
         "VALUES (%s, %s, %s, %s, %s)",
         (transfer_data["batch_no"], transfer_data["operation_type"],
          transfer_data.get("location"), transfer_data.get("vehicle_id"),
          transfer_data["operator"])),
    ])
