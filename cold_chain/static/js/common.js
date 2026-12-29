/**
 * 公共组件：消息提示、确认弹窗、状态标签、分页与主框架初始化。
 * 依赖 request.js 暴露的 window.api 与 window.session。
 */
(function (window) {
  "use strict";

  var ROLE_TEXT = { admin: "系统管理员", operator: "仓库操作员", inspector: "质检员", enterprise_admin: "企业管理员", enterprise_owner: "企业负责人" };
  var BATCH_STATUS = {
    new: ["新建", "secondary"],
    in_storage: ["在库", "primary"],
    in_transit: ["转运中", "info"],
  };
  var ALARM_STATUS = {
    pending: ["未处理", "danger"],
    confirmed: ["已确认", "success"],
  };
  var ALARM_TYPE = {
    temp: ["温度", "warning"],
    humidity: ["湿度", "info"],
  };
  var QUALITY_RESULT = {
    pass: ["合格", "success"],
    fail: ["不合格", "danger"],
  };
  var VEHICLE_STATUS = {
    idle: ["空闲", "success"],
    transporting: ["运输中", "warning"],
  };

  function escape_html(value) {
    return String(value === undefined || value === null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function toast(message, type) {
    var container = document.getElementById("app-toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "app-toast-container";
      container.className = "app-toast-container";
      document.body.appendChild(container);
    }
    var cls = "alert-danger";
    if (type === "success") {
      cls = "alert-success";
    } else if (type === "warning") {
      cls = "alert-warning";
    }
    var el = document.createElement("div");
    el.className = "alert " + cls + " shadow-sm app-toast";
    el.setAttribute("role", "alert");
    el.textContent = message;
    container.appendChild(el);
    window.setTimeout(function () {
      el.remove();
    }, 3500);
  }

  function confirm_dialog(message, title) {
    return new Promise(function (resolve) {
      var modal_el = document.createElement("div");
      modal_el.className = "modal fade";
      modal_el.tabIndex = -1;
      modal_el.innerHTML =
        '<div class="modal-dialog modal-dialog-centered"><div class="modal-content">' +
        '<div class="modal-header"><h5 class="modal-title"></h5>' +
        '<button type="button" class="btn-close" data-bs-dismiss="modal" ' +
        'aria-label="关闭"></button></div>' +
        '<div class="modal-body"></div>' +
        '<div class="modal-footer">' +
        '<button type="button" class="btn btn-secondary" data-bs-dismiss="modal">取消</button>' +
        '<button type="button" class="btn btn-danger" data-confirm-ok>确定</button>' +
        "</div></div></div>";
      modal_el.querySelector(".modal-title").textContent = title || "确认操作";
      modal_el.querySelector(".modal-body").textContent = message;
      document.body.appendChild(modal_el);

      var modal = new window.bootstrap.Modal(modal_el);
      var resolved = false;
      modal_el.querySelector("[data-confirm-ok]").addEventListener("click", function () {
        resolved = true;
        modal.hide();
        resolve(true);
      });
      modal_el.addEventListener("hidden.bs.modal", function () {
        modal_el.remove();
        if (!resolved) {
          resolve(false);
        }
      });
      modal.show();
    });
  }

  function to_datetime(value) {
    if (!value) {
      return "-";
    }
    return String(value).replace("T", " ");
  }

  function status_badge(value, kind) {
    var maps = {
      batch: BATCH_STATUS,
      alarm: ALARM_STATUS,
      alarm_type: ALARM_TYPE,
      quality: QUALITY_RESULT,
      vehicle: VEHICLE_STATUS,
    };
    var map = maps[kind] || {};
    var item = map[value] || [value || "-", "secondary"];
    return '<span class="badge text-bg-' + item[1] + '">' + escape_html(item[0]) + "</span>";
  }

  function pagination(container, total, page, page_size, on_change) {
    container.innerHTML = "";
    var pages = Math.max(1, Math.ceil((total || 0) / page_size));
    if (pages <= 1) {
      return;
    }
    var ul = document.createElement("ul");
    ul.className = "pagination pagination-sm mb-0";

    function add_item(label, target, disabled, active) {
      var li = document.createElement("li");
      li.className =
        "page-item" + (disabled ? " disabled" : "") + (active ? " active" : "");
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "page-link";
      btn.textContent = label;
      if (!disabled && !active) {
        btn.addEventListener("click", function () {
          on_change(target);
        });
      }
      li.appendChild(btn);
      ul.appendChild(li);
    }

    add_item("上一页", page - 1, page <= 1, false);
    for (var i = 1; i <= pages; i += 1) {
      add_item(String(i), i, false, i === page);
    }
    add_item("下一页", page + 1, page >= pages, false);
    container.appendChild(ul);
  }

  function require_login() {
    if (!window.session.get_token()) {
      window.session.redirect_login();
      return false;
    }
    return true;
  }

  // 未读通知数量刷新间隔；通知属辅助信息，失败时保留原红点不报错
  var UNREAD_REFRESH_MS = 30000;

  function refresh_unread() {
    if (!window.session.get_token()) {
      return;
    }
    window.api
      .get("/notifications/unread-count")
      .then(function (data) {
        var badge = document.getElementById("notify-badge");
        if (!badge) {
          return;
        }
        var count = (data && data.unread) || 0;
        badge.textContent = count > 99 ? "99+" : String(count);
        badge.classList.toggle("d-none", count <= 0);
      })
      .catch(function () {
        return null;
      });
  }

  function initLayout() {
    if (!require_login()) {
      return;
    }
    var user = window.session.get_user();
    // FR-24：负责人首次登录未完成强制修改前，禁止进入任何业务页面
    if (user.must_change === 1 && window.location.pathname !== "/force-change") {
      window.location.href = "/force-change";
      return;
    }
    var label = document.getElementById("current-user");
    if (label) {
      label.textContent =
        (user.username || "-") + "（" + (ROLE_TEXT[user.role] || user.role || "-") + "）";
    }
    // 统一处理带 data-roles 的元素：导航、导出按钮等按角色显隐
    Array.prototype.forEach.call(
      document.querySelectorAll("[data-roles]"),
      function (el) {
        var roles = (el.getAttribute("data-roles") || "all").split(",");
        // 企业管理员在本企业内拥有管理员级权限；企业负责人拥有本企业全部权限，
        // 标记为 admin / enterprise_admin / operator / inspector 的入口对其同样可见
        var user_roles = [user.role];
        if (user.role === "enterprise_admin") {
          user_roles = [user.role, "admin"];
        } else if (user.role === "enterprise_owner") {
          user_roles = [user.role, "enterprise_admin", "admin", "operator", "inspector"];
        }
        var visible = roles.indexOf("all") !== -1;
        for (var i = 0; i < user_roles.length; i += 1) {
          if (roles.indexOf(user_roles[i]) !== -1) { visible = true; }
        }
        if (!visible) {
          el.style.display = "none";
        }
      }
    );
    Array.prototype.forEach.call(
      document.querySelectorAll(".app-nav-link"),
      function (link) {
        if (link.getAttribute("href") === window.location.pathname) {
          link.classList.add("active");
        }
      }
    );
    var logout = document.getElementById("logout-btn");
    if (logout) {
      logout.addEventListener("click", function () {
        window.api
          .post("/auth/logout")
          .catch(function () {
            return null;
          })
          .then(function () {
            window.session.clear_session();
            window.location.href = "/login";
          });
      });
    }

    refresh_unread();
    window.setInterval(refresh_unread, UNREAD_REFRESH_MS);
  }

  window.App = {
    escape_html: escape_html,
    toast: toast,
    confirm: confirm_dialog,
    to_datetime: to_datetime,
    status_badge: status_badge,
    pagination: pagination,
    require_login: require_login,
    initLayout: initLayout,
    refresh_unread: refresh_unread,
  };
})(window);
