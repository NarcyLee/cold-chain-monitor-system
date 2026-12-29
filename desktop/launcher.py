"""ColdTrace 桌面应用启动器（Windows 桌面端入口）。

打包为可执行文件后作为进程入口，不改动任何业务代码、接口与页面：
1. 定位资源目录（templates/static/db）与可写应用目录（exe 所在目录）；
2. 自动准备数据库（无手动配置向导）：
   - 若存在 config.ini / 环境变量配置，按外部 MySQL 配置启动；
   - 否则自动使用本机 MySQL 的 mysqld 在应用目录初始化并拉起私有演示实例
     （免手动填写数据库密码），自动建库建表并写入演示数据；
   - 已存在的演示库不会重复清空，仅缺失表、缺少关键结构列（旧版表结构）或缺少账号时自动初始化；
3. 启动内嵌 Flask 服务后直接打开 Web 登录页（http://127.0.0.1:<端口>/login）；
4. 保留本地控制台页面（默认不自动打开，用于重置演示库/退出程序）。

配置、上传、日志、私有 MySQL 数据目录全部落在 exe 同目录，避免写入临时
解压目录；业务规则、权限与浏览器端全部 100 个 API 接口、22 张表保持原样。
桌面端仅为本地 Web 服务的便捷载体，页面、静态资源、数据库脚本与初始化逻辑
直接复用 cold_chain 源码，不另起实现。
"""

import argparse
import configparser
import ctypes
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from html import escape as html_escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP_TITLE = "ColdTrace"
DEFAULT_VALUES = {
    "host": "127.0.0.1",
    "port": "3306",
    "user": "root",
    "password": "",
    "database": "cold_chain_demo",
    "token_secret": "",
}

# 私有演示数据库（由启动器用本机 mysqld 自动初始化，免手动配置）
EMBEDDED_STATE_FILE = ".coldtrace-local-mysql.json"
EMBEDDED_DATA_DIR = "mysql_data"
EMBEDDED_PORT_START = 33306
EXPECTED_TABLE_COUNT = 22
# 浏览器端关键结构列：旧版演示库（如仍为 t_enterprise.next_serial 或旧维保表）
# 缺列时视为未就绪，由启动器自动重建演示库，避免带病启动后接口报未知列
REQUIRED_SCHEMA_COLUMNS = {
    "t_user": ("enterprise_id", "nickname", "phone", "must_change"),
    "t_enterprise": ("adm_serial", "op_serial", "qc_serial"),
    "t_maintenance_order": (
        "issue",
        "applicant",
        "review_status",
        "reviewer",
        "review_comment",
        "reviewed_at",
    ),
}

# Windows 下隐藏子进程控制台窗口（非 Windows 环境为 0）
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# 与 cold_chain/config/config.ini.example 一致的配置模板（占位符在保存时替换）
_CONFIG_TEMPLATE = """[database]
host = <DB_HOST>
port = <DB_PORT>
user = <DB_USER>
password = ${DB_PASSWORD}
database = cold_chain_demo
charset = utf8mb4

[threshold]
cold_temp_upper = 8.00
cold_temp_lower = 6.00
cold_humidity_upper = 85.00
cold_humidity_lower = 80.00
vehicle_temp_upper = 10.00
vehicle_temp_lower = 7.00
vehicle_humidity_upper = 85.00
vehicle_humidity_lower = 80.00

[simulator]
seed = 20261201
interval_seconds = 5

[dashboard]
series_limit = 20
refresh_seconds = 3

[security]
token_expire_hours = 2
token_secret = <TOKEN_SECRET>
login_max_attempts = 10
login_window_seconds = 60

[gateway]
enabled = true
request_id_header = X-Request-ID
rate_limit_enabled = false
rate_limit_max = 300
rate_limit_window_seconds = 60
max_content_length = 2097152
security_headers_enabled = true
access_log_enabled = false
access_log_target = file
ip_blacklist =

[logging]
business_log_target = mysql
system_log_file = ./logs/system.log

[server]
host = 127.0.0.1
port = 5000

[upload]
photo_dir = uploads/quality
max_bytes = 1048576
allowed_ext = jpg,jpeg,png,gif,webp
avatar_dir = uploads/avatars
avatar_max_bytes = 1048576
avatar_allowed_ext = jpg,jpeg,png,gif,webp
"""

# 与 config.validate_config 一致的占位符黑名单（避免生成无法启动的配置）
_PLACEHOLDERS = {
    "changeme",
    "your_password",
    "your_password_here",
    "xxx",
    "todo",
    "replace_me",
}

# 本地控制台页面样式（内联，避免依赖外部资源）
_PAGE_STYLE = """
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh; padding: 28px 16px;
    font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", Arial, sans-serif;
    font-size: 14px; color: #333;
    background: linear-gradient(135deg, #16568c 0%, #1f6fb2 55%, #3d8fd1 100%);
    display: flex; align-items: flex-start; justify-content: center;
  }
  .card {
    width: 100%; max-width: 560px; padding: 24px;
    background: #fff; border-radius: 8px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.24);
  }
  .head { padding-bottom: 14px; margin-bottom: 16px; border-bottom: 1px solid #e3e9ef; text-align: center; }
  .head h1 { margin: 0 0 6px; font-size: 26px; color: #16568c; letter-spacing: 1px; }
  .head p { margin: 0; color: #5b6773; font-size: 13px; }
  .msg { margin: 10px 0; padding: 8px 10px; border-radius: 4px; font-size: 13px; }
  .msg:empty { display: none; }
  .msg.info { background: #eef4fb; color: #16568c; }
  .msg.ok { background: #eaf7ee; color: #1f7a3f; }
  .msg.error { background: #fdeeee; color: #a52828; }
  .warn { margin: 10px 0; padding: 10px 12px; background: #fff6e8; color: #8a5300;
          border: 1px solid #f0d7a8; border-radius: 4px; font-size: 13px; line-height: 1.7; }
  .kv { margin: 8px 0; padding: 10px 12px; background: #f5f8fb; border: 1px solid #e0e8f0;
        border-radius: 4px; font-size: 13px; line-height: 1.9; }
  .kv code { color: #16568c; word-break: break-all; }
  .actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 16px; }
  .actions button, .actions .btn {
    flex: 1; min-width: 140px; padding: 10px 14px; border: 0; border-radius: 4px;
    font-size: 14px; cursor: pointer; text-align: center; text-decoration: none;
    color: #fff; background: #1f6fb2; transition: background 0.2s ease;
  }
  .actions .btn:hover, .actions button:hover { background: #16568c; }
  button.warn-btn { background: #b35c00; }
  button.warn-btn:hover { background: #8f4900; }
  button.gray { color: #444; background: #eceff2; }
  button.gray:hover { background: #dde2e7; }
  button:disabled { opacity: 0.6; cursor: not-allowed; }
  .foot { margin-top: 14px; color: #8a949e; font-size: 12px; text-align: center; }
"""


def _resolve_paths():
    """返回 (资源目录, 可写应用目录)。

    打包后资源在 PyInstaller 临时解压目录（templates/static/db），可写目录为
    exe 所在目录；源码运行时资源目录为 cold_chain/，应用目录为 desktop/。
    """
    if getattr(sys, "frozen", False):
        resource_dir = Path(getattr(sys, "_MEIPASS", str(Path(sys.executable).parent)))
        app_dir = Path(sys.executable).resolve().parent
    else:
        app_dir = Path(__file__).resolve().parent
        resource_dir = app_dir.parent / "cold_chain"
    return resource_dir.resolve(), app_dir.resolve()


def _resolve_config_path(resource_dir, app_dir, explicit=None):
    """配置文件位置：显式指定 > 环境变量 > exe 同目录 config.ini > 源码项目配置。"""
    if explicit:
        return Path(explicit).resolve()
    env_path = os.getenv("COLDTRACE_CONFIG")
    if env_path:
        return Path(env_path).resolve()
    if getattr(sys, "frozen", False):
        return app_dir / "config.ini"
    return resource_dir / "config" / "config.ini"


def _clean(value, fallback):
    """过滤占位符或空值，返回可用的配置初始值。"""
    text = str(value or "").strip()
    if not text or text.startswith("<") or text.startswith("${"):
        return fallback
    return text


def _read_values(path):
    """读取已有 config.ini，作为外部数据库连接配置。"""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(str(path), encoding="utf-8")

    def get(section, key, fallback=""):
        try:
            return parser.get(section, key)
        except (configparser.NoSectionError, configparser.NoOptionError):
            return fallback

    return {
        "host": _clean(get("database", "host", DEFAULT_VALUES["host"]), "127.0.0.1"),
        "port": _clean(get("database", "port", DEFAULT_VALUES["port"]), "3306"),
        "user": _clean(get("database", "user", DEFAULT_VALUES["user"]), "root"),
        "password": get("database", "password", "").strip(),
        "database": _clean(
            get("database", "database", DEFAULT_VALUES["database"]), "cold_chain_demo"
        ),
        "token_secret": _clean(get("security", "token_secret", ""), ""),
    }


def _config_is_usable(path):
    """判断已有 config.ini 是否可直接用于外部 MySQL 连接。"""
    if not path.exists():
        return False
    try:
        values = _read_values(path)
    except Exception:  # noqa: BLE001 - 损坏的配置按不可用处理
        return False
    for key in ("host", "user", "database", "token_secret", "password"):
        if not values.get(key):
            return False
    if str(values["password"]).strip().lower() in _PLACEHOLDERS:
        return False
    if str(values["token_secret"]).strip().lower() in _PLACEHOLDERS:
        return False
    if not str(values["port"]).isdigit():
        return False
    return "demo" in values["database"].lower() or "test" in values["database"].lower()


def _has_env_database():
    """是否通过环境变量显式提供了数据库配置。"""
    for key in (
        "COLDTRACE_DB_HOST",
        "COLDTRACE_DB_PORT",
        "COLDTRACE_DB_USER",
        "COLDTRACE_DB_PASSWORD",
        "COLDTRACE_DB_NAME",
        "DB_PASSWORD",
    ):
        if os.getenv(key):
            return True
    return False


def _values_from_env():
    """读取环境变量中的数据库配置（优先 COLDTRACE_DB_*，兼容 DB_*）。"""
    values = dict(DEFAULT_VALUES)
    values["host"] = (
        os.getenv("COLDTRACE_DB_HOST") or os.getenv("DB_HOST") or values["host"]
    )
    values["port"] = (
        os.getenv("COLDTRACE_DB_PORT") or os.getenv("DB_PORT") or values["port"]
    )
    values["user"] = (
        os.getenv("COLDTRACE_DB_USER") or os.getenv("DB_USER") or values["user"]
    )
    password = os.getenv("COLDTRACE_DB_PASSWORD")
    if password is None:
        password = os.getenv("DB_PASSWORD")
    values["password"] = password or ""
    values["database"] = (
        os.getenv("COLDTRACE_DB_NAME") or os.getenv("DB_NAME") or values["database"]
    )
    values["token_secret"] = os.getenv(
        "COLDTRACE_TOKEN_SECRET"
    ) or secrets.token_urlsafe(24)
    return values


def _build_config_text(values, app_dir):
    """按模板生成 config.ini 文本，上传与日志目录固定到应用目录（可写）。"""
    uploads = str(app_dir / "uploads").replace("\\", "/")
    logs = str(app_dir / "logs").replace("\\", "/")
    text = _CONFIG_TEMPLATE
    text = text.replace("<DB_HOST>", values["host"])
    text = text.replace("<DB_PORT>", values["port"])
    text = text.replace("<DB_USER>", values["user"])
    text = text.replace("${DB_PASSWORD}", values["password"])
    text = text.replace("<TOKEN_SECRET>", values["token_secret"])
    text = text.replace(
        "database = cold_chain_demo", "database = " + values["database"]
    )
    text = text.replace(
        "photo_dir = uploads/quality", "photo_dir = " + uploads + "/quality"
    )
    text = text.replace(
        "avatar_dir = uploads/avatars", "avatar_dir = " + uploads + "/avatars"
    )
    text = text.replace(
        "system_log_file = ./logs/system.log",
        "system_log_file = " + logs + "/system.log",
    )
    return text


def _save_config(config_path, values, app_dir):
    """写入 config.ini（UTF-8，覆盖保存）。"""
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(_build_config_text(values, app_dir), encoding="utf-8")


def _ensure_app_dirs(app_dir):
    """确保上传与日志目录存在（配置中的绝对路径指向应用目录）。"""
    for relative in ("logs", "uploads/quality", "uploads/avatars"):
        try:
            (Path(app_dir) / relative).mkdir(parents=True, exist_ok=True)
        except OSError:
            return


def _write_error_log(app_dir, message):
    """记录启动器日志，便于无控制台排查。"""
    try:
        log_path = Path(app_dir) / "coldtrace-desktop.log"
        line = "%s %s\n" % (
            time.strftime("%Y-%m-%d %H:%M:%S"),
            str(message).replace("\n", " "),
        )
        with log_path.open("a", encoding="utf-8") as file:
            file.write(line)
    except OSError:
        return


def _values_from_config(config_module):
    """从已加载的配置对象读取数据库与安全配置，供连接测试与初始化使用。"""
    db = config_module.get_database_config()
    security = config_module.get_security_config()
    return {
        "host": str(db["host"]),
        "port": str(db["port"]),
        "user": str(db["user"]),
        "password": str(db["password"]),
        "database": str(db["database"]),
        "token_secret": str(security.get("token_secret") or ""),
    }


# ---------------------------------------------------------------------------
# 私有本地 MySQL 实例：无需用户填写密码，自动初始化演示库
# ---------------------------------------------------------------------------


def _find_mysqld():
    """查找本机 MySQL 的 mysqld 可执行文件；找不到返回 None。"""
    found = shutil.which("mysqld")
    if found:
        return Path(found)
    roots = []
    for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env_key)
        if base:
            roots.append(Path(base) / "MySQL")
    roots.extend(
        [
            Path("C:/xampp/mysql"),
            Path("D:/xampp/mysql"),
            Path("C:/laragon/bin/mysql"),
            Path("C:/phpstudy_pro/Extensions/MySQL"),
        ]
    )
    candidates = []
    for root in roots:
        if not root.exists():
            continue
        candidates.extend(sorted(root.glob("*/bin/mysqld.exe"), reverse=True))
        candidates.extend(sorted(root.glob("bin/mysqld.exe")))
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _mysqld_supports_mysqlx_off(mysqld):
    """MySQL 8+ 支持 --mysqlx=OFF；旧版本不传该参数避免启动失败。"""
    try:
        result = subprocess.run(
            [str(mysqld), "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=_NO_WINDOW,
        )
        text = (result.stdout or "") + (result.stderr or "")
        for major in ("8.", "9."):
            if major in text:
                return True
    except Exception:  # noqa: BLE001 - 版本探测失败按不支持处理
        return False
    return False


def _port_free(port):
    """判断本机 127.0.0.1 端口是否可绑定。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", int(port)))
            return True
        except OSError:
            return False


def _pick_free_port(start=EMBEDDED_PORT_START, count=80):
    """从 start 起挑选一个空闲端口供私有 MySQL 使用。"""
    for port in range(int(start), int(start) + int(count)):
        if _port_free(port):
            return port
    raise RuntimeError("未找到可用的本地 MySQL 端口")


_SINGLE_INSTANCE_MUTEX = None


def _acquire_single_instance_mutex(app_dir):
    """进程级单实例互斥锁（Win32 命名 Mutex，按应用目录区分）。

    在数据库初始化之前获取，避免并发双击时两个进程同时进入
    _ensure_embedded_mysql 而共用同一私有 MySQL；锁由进程持有至退出自动释放。
    返回 True 表示本进程获得独占启动权，False 表示已有实例正在运行/启动。
    """
    global _SINGLE_INSTANCE_MUTEX
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_wchar_p,
        ]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int
        token = hashlib.md5(str(Path(app_dir).resolve()).encode("utf-8")).hexdigest()[
            :12
        ]
        name = "Local\\ColdTrace_SingleInstance_%s" % token
        handle = kernel32.CreateMutexW(None, 0, name)
        if not handle:
            return True
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return False
        _SINGLE_INSTANCE_MUTEX = handle
        return True
    except Exception:  # noqa: BLE001 - 非 Windows 或 API 不可用时降级为不阻塞
        return True


def _wait_for_existing_instance(app_dir, timeout=45):
    """等待正在启动的已有实例写出可用的登录 URL（用于并发双击场景）。"""
    import urllib.request

    url_file = Path(app_dir) / "login-url.txt"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            url = url_file.read_text(encoding="utf-8").strip()
        except OSError:
            url = ""
        if url:
            try:
                with urllib.request.urlopen(url, timeout=2) as resp:
                    if resp.status == 200 and "ColdTrace" in resp.read(4096).decode(
                        "utf-8", "ignore"
                    ):
                        return url
            except Exception:  # noqa: BLE001 - 实例尚未就绪，继续等待
                pass
        time.sleep(0.5)
    return None


def _detect_running_instance(app_dir, app_port=5000):
    """检测是否已有 ColdTrace 桌面服务在运行，返回登录 URL 或 None。

    双击多次时避免重复拉起多个 Flask / 私有 MySQL 实例导致端口与配置竞争
    （5000 业务端口与 8765 控制台端口为本实例配套，主服务在跑即代表实例存活）。
    仅当候选端口的 /login 返回包含 ColdTrace 的页面时才认定为已有实例，
    避免误判占用相同端口的其他程序。
    """
    import urllib.request

    candidates = []
    url_file = Path(app_dir) / "login-url.txt"
    if url_file.exists():
        try:
            candidates.append(url_file.read_text(encoding="utf-8").strip())
        except OSError:
            pass
    candidates.append("http://127.0.0.1:%d/login" % int(app_port))
    for url in candidates:
        if not url:
            continue
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200 and "ColdTrace" in resp.read(4096).decode(
                    "utf-8", "ignore"
                ):
                    return url
        except Exception:  # noqa: BLE001 - 端口空闲或非 ColdTrace 服务，继续探测
            continue
    return None


def _ping_mysql(port, password, timeout=2):
    """尝试连接私有 MySQL 实例，用于就绪探测。"""
    try:
        import pymysql

        conn = pymysql.connect(
            host="127.0.0.1",
            port=int(port),
            user="root",
            password=password,
            charset="utf8mb4",
            connect_timeout=timeout,
        )
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
        finally:
            conn.close()
        return True
    except Exception:  # noqa: BLE001 - 探测失败统一视为未就绪
        return False


def _read_json(path):
    """读取 JSON 文件；不存在或损坏返回 None。"""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json(path, data):
    """写入 JSON 文件（原子性由单进程局部写入保证，失败仅记录不抛出）。"""
    try:
        Path(path).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError:
        return


def _log_tail(path, limit=600):
    """读取日志文件末尾片段，用于启动失败提示。"""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        return text[-limit:].replace("\n", " ")
    except OSError:
        return ""


def _initialize_mysqld(mysqld, basedir, datadir, app_dir):
    """执行 mysqld --initialize-insecure，初始化私有实例数据目录。"""
    datadir.mkdir(parents=True, exist_ok=True)
    log_path = Path(app_dir) / "mysql-init.log"
    args = [
        str(mysqld),
        "--no-defaults",
        "--initialize-insecure",
        "--basedir=" + str(basedir),
        "--datadir=" + str(datadir),
        "--console",
    ]
    with log_path.open("ab") as log_file:
        result = subprocess.run(
            args,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            timeout=180,
            creationflags=_NO_WINDOW,
            check=False,
        )
    return result.returncode


def _spawn_mysqld(mysqld, basedir, datadir, port, app_dir):
    """启动私有 mysqld 进程，返回 (Popen, 日志文件对象)。"""
    log_path = Path(app_dir) / "mysql-server.log"
    log_file = log_path.open("ab")
    args = [
        str(mysqld),
        "--no-defaults",
        "--basedir=" + str(basedir),
        "--datadir=" + str(datadir),
        "--port=" + str(port),
        "--bind-address=127.0.0.1",
        "--console",
    ]
    if _mysqld_supports_mysqlx_off(mysqld):
        args.append("--mysqlx=OFF")
    try:
        proc = subprocess.Popen(
            args,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=_NO_WINDOW,
        )
    except Exception:
        log_file.close()
        raise
    return proc, log_file


def _wait_for_mysql(port, password, proc=None, timeout=45):
    """等待私有 MySQL 端口可连接；返回是否就绪。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _ping_mysql(port, password):
            return True
        if proc is not None and proc.poll() is not None:
            time.sleep(0.3)
            return _ping_mysql(port, password)
        time.sleep(0.4)
    return False


def _set_mysql_root_password(port, password):
    """把私有实例 root 的初始空密码改为配置中的随机密码。"""
    import pymysql

    conn = pymysql.connect(
        host="127.0.0.1",
        port=int(port),
        user="root",
        password="",
        charset="utf8mb4",
        connect_timeout=5,
    )
    try:
        with conn.cursor() as cursor:
            quoted = conn.escape(password)
            cursor.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY " + quoted)
            cursor.execute("FLUSH PRIVILEGES")
        conn.commit()
    finally:
        conn.close()


def _ensure_embedded_mysql(app_dir):
    """确保私有 MySQL 实例运行并返回句柄。

    首次运行时在 app_dir/mysql_data 初始化实例、随机端口与随机 root 密码并
    保存状态；后续运行复用状态文件，已运行则直接返回。句柄包含 proc / port /
    password / log_file，用于退出时优雅关闭。
    """
    app_dir = Path(app_dir)
    state_path = app_dir / EMBEDDED_STATE_FILE
    state = _read_json(state_path)

    if state:
        mysqld = Path(str(state.get("mysqld") or ""))
        if not mysqld.exists():
            mysqld = _find_mysqld()
        datadir = Path(str(state.get("datadir") or (app_dir / EMBEDDED_DATA_DIR)))
        password = str(state.get("password") or "")
        port = int(state.get("port") or EMBEDDED_PORT_START)
        basedir = Path(str(state.get("basedir") or mysqld.parent.parent))
        if not mysqld or not password:
            raise RuntimeError("私有数据库状态文件不完整，请删除状态文件后重试")
        if _ping_mysql(port, password):
            return {
                "proc": None,
                "log_file": None,
                "port": port,
                "password": password,
                "mysqld": mysqld,
                "basedir": basedir,
                "datadir": datadir,
            }
        if not _port_free(port):
            port = _pick_free_port()
        proc, log_file = _spawn_mysqld(mysqld, basedir, datadir, port, app_dir)
        if not _wait_for_mysql(port, password, proc=proc, timeout=45):
            tail = _log_tail(app_dir / "mysql-server.log")
            raise RuntimeError("私有数据库启动失败：%s" % tail)
        state["port"] = port
        _write_json(state_path, state)
        return {
            "proc": proc,
            "log_file": log_file,
            "port": port,
            "password": password,
            "mysqld": mysqld,
            "basedir": basedir,
            "datadir": datadir,
        }

    mysqld = _find_mysqld()
    if not mysqld:
        raise RuntimeError("未找到本机 mysqld 可执行文件")
    basedir = mysqld.parent.parent
    datadir = app_dir / EMBEDDED_DATA_DIR
    if not (datadir / "mysql").exists():
        code = _initialize_mysqld(mysqld, basedir, datadir, app_dir)
        if code != 0:
            tail = _log_tail(app_dir / "mysql-init.log")
            raise RuntimeError("私有数据库初始化失败（exit=%s）：%s" % (code, tail))
    port = _pick_free_port()
    password = secrets.token_hex(16)
    proc, log_file = _spawn_mysqld(mysqld, basedir, datadir, port, app_dir)
    if not _wait_for_mysql(port, "", proc=proc, timeout=60):
        tail = _log_tail(app_dir / "mysql-server.log")
        raise RuntimeError("私有数据库首次启动失败：%s" % tail)
    _set_mysql_root_password(port, password)
    if not _wait_for_mysql(port, password, timeout=15):
        tail = _log_tail(app_dir / "mysql-server.log")
        raise RuntimeError("私有数据库密码设置后无法连接：%s" % tail)
    state = {
        "mysqld": str(mysqld),
        "basedir": str(basedir),
        "datadir": str(datadir),
        "port": port,
        "password": password,
    }
    _write_json(state_path, state)
    return {
        "proc": proc,
        "log_file": log_file,
        "port": port,
        "password": password,
        "mysqld": mysqld,
        "basedir": basedir,
        "datadir": datadir,
    }


def _stop_embedded_mysql(handle):
    """仅关闭由本实例拉起的私有 MySQL，绝不误关被其他实例复用的共享实例。

    handle["proc"] 为 None 表示本次启动复用了已运行的 mysqld（_ensure_embedded_mysql
    中 _ping_mysql 命中即返回 proc=None）。此时若仍执行 SQL SHUTDOWN，会连带关闭
    另一存活 ColdTrace 实例正在使用的私有库，导致其业务接口报 2003「服务端内部错误」。
    """
    if not handle:
        return
    if handle.get("proc") is None:
        return
    port = handle.get("port")
    password = handle.get("password")
    if port and password is not None:
        try:
            import pymysql

            conn = pymysql.connect(
                host="127.0.0.1",
                port=int(port),
                user="root",
                password=password,
                charset="utf8mb4",
                connect_timeout=3,
                autocommit=True,
            )
            try:
                with conn.cursor() as cursor:
                    cursor.execute("SHUTDOWN")
            finally:
                conn.close()
        except Exception:  # noqa: BLE001 - 已关闭或连接断开均视为完成
            pass
    proc = handle.get("proc")
    if proc is not None:
        try:
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001 - 超时则强制结束
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001 - 清理尽力而为
                pass
    log_file = handle.get("log_file")
    if log_file is not None:
        try:
            log_file.close()
        except Exception:  # noqa: BLE001 - 清理尽力而为
            pass


# ---------------------------------------------------------------------------
# 配置准备与数据库自动初始化
# ---------------------------------------------------------------------------


def _default_external_values():
    """无本机 mysqld 时的外部 MySQL 默认配置（密码由用户通过环境变量覆盖）。"""
    values = _values_from_env()
    if not values["password"]:
        # 后端配置校验不允许空密码；此处填入非占位符默认值，连接失败会记入日志
        values["password"] = "coldtrace-demo"
    return values


def _can_connect_database(values):
    """降级前校验外部 MySQL 连接是否真实可用，避免保存必错配置导致误导。"""
    import pymysql

    try:
        conn = pymysql.connect(
            host=values["host"],
            port=int(values["port"]),
            user=values["user"],
            password=values["password"],
            charset="utf8mb4",
            connect_timeout=3,
        )
    except Exception:  # noqa: BLE001 - 连接失败即判定不可用
        return False
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() is not None
    except Exception:  # noqa: BLE001 - 认证或查询失败同样判定不可用
        return False
    finally:
        conn.close()


def _embedded_config_values(app_dir, config_path, handle):
    """由私有 MySQL 句柄生成配置，保留已有 config.ini 的 token 密钥。"""
    existing = _read_values(config_path) if config_path.exists() else {}
    token = existing.get("token_secret") or secrets.token_urlsafe(24)
    database = existing.get("database") or "cold_chain_demo"
    if "demo" not in database.lower() and "test" not in database.lower():
        database = "cold_chain_demo"
    return {
        "host": "127.0.0.1",
        "port": str(handle["port"]),
        "user": "root",
        "password": handle["password"],
        "database": database,
        "token_secret": token,
    }


def _prepare_runtime(app_dir, config_path, explicit_config=None):
    """自动准备运行时配置与私有数据库，返回 (values, embedded_handle)。

    顺序：显式配置/已有可用 config.ini > 环境变量 > 自动私有 MySQL 实例 >
    外部 MySQL 默认配置（仅当本机没有 mysqld 时）。
    """
    app_dir = Path(app_dir)
    state_path = app_dir / EMBEDDED_STATE_FILE
    explicit = bool(explicit_config or os.getenv("COLDTRACE_CONFIG"))

    if state_path.exists() and not explicit:
        handle = _ensure_embedded_mysql(app_dir)
        values = _embedded_config_values(app_dir, config_path, handle)
        _save_config(config_path, values, app_dir)
        return values, handle

    if explicit:
        if not _config_is_usable(config_path):
            raise RuntimeError("指定的配置文件不存在或内容不完整：%s" % config_path)
        return _read_values(config_path), None

    if _config_is_usable(config_path):
        return _read_values(config_path), None

    if _has_env_database():
        values = _values_from_env()
        _save_config(config_path, values, app_dir)
        return values, None

    try:
        handle = _ensure_embedded_mysql(app_dir)
        values = _embedded_config_values(app_dir, config_path, handle)
        _save_config(config_path, values, app_dir)
        return values, handle
    except Exception as exc:  # noqa: BLE001 - 尝试降级到外部 MySQL
        _write_error_log(app_dir, "私有数据库不可用，尝试降级外部 MySQL：%s" % exc)
        values = _default_external_values()
        # 防护②：降级前先校验外部 MySQL 连接，失败则不保存必错配置、直接报错，
        # 避免带病启动 Flask 后在业务接口上报 1045「服务端内部错误」
        if not _can_connect_database(values):
            raise RuntimeError(
                "私有数据库初始化失败，且外部 MySQL %s:%s 无法连接（请检查本机 MySQL "
                "或清理 mysql_data 后重试）；已跳过写入错误配置：%s"
                % (values["host"], values["port"], exc)
            ) from exc
        _save_config(config_path, values, app_dir)
        return values, None


def _missing_schema_columns(conn, database):
    """返回缺失的关键结构列（表名 -> 列名列表）；空字典表示结构就绪。"""
    missing = {}
    with conn.cursor() as cursor:
        for table, columns in REQUIRED_SCHEMA_COLUMNS.items():
            cursor.execute(
                "SELECT COLUMN_NAME FROM information_schema.columns "
                "WHERE table_schema = %s AND table_name = %s",
                (database, table),
            )
            present = {row[0] for row in cursor.fetchall()}
            lost = [column for column in columns if column not in present]
            if lost:
                missing[table] = lost
    return missing


def _database_ready(values):
    """检查目标演示库是否存在、22 张表齐全、关键列匹配且已有账号数据。"""
    import pymysql

    kwargs = {
        "host": values["host"],
        "port": int(values["port"]),
        "user": values["user"],
        "password": values["password"],
        "charset": "utf8mb4",
        "connect_timeout": 5,
    }
    try:
        conn = pymysql.connect(database=values["database"], **kwargs)
    except pymysql.err.OperationalError as exc:
        if exc.args and exc.args[0] == 1049:
            return False
        raise
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = %s",
                (values["database"],),
            )
            if int(cursor.fetchone()[0]) < EXPECTED_TABLE_COUNT:
                return False
        if _missing_schema_columns(conn, values["database"]):
            return False
        with conn.cursor() as cursor:
            try:
                cursor.execute("SELECT COUNT(*) FROM t_user")
                return int(cursor.fetchone()[0]) > 0
            except Exception:  # noqa: BLE001 - 表结构缺失视为未初始化
                return False
    finally:
        conn.close()


def _initialize_database(app_dir):
    """建库、建 22 张表并预置演示账号/档案/字典；返回数据库名。

    调用前须已通过 config.load_config 加载当前 config.ini；仅作用于名称含
    demo 或 test 的库（由 init_env._assert_demo_database 安全护栏保证）。
    """
    import init_env

    database = init_env.init_database()
    init_env.seed_initial_data()
    init_env.seed_dictionary_config()
    return database


def _ensure_database_initialized(app_dir):
    """自动检测并初始化演示数据库；返回 (是否成功, 失败信息)。"""
    import config.config as config_module

    values = _values_from_config(config_module)
    try:
        ready = _database_ready(values)
    except Exception as exc:  # noqa: BLE001 - 连接异常写入日志并继续启动
        message = "数据库连接失败：%s" % exc
        _write_error_log(app_dir, message)
        return False, message
    if ready:
        _write_error_log(
            app_dir,
            "数据库已就绪：%s@%s:%s/%s"
            % (values["user"], values["host"], values["port"], values["database"]),
        )
        return True, ""
    try:
        database = _initialize_database(app_dir)
    except Exception as exc:  # noqa: BLE001 - 初始化异常写入日志并继续启动
        message = "数据库自动初始化失败：%s" % exc
        _write_error_log(app_dir, message)
        return False, message
    _write_error_log(app_dir, "数据库自动初始化完成：%s" % database)
    return True, ""


def _create_app():
    """创建 Flask 应用（复用原有 create_app，不重复实现业务逻辑）。"""
    from app import create_app

    return create_app()


def _start_server(app, host, port):
    """启动内嵌 HTTP 服务；端口被占用时顺延尝试 10 个端口。"""
    from werkzeug.serving import make_server

    last_error = None
    for candidate in [int(port)] + list(range(int(port) + 1, int(port) + 11)):
        try:
            server = make_server(host, candidate, app, threaded=True)
            return server, candidate
        except OSError as exc:
            last_error = exc
    raise RuntimeError("端口启动失败：%s" % last_error)


def _start_ui_server(host, ports, handler_cls):
    """在 127.0.0.1 的候选端口上启动本地页面服务。"""
    last_error = None
    for port in ports:
        try:
            server = ThreadingHTTPServer((host, port), handler_cls)
            return server, port
        except OSError as exc:
            last_error = exc
    raise RuntimeError("本地页面端口启动失败：%s" % last_error)


def _render_control_page(app_url, db_ready, db_message):
    """渲染运行控制台页面：打开系统、初始化/重置演示库、退出程序。"""
    warn_html = ""
    if not db_ready:
        warn_html = (
            '<div class="warn">数据库尚未就绪：%s<br>'
            "请点击下方「初始化/重置演示数据库」完成建库建表后再登录。</div>"
            % html_escape(str(db_message or "连接失败"))
        )
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ColdTrace 控制台</title>
<style>%(style)s</style>
</head>
<body>
<div class="card">
  <div class="head">
    <h1>ColdTrace</h1>
    <p>冷链两段溯源监测系统 · 桌面版已启动（数据库自动初始化）</p>
  </div>
  %(warn)s
  <div class="kv">
    系统页面：<a href="%(url)s" target="_blank"><code>%(url)s</code></a><br>
    演示账号：admin / admin（系统管理员）<br>
    　　　　　operator01 / operator01（仓库操作员）<br>
    　　　　　inspector01 / inspector01（质检员）
  </div>
  <div id="c-message" class="msg"></div>
  <div class="actions">
    <a class="btn" href="%(url)s" target="_blank">打开 ColdTrace 页面</a>
    <button id="c-init" type="button" class="warn-btn">初始化/重置演示数据库</button>
    <button id="c-exit" type="button" class="gray">退出程序</button>
  </div>
  <div class="foot">可关闭本页面；需要退出服务请点击「退出程序」</div>
</div>
<script>
(function () {
  "use strict";
  function show(text, is_error) {
    var box = document.getElementById("c-message");
    box.className = "msg " + (is_error ? "error" : "ok");
    box.textContent = text;
  }
  document.getElementById("c-init").addEventListener("click", function () {
    var confirmed = window.confirm(
      "将删除并重建演示数据库中的 22 张表，并预置演示账号、档案与字典。是否继续？"
    );
    if (!confirmed) { return; }
    var button = this;
    button.disabled = true;
    show("正在初始化演示数据库，请稍候...", false);
    window.fetch("/api/init", { method: "POST" })
      .then(function (resp) { return resp.json(); })
      .then(function (data) {
        show(data.message || (data.ok ? "初始化完成" : "初始化失败"), !data.ok);
      })
      .catch(function () { show("请求失败，请重试", true); })
      .then(function () { button.disabled = false; });
  });
  document.getElementById("c-exit").addEventListener("click", function () {
    var confirmed = window.confirm("确认退出 ColdTrace 桌面服务？");
    if (!confirmed) { return; }
    window.fetch("/api/exit", { method: "POST" })
      .catch(function () { return null; })
      .then(function () {
        show("服务已退出，可关闭本页面。", false);
      });
  });
})();
</script>
</body>
</html>""" % {
        "style": _PAGE_STYLE,
        "warn": warn_html,
        "url": html_escape(app_url),
    }


class _ControlHandler(BaseHTTPRequestHandler):
    """运行控制台 HTTP 处理器（只监听本机回环地址）。"""

    def log_message(self, fmt, *args):  # noqa: N802 - 覆盖基类方法
        return

    def _send(self, status, text, content_type="text/plain; charset=utf-8"):
        data = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status, payload):
        self._send(
            status,
            json.dumps(payload, ensure_ascii=False),
            "application/json; charset=utf-8",
        )

    def do_GET(self):  # noqa: N802 - 覆盖基类方法
        path = self.path.split("?")[0]
        if path not in ("/", "/index.html"):
            self._send(404, "not found")
            return
        server = self.server
        page = _render_control_page(server.app_url, server.db_ready, server.db_message)
        self._send(200, page, "text/html; charset=utf-8")

    def do_POST(self):  # noqa: N802 - 覆盖基类方法
        server = self.server
        path = self.path.split("?")[0]
        if path == "/api/init":
            try:
                database = _initialize_database(server.app_dir)
            except Exception as exc:  # noqa: BLE001 - 页面展示原始错误
                _write_error_log(server.app_dir, "初始化演示数据库失败：%s" % exc)
                self._json(200, {"ok": False, "message": "初始化失败：%s" % exc})
                return
            server.db_ready = True
            server.db_message = ""
            self._json(200, {"ok": True, "message": "演示数据库「%s」初始化完成。" % database})
            return
        if path == "/api/exit":
            self._json(200, {"ok": True, "message": "服务已退出"})
            threading.Timer(0.2, server.stop_event.set).start()
            return
        self._send(404, "not found")


def _run_self_test(app_dir):
    """打包自检：临时配置创建应用并校验关键页面、静态资源与初始化模块。"""
    import config.config as config_module

    tmp_dir = Path(tempfile.mkdtemp(prefix="coldtrace-selftest-"))
    config_path = tmp_dir / "config.ini"
    values = dict(DEFAULT_VALUES)
    values["password"] = "selftest-password"
    values["token_secret"] = "selftest-token-secret"
    config_path.write_text(_build_config_text(values, app_dir), encoding="utf-8")
    config_module.CONFIG_PATH = config_path

    lines = []
    ok = True
    try:
        config_module.load_config(str(config_path))
        config_module.validate_config()
        app = _create_app()
        client = app.test_client()
        # 覆盖浏览器端全部 24 个页面路由（与 page_bp 对齐）与关键静态资源
        checks = (
            ("/login", 200, "游客预览"),
            ("/accounts", 200, None),
            ("/archives", 200, None),
            ("/batches", 200, None),
            ("/dashboard", 200, None),
            ("/equipment", 200, None),
            ("/monitor", 200, None),
            ("/alarms", 200, None),
            ("/quality", 200, None),
            ("/trace", 200, None),
            ("/routes", 200, None),
            ("/notifications", 200, None),
            ("/thresholds", 200, None),
            ("/statistics", 200, None),
            ("/audit", 200, None),
            ("/dictionary", 200, None),
            ("/gateway", 200, None),
            ("/maintenance", 200, "提交维保申请"),
            ("/enterprise-register", 200, None),
            ("/employee-register", 200, None),
            ("/invites", 200, None),
            ("/profile", 200, None),
            ("/forgot-password", 200, None),
            ("/force-change", 200, None),
            ("/static/guest-preview.html", 200, "ColdTrace"),
            ("/static/css/app.css", 200, None),
            (
                "/static/vendor/coldtrace-theme/css/coldtrace-theme.css",
                200,
                None,
            ),
            ("/static/js/pages/login.js", 200, "sms-code"),
            ("/static/js/pages/forgot-password.js", 200, "reset-password"),
            ("/static/js/pages/force-change.js", 200, "force-change"),
            ("/static/js/pages/profile.js", 200, "phone"),
            ("/static/js/pages/batches.js", 200, "dispatch"),
            ("/static/js/pages/maintenance.js", 200, "review_status"),
            ("/static/js/pages/archives.js", 200, None),
            ("/static/js/pages/routes.js", 200, None),
            ("/static/js/pages/trace.js", 200, "pipeline"),
            ("/static/img/default-avatar.svg", 200, None),
        )
        for path, expected, keyword in checks:
            resp = client.get(path)
            body = resp.get_data(as_text=True)
            passed = resp.status_code == expected and (
                keyword is None or keyword in body
            )
            ok = ok and passed
            lines.append("%-52s status=%s passed=%s" % (path, resp.status_code, passed))
        # 自检初始化模块、dispatch/vehicle_adjustment/maintenance 分层模块是否随包可导入
        import init_env  # noqa: F401 - 验证打包包含初始化模块

        from route import (  # noqa: F401 - 校验维保工单等分层模块随包
            dispatch_bp,
            maintenance_bp,
            vehicle_adjustment_bp,
        )

        lines.append(
            "init_env & dispatch/vehicle_adjustment/maintenance import: passed=True"
        )
        # 校验内嵌窗口依赖（pywebview + WebView2 后端）随包可导入
        import webview  # noqa: F401 - 验证打包包含 pywebview
        from webview.platforms import edgechromium  # noqa: F401

        lines.append("pywebview/edgechromium import: passed=True")
        control_page = _render_control_page("http://127.0.0.1:5000/login", False, "测试")
        ui_ok = "ColdTrace 控制台" in control_page and "数据库自动初始化" in control_page
        ok = ok and ui_ok
        lines.append("local ui page: passed=%s" % ui_ok)
    except Exception as exc:  # noqa: BLE001 - 自检需输出完整异常
        ok = False
        lines.append("EXCEPTION: %r" % exc)
    lines.append("SELF-TEST: %s" % ("PASS" if ok else "FAIL"))
    (Path(app_dir) / "self-test-result.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    shutil.rmtree(tmp_dir, ignore_errors=True)
    return 0 if ok else 1


def _run_auto_test(app_dir):
    """全链路自检：自动初始化私有 MySQL → 建表种子 → 登录接口可用 → 清理。"""
    import config.config as config_module

    tmp_dir = Path(tempfile.mkdtemp(prefix="coldtrace-autotest-"))
    config_path = tmp_dir / "config.ini"
    lines = []
    ok = True
    handle = None
    try:
        handle = _ensure_embedded_mysql(tmp_dir)
        lines.append("embedded mysql: port=%s ready=True" % handle.get("port"))
        values = {
            "host": "127.0.0.1",
            "port": str(handle["port"]),
            "user": "root",
            "password": handle["password"],
            "database": "cold_chain_demo",
            "token_secret": "auto-test-token-secret",
        }
        _save_config(config_path, values, tmp_dir)
        config_module.CONFIG_PATH = config_path
        config_module.load_config(str(config_path))
        config_module.validate_config()
        db_ok, db_msg = _ensure_database_initialized(tmp_dir)
        lines.append("auto init database: ok=%s message=%s" % (db_ok, db_msg))
        if not db_ok:
            raise RuntimeError(db_msg)
        # 校验新建演示库含浏览器端最新结构列（按角色流水号列、维保审核字段）
        import pymysql

        conn = pymysql.connect(
            host="127.0.0.1",
            port=int(handle["port"]),
            user="root",
            password=handle["password"],
            database="cold_chain_demo",
            charset="utf8mb4",
            connect_timeout=5,
        )
        try:
            missing = _missing_schema_columns(conn, "cold_chain_demo")
        finally:
            conn.close()
        schema_ok = not missing
        lines.append(
            "schema columns (serial/maintenance) passed=%s missing=%s"
            % (schema_ok, missing or "none")
        )
        app = _create_app()
        client = app.test_client()
        login_page = client.get("/login")
        preview_page = client.get("/static/guest-preview.html")
        lines.append(
            "GET /login status=%s has_guest_preview=%s"
            % (
                login_page.status_code,
                "游客预览" in login_page.get_data(as_text=True),
            )
        )
        lines.append(
            "GET /static/guest-preview.html status=%s" % preview_page.status_code
        )
        resp = client.post(
            "/api/auth/login", json={"username": "admin", "password": "admin"}
        )
        payload = resp.get_json() or {}
        login_ok = resp.status_code == 200 and payload.get("code") == 0
        lines.append("POST /api/auth/login (admin) code=%s" % payload.get("code"))
        if not login_ok:
            raise RuntimeError("管理员登录失败：%s" % payload)
        token = payload["data"]["token"]
        batches = client.get(
            "/api/batches", headers={"Authorization": "Bearer " + token}
        )
        batches_body = batches.get_json() or {}
        lines.append("GET /api/batches with token code=%s" % batches_body.get("code"))
        # FR-24 新增能力自检：个人中心企业展示、模拟验证码发送与频控、新页面可达
        profile = client.get(
            "/api/profile", headers={"Authorization": "Bearer " + token}
        )
        profile_body = profile.get_json() or {}
        profile_ok = (
            profile.status_code == 200
            and profile_body.get("code") == 0
            and "has_enterprise" in profile_body.get("data", {})
        )
        lines.append("GET /api/profile (FR-24) code=%s" % profile_body.get("code"))
        sms = client.post(
            "/api/auth/sms-code",
            json={"phone": "13800138000", "scene": "login"},
        )
        sms_body = sms.get_json() or {}
        sms_ok = (
            sms.status_code == 200
            and sms_body.get("code") == 0
            and "dev_code" in sms_body.get("data", {})
        )
        lines.append("POST /api/auth/sms-code (FR-24) code=%s" % sms_body.get("code"))
        sms_again = client.post(
            "/api/auth/sms-code",
            json={"phone": "13800138000", "scene": "login"},
        )
        freq_ok = (sms_again.get_json() or {}).get("code") == 9203
        lines.append(
            "POST /api/auth/sms-code freq (FR-24) code=%s"
            % (sms_again.get_json() or {}).get("code")
        )
        forgot_page = client.get("/forgot-password")
        force_page = client.get("/force-change")
        pages_ok = forgot_page.status_code == 200 and force_page.status_code == 200
        lines.append(
            "GET /forgot-password & /force-change (FR-24) passed=%s" % pages_ok
        )
        # 派车调度 / 车辆温湿度调节（批次流转流水线）只读接口自检
        avail = client.get(
            "/api/vehicles/available", headers={"Authorization": "Bearer " + token}
        )
        avail_body = avail.get_json() or {}
        avail_ok = avail.status_code == 200 and avail_body.get("code") == 0
        lines.append(
            "GET /api/vehicles/available (dispatch) code=%s" % avail_body.get("code")
        )
        adjust = client.get(
            "/api/vehicle-adjustments", headers={"Authorization": "Bearer " + token}
        )
        adjust_body = adjust.get_json() or {}
        adjust_ok = adjust.status_code == 200 and adjust_body.get("code") == 0
        lines.append(
            "GET /api/vehicle-adjustments (vehicle-adjustment) code=%s"
            % adjust_body.get("code")
        )
        # FR-22 维保工单（申请 + 审核合一）只读列表自检
        orders = client.get(
            "/api/maintenance/orders", headers={"Authorization": "Bearer " + token}
        )
        orders_body = orders.get_json() or {}
        orders_ok = orders.status_code == 200 and orders_body.get("code") == 0
        lines.append(
            "GET /api/maintenance/orders (maintenance) code=%s"
            % orders_body.get("code")
        )
        ok = (
            login_page.status_code == 200
            and "游客预览" in login_page.get_data(as_text=True)
            and preview_page.status_code == 200
            and login_ok
            and batches_body.get("code") == 0
            and profile_ok
            and sms_ok
            and freq_ok
            and pages_ok
            and avail_ok
            and adjust_ok
            and schema_ok
            and orders_ok
        )
    except Exception as exc:  # noqa: BLE001 - 自检需输出完整异常
        ok = False
        lines.append("EXCEPTION: %r" % exc)
    finally:
        _stop_embedded_mysql(handle)
        shutil.rmtree(tmp_dir, ignore_errors=True)
    lines.append("AUTO-TEST: %s" % ("PASS" if ok else "FAIL"))
    (Path(app_dir) / "auto-test-result.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    print("\n".join(lines))
    return 0 if ok else 1


def _run_headless(args, resource_dir, app_dir):
    """无窗口模式：自动准备配置与数据库并启动服务阻塞运行（命令行验证）。"""
    import config.config as config_module

    config_path = _resolve_config_path(resource_dir, app_dir, args.config)
    embedded = None
    try:
        _, embedded = _prepare_runtime(app_dir, config_path, args.config)
        config_module.CONFIG_PATH = config_path
        config_module.load_config(str(config_path))
        config_module.validate_config()
        _ensure_database_initialized(app_dir)
        app = _create_app()
        server_cfg = config_module.get_server_config()
        server, port = _start_server(app, "127.0.0.1", int(server_cfg["port"]))
        url = "http://127.0.0.1:%d/login" % port
        (Path(app_dir) / "headless-url.txt").write_text(url, encoding="utf-8")
        print("ColdTrace 已启动：%s" % url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            _stop_embedded_mysql(embedded)
        return 0
    except Exception as exc:  # noqa: BLE001 - 无窗口模式记录日志
        _write_error_log(app_dir, "无窗口启动失败：%s" % exc)
        _stop_embedded_mysql(embedded)
        return 1


def _refresh_shell_icon_cache():
    """通知 Windows 外壳刷新图标缓存，避免 exe/快捷方式换图标后仍显示旧图。"""
    try:
        import ctypes

        # SHCNE_ASSOCCHANGED=0x08000000, SHCNF_IDLIST=0x0000
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:  # noqa: BLE001 - 刷新失败不影响主程序
        pass


def _create_desktop_shortcut(app_dir):
    """在桌面生成或刷新 ColdTrace.lnk 快捷方式（幂等，已存在则校验并按需更新）。

    仅使用 pywin32（WScript.Shell COM），不依赖 tkinter；打包后指向 exe 自身，
    源码模式指向当前 Python 解释器与 launcher.py。已存在的快捷方式会核对
    Targetpath 与 IconLocation，若与当前 exe 不一致（如重建 exe 换了图标、
    旧快捷方式指向旧路径）则更新并刷新外壳图标缓存，避免桌面仍显示旧图标。
    返回快捷方式路径或 None。
    """
    exe_path = Path(sys.executable).resolve()
    frozen = bool(getattr(sys, "frozen", False))
    target = str(exe_path)
    arguments = ""
    work_dir = str(exe_path.parent)
    if not frozen:
        launcher_path = Path(__file__).resolve()
        arguments = '"%s"' % launcher_path
        work_dir = str(launcher_path.parent)
    icon_location = "%s,0" % target
    try:
        import win32com.client

        shell = win32com.client.Dispatch("WScript.Shell")
        desktop = Path(str(shell.SpecialFolders("Desktop")))
        lnk_path = desktop / ("%s.lnk" % APP_TITLE)
        shortcut = shell.CreateShortCut(str(lnk_path))
        if lnk_path.exists() and (
            str(shortcut.Targetpath) == target
            and str(shortcut.IconLocation) == icon_location
        ):
            # 路径与图标串一致，但仍刷新外壳图标缓存（exe 图标资源本身可能已更新）
            _refresh_shell_icon_cache()
            return str(lnk_path)
        shortcut.Targetpath = target
        shortcut.Arguments = arguments
        shortcut.WorkingDirectory = work_dir
        shortcut.Description = "ColdTrace 冷链两段溯源监测系统"
        shortcut.IconLocation = icon_location
        shortcut.save()
        _refresh_shell_icon_cache()
        _write_error_log(app_dir, "桌面快捷方式已生成/刷新：%s" % lnk_path)
        return str(lnk_path)
    except Exception as exc:  # noqa: BLE001 - 快捷方式失败不影响主程序
        _write_error_log(app_dir, "桌面快捷方式生成失败：%s" % exc)
        return None


def _focus_existing_window():
    """重复启动时激活已有的 ColdTrace 内嵌窗口，不新开窗口。

    仅调用 Win32 API（pywin32），不依赖 tkinter；找不到窗口时返回 None。
    """
    try:
        import win32con
        import win32gui

        found = []

        def _enum(hwnd, _):
            if win32gui.IsWindowVisible(hwnd) and APP_TITLE in win32gui.GetWindowText(
                hwnd
            ):
                found.append(hwnd)

        win32gui.EnumWindows(_enum, None)
        if found:
            hwnd = found[0]
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            try:
                win32gui.SetForegroundWindow(hwnd)
            except Exception:  # noqa: BLE001 - 前台焦点限制不影响单实例结果
                pass
            return hwnd
    except Exception:  # noqa: BLE001 - 窗口查找失败不影响主流程
        pass
    return None


def _open_app_window(url, app_dir):
    """使用 pywebview 打开内嵌独立窗体（无浏览器地址栏），阻塞至窗口关闭。

    Flask 服务由 main() 在后台线程运行；本函数在主线程调用 webview.start()，
    Windows 下使用系统内置 WebView2（EdgeChromium）后端，无需 tkinter。
    """
    import webview

    window = webview.create_window(
        "%s 冷链两段溯源监测系统" % APP_TITLE,
        url=url,
        width=1280,
        height=820,
        min_size=(960, 620),
        resizable=True,
        background_color="#f3f7fb",
        text_select=True,
    )

    def _on_closed():
        try:
            _write_error_log(app_dir, "内嵌窗口已关闭，准备退出服务")
        except Exception:  # noqa: BLE001 - 退出清理尽力而为
            pass

    try:
        window.events.closed += _on_closed
    except Exception:  # noqa: BLE001 - 事件绑定失败不影响窗口展示
        pass
    webview.start()
    return window


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="ColdTrace 桌面应用启动器")
    parser.add_argument("--config", help="指定 config.ini 路径（外部 MySQL）")
    parser.add_argument("--no-browser", action="store_true", help="不打开内嵌窗口（仅后台服务）")
    parser.add_argument("--shortcut", action="store_true", help="仅生成桌面快捷方式后退出")
    parser.add_argument("--headless", action="store_true", help="无窗口运行本地服务")
    parser.add_argument("--self-test", action="store_true", help="打包自检后退出")
    parser.add_argument("--auto-test", action="store_true", help="私有数据库全链路自检后退出")
    return parser.parse_args(argv)


def main(argv=None):
    """桌面端主流程：自动配置/初始化数据库 → 启动服务 → 直接打开登录页。"""
    args = _parse_args(argv)
    resource_dir, app_dir = _resolve_paths()
    if str(resource_dir) not in sys.path:
        sys.path.insert(0, str(resource_dir))
    # 源码模式下先把 argv[0] 规范化为绝对路径：pywebview 的 get_app_root()
    # 依赖 sys.argv[0]，若 os.chdir 后仍为相对路径会被重复拼接导致路径不存在
    if sys.argv and not Path(sys.argv[0]).is_absolute():
        try:
            sys.argv[0] = str(Path(sys.argv[0]).resolve())
        except OSError:
            pass
    try:
        os.chdir(str(app_dir))
    except OSError:
        pass
    _ensure_app_dirs(app_dir)

    if args.self_test:
        return _run_self_test(app_dir)
    if args.auto_test:
        return _run_auto_test(app_dir)
    if args.shortcut:
        ok = _create_desktop_shortcut(app_dir)
        print("桌面快捷方式：%s" % (ok or "生成失败，请查看日志"))
        return 0 if ok else 1

    # 首次启动自动生成桌面快捷方式（幂等，已存在不覆盖）
    _create_desktop_shortcut(app_dir)

    # 防护⓪：进程级单实例互斥——在数据库初始化之前获取，避免并发双击时
    # 两个进程共用同一私有 MySQL，其中一个退出把共享实例 SHUTDOWN 导致另一个报 2003
    if not _acquire_single_instance_mutex(app_dir):
        hwnd = _focus_existing_window()
        if hwnd is None and not args.headless:
            existing_url = _wait_for_existing_instance(app_dir)
            if existing_url and not args.no_browser:
                try:
                    _open_app_window(existing_url, app_dir)
                except Exception as exc:  # noqa: BLE001 - 窗口失败仅记录
                    _write_error_log(app_dir, "打开已有实例窗口失败：%s" % exc)
        _write_error_log(
            app_dir,
            "已有 ColdTrace 实例正在运行，激活/打开已有窗口后退出（hwnd=%s）" % hwnd,
        )
        return 0

    if args.headless:
        return _run_headless(args, resource_dir, app_dir)

    # 防护①：单实例/端口检测——5000（及 login-url.txt 记录端口）已有 ColdTrace
    # 实例在跑时以内嵌窗口打开已有登录页，不重复拉起 Flask 服务与私有 MySQL，
    # 避免多实例端口/配置竞争（8765 控制台端口随主服务配套，主服务在跑即代表实例存活）
    existing_url = _detect_running_instance(app_dir)
    if existing_url:
        hwnd = _focus_existing_window()
        _write_error_log(
            app_dir,
            "检测到已有运行实例，激活已有窗口（hwnd=%s）后退出：%s" % (hwnd, existing_url),
        )
        return 0

    import config.config as config_module

    config_path = _resolve_config_path(resource_dir, app_dir, args.config)
    embedded = None
    try:
        _, embedded = _prepare_runtime(app_dir, config_path, args.config)
        config_module.CONFIG_PATH = config_path
        config_module.load_config(str(config_path))
        config_module.validate_config()
        _ensure_database_initialized(app_dir)
        app = _create_app()
    except Exception as exc:  # noqa: BLE001 - 写出错误并返回非零
        _write_error_log(app_dir, "启动失败：%s" % exc)
        _stop_embedded_mysql(embedded)
        return 1

    server_cfg = config_module.get_server_config()
    try:
        server, port = _start_server(app, "127.0.0.1", int(server_cfg["port"]))
    except Exception as exc:  # noqa: BLE001 - 记录并退出
        _write_error_log(app_dir, "服务启动失败：%s" % exc)
        _stop_embedded_mysql(embedded)
        return 1
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    url = "http://127.0.0.1:%d/login" % port
    (Path(app_dir) / "login-url.txt").write_text(url, encoding="utf-8")

    # 本地控制台保留在后台（默认不自动打开），用于重置演示库/退出程序
    stop_event = threading.Event()
    control_server, _control_port = _start_ui_server(
        "127.0.0.1", range(8765, 8776), _ControlHandler
    )
    control_server.app_url = url
    control_server.app_dir = Path(app_dir)
    control_server.db_ready = True
    control_server.db_message = ""
    control_server.stop_event = stop_event
    threading.Thread(target=control_server.serve_forever, daemon=True).start()
    control_url = "http://127.0.0.1:%d/" % _control_port
    (Path(app_dir) / "control-url.txt").write_text(control_url, encoding="utf-8")
    _write_error_log(app_dir, "桌面端已启动：%s" % url)

    # 双击启动后以 pywebview 内嵌独立窗体打开登录页（无浏览器地址栏）；
    # Flask 已在后台线程运行，本线程阻塞至窗口关闭后执行清理
    if not args.no_browser:
        try:
            _open_app_window(url, app_dir)
        except Exception as exc:  # noqa: BLE001 - 窗口异常时保留服务并记日志
            _write_error_log(app_dir, "内嵌窗口启动失败，服务仍在后台运行：%s" % exc)
            stop_event.wait()
    else:
        stop_event.wait()
    time.sleep(0.2)
    try:
        server.shutdown()
    except Exception:  # noqa: BLE001 - 退出清理尽力而为
        pass
    try:
        control_server.shutdown()
        control_server.server_close()
    except Exception:  # noqa: BLE001 - 退出清理尽力而为
        pass
    _stop_embedded_mysql(embedded)
    return 0


if __name__ == "__main__":
    sys.exit(main())
