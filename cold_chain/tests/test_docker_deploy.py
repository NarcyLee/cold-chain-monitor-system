"""Docker Compose 部署配置验证测试（路线 B-4）。

只验证配置文件结构与配置覆盖机制，不实际启动容器、不连数据库：
1. Dockerfile：基础镜像、工作目录、依赖安装、CMD、敏感配置不入库；
2. docker-compose.yml：两服务（mysql/web）、环境变量注入、健康检查、数据卷；
3. .dockerignore：排除 venv/缓存/敏感 config.ini；
4. .env.example：必需的敏感变量占位；
5. config.ini.docker.example：host=mysql 服务名、敏感项留环境变量覆盖，
   且环境变量确实能覆盖 ini 值（非侵入机制验证）。

全程读文本与 configparser，不执行 docker 命令。
"""

import configparser
from pathlib import Path

# 仓库根目录（tests 的上一级是 cold_chain，再上一级是仓库根）
ROOT = Path(__file__).resolve().parents[2]
COLD_CHAIN = ROOT / "cold_chain"


# ===================================================================
# 1. Dockerfile
# ===================================================================


def test_dockerfile_exists_and_key_instructions():
    """Dockerfile 含基础镜像、工作目录、依赖安装、CMD 启动。"""
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:" in text
    assert "WORKDIR /app" in text
    assert "pip install" in text and "requirements.txt" in text
    assert 'CMD ["python", "app.py"]' in text
    assert "EXPOSE 5000" in text


def test_dockerfile_uses_docker_config_template():
    """Dockerfile 用 docker 配置模板生成容器 config.ini，不硬编码密钥。"""
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "config.ini.docker.example" in text
    assert "cp /app/config/config.ini.docker.example /app/config/config.ini" in text
    # 真实密钥不应出现在 Dockerfile
    assert "TOKEN_SECRET=" not in text
    assert "PASSWORD=" not in text


# ===================================================================
# 2. docker-compose.yml
# ===================================================================


def test_compose_has_two_services():
    """compose 编排 mysql + web 两个服务。"""
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "mysql:" in text
    assert "web:" in text
    assert "mysql:8.0" in text
    assert "dockerfile: Dockerfile" in text


def test_compose_injects_secrets_via_env():
    """敏感值通过环境变量注入（PASSWORD/TOKEN_SECRET），不写死。"""
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "PASSWORD: ${DB_PASSWORD" in text
    assert "TOKEN_SECRET: ${TOKEN_SECRET" in text
    assert "FLASK_HOST: 0.0.0.0" in text
    assert "FLASK_PORT" in text


def test_compose_has_healthcheck_and_volume():
    """compose 含健康检查、数据卷与网络。"""
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "healthcheck:" in text
    assert "mysql-data:/var/lib/mysql" in text
    assert "cold-chain-net" in text
    assert "depends_on:" in text


# ===================================================================
# 3. .dockerignore / .env.example
# ===================================================================


def test_dockerignore_excludes_sensitive_and_cache():
    """.dockerignore 排除 venv、缓存与真实 config.ini。"""
    text = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert "venv/" in text
    assert "__pycache__/" in text
    assert "config.ini" in text
    assert "node_modules/" in text


def test_env_example_has_required_vars():
    """.env.example 含三个必需敏感变量占位。"""
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for key in ("MYSQL_ROOT_PASSWORD", "DB_PASSWORD", "TOKEN_SECRET"):
        assert key + "=" in text


# ===================================================================
# 4. docker 配置模板与覆盖机制
# ===================================================================


def test_docker_ini_host_is_mysql_service():
    """容器配置数据库 host 用 compose 服务名 mysql。"""
    parser = configparser.ConfigParser()
    parser.read(COLD_CHAIN / "config" / "config.ini.docker.example", encoding="utf-8")
    assert parser.get("database", "host") == "mysql"
    assert parser.get("server", "host") == "0.0.0.0"
    assert parser.get("server", "port") == "5000"


def test_env_overrides_ini(monkeypatch):
    """环境变量可覆盖 ini 值（非侵入配置机制核心）。"""
    import sys

    sys.path.insert(0, str(COLD_CHAIN))
    from config import config as cfg

    cfg.load_config(str(COLD_CHAIN / "config" / "config.ini.docker.example"))
    monkeypatch.setenv("PASSWORD", "real_pwd")
    monkeypatch.setenv("TOKEN_SECRET", "real_secret")
    monkeypatch.setenv("FLASK_HOST", "0.0.0.0")
    assert cfg.get_database_config()["password"] == "real_pwd"
    assert cfg.get_security_config()["token_secret"] == "real_secret"
    assert cfg.get_server_config()["host"] == "0.0.0.0"


def test_docker_config_no_real_secret():
    """模板中敏感项为占位符，非真实密钥。"""
    parser = configparser.ConfigParser()
    parser.read(COLD_CHAIN / "config" / "config.ini.docker.example", encoding="utf-8")
    assert "CHANGE_ME" in parser.get("database", "password")
    assert "CHANGE_ME" in parser.get("security", "token_secret")
