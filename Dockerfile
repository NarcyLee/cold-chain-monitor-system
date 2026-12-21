# 冷链两段溯源监测系统 Web 应用镜像（路线 B-4 部署配置）
# 基于官方 Python 基础镜像，只复制 cold_chain/ 源码，不侵入业务代码。
FROM python:3.11-slim

# 元数据标签
LABEL org.opencontainers.image.title="cold-chain-trace-system" \
      org.opencontainers.image.description="冷链两段溯源监测系统 Web 服务" \
      org.opencontainers.image.version="1.0.0"

# 环境变量：Python 不生成 pyc、日志实时输出
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai

# 工作目录
WORKDIR /app

# 先复制依赖清单，利用 Docker 层缓存：依赖不变时跳过重装
COPY cold_chain/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# 复制后端源码（业务代码原样，不做任何修改）
COPY cold_chain/ /app/

# 用 docker 专用配置模板作为容器内默认 config.ini。
# 敏感项（PASSWORD/TOKEN_SECRET）由 docker-compose 环境变量在运行时覆盖，
# 不把真实密钥打进镜像。
RUN cp /app/config/config.ini.docker.example /app/config/config.ini

# 确保日志目录存在（结构化日志分级落盘需要）
RUN mkdir -p /app/logs

# 容器监听 5000（compose 也通过 FLASK_PORT 注入，保持一致）
EXPOSE 5000

# 启动 Flask 应用（host/port 由 config 的 [server] 或 FLASK_HOST/FLASK_PORT 决定）
CMD ["python", "app.py"]
