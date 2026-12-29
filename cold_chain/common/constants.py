"""公共常量：枚举取值、浮点精度与告警状态机取值。"""

# 浮点比较容差，避免临界值误判（见 error_spec.md、test.md）
EPSILON = 1e-6

# 告警类型：温度 / 湿度两套独立判定
ALARM_TYPE_TEMP = "temp"
ALARM_TYPE_HUMIDITY = "humidity"

# 告警记录状态
ALARM_STATUS_PENDING = "pending"
ALARM_STATUS_CONFIRMED = "confirmed"

# 批次状态流转
BATCH_STATUS_NEW = "new"
BATCH_STATUS_IN_STORAGE = "in_storage"
BATCH_STATUS_IN_TRANSIT = "in_transit"

# 流转记录操作类型
TRANSFER_INBOUND = "inbound"
TRANSFER_OUTBOUND = "outbound"

# 角色
ROLE_ADMIN = "admin"
ROLE_OPERATOR = "operator"
ROLE_INSPECTOR = "inspector"
# 企业管理员（FR-23 多租户）：企业内部管理岗，管理本企业成员、档案与报表等
ROLE_ENTERPRISE_ADMIN = "enterprise_admin"
# 企业负责人：企业内唯一最高权限角色（企业注册自动生成，不可降级/删除）
ROLE_ENTERPRISE_OWNER = "enterprise_owner"
# 企业管理员可生成的邀请码目标角色（仅操作员 / 质检员）
INVITE_TARGET_ROLES = (ROLE_OPERATOR, ROLE_INSPECTOR)
# 企业负责人可生成的邀请码目标角色（企业管理员 / 操作员 / 质检员，不可生成负责人）
OWNER_INVITE_TARGET_ROLES = (
    ROLE_ENTERPRISE_ADMIN,
    ROLE_OPERATOR,
    ROLE_INSPECTOR,
)

# 邀请注册自动账号编码：企业ID + 角色标识 + 4 位流水号（负责人账号自定义，不参与编码）
# 角色标识：企业管理员=ADM、仓库操作员=OP、质检员=QC
ACCOUNT_ROLE_CODES = {
    ROLE_ENTERPRISE_ADMIN: "ADM",
    ROLE_OPERATOR: "OP",
    ROLE_INSPECTOR: "QC",
}
# 成员账号流水号上限与位数（0001~9999，只增不减，永久不回收）
ACCOUNT_SERIAL_DIGITS = 4
ACCOUNT_SERIAL_MAX = 10**ACCOUNT_SERIAL_DIGITS - 1
# 按角色独立的流水号列：ADM / OP / QC 各自从 0001 起算、互不占用
ACCOUNT_SERIAL_COLUMNS = {
    "ADM": "adm_serial",
    "OP": "op_serial",
    "QC": "qc_serial",
}

# 用户启用状态
STATUS_USER_ENABLED = 1
STATUS_USER_DISABLED = 0

# 告警状态机（内存中按 batch_no + alarm_type 维护）
STATE_NORMAL = "NORMAL"
STATE_ALARM = "ALARM"

# 滞环判定结果（函数返回枚举，不返回布尔值）
DECISION_NONE = "NONE"
DECISION_TRIGGER = "TRIGGER"
DECISION_RELEASE = "RELEASE"

# 温湿度数据来源
SOURCE_SIMULATE = "simulate"
SOURCE_SENSOR = "sensor"

# 质检结论
RESULT_PASS = "pass"
RESULT_FAIL = "fail"

# 运输路线状态流转
ROUTE_STATUS_PLANNED = "planned"
ROUTE_STATUS_IN_PROGRESS = "in_progress"
ROUTE_STATUS_COMPLETED = "completed"

# 站内通知已读状态（数据库为 TINYINT，0 未读 / 1 已读）
NOTIFY_UNREAD = 0
NOTIFY_READ = 1

# 站内通知分类（FR-16 授权新增字段，追加在 t_notification 末尾）
NOTIFY_CATEGORY_ALARM = "alarm"
NOTIFY_CATEGORY_QUALITY = "quality"
NOTIFY_CATEGORY_SYSTEM = "system"
NOTIFY_CATEGORIES = (
    NOTIFY_CATEGORY_ALARM,
    NOTIFY_CATEGORY_QUALITY,
    NOTIFY_CATEGORY_SYSTEM,
)

# 站内通知优先级（FR-16 授权新增字段）
NOTIFY_PRIORITY_LOW = "low"
NOTIFY_PRIORITY_NORMAL = "normal"
NOTIFY_PRIORITY_HIGH = "high"
NOTIFY_PRIORITIES = (
    NOTIFY_PRIORITY_LOW,
    NOTIFY_PRIORITY_NORMAL,
    NOTIFY_PRIORITY_HIGH,
)

# 设备台账：设备类型与运行状态
EQUIPMENT_TYPE_SENSOR = "sensor"
EQUIPMENT_TYPE_GATEWAY = "gateway"
EQUIPMENT_TYPE_RECORDER = "recorder"
EQUIPMENT_STATUS_ACTIVE = "active"
EQUIPMENT_STATUS_OFFLINE = "offline"
EQUIPMENT_STATUS_FAULT = "fault"
EQUIPMENT_STATUS_CALIBRATING = "calibrating"

# 设备维保工单（FR-22）：维保结果与工单状态
MAINTENANCE_RESULT_PASS = "pass"
MAINTENANCE_RESULT_FAIL = "fail"
MAINTENANCE_RESULTS = (MAINTENANCE_RESULT_PASS, MAINTENANCE_RESULT_FAIL)
# 维保工单审核状态（FR-22 新口径：维保申请 + 维保结果合一）：待审核 / 已办结 / 驳回
MAINTENANCE_STATUS_PENDING = "pending"
MAINTENANCE_STATUS_COMPLETED = "completed"
MAINTENANCE_STATUS_REJECTED = "rejected"
MAINTENANCE_STATUSES = (
    MAINTENANCE_STATUS_PENDING,
    MAINTENANCE_STATUS_COMPLETED,
    MAINTENANCE_STATUS_REJECTED,
)
# 审核可流转的目标状态（仅管理员对 pending 工单审核）
MAINTENANCE_REVIEW_TARGETS = (
    MAINTENANCE_STATUS_COMPLETED,
    MAINTENANCE_STATUS_REJECTED,
)

# 校准到期提醒推送默认提前天数（与接口 48 calibration_due 默认口径一致）
CALIBRATION_NOTIFY_DAYS_AHEAD = 30

# 模拟短信验证码场景（FR-24）：按手机号 + 场景绑定，一次性使用
SMS_SCENE_LOGIN = "login"
SMS_SCENE_RESET_PASSWORD = "reset_password"
SMS_SCENE_BIND_PHONE = "bind_phone"
SMS_SCENES = (SMS_SCENE_LOGIN, SMS_SCENE_RESET_PASSWORD, SMS_SCENE_BIND_PHONE)
SMS_CODE_LENGTH = 6
SMS_CODE_TTL_MINUTES = 5
SMS_SEND_INTERVAL_SECONDS = 60

# 企业负责人首次登录强制修改标记（FR-24）
MUST_CHANGE_YES = 1
MUST_CHANGE_NO = 0

# 车辆状态（批次流转流水线：分配出库置 transporting，签收后恢复 idle）
VEHICLE_STATUS_IDLE = "idle"
VEHICLE_STATUS_TRANSPORTING = "transporting"
VEHICLE_STATUSES = (VEHICLE_STATUS_IDLE, VEHICLE_STATUS_TRANSPORTING)

# 车辆温湿度调节申请单状态：adjusting 调节中（车辆暂不可出库）→ completed 调节完成（更新车辆阈值并可用）
VEHICLE_ADJUST_ADJUSTING = "adjusting"
VEHICLE_ADJUST_COMPLETED = "completed"
VEHICLE_ADJUST_STATUSES = (VEHICLE_ADJUST_ADJUSTING, VEHICLE_ADJUST_COMPLETED)
