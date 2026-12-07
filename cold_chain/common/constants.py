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
