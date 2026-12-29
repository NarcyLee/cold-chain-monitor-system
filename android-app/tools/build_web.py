"""构建安卓端 Web 资源：将 uniapp/ Web 镜像版源码编译为 H5 并输出到 android-app/www。

流程：
1. 同步 uniapp/ 源码到 uniapp-build/src/（Vite + @dcloudio/vite-plugin-uni 编译工程）；
2. 在 uniapp-build/ 执行 `npm run build:h5`，每次输出到带时间戳的新目录（通过
   UNI_OUTPUT_DIR 指定），避免 Vite 清理旧目录时触发批量删除保护；
3. 用本次编译产物覆盖同步到 android-app/www/（Capacitor 的 webDir）。

说明：不再生成离线演示页面、离线 Mock 数据或模式选择页；App 启动直接进入
UniApp 业务登录页（pages/login/login），所有接口请求均发往 Flask 后端。
"""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
ROOT = APP_DIR.parent
UNIAPP = ROOT / "uniapp"
BUILD_DIR = APP_DIR / "uniapp-build"
SRC_DIR = BUILD_DIR / "src"
DIST_ROOT = BUILD_DIR / "dist" / "build"
WWW = APP_DIR / "www"


def inject_builtin_server_url():
    """从 capacitor.config.json 的 appServerUrl 读取内置服务地址，覆盖编译工程 config.js。

    Web 镜像版不在登录页提供服务器地址输入框，服务地址在打包配置中内置。
    真机部署时修改 android-app/capacitor.config.json 的 appServerUrl 后重新打包即可。
    """
    config_path = APP_DIR / "capacitor.config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    url = str(config.get("appServerUrl") or "").strip().rstrip("/")
    if not url or not url.startswith(("http://", "https://")):
        raise RuntimeError("capacitor.config.json 的 appServerUrl 须为合法 http(s) 地址")
    target = SRC_DIR / "utils" / "config.js"
    target.write_text(
        "// 内置服务地址：由 build_web.py 从 capacitor.config.json appServerUrl 注入。\n"
        "export const BUILTIN_BASE_URL = %s;\n" % json.dumps(url, ensure_ascii=False),
        encoding="utf-8",
    )
    print("内置服务地址：%s" % url)


def sync_source():
    """把 uniapp/ Web 镜像版源码复制到编译工程的 src/ 目录（覆盖同步）。"""
    SRC_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("App.vue", "main.js", "manifest.json", "pages.json"):
        shutil.copyfile(UNIAPP / name, SRC_DIR / name)
    for sub in ("pages", "utils", "components", "static"):
        shutil.copytree(UNIAPP / sub, SRC_DIR / sub, dirs_exist_ok=True)
    inject_builtin_server_url()


def build_h5():
    """调用 uni-app Vite CLI 编译 H5 产物；每次输出到新时间戳目录，避免清理旧目录失败。"""
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise RuntimeError("未找到 npm，请先安装 Node.js 20+")
    for attempt in range(3):
        stamp = time.strftime("%Y%m%d%H%M%S")
        out_dir = DIST_ROOT / ("h5-%s-%d" % (stamp, attempt + 1))
        env = dict(os.environ)
        env["UNI_OUTPUT_DIR"] = str(out_dir)
        result = subprocess.run([npm, "run", "build:h5"], cwd=str(BUILD_DIR), env=env)
        if result.returncode == 0 and out_dir.exists():
            return out_dir
        print("H5 编译偶发失败，等待后重试（%d/3）…" % (attempt + 1))
        time.sleep(1.5)
    raise RuntimeError("H5 编译连续三次失败，请查看上方 npm 输出")


def copy_to_www(dist_dir):
    """用本次 H5 编译产物覆盖同步到 android-app/www。

    覆盖式复制（dirs_exist_ok=True），不删除旧 webDir；产物以内容哈希命名，
    index.html 指向本次新 chunk，历史未被引用的旧 chunk 不会加载、不影响运行。
    """
    if not Path(dist_dir).exists():
        raise RuntimeError("未找到 H5 编译产物：%s" % dist_dir)
    shutil.copytree(dist_dir, WWW, dirs_exist_ok=True)


def main():
    """入口：同步源码 → 编译 H5 → 替换 Capacitor webDir。"""
    sync_source()
    dist_dir = build_h5()
    copy_to_www(dist_dir)
    files = sorted(p.relative_to(WWW).as_posix() for p in WWW.rglob("*") if p.is_file())
    print("UniApp H5 编译完成：%s（%d 个文件）" % (WWW, len(files)))
    for name in files[:8]:
        print("  -", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
