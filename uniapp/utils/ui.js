/**
 * 移动端通用 UI 辅助：统一 toast / 确认 / 后端错误提示 / 权限拦截提示。
 * 权限完全由后端 check_permission 管控（1003），前端仅按 code 提示，不隐藏入口。
 */

export function toast(message, icon) {
  uni.showToast({ title: String(message || "操作完成"), icon: icon || "none" });
}

/** 后端业务错误提示：1003 单独给出「后端权限校验」说明，不隐藏任何入口。 */
export function err_toast(err, fallback) {
  var code = err && err.code;
  var msg = (err && err.message) || fallback || "操作失败";
  if (code === 1003) {
    toast("权限不足（后端校验 1003）：" + msg);
  } else {
    toast(msg);
  }
}

export function confirm_box(title, content) {
  return new Promise(function (resolve) {
    uni.showModal({
      title: title || "确认",
      content: content || "确认执行此操作？",
      success: function (res) {
        resolve(!!res.confirm);
      },
      fail: function () {
        resolve(false);
      },
    });
  });
}

/** 文本输入弹窗（替代 Web 端 window.prompt，用于重置密码等）。 */
export function prompt_box(title, placeholder) {
  return new Promise(function (resolve) {
    uni.showModal({
      title: title || "输入",
      editable: true,
      placeholderText: placeholder || "",
      success: function (res) {
        resolve(res.confirm ? (res.content || "") : null);
      },
      fail: function () {
        resolve(null);
      },
    });
  });
}

export function format_datetime(value) {
  if (!value) {
    return "-";
  }
  return String(value).replace("T", " ").slice(0, 19);
}

export function status_text(status) {
  var map = {
    new: "新建",
    in_storage: "在库",
    in_transit: "转运中",
    pending: "未处理",
    confirmed: "已确认",
    pass: "合格",
    fail: "不合格",
    planned: "计划中",
    in_progress: "进行中",
    completed: "已完成",
    active: "在用",
    offline: "离线",
    fault: "故障",
    calibrating: "校准中",
    high: "高",
    normal: "普通",
    low: "低",
  };
  return map[status] || status || "-";
}
