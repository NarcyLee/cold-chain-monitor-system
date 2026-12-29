# desktop/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充 Windows 桌面端目录专属约束，根文件规则全部继承生效。

## 1. 目录用途
存放 Windows 桌面端（`ColdTrace.exe`）的启动器源码与 PyInstaller 打包脚本。桌面端本质是把 Flask Web 服务 + 页面 + 静态资源打进单文件 exe，由 `pywebview` 内嵌独立窗体（WebView2/EdgeChromium 后端，无浏览器地址栏）展示，并自动拉起本机私有 MySQL 演示实例、生成桌面快捷方式；不改动 `cold_chain/` 内任何业务代码。

## 2. 包含文件
| 文件/目录 | 说明 |
| --- | --- |
| `launcher.py` | 启动器：Flask 后台线程 + pywebview 窗体 + 私有 MySQL 拉起 + 单实例互斥 + 桌面快捷方式生成 + 自检入口 |
| `build_windows.py` | PyInstaller 打包入口：收集 `templates`/`static`/`db`/`config.ini.example` 与 hidden-import，输出到 `release/windows/ColdTrace.exe` |
| `ColdTrace.spec` | PyInstaller 规格文件（命令行构建会按 `--icon` 等参数重写，保持一致） |
| `ColdTrace.ico` | exe 图标，由 APK 启动图标 `android-app/android/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png` 转换（16/24/32/48/64/128/256 七档） |
| `requirements-build.txt` | 打包依赖精确版本 |
| `build_dist/`、`build_work/`、`mysql_data/`、`uploads/`、`logs/` | 构建临时产物、私有演示库与运行日志（非交付物，不入库） |
| `auto-test-result.txt`、`coldtrace-desktop.log`、`headless-url.txt`、`mysql-*.log` | 运行诊断产物（非交付物） |

## 3. 执行方式
```bash
# 构建（仓库根目录执行，产物复制到 release/windows/ColdTrace.exe）
cold_chain/venv/Scripts/python.exe desktop/build_windows.py

# 自检（结果写入 exe 同目录 self-test-result.txt / auto-test-result.txt）
release/windows/ColdTrace.exe --self-test
release/windows/ColdTrace.exe --auto-test

# 运行参数（launcher.py argparse）
release/windows/ColdTrace.exe                # 正常启动内嵌窗体
release/windows/ColdTrace.exe --shortcut      # 仅生成/刷新桌面快捷方式后退出
release/windows/ColdTrace.exe --headless      # 无窗口运行本地服务
release/windows/ColdTrace.exe --no-browser    # 仅后台服务
```
启动器命令行开关定义见 `launcher.py` 的 `main()`；`--self-test`/`--auto-test` 覆盖全部页面路由、关键静态资源、新分层模块导入、私有库建表与关键结构列校验。

## 4. 边界约束
1. **不碰业务代码**：仅新增/修改打包入口与启动器；页面、接口、权限、BR-01～BR-05 规则全部沿用 `cold_chain/`。
2. **数据库就绪检测**：`EXPECTED_TABLE_COUNT=22`、`REQUIRED_SCHEMA_COLUMNS` 校验 `t_user`/`t_enterprise`/`t_maintenance_order` 关键列（含按角色独立流水号列 `adm_serial`/`op_serial`/`qc_serial` 与维保申请审核字段）；表不齐或关键列缺失时自动重建演示库，避免带病启动。
3. **hidden-import 加固**：新增分层模块（dto/model/service/route）须同步加入 `build_windows.py` 的 `--hidden-import` 与 `ColdTrace.spec` 的 `hiddenimports`，防止 PyInstaller 静态分析漏收。
4. **图标与快捷方式**：exe 图标保持与 APK 同款（`ColdTrace.ico`）；`_create_desktop_shortcut` 已存在时核对 Targetpath/IconLocation 并按需更新，且每次调用 `_refresh_shell_icon_cache()`（`SHChangeNotify`），避免换图标后桌面仍显示旧图。
5. **兜底约定**：私有 MySQL 随机端口 33306 起；单实例互斥避免并发双击共用私有库；配置、上传、日志写入 exe 同目录，不写临时解压目录。
6. **安全**：`config.ini`、私有 MySQL 状态文件含本地演示密码，不入库（`.gitignore` 已排除）；只向 `release/windows/` 交付最新 exe 与 `config.ini.example`。

## 5. 验收标准
- `ruff` / `black` / `isort` 对 `launcher.py`、`build_windows.py` 全通过；`python -m py_compile` 通过。
- `ColdTrace.exe --self-test` PASS（24 个页面路由 + 关键静态资源 + `init_env`/`dispatch_bp`/`vehicle_adjustment_bp`/`maintenance_bp` 随包导入）。
- `ColdTrace.exe --auto-test` PASS（私有 MySQL 自动拉起、22 表建库、关键结构列 `missing=none`、登录/批次/个人中心/验证码频控/派车/车辆调节/维保列表均 `code=0`），临时实例清理、端口释放、无残留进程。
- 现有 `release/windows` 演示库 `_database_ready` 为 True 时保留用户已建数据不覆盖。

## 6. 当前基线口径（与根目录 `AGENTS.md:76` 一致）
23 业务蓝图、100 接口、22 表、24 页面（移动端 26 页面全量对齐 Web）、1119 项 pytest、67 项前端工具单测、覆盖率 89.11%；需求编号 FR-01～FR-24、规则 BR-01～BR-05。一键门禁 `python check_all.py`（6/6）。

## 按需加载
- 改启动器或打包脚本前：`review/code-review.md` 第 1～2 节（L1）；涉及路径/配置/图标/快捷方式时加载本文件第 4 节。
- 打包说明同步：`docs/桌面与安卓应用打包说明.md`。
