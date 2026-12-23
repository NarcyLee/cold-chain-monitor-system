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
# 企业超级管理员（FR-23 多租户）：仅属于一个企业，管理本企业成员与邀请码
ROLE_ENTERPRISE_ADMIN = "enterprise_admin"
# 邀请码可分配的企业内角色（仅操作员 / 质检员）
INVITE_TARGET_ROLES = (ROLE_OPERATOR, ROLE_INSPECTOR)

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
MAINTENANCE_STATUS_PENDING = "pending"
MAINTENANCE_STATUS_COMPLETED = "completed"
MAINTENANCE_STATUSES = (MAINTENANCE_STATUS_PENDING, MAINTENANCE_STATUS_COMPLETED)

# 校准到期提醒推送默认提前天数（与接口 48 calibration_due 默认口径一致）
CALIBRATION_NOTIFY_DAYS_AHEAD = 30
