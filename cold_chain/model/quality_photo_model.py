"""质检照片数据访问：参数化 CRUD，不改现有质检表。

照片元数据存于独立表 t_quality_photo，通过 batch_no 关联批次、
可选 check_id 关联质检单；图片二进制落本地目录，本表只存相对路径与元信息。
所有查询参数化，复用 idx_batch / idx_check 索引。
"""

from common.tenant import get_current_enterprise_id, tenant_clause, tenant_insert
from model.db import execute_query, execute_update

_LIST_COLUMNS = (
    "id, batch_no, check_id, file_name, file_path, mime_type, "
    "size_bytes, uploader, created_at"
)


def insert_photo(data):
    """存档照片元数据，返回新记录主键。"""
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_quality_photo "
        "(batch_no, check_id, file_name, file_path, mime_type, size_bytes, uploader"
        + col_sql
        + ") VALUES (%s, %s, %s, %s, %s, %s, %s"
        + ph_sql
        + ")",
        (
            data["batch_no"],
            data.get("check_id"),
            data["file_name"],
            data["file_path"],
            data.get("mime_type"),
            data.get("size_bytes"),
            data["uploader"],
        )
        + tuple(extra),
    )


def _build_where(filters):
    """按批次编号 / 质检单主键构造参数化 WHERE（均可选）。"""
    clauses = []
    params = []
    if not filters:
        enterprise_id = get_current_enterprise_id()
        if enterprise_id is None:
            return "", params
        return " WHERE enterprise_id = %s", [enterprise_id]
    if filters.get("batch_no"):
        clauses.append("batch_no = %s")
        params.append(filters["batch_no"])
    if filters.get("check_id"):
        clauses.append("check_id = %s")
        params.append(filters["check_id"])
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("enterprise_id = %s")
        params.append(enterprise_id)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def list_photos(filters, page, page_size):
    """分页查询照片元数据，按上传时间倒序。"""
    where, params = _build_where(filters)
    sql = (
        "SELECT "
        + _LIST_COLUMNS
        + " FROM t_quality_photo"
        + where
        + " ORDER BY created_at DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_photos_total(filters):
    """按相同条件统计照片总数。"""
    where, params = _build_where(filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_quality_photo" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def get_photo_by_id(photo_id):
    """按主键查询照片元数据。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT " + _LIST_COLUMNS + " FROM t_quality_photo WHERE id = %s" + clause,
        tuple([photo_id] + extra),
    )
    return rows[0] if rows else None


def delete_photo(photo_id):
    """按主键删除照片元数据，返回受影响行数；租户上下文非空时限定本企业数据。"""
    clause, extra = tenant_clause()
    return execute_update(
        "DELETE FROM t_quality_photo WHERE id = %s" + clause,
        tuple([photo_id] + extra),
    )
