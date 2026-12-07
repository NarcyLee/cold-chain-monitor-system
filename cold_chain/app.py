"""程序入口：只加载配置、注册蓝图、全局异常捕获、启动服务。"""

import logging

from flask import Flask, jsonify

from common.exception import BusinessError
from common.resp import fail
from config.config import get_server_config, load_config, validate_config
from route import archive_bp, auth_bp, batch_bp, log_bp, monitor_bp, quality_bp


def create_app():
    """创建应用：配置校验失败直接退出，不启动服务。"""
    load_config()
    validate_config()

    app = Flask(__name__)

    # 注册蓝图：路由层只做参数接收与转发
    app.register_blueprint(auth_bp.auth_bp)
    app.register_blueprint(archive_bp.archive_bp)
    app.register_blueprint(batch_bp.batch_bp)
    app.register_blueprint(monitor_bp.monitor_bp)
    app.register_blueprint(quality_bp.quality_bp)
    app.register_blueprint(log_bp.log_bp)

    @app.errorhandler(BusinessError)
    def handle_business_error(error):
        """自定义异常按 error_spec.md 的 code 与 http_status 返回。"""
        return jsonify(error.to_response()), error.http_status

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
