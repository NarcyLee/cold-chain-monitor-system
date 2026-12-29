# Docker Compose 部署说明（路线 B-4）

本文档描述用 Docker Compose 编排 **Flask Web 应用 + MySQL** 的部署方式。全部为新增部署配置，**不侵入业务代码**：应用镜像只运行既有的 `app.py`，配置经环境变量覆盖，不改动 100 个业务接口、21 张业务表与原业务规则。

## 一、交付文件

| 文件 | 说明 |
| --- | --- |
| `Dockerfile` | Flask 应用镜像：python:3.11-slim + requirements.txt + cold_chain 源码 |
| `docker-compose.yml` | 两服务编排：mysql + web，含健康检查、数据卷、网络 |
| `.dockerignore` | 构建上下文排除项（venv/缓存/敏感配置/文档等） |
| `.env.example` | 环境变量模板（复制为 `.env` 填真实值） |
| `cold_chain/config/config.ini.docker.example` | 容器内默认配置（host=mysql 服务名，敏感项由环境变量覆盖） |

## 二、前置条件

- 已安装 Docker 与 Docker Compose v2；
- 仓库根目录有 `.env`（从 `.env.example` 复制并填写真实密码与密钥）。

## 三、部署步骤

```bash
# 1. 准备环境变量（填真实值）
cp .env.example .env
# 编辑 .env：设置 MYSQL_ROOT_PASSWORD / DB_PASSWORD / TOKEN_SECRET

# 2. 构建镜像并启动（后台）
docker compose up -d --build

# 3. 查看服务状态（两个服务均 healthy）
docker compose ps

# 4. 查看应用日志
docker compose logs -f web

# 5. 初始化数据库（首次启动后，容器网络内执行 schema.sql）
docker compose exec -T mysql mysql -ucold_chain -p${DB_PASSWORD} cold_chain_demo < cold_chain/db/schema.sql
# 或进入 web 容器用项目初始化脚本建表 + 预置数据
docker compose exec web python init_env.py --init-db

# 6. 访问
#    http://localhost:5000/login
```

停止：`docker compose down`（加 `-v` 会删除 mysql 数据卷，慎用）。

## 四、配置覆盖机制（非侵入关键）

项目 `config.py` 的 `_get()` 用 `os.getenv(key.upper())` 优先覆盖 ini 值：
- `PASSWORD` 覆盖 `[database] password`（compose 从 `.env` 的 `DB_PASSWORD` 注入）；
- `TOKEN_SECRET` 覆盖 `[security] token_secret`；
- `FLASK_HOST` / `FLASK_PORT` 覆盖 `[server]`。

`config.ini.docker.example` 里数据库 host 固定为 compose 服务名 `mysql`，容器网络内可直接解析。敏感值不写进镜像（Dockerfile 只 COPY 模板为 config.ini，真实值运行时注入）。

## 五、与现有部署的关系

- 本地开发仍用 `cold_chain/venv` + 本地 MySQL + `config.ini`，不受影响；
- Docker 部署是并行的可选方式，两者共用同一份业务代码与 `schema.sql`；
- `init_env.py` 仍是推荐的初始化入口（建库 + 建表 + 预置数据），容器内同样适用。

## 六、安全提示

- `.env` 含真实密码与密钥，已被 `.gitignore` 排除，切勿提交；
- `TOKEN_SECRET` 须为足够长的随机串；
- 生产环境建议再用反向代理（Nginx）终止 TLS 并限制直接暴露 5000 端口。
