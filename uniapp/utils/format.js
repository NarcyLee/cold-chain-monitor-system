/**
 * 展示格式化工具：时间、状态文案与徽标样式。
 * 与 Web 端保持同一套枚举文案，避免两端口径不一致。
 */

const BATCH_STATUS = { new: "新建", in_storage: "在库", in_transit: "转运中" };
const ALARM_STATUS = { pending: "未处理", confirmed: "已确认" };
const ALARM_TYPE = { temp: "温度", humidity: "湿度" };
const QUALITY_RESULT = { pass: "合格", fail: "不合格" };
// 阈值来源：三级优先级解析结果标注，与 Web 端 thresholds.js 口径一致
const THRESHOLD_SOURCE = {
  batch_override: "批次覆盖",
  template: "品类模板",
  archive: "档案兜底",
};

const BATCH_STATUS_CLASS = {
  new: "badge-muted",
  in_storage: "badge-primary",
  in_transit: "badge-warning",
};
const ALARM_STATUS_CLASS = { pending: "badge-danger", confirmed: "badge-success" };

export function format_datetime(value) {
  if (!value) {
    return "-";
  }
  return String(value).replace("T", " ");
}

export function batch_status_text(value) {
  return BATCH_STATUS[value] || value || "-";
}

export function batch_status_class(value) {
  return BATCH_STATUS_CLASS[value] || "badge-muted";
}

export function alarm_status_text(value) {
  return ALARM_STATUS[value] || value || "-";
}

export function alarm_status_class(value) {
  return ALARM_STATUS_CLASS[value] || "badge-muted";
}

export function alarm_type_text(value) {
  return ALARM_TYPE[value] || value || "-";
}

export function quality_result_text(value) {
  return QUALITY_RESULT[value] || value || "-";
}

export function threshold_source_text(value) {
  return THRESHOLD_SOURCE[value] || value || "-";
}
