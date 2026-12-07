-- 冷链两段溯源监测系统建表脚本（支持重复执行：先删后建）
-- 字符集 utf8mb4，引擎 InnoDB；t_env_data 联合唯一索引兜底重复上报幂等

DROP TABLE IF EXISTS t_quality_check;
DROP TABLE IF EXISTS t_alarm;
DROP TABLE IF EXISTS t_env_data;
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
    role          VARCHAR(32)     NOT NULL COMMENT '角色：admin/operator/inspector',
    status        TINYINT         NOT NULL DEFAULT 1 COMMENT '1=启用，0=禁用',
    created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (id),
    UNIQUE KEY uk_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户账号表';

CREATE TABLE t_operation_log (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    operator       VARCHAR(64)     NOT NULL COMMENT '操作人账号',
    operation_type VARCHAR(64)     NOT NULL COMMENT '操作类型',
    content        VARCHAR(512)    DEFAULT NULL COMMENT '操作内容',
    ip             VARCHAR(64)     DEFAULT NULL COMMENT '操作来源IP',
    created_at     DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
    PRIMARY KEY (id),
    KEY idx_created_at (created_at)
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
    PRIMARY KEY (id),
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
    PRIMARY KEY (id),
    UNIQUE KEY uk_plate_no (plate_no)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='冷链车辆档案表';

CREATE TABLE t_batch (
    id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no     VARCHAR(64)     NOT NULL COMMENT '批次编号（唯一）',
    product_name VARCHAR(128)    NOT NULL COMMENT '品名',
    status       VARCHAR(32)     NOT NULL DEFAULT 'new' COMMENT '状态：new/in_storage/in_transit',
    created_by   VARCHAR(64)     DEFAULT NULL COMMENT '创建人账号',
    created_at   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    PRIMARY KEY (id),
    UNIQUE KEY uk_batch_no (batch_no)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='生鲜批次表';

CREATE TABLE t_transfer_record (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no       VARCHAR(64)     NOT NULL COMMENT '批次编号',
    operation_type VARCHAR(32)     NOT NULL COMMENT '操作类型：inbound/outbound',
    location       VARCHAR(128)    DEFAULT NULL COMMENT '地点',
    vehicle_id     BIGINT UNSIGNED DEFAULT NULL COMMENT '绑定车辆档案编号',
    operator       VARCHAR(64)     DEFAULT NULL COMMENT '操作人账号',
    created_at     DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
    PRIMARY KEY (id),
    KEY idx_batch (batch_no)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='流转记录表';

CREATE TABLE t_env_data (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no    VARCHAR(64)     NOT NULL COMMENT '批次编号',
    temperature DECIMAL(6,2)    NOT NULL COMMENT '温度采集值（摄氏度）',
    humidity    DECIMAL(6,2)    NOT NULL COMMENT '湿度采集值（百分比）',
    recorded_at DATETIME        NOT NULL COMMENT '采集时间',
    source      VARCHAR(16)     NOT NULL DEFAULT 'simulate' COMMENT '来源：simulate/sensor',
    PRIMARY KEY (id),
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
    PRIMARY KEY (id),
    KEY idx_batch_type_status (batch_no, alarm_type, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='告警记录表';

CREATE TABLE t_quality_check (
    id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
    batch_no   VARCHAR(64)     NOT NULL COMMENT '批次编号',
    result     VARCHAR(16)     NOT NULL COMMENT '结论：pass/fail',
    remark     VARCHAR(512)    DEFAULT NULL COMMENT '备注；判合格且有未处理告警时必填',
    inspector  VARCHAR(64)     DEFAULT NULL COMMENT '质检员账号',
    created_at DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '提交时间',
    PRIMARY KEY (id),
    KEY idx_batch (batch_no)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='质检单表';
