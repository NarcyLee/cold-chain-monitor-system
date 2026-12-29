-- 冷链两段溯源监测系统建表脚本（支持重复执行：先删后建）
-- 字符集 utf8mb4，引擎 InnoDB；t_env_data 联合唯一索引兜底重复上报幂等

DROP TABLE IF EXISTS t_sms_code;
DROP TABLE IF EXISTS t_enterprise_invite;
DROP TABLE IF EXISTS t_enterprise;
DROP TABLE IF EXISTS t_maintenance_order;
DROP TABLE IF EXISTS t_gateway_access_log;
DROP TABLE IF EXISTS t_system_config;
DROP TABLE IF EXISTS t_data_dict;
DROP TABLE IF EXISTS t_notification;
DROP TABLE IF EXISTS t_threshold_template;
DROP TABLE IF EXISTS t_transport_route;
DROP TABLE IF EXISTS t_quality_photo;
DROP TABLE IF EXISTS t_quality_check;
DROP TABLE IF EXISTS t_alarm;
DROP TABLE IF EXISTS t_env_data;
DROP TABLE IF EXISTS t_equipment;
DROP TABLE IF EXISTS t_transfer_record;
DROP TABLE IF EXISTS t_batch;
DROP TABLE IF EXISTS t_cold_storage;
DROP TABLE IF EXISTS t_vehicle;
DROP TABLE IF EXISTS t_operation_log;
DROP TABLE IF EXISTS t_user;

CREATE TABLE t_user (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    username      VARCHAR(64)     NOT NULL COMMENT '账号',
    password_hash VARCHAR(255)    NOT NULL COMMENT '密码哈希',
    role          VARCHAR(32)     NOT NULL COMMENT '角色：admin/operator/inspector/enterprise_admin',
    status        TINYINT         NOT NULL DEFAULT 1 COMMENT '1=启用，0=禁用',
    created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    -- 多租户与个人中心新增字段（FR-23）：老账号 enterprise_id 为空保留兼容
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（空=历史兼容老账号）',
    nickname      VARCHAR(64)     DEFAULT NULL COMMENT '个人昵称',
    avatar        VARCHAR(255)    DEFAULT NULL COMMENT '头像相对路径（空=使用默认头像）',
    -- FR-24：手机号验证码登录 / 找回密码与负责人首次登录强制修改
    phone         VARCHAR(20)     DEFAULT NULL COMMENT '绑定手机号（唯一，空=未绑定）',
    must_change   TINYINT         NOT NULL DEFAULT 0 COMMENT '首次登录须强制修改账号与密码：1=是，0=否',
    PRIMARY KEY (id),
    UNIQUE KEY uk_username (username),
    UNIQUE KEY uk_phone (phone),
    KEY idx_enterprise (enterprise_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户账号表（含多租户、个人中心与手机号字段）';

CREATE TABLE t_operation_log (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    operator       VARCHAR(64)     NOT NULL COMMENT '操作人账号',
    operation_type VARCHAR(64)     NOT NULL COMMENT '操作类型',
    content        VARCHAR(512)    DEFAULT NULL COMMENT '操作内容',
    ip             VARCHAR(64)     DEFAULT NULL COMMENT '操作来源IP',
    created_at     DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    KEY idx_created_at (created_at),
    KEY idx_operator_created (operator, created_at),
    KEY idx_type_created (operation_type, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='操作日志表';

CREATE TABLE t_cold_storage (
    id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    code              VARCHAR(64)     NOT NULL COMMENT '冷库编号',
    name              VARCHAR(128)    NOT NULL COMMENT '冷库名称',
    category          VARCHAR(64)     DEFAULT NULL COMMENT '存储品类',
    alarm_upper       DECIMAL(6,2)    NOT NULL COMMENT '温度告警上限H_t',
    hysteresis_lower  DECIMAL(6,2)    NOT NULL COMMENT '温度滞环解除阈值L_t',
    humidity_upper    DECIMAL(6,2)    NOT NULL COMMENT '湿度告警上限H_h',
    humidity_lower    DECIMAL(6,2)    NOT NULL COMMENT '湿度滞环解除阈值L_h',
    remark            VARCHAR(255)    DEFAULT NULL COMMENT '备注',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    UNIQUE KEY uk_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='冷库档案表';

CREATE TABLE t_vehicle (
    id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    plate_no          VARCHAR(32)     NOT NULL COMMENT '车牌号',
    carrier           VARCHAR(128)    DEFAULT NULL COMMENT '承运商',
    vehicle_type      VARCHAR(64)     DEFAULT NULL COMMENT '车型',
    alarm_upper       DECIMAL(6,2)    NOT NULL COMMENT '温度告警上限H_t',
    hysteresis_lower  DECIMAL(6,2)    NOT NULL COMMENT '温度滞环解除阈值L_t',
    humidity_upper    DECIMAL(6,2)    NOT NULL COMMENT '湿度告警上限H_h',
    humidity_lower    DECIMAL(6,2)    NOT NULL COMMENT '湿度滞环解除阈值L_h',
    remark            VARCHAR(255)    DEFAULT NULL COMMENT '备注',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    status            VARCHAR(16)     NOT NULL DEFAULT 'idle' COMMENT '车辆状态：idle空闲/transporting运输中（分配出库自动置transporting，签收后恢复idle）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    UNIQUE KEY uk_plate_no (plate_no)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='冷链车辆档案表';

-- 品类预警阈值模板：按品类预设温湿度阈值与滞环阈值，供新建批次自动套用。
-- 阈值三级优先级为【批次覆盖 → 品类模板 → 档案兜底】，本表提供中间一级。
CREATE TABLE t_threshold_template (
    id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    category         VARCHAR(64)     NOT NULL COMMENT '适用品类（唯一）',
    alarm_upper      DECIMAL(6,2)    NOT NULL COMMENT '温度告警上限H_t',
    hysteresis_lower DECIMAL(6,2)    NOT NULL COMMENT '温度滞环解除阈值L_t',
    humidity_upper   DECIMAL(6,2)    NOT NULL COMMENT '湿度告警上限H_h',
    humidity_lower   DECIMAL(6,2)    NOT NULL COMMENT '湿度滞环解除阈值L_h',
    remark           VARCHAR(255)    DEFAULT NULL COMMENT '备注',
    created_by       VARCHAR(64)     DEFAULT NULL COMMENT '创建人账号',
    created_at       DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    UNIQUE KEY uk_category (category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='品类预警阈值模板表';

-- 冷链设备台账：温湿度采集设备档案、校准与维保、绑定测点/批次。
-- 为不改动 t_env_data 核心表，设备与批次的关联用 current_batch_no 冗余字段表达，
-- 溯源时按 batch_no 反查关联设备；原始数据仍只由仿真脚本写入。
CREATE TABLE t_equipment (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    code           VARCHAR(64)     NOT NULL COMMENT '设备编号（唯一）',
    name           VARCHAR(128)    NOT NULL COMMENT '设备名称',
    device_type    VARCHAR(32)     NOT NULL COMMENT '设备类型：sensor/gateway/recorder',
    location       VARCHAR(128)    DEFAULT NULL COMMENT '安装位置',
    zone           VARCHAR(64)     DEFAULT NULL COMMENT '所属库区（预留多库区扩展）',
    supplier       VARCHAR(128)    DEFAULT NULL COMMENT '供应商',
    calibrate_cycle_days INT       NOT NULL DEFAULT 365 COMMENT '校准周期（天）',
    last_calibrated_at DATETIME    DEFAULT NULL COMMENT '上次校准时间',
    maintenance_record VARCHAR(512) DEFAULT NULL COMMENT '维保记录摘要',
    current_batch_no VARCHAR(64)   DEFAULT NULL COMMENT '当前绑定批次编号（冗余，便于溯源反查）',
    status         VARCHAR(16)     NOT NULL DEFAULT 'active' COMMENT '状态：active/offline/fault/calibrating',
    remark         VARCHAR(255)    DEFAULT NULL COMMENT '备注',
    created_by     VARCHAR(64)     DEFAULT NULL COMMENT '创建人账号',
    created_at     DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    UNIQUE KEY uk_code (code),
    KEY idx_status (status),
    KEY idx_batch (current_batch_no)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='冷链设备台账表';

-- 设备维保工单（FR-22 授权新增）：维保申请与维保结果合一，与
-- t_equipment.maintenance_record（设备档案上的维保记录摘要）明确区分，互不覆盖。
-- 操作员提交申请（设备 + 异常描述，状态 pending 待审核）→ 管理员审核：
-- 办结（completed，填写维保内容/结果/维保时间/维保人/下次校准时间，并联动回写设备
-- last_calibrated_at、校准周期）或驳回（rejected，填写审核意见）。
CREATE TABLE t_maintenance_order (
    id                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    equipment_id        BIGINT UNSIGNED NOT NULL COMMENT '关联设备主键',
    issue               VARCHAR(512)    NOT NULL COMMENT '设备异常描述（申请时填写）',
    applicant           VARCHAR(64)     NOT NULL COMMENT '申请人账号',
    review_status       VARCHAR(16)     NOT NULL DEFAULT 'pending' COMMENT '审核状态：pending待审核/completed已办结/rejected驳回',
    reviewer            VARCHAR(64)     DEFAULT NULL COMMENT '审核人账号',
    review_comment      VARCHAR(512)    DEFAULT NULL COMMENT '审核意见',
    reviewed_at         DATETIME        DEFAULT NULL COMMENT '审核时间',
    maintenance_at      DATETIME        DEFAULT NULL COMMENT '维保时间（办结时填写）',
    maintainer          VARCHAR(64)     DEFAULT NULL COMMENT '维保人（办结时填写）',
    content             VARCHAR(512)    DEFAULT NULL COMMENT '维保内容（办结时填写）',
    result              VARCHAR(16)     DEFAULT NULL COMMENT '维保结果：pass/fail（办结时填写）',
    next_calibration_at DATETIME        DEFAULT NULL COMMENT '下次校准时间（办结时填写）',
    created_at          DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '申请时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    KEY idx_equipment_created (equipment_id, created_at),
    KEY idx_review_status_created (review_status, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='设备维保工单表（FR-22）';

CREATE TABLE t_batch (
    id                   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no             VARCHAR(64)     NOT NULL COMMENT '批次编号（唯一）',
    product_name         VARCHAR(128)    NOT NULL COMMENT '品名',
    category             VARCHAR(64)     DEFAULT NULL COMMENT '品类：关联品类阈值模板，为空则仅档案兜底',
    template_id          BIGINT UNSIGNED DEFAULT NULL COMMENT '套用的品类阈值模板主键（可空）',
    override_temp_upper     DECIMAL(6,2) DEFAULT NULL COMMENT '批次覆盖-温度告警上限（优先于模板与档案）',
    override_temp_lower     DECIMAL(6,2) DEFAULT NULL COMMENT '批次覆盖-温度滞环解除阈值',
    override_humidity_upper DECIMAL(6,2) DEFAULT NULL COMMENT '批次覆盖-湿度告警上限',
    override_humidity_lower DECIMAL(6,2) DEFAULT NULL COMMENT '批次覆盖-湿度滞环解除阈值',
    status               VARCHAR(32)     NOT NULL DEFAULT 'new' COMMENT '状态：new/in_storage/in_transit',
    created_by           VARCHAR(64)     DEFAULT NULL COMMENT '创建人账号',
    created_at           DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    UNIQUE KEY uk_batch_no (batch_no),
    KEY idx_status_created (status, created_at),
    KEY idx_category (category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='生鲜批次表';

CREATE TABLE t_transfer_record (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no       VARCHAR(64)     NOT NULL COMMENT '批次编号',
    operation_type VARCHAR(32)     NOT NULL COMMENT '操作类型：inbound/outbound',
    location       VARCHAR(128)    DEFAULT NULL COMMENT '地点',
    vehicle_id     BIGINT UNSIGNED DEFAULT NULL COMMENT '绑定车辆档案编号',
    operator       VARCHAR(64)     DEFAULT NULL COMMENT '操作人账号',
    created_at     DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    route_id       BIGINT UNSIGNED DEFAULT NULL COMMENT '关联运输路线主键（出库绑定时写入，签收链路展示）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    KEY idx_batch_created (batch_no, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='流转记录表';

CREATE TABLE t_env_data (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no    VARCHAR(64)     NOT NULL COMMENT '批次编号',
    temperature DECIMAL(6,2)    NOT NULL COMMENT '温度采集值（摄氏度）',
    humidity    DECIMAL(6,2)    NOT NULL COMMENT '湿度采集值（百分比）',
    recorded_at DATETIME        NOT NULL COMMENT '采集时间',
    source      VARCHAR(16)     NOT NULL DEFAULT 'simulate' COMMENT '来源：simulate/sensor',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    UNIQUE KEY uk_batch_time (batch_no, recorded_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='温湿度数据表';

CREATE TABLE t_alarm (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no      VARCHAR(64)     NOT NULL COMMENT '批次编号',
    alarm_type    VARCHAR(16)     NOT NULL COMMENT '告警类型：temp/humidity',
    trigger_value DECIMAL(6,2)    NOT NULL COMMENT '触发时对应指标值快照',
    threshold     DECIMAL(6,2)    NOT NULL COMMENT '触发时对应指标上限快照',
    status        VARCHAR(16)     NOT NULL DEFAULT 'pending' COMMENT 'pending/confirmed',
    triggered_at  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '触发时间',
    confirmed_by  VARCHAR(64)     DEFAULT NULL COMMENT '确认人账号',
    confirmed_at  DATETIME        DEFAULT NULL COMMENT '确认时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    KEY idx_batch_type_status (batch_no, alarm_type, status),
    KEY idx_status_triggered (status, triggered_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='告警记录表';

CREATE TABLE t_quality_check (
    id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no   VARCHAR(64)     NOT NULL COMMENT '批次编号',
    result     VARCHAR(16)     NOT NULL COMMENT '结论：pass/fail',
    remark     VARCHAR(512)    DEFAULT NULL COMMENT '备注；判合格且有未处理告警时必填',
    inspector  VARCHAR(64)     DEFAULT NULL COMMENT '质检员账号',
    created_at DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '提交时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    KEY idx_batch_created (batch_no, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='质检单表';

CREATE TABLE t_quality_photo (
    id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no   VARCHAR(64)     NOT NULL COMMENT '关联批次编号',
    check_id   BIGINT UNSIGNED DEFAULT NULL COMMENT '可选关联质检单主键',
    file_name  VARCHAR(128)    NOT NULL COMMENT '服务端生成的安全文件名',
    file_path  VARCHAR(512)    NOT NULL COMMENT '相对项目根的落盘路径',
    mime_type  VARCHAR(64)     DEFAULT NULL COMMENT '上传声明的 MIME 类型',
    size_bytes INT UNSIGNED    DEFAULT NULL COMMENT '文件字节数',
    uploader   VARCHAR(64)     DEFAULT NULL COMMENT '上传质检员账号',
    created_at DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '上传时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    KEY idx_batch (batch_no),
    KEY idx_check (check_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='质检照片元数据表';

CREATE TABLE t_transport_route (
    id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no          VARCHAR(64)     NOT NULL COMMENT '关联转运批次编号',
    origin            VARCHAR(128)    NOT NULL COMMENT '起点',
    destination       VARCHAR(128)    NOT NULL COMMENT '终点',
    waypoints         VARCHAR(512)    DEFAULT NULL COMMENT '途经点（逗号分隔）',
    planned_departure DATETIME        DEFAULT NULL COMMENT '计划发车时间',
    planned_arrival   DATETIME        DEFAULT NULL COMMENT '计划到达时间',
    status            VARCHAR(16)     NOT NULL DEFAULT 'planned' COMMENT 'planned/in_progress/completed',
    remark            VARCHAR(255)    DEFAULT NULL COMMENT '备注',
    created_by        VARCHAR(64)     DEFAULT NULL COMMENT '创建人账号',
    created_at        DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    signed_at         DATETIME        DEFAULT NULL COMMENT '签收完成时间（签收后写入）',
    signed_by         VARCHAR(64)     DEFAULT NULL COMMENT '签收操作人账号',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    KEY idx_batch (batch_no),
    KEY idx_status_created (status, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='运输路线表';

CREATE TABLE t_notification (
    id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    user_id    BIGINT UNSIGNED NOT NULL COMMENT '接收人用户主键',
    username   VARCHAR(64)     NOT NULL COMMENT '接收人账号（冗余便于列表展示）',
    alarm_id   BIGINT UNSIGNED NOT NULL COMMENT '关联告警主键',
    batch_no   VARCHAR(64)     NOT NULL COMMENT '关联批次编号',
    title      VARCHAR(128)    NOT NULL COMMENT '通知标题',
    content    VARCHAR(512)    NOT NULL COMMENT '通知内容',
    is_read    TINYINT         NOT NULL DEFAULT 0 COMMENT '0=未读，1=已读',
    created_at DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    -- 以下为 FR-16 授权新增字段：追加在末尾并带默认值，原 9 字段定义保持不变，
    -- 原有 INSERT（只写原字段）与既有通知接口不受影响。
    category   VARCHAR(32)     NOT NULL DEFAULT 'alarm' COMMENT '通知分类：alarm/quality/system（FR-16）',
    priority   VARCHAR(16)     NOT NULL DEFAULT 'normal' COMMENT '优先级：low/normal/high（FR-16）',
    read_at    DATETIME        DEFAULT NULL COMMENT '实际已读时间，未读为 NULL（FR-16）',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    KEY idx_user_read (user_id, is_read, created_at),
    KEY idx_alarm (alarm_id),
    KEY idx_user_category (user_id, category, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='站内通知表（含 FR-16 分类/优先级/已读时间）';

-- 数据字典（FR-18 授权新增）：集中维护系统枚举取值的中文说明，只读展示用。
-- 不改变任何业务枚举的判定逻辑，仅提供术语说明与检索。
CREATE TABLE t_data_dict (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    dict_type   VARCHAR(64)     NOT NULL COMMENT '字典类型：role/batch_status/alarm_type/quality_result等',
    code        VARCHAR(64)     NOT NULL COMMENT '字典编码（与业务枚举取值一致）',
    label       VARCHAR(128)    NOT NULL COMMENT '中文名称',
    description VARCHAR(512)    DEFAULT NULL COMMENT '说明',
    sort_order  INT             NOT NULL DEFAULT 0 COMMENT '展示顺序',
    enabled     TINYINT         NOT NULL DEFAULT 1 COMMENT '1=启用，0=停用',
    remark      VARCHAR(255)    DEFAULT NULL COMMENT '备注',
    created_by  VARCHAR(64)     DEFAULT NULL COMMENT '创建人账号',
    created_at  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (id),
    UNIQUE KEY uk_type_code (dict_type, code),
    KEY idx_type_enabled (dict_type, enabled, sort_order)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据字典表（FR-18，只读展示不改业务判定）';

-- 系统参数配置（FR-18 授权新增）：集中展示/维护可配置参数的说明与当前值。
-- 仅展示与维护，不接入现有业务判定逻辑（阈值/滞环/质检规则仍按原实现），
-- value 为配置值的展示副本，避免改动 config.ini 与现有业务读取路径。
CREATE TABLE t_system_config (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    config_key    VARCHAR(128)    NOT NULL COMMENT '参数键（与 config.ini 键名一致）',
    config_value  VARCHAR(255)    NOT NULL COMMENT '参数值展示副本',
    config_group  VARCHAR(64)     NOT NULL COMMENT '参数分组：threshold/simulator/dashboard/security等',
    description   VARCHAR(512)    DEFAULT NULL COMMENT '参数说明',
    value_type    VARCHAR(16)     NOT NULL DEFAULT 'string' COMMENT '值类型：string/int/float/bool',
    enabled       TINYINT         NOT NULL DEFAULT 1 COMMENT '1=启用，0=停用',
    remark        VARCHAR(255)    DEFAULT NULL COMMENT '备注',
    updated_by    VARCHAR(64)     DEFAULT NULL COMMENT '最后修改人账号',
    created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    PRIMARY KEY (id),
    UNIQUE KEY uk_config_key (config_key),
    KEY idx_group_enabled (config_group, enabled)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='系统参数配置表（FR-18，只读展示与维护，不接入业务判定）';

-- API 网关访问日志（FR-19 授权新增）：前置拦截层记录的请求元数据。
-- 仅记录元数据（追踪ID/方法/路径/IP/状态码/耗时），不记录请求体与 token。
-- 默认写本地日志，access_log_target=database/both 时写本表；不改动任何既有业务表。
CREATE TABLE t_gateway_access_log (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    request_id  VARCHAR(64)     NOT NULL COMMENT '请求追踪 ID',
    method      VARCHAR(16)     NOT NULL COMMENT 'HTTP 方法',
    path        VARCHAR(255)    NOT NULL COMMENT '请求路径',
    ip          VARCHAR(64)     DEFAULT NULL COMMENT '来源 IP',
    status_code INT             NOT NULL DEFAULT 0 COMMENT '响应状态码',
    cost_ms     INT             NOT NULL DEFAULT 0 COMMENT '处理耗时（毫秒）',
    created_at  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '记录时间',
    PRIMARY KEY (id),
    KEY idx_created_at (created_at),
    KEY idx_ip_created (ip, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='API 网关访问日志表（FR-19）';

-- 企业表（FR-23 授权新增）：多租户根实体，企业名称唯一，注册成功自动生成企业超级管理员账号
CREATE TABLE t_enterprise (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    name           VARCHAR(128)    NOT NULL COMMENT '企业名称（唯一）',
    contact_person VARCHAR(64)     NOT NULL COMMENT '联系人',
    contact_phone  VARCHAR(32)     NOT NULL COMMENT '联系电话',
    status         TINYINT         NOT NULL DEFAULT 1 COMMENT '1=正常，0=停用',
    created_at     DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    adm_serial     INT UNSIGNED    NOT NULL DEFAULT 0 COMMENT '已分配企业管理员(ADM)账号最大流水号，按角色独立从 0001 起，只增不减、永久不回收；负责人账号不占号',
    op_serial      INT UNSIGNED    NOT NULL DEFAULT 0 COMMENT '已分配仓库操作员(OP)账号最大流水号，按角色独立从 0001 起，只增不减、永久不回收；负责人账号不占号',
    qc_serial      INT UNSIGNED    NOT NULL DEFAULT 0 COMMENT '已分配质检员(QC)账号最大流水号，按角色独立从 0001 起，只增不减、永久不回收；负责人账号不占号',
    PRIMARY KEY (id),
    UNIQUE KEY uk_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='企业表（FR-23 多租户）';

-- 企业邀请码表（FR-23 授权新增）：企业超级管理员生成，一次性消耗，绑定目标角色与有效期
CREATE TABLE t_enterprise_invite (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    enterprise_id BIGINT UNSIGNED NOT NULL COMMENT '所属企业主键',
    invite_code   VARCHAR(64)     NOT NULL COMMENT '邀请码（唯一）',
    target_role   VARCHAR(32)     NOT NULL COMMENT '目标角色：operator/inspector',
    expires_at    DATETIME        NOT NULL COMMENT '过期时间',
    consumed      TINYINT         NOT NULL DEFAULT 0 COMMENT '是否已消耗：0=未使用，1=已使用',
    consumed_at   DATETIME        DEFAULT NULL COMMENT '消耗时间',
    consumed_by   VARCHAR(64)     DEFAULT NULL COMMENT '消耗人账号',
    created_by    VARCHAR(64)     DEFAULT NULL COMMENT '生成人账号',
    created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (id),
    UNIQUE KEY uk_invite_code (invite_code),
    KEY idx_enterprise (enterprise_id),
    KEY idx_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='企业邀请码表（FR-23）';

-- 模拟短信验证码表（FR-24 授权新增）：课设内部模拟验证码服务，不接入真实第三方短信。
-- 验证码按「手机号 + 场景」绑定，一次性使用、带有效期，防止跨场景复用与重放。
CREATE TABLE t_sms_code (
    id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    phone      VARCHAR(20)     NOT NULL COMMENT '目标手机号',
    code       VARCHAR(6)      NOT NULL COMMENT '6位数字模拟验证码（课设演示用，不入真实短信通道）',
    scene      VARCHAR(32)     NOT NULL COMMENT '场景：login/reset_password/bind_phone',
    expires_at DATETIME        NOT NULL COMMENT '过期时间',
    used       TINYINT         NOT NULL DEFAULT 0 COMMENT '是否已使用：0=未使用，1=已使用',
    created_at DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (id),
    KEY idx_phone_scene_created (phone, scene, created_at),
    KEY idx_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='模拟短信验证码表（FR-24）';

-- 车辆温湿度调节申请单（提前申请调节车辆温湿度带，调节完成后车辆可用）：
-- 调节中的车辆暂不可出库绑定；完成时按目标区间更新车辆档案阈值并置为 completed。
CREATE TABLE t_vehicle_adjustment (
    id                     BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    vehicle_id             BIGINT UNSIGNED NOT NULL COMMENT '调节车辆档案主键',
    batch_id               BIGINT UNSIGNED DEFAULT NULL COMMENT '关联批次主键（可选，触发调节需求的批次）',
    target_temp_lower      DECIMAL(6,2)    NOT NULL COMMENT '目标温度滞环解除阈值 L_t（℃）',
    target_temp_upper      DECIMAL(6,2)    NOT NULL COMMENT '目标温度告警上限 H_t（℃）',
    target_humidity_lower  DECIMAL(6,2)    NOT NULL COMMENT '目标湿度滞环解除阈值 L_h（%）',
    target_humidity_upper  DECIMAL(6,2)    NOT NULL COMMENT '目标湿度告警上限 H_h（%）',
    status                 VARCHAR(16)     NOT NULL DEFAULT 'adjusting' COMMENT '状态：adjusting调节中/completed调节完成',
    applicant              VARCHAR(64)     DEFAULT NULL COMMENT '申请人账号',
    completed_by           VARCHAR(64)     DEFAULT NULL COMMENT '完成人账号',
    remark                 VARCHAR(255)    DEFAULT NULL COMMENT '备注',
    created_at             DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '申请时间',
    completed_at           DATETIME        DEFAULT NULL COMMENT '调节完成时间',
    enterprise_id BIGINT UNSIGNED DEFAULT NULL COMMENT '所属企业主键（多租户隔离）',
    PRIMARY KEY (id),
    KEY idx_enterprise (enterprise_id),
    KEY idx_vehicle_status (vehicle_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='车辆温湿度调节申请单表';
