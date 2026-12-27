"""构建 Windows 桌面端 ColdTrace.exe（PyInstaller 6.16.0）。

用法（在仓库根目录执行）：
    cold_chain/venv/Scripts/python.exe desktop/build_windows.py
产物：
    release/windows/ColdTrace.exe（单文件，双击启动）

说明：仅新增打包入口脚本与资源收集，不改动 cold_chain 内业务代码；
templates/static/db 作为只读资源打进 exe，config/上传/日志写入 exe 同目录。
FR-24 新增的 dto/sms_auth_dto、model/sms_code_model、service/sms_service
与 P23/P24 页面随 --paths / --add-data 整目录收集；以下显式 hidden-import
为加固，避免 PyInstaller 静态分析漏收新增分层模块。
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESKTOP = ROOT / "desktop"
COLD_CHAIN = ROOT / "cold_chain"
OUT_DIR = ROOT / "release" / "windows"


def main():
    """清理旧产物并调用 PyInstaller 单文件打包。"""
    # 每次构建输出到独立临时目录（避免沙箱下覆盖/删除旧 exe 被拦截），再复制到 release
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d%H%M%S")
    dist_tmp = DESKTOP / "build_dist" / stamp
    work_tmp = DESKTOP / "build_work" / stamp
    dist_tmp.mkdir(parents=True, exist_ok=True)
    work_tmp.mkdir(parents=True, exist_ok=True)

    sep = os.pathsep
    add_data = [
        f"{COLD_CHAIN / 'templates'}{sep}templates",
        f"{COLD_CHAIN / 'static'}{sep}static",
        f"{COLD_CHAIN / 'db'}{sep}db",
        f"{COLD_CHAIN / 'config' / 'config.ini.example'}{sep}config",
    ]
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--noconsole",
        "--name",
        "ColdTrace",
        "--paths",
        str(COLD_CHAIN),
        "--collect-data",
        "reportlab",
        "--hidden-import",
        "pymysql",
        "--hidden-import",
        "cryptography",
        "--hidden-import",
        "webview",
        "--hidden-import",
        "webview.platforms.edgechromium",
        "--hidden-import",
        "clr_loader",
        "--hidden-import",
        "win32com.client",
        # FR-24 分层模块显式收集加固
        "--hidden-import",
        "dto.sms_auth_dto",
        "--hidden-import",
        "model.sms_code_model",
        "--hidden-import",
        "service.sms_service",
        "--collect-data",
        "webview",
        "--collect-binaries",
        "webview",
        "--distpath",
        str(dist_tmp),
        "--workpath",
        str(work_tmp),
        "--specpath",
        str(DESKTOP),
    ]
    for item in add_data:
        cmd.extend(["--add-data", item])
    cmd.append(str(DESKTOP / "launcher.py"))

    print("运行 PyInstaller：", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=str(ROOT))
    built = dist_tmp / "ColdTrace.exe"
    if not built.exists():
        print("构建失败：未生成 ColdTrace.exe")
        return 1
    exe = OUT_DIR / "ColdTrace.exe"
    shutil.copyfile(built, exe)
    print("构建完成：%s（%.1f MB）" % (exe, exe.stat().st_size / 1024 / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
