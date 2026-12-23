"""构建安卓端 Web 资源：将 uniapp/ 质检员端源码编译为 H5 并输出到 android-app/www。

流程：
1. 同步 uniapp/ 源码到 uniapp-build/src/（Vite + @dcloudio/vite-plugin-uni 编译工程）；
2. 在 uniapp-build/ 执行 `npm run build:h5`，产物位于 dist/build/h5；
3. 用编译产物替换 android-app/www/（Capacitor 的 webDir）。

说明：不再生成离线演示页面、离线 Mock 数据或模式选择页；App 启动直接进入
UniApp 业务登录页（pages/login/login），所有接口请求均发往 Flask 后端。
"""

import shutil
import subprocess
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
ROOT = APP_DIR.parent
UNIAPP = ROOT / "uniapp"
BUILD_DIR = APP_DIR / "uniapp-build"
SRC_DIR = BUILD_DIR / "src"
DIST_H5 = BUILD_DIR / "dist" / "build" / "h5"
WWW = APP_DIR / "www"


def sync_source():
    """把 uniapp/ 质检员端源码复制到编译工程的 src/ 目录（覆盖同步）。"""
    SRC_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("App.vue", "main.js", "manifest.json", "pages.json"):
        shutil.copyfile(UNIAPP / name, SRC_DIR / name)
    for sub in ("pages", "utils", "components"):
        shutil.copytree(UNIAPP / sub, SRC_DIR / sub, dirs_exist_ok=True)


def build_h5():
    """调用 uni-app Vite CLI 编译 H5 产物。"""
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise RuntimeError("未找到 npm，请先安装 Node.js 20+")
    subprocess.run([npm, "run", "build:h5"], cwd=str(BUILD_DIR), check=True)


def copy_to_www():
    """用本次 H5 编译产物替换 android-app/www，避免残留旧页面资源。"""
    if not DIST_H5.exists():
        raise RuntimeError("未找到 H5 编译产物：%s" % DIST_H5)
    if WWW.exists():
        shutil.rmtree(WWW)
    shutil.copytree(DIST_H5, WWW)


def main():
    """入口：同步源码 → 编译 H5 → 替换 Capacitor webDir。"""
    sync_source()
    build_h5()
    copy_to_www()
    files = sorted(p.relative_to(WWW).as_posix() for p in WWW.rglob("*") if p.is_file())
    print("UniApp H5 编译完成：%s（%d 个文件）" % (WWW, len(files)))
    for name in files[:8]:
        print("  -", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
