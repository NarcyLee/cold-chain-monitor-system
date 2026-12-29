"""程序入口：只加载配置、注册蓝图、全局异常捕获、启动服务。"""

import logging

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from common.exception import BusinessError
from common.resp import fail
from common.tenant import reset_current_enterprise_id
from config.config import get_server_config, load_config, validate_config
from gateway.gateway_bp import gateway_bp
from gateway.middleware import init_gateway
from logging_config.structured_logging import init_structured_logging
from metrics.metrics_middleware import init_metrics
from route import (
    account_bp,
    archive_bp,
    audit_bp,
    auth_bp,
    batch_bp,
    config_bp,
    dict_bp,
    dispatch_bp,
    enterprise_bp,
    equipment_bp,
    log_bp,
    maintenance_bp,
    monitor_bp,
    notification_bp,
    page_bp,
    profile_bp,
    quality_bp,
    quality_photo_bp,
    report_bp,
    stat_bp,
    threshold_bp,
    transport_bp,
    vehicle_adjustment_bp,
)


def create_app():
    """创建应用：配置校验失败直接退出，不启动服务。"""
    load_config()
    validate_config()

    app = Flask(__name__)

    # 多租户上下文随请求重置，避免线程复用导致租户串扰
    @app.before_request
    def _reset_tenant_context():
        reset_current_enterprise_id()

    # 结构化日志：非侵入替换根 logger handler（JSON 分级落盘 + 绑定请求 ID），
    # 组件内部 fail-open，初始化失败仅降级标准输出、不阻断服务。
    try:
        init_structured_logging(app)
    except Exception:  # noqa: BLE001 - 双保险：日志组件绝不阻断业务
        logging.getLogger(__name__).warning("结构化日志初始化跳过", exc_info=True)

    # 注册蓝图：路由层只做参数接收与转发
    app.register_blueprint(account_bp.account_bp)
    app.register_blueprint(auth_bp.auth_bp)
    app.register_blueprint(archive_bp.archive_bp)
    app.register_blueprint(batch_bp.batch_bp)
    app.register_blueprint(monitor_bp.monitor_bp)
    app.register_blueprint(quality_bp.quality_bp)
    # 质检照片上传（接口 71/72，新增模块，不改动现有质检接口）
    app.register_blueprint(quality_photo_bp.quality_photo_bp)
    # 照片静态资源访问（非 /api 业务接口，不计入接口数）
    app.register_blueprint(quality_photo_bp.photo_static_bp)
    app.register_blueprint(log_bp.log_bp)
    # 页面路由：返回页面骨架，数据仍走 /api
    app.register_blueprint(transport_bp.transport_bp)
    app.register_blueprint(report_bp.report_bp)
    app.register_blueprint(notification_bp.notification_bp)
    app.register_blueprint(threshold_bp.threshold_bp)
    app.register_blueprint(equipment_bp.equipment_bp)
    # 企业多租户 + 邀请码 + 个人中心（FR-23，新增模块，不改动原有业务规则）
    app.register_blueprint(enterprise_bp.enterprise_bp)
    app.register_blueprint(profile_bp.profile_bp)
    app.register_blueprint(profile_bp.avatar_static_bp)
    # 设备维保工单（FR-22，接口 73～77，不改动原有接口与业务规则）
    app.register_blueprint(maintenance_bp.maintenance_bp)
    # 统计报表中心（新增只读模块，不改动原有 50 接口）
    app.register_blueprint(stat_bp.stat_bp)
    # 操作日志审计分析（新增管理员只读模块，不改动原日志接口与表结构）
    app.register_blueprint(audit_bp.audit_bp)
    # 数据字典与参数配置（新增模块，不改动现有业务规则与接口）
    app.register_blueprint(dict_bp.dict_bp)
    app.register_blueprint(config_bp.config_bp)
    # API 网关管理接口（新增只读模块，不改动现有业务接口）
    app.register_blueprint(gateway_bp)
    # 批次流转流水线（空闲车辆/出库调度/签收/溯源流水线，新增接口 94～97）
    app.register_blueprint(dispatch_bp.dispatch_bp)
    app.register_blueprint(vehicle_adjustment_bp.vehicle_adjustment_bp)
    app.register_blueprint(page_bp.page_bp)

    # 注册 Prometheus 指标钩子（先于网关注册，确保请求起点被记录；fail-open）
    init_metrics(app)
    # 注册网关前置/后置拦截钩子（统一拦截 /api/*，fail-open 不阻断业务）
    init_gateway(app)

    @app.errorhandler(BusinessError)
    def handle_business_error(error):
        """自定义异常按 error_spec.md 的 code 与 http_status 返回。"""
        return jsonify(error.to_response()), error.http_status

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        """HTTP 层异常：路径或方法不存在映射为 1004（404），其余保持原状态码。

        未单独处理时，404/405 会被下方 Exception 处理器吞成 1005，与
        error_spec.md 表 1（1004 请求路径或方法不存在）不一致，故此处显式区分。
        """
        if error.code in (404, 405):
            return jsonify(fail(1004, "请求路径或方法不存在")), 404
        return jsonify(fail(1001, error.description or error.name)), error.code

    @app.errorhandler(Exception)
    def handle_unexpected(error):
        """未捕获异常记 1005 / 500，并写本地系统日志。"""
        logging.exception("未捕获异常：%s", error)
        return jsonify(fail(1005, "服务端内部错误")), 500

    return app


if __name__ == "__main__":
    # 监听地址与端口全部从配置层读取，不在代码中硬编码
    server = get_server_config()
    create_app().run(host=server["host"], port=server["port"])
