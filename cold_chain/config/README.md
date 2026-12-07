# config 配置读取模块

## 1. 模块职责

`config/` 是配置抽离层，负责读取 ini 配置文件与环境变量，对外只暴露 `get_xxx` 函数。目标是保证同一份源码在本机与封闭环境中均可运行，且不依赖任何硬编码的本机私有信息（对应《配置说明 config.md》1.3 配置原则、C-05 封闭可复现）。

## 2. 目录内文件清单及作用

| 文件 | 作用 |
| --- | --- |
| `config.py` | 配置读取封装：定位配置文件、读取 ini、环境变量优先取值，对外提供 `get_database_config` 等 7 个 `get_*` 函数与 `validate_config` 启动校验 |
| `config.ini.example` | 配置模板，仅含占位符与非敏感默认值；仓库只提交此模板，不提交真实 `config.ini` |
| `__init__.py` | 包标识 |

## 3. 对外暴露的能力

| 函数 | 返回内容 |
| --- | --- |
| `load_config(path=None)` | 读取配置，返回配置字典；文件不存在则报错退出 |
| `get_database_config()` | 数据库连接参数（host/port/user/password/database/charset） |
| `get_threshold_defaults()` | 冷库与车辆的温湿度阈值组（仅用于初始化档案） |
| `get_simulator_config()` | seed 与采样间隔 |
| `get_dashboard_config()` | 看板返回条数与刷新间隔 |
| `get_security_config()` | token 有效期与签名密钥 |
| `get_log_config()` | 业务日志目标与系统日志相对路径 |
| `get_server_config()` | 服务监听地址与端口 |
| `validate_config()` | 启动校验（当前为 TODO 桩，见下） |

## 4. 关键约束与核心规则

- **配置抽离、禁止硬编码**：不硬编码本机路径、数据库地址、端口、账号、密钥、采样间隔、刷新间隔（对应 config.md 第 9 章禁止硬编码清单）。
- **读取优先级**：环境变量 > 本地 `config/config.ini` > 模板默认值（仅非敏感项）。敏感项（数据库密码、token 签名密钥）无模板默认值，缺失时必须报错，不得回退空字符串（对应 config.md 2.2）。
- **阈值默认值非固定常量**：配置中的阈值仅用于 `init_env` 初始化档案；运行时滞环判定从档案表读取，判定代码不得直接使用配置默认值（对应 BR-01、config.md 5.2）。
- **配置路径自定位**：`BASE_DIR` 基于文件位置计算，不使用 `D:\...` 等绝对路径。
- **遗留待办**：`validate_config()` 当前为 TODO 桩（直接 `return True`），后续须补齐数据库必填项、敏感项非占位符、阈值 L < H、仿真参数为正数的校验，启动时任一失败即退出（对应 AGENTS.md 与代码 TODO）。
