"""质检照片路由：接口 71 上传（仅质检员）、接口 72 查询（质检员+管理员）。

只接收参数、调用 service、返回 json；权限按角色白名单，越权由 auth_service 拦截。
上传走 multipart/form-data：文件字段 file，表单字段 batch_no（必填）、
check_id（可选）。响应只返回元数据，不返回二进制。
"""

from pathlib import Path

from flask import Blueprint, request, send_from_directory

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from config.config import BASE_DIR, get_upload_config
from service import auth_service, quality_photo_service

quality_photo_bp = Blueprint("quality_photo", __name__, url_prefix="/api")

# 静态资源访问：非 /api 业务接口，不计入接口数。send_from_directory 内部做
# 安全路径校验，防止 ../ 穿越；文件名由服务端 uuid 生成，不含用户输入路径。
photo_static_bp = Blueprint("photo_static", __name__)


@photo_static_bp.get("/uploads/quality/<path:filename>")
def uploaded_photo(filename):
    """访问已上传的质检照片二进制资源。"""
    configured = get_upload_config()["photo_dir"]
    upload_dir = Path(configured)
    if not upload_dir.is_absolute():
        upload_dir = BASE_DIR / upload_dir
    return send_from_directory(str(upload_dir), filename)


def _current_inspector():
    """上传仅质检员：角色校验由 auth_service 完成。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_INSPECTOR]
    )
    return payload["username"]


def _photo_reader():
    """查询：质检员与管理员可读，仓库操作员不可访问。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_INSPECTOR, ROLE_ADMIN],
    )


@quality_photo_bp.post("/quality-photos")
def upload_photo():
    """接口 71：上传质检照片；类型/大小校验在 service，批次不存在抛 3005。"""
    uploader = _current_inspector()
    form = request.form.to_dict()
    return success(
        quality_photo_service.save_photo(form, request.files.get("file"), uploader)
    )


@quality_photo_bp.get("/quality-photos")
def list_photos():
    """接口 72：分页查询质检照片元数据；质检员与管理员只读。"""
    _photo_reader()
    page, page_size = parse_paging(request.args)
    items = quality_photo_service.list_photos(request.args, page, page_size)
    return page_result(
        items,
        quality_photo_service.list_photos_total(request.args),
        page,
        page_size,
    )
