# dto 入参校验模块

## 1. 模块职责

`dto/` 位于应用层入口，负责**请求入参是否合法**的校验（必填、限长、类型、枚举白名单、时间/分页格式归一化）；业务规则（阈值关系、状态顺序、权限、滞环判定、维保联动等）仍由 service 层负责，二者不越界（`docs/概要设计说明书.md` 2.4、`docs/详细设计说明书.md`）。

## 2. 目录内文件清单及作用

| 文件 | 作用 |
| --- | --- |
| `base.py` | `BaseDTO` 基类：`from_dict` 非字典兜底与统一 `parse` 入口 |
| `auth_dto.py` / `account_dto.py` | 登录与账号新增/修改/重置密码入参 |
| `archive_dto.py` / `threshold_dto.py` | 冷库、车辆档案与品类阈值模板入参（阈值数值与关系校验） |
| `batch_dto.py` / `board_dto.py` | 批次新建/流转与看板查询入参 |
| `alarm_dto.py` | 告警筛选与确认入参 |
| `quality_dto.py` / `quality_photo_dto.py` | 质检提交/查询与质检照片上传/查询入参 |
| `report_dto.py` / `trace_report_dto.py` | 报表/质检报告 PDF 与全链路溯源 PDF 入参（`_normalize_time` 统一时间口径） |
| `equipment_dto.py` / `maintenance_order_dto.py` | 设备台账与维保工单（FR-22）入参 |
| `notification_dto.py` / `notification_enhanced_dto.py` | 通知查询与增强筛选（分类/优先级白名单） |
| `stat_dto.py` / `audit_dto.py` | 统计报表与审计分析查询入参 |
| `dict_dto.py` / `config_dto.py` | 数据字典与系统参数维护入参 |
| `transport_dto.py` | 运输路线入参 |

## 3. 对外暴露的能力

- 统一通过 `XxxDTO.from_dict(data).values` 返回校验后的字段字典。
- 校验失败抛 `ValidationError`（1001）；时间格式非法统一抛 `TimeRangeError`（4002）。
- 枚举白名单来自 `common/constants.py` / `common/enums.py` 单一真源。

## 4. 关键约束与核心规则

- **只校验格式**：DTO 不判断业务规则（不查库、不判状态顺序、不判阈值大小关系由 service 判定）。
- **时间口径唯一**：复用 `dto/report_dto._normalize_time`，支持 `YYYY-MM-DD`、`YYYY-MM-DD HH:MM[:SS]`、`YYYY-MM-DDTHH:MM`，统一归一为秒级字符串。
- **修改场景可选字段**：Update DTO 只校验已提交字段，未提交字段不出现在结果中，避免误判缺失。

## 5. 项目规约（工程规范）

**加载时机**：新增/修改接口入参、校验规则或字段白名单时加载本节。

- **命名规范**：类名 `PascalCase` 且以 `DTO` 结尾；文件 `*_dto.py`；变量 `snake_case`。
- **复用校验器**：统一调用 `common/validators.py`（`require_length`、`require_one_of`、`require_positive_int`、`optional_text` 等），不重复写 if 校验。
- **禁止事项**：禁止在 DTO 中访问数据库或调用 model/service；禁止在 DTO 中拼接 SQL；禁止自行定义错误码（统一 1001/4002）。
- **同步要求**：新增 DTO 须同步 `docs/详细设计说明书.md` 与相关测试（`test_dto.py`、`test_account_dto.py`、`test_notification_dto.py` 等）。
- **评审与基线**：按需加载 `review/code-review.md` L2；提交前 `python check_all.py` 6/6（当前基线 1119 项 pytest、100 个接口、22 张表）。