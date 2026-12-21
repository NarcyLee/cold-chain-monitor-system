/** P02 账号与日志页：账号管理（增/改/启停/重置）与操作日志检索。 */
(function (window) {
  "use strict";

  var App = window.App;
  var current_user = window.session.get_user();
  var PAGE_SIZE = 10;
  var account_state = { page: 1, role: "", status: "" };
  var log_state = { page: 1, operator: "", operation_type: "", keyword: "" };
  var account_modal = null;
  var ROLE_TEXT = { admin: "系统管理员", operator: "仓库操作员", inspector: "质检员" };

  function load_accounts() {
    var query = { page: account_state.page, page_size: PAGE_SIZE };
    if (account_state.role) {
      query.role = account_state.role;
    }
    if (account_state.status !== "") {
      query.status = account_state.status;
    }
    window.api
      .get("/accounts", query)
      .then(function (data) {
        render_accounts(data.list || []);
        App.pagination(
          document.getElementById("account-pagination"),
          data.total || 0,
          account_state.page,
          PAGE_SIZE,
          function (p) {
            account_state.page = p;
            load_accounts();
          }
        );
      })
      .catch(function (err) {
        App.toast(err.message || "加载账号失败", "danger");
      });
  }

  function render_accounts(rows) {
    var body = document.getElementById("account-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="5" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
      .map(function (row) {
        var is_self = row.username === current_user.username;
        var status_badge =
          row.status === 1
            ? '<span class="badge text-bg-success">启用</span>'
            : '<span class="badge text-bg-secondary">禁用</span>';
        var role_select =
          '<select class="form-select form-select-sm" data-role-select="' + row.id + '"' +
          (is_self ? " disabled" : "") + ">" +
          ["admin", "operator", "inspector"]
            .map(function (r) {
              return (
                '<option value="' + r + '"' + (r === row.role ? " selected" : "") + ">" +
                ROLE_TEXT[r] + "</option>"
              );
            })
            .join("") +
          "</select>";
        var toggle_text = row.status === 1 ? "禁用" : "启用";
        var toggle_cls = row.status === 1 ? "btn-outline-danger" : "btn-outline-success";
        var actions =
          '<div class="d-flex gap-1 justify-content-end">' +
          '<button class="btn btn-sm ' + toggle_cls + '" data-toggle="' + row.id +
          '" data-status="' + row.status + '">' + toggle_text + "</button>" +
          '<button class="btn btn-sm btn-outline-secondary" data-reset="' + row.id +
          '">重置密码</button></div>';
        return (
          "<tr><td>" + App.escape_html(row.username) + "</td><td>" + role_select +
          "</td><td>" + status_badge + "</td><td>" + App.to_datetime(row.created_at) +
          '</td><td class="text-end">' + actions + "</td></tr>"
        );
      })
      .join("");
  }

  document.getElementById("account-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-toggle],button[data-reset]");
    if (!btn) {
      return;
    }
    if (btn.hasAttribute("data-toggle")) {
      var new_status = btn.getAttribute("data-status") === "1" ? 0 : 1;
      App.confirm("确认切换该账号状态？").then(function (ok) {
        if (!ok) {
          return;
        }
        window.api
          .put("/accounts/" + btn.getAttribute("data-toggle"), { status: new_status })
          .then(function () {
            App.toast("状态已更新", "success");
            load_accounts();
          })
          .catch(function (err) {
            App.toast(err.message || "更新失败", "danger");
          });
      });
    } else {
      var pwd = window.prompt("请输入新密码");
      if (!pwd) {
        return;
      }
      window.api
        .post("/accounts/" + btn.getAttribute("data-reset") + "/reset-password", {
          new_password: pwd,
        })
        .then(function () {
          App.toast("密码已重置", "success");
        })
        .catch(function (err) {
          App.toast(err.message || "重置失败", "danger");
        });
    }
  });

  document.getElementById("account-body").addEventListener("change", function (event) {
    var select = event.target.closest("select[data-role-select]");
    if (!select) {
      return;
    }
    window.api
      .put("/accounts/" + select.getAttribute("data-role-select"), { role: select.value })
      .then(function () {
        App.toast("角色已更新", "success");
        load_accounts();
      })
      .catch(function (err) {
        App.toast(err.message || "更新失败", "danger");
        load_accounts();
      });
  });

  function load_logs() {
    var query = { page: log_state.page, page_size: PAGE_SIZE };
    if (log_state.operator) {
      query.operator = log_state.operator;
    }
    if (log_state.operation_type) {
      query.operation_type = log_state.operation_type;
    }
    if (log_state.keyword) {
      query.keyword = log_state.keyword;
    }
    window.api
      .get("/logs", query)
      .then(function (data) {
        render_logs(data.list || []);
        App.pagination(
          document.getElementById("log-pagination"),
          data.total || 0,
          log_state.page,
          PAGE_SIZE,
          function (p) {
            log_state.page = p;
            load_logs();
          }
        );
      })
      .catch(function (err) {
        App.toast(err.message || "加载日志失败", "danger");
      });
  }

  function render_logs(rows) {
    var body = document.getElementById("log-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="5" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
      .map(function (row) {
        return (
          "<tr><td>" + App.escape_html(row.operator) + "</td><td>" +
          App.to_datetime(row.created_at) + "</td><td>" +
          App.escape_html(row.operation_type) + "</td><td>" +
          App.escape_html(row.content) + "</td><td>" +
          App.escape_html(row.ip) + "</td></tr>"
        );
      })
      .join("");
  }

  document.getElementById("tab-bar").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-tab]");
    if (!btn) {
      return;
    }
    var tab = btn.getAttribute("data-tab");
    var tabs = document.querySelectorAll("#tab-bar .nav-link");
    Array.prototype.forEach.call(tabs, function (b) {
      b.classList.toggle("active", b === btn);
    });
    document.getElementById("tab-accounts").classList.toggle("d-none", tab !== "accounts");
    document.getElementById("tab-logs").classList.toggle("d-none", tab !== "logs");
    if (tab === "logs") {
      load_logs();
    }
  });

  document.getElementById("account-filter").addEventListener("submit", function (event) {
    event.preventDefault();
    account_state.page = 1;
    account_state.role = document.getElementById("af-role").value;
    account_state.status = document.getElementById("af-status").value;
    load_accounts();
  });

  document.getElementById("log-filter").addEventListener("submit", function (event) {
    event.preventDefault();
    log_state.page = 1;
    log_state.operator = document.getElementById("lf-operator").value.trim();
    log_state.operation_type = document.getElementById("lf-type").value.trim();
    log_state.keyword = document.getElementById("lf-keyword").value.trim();
    load_logs();
  });

  document.getElementById("account-create-btn").addEventListener("click", function () {
    document.getElementById("new-username").value = "";
    document.getElementById("new-password").value = "";
    if (!account_modal) {
      account_modal = new window.bootstrap.Modal(document.getElementById("account-modal"));
    }
    account_modal.show();
  });

  document.getElementById("new-account-submit").addEventListener("click", function () {
    var username = document.getElementById("new-username").value.trim();
    var password = document.getElementById("new-password").value;
    var role = document.getElementById("new-role").value;
    if (!username || !password) {
      App.toast("账号与密码必填", "warning");
      return;
    }
    window.api
      .post("/accounts", { username: username, password: password, role: role })
      .then(function () {
        account_modal.hide();
        App.toast("新增成功", "success");
        load_accounts();
      })
      .catch(function (err) {
        App.toast(err.message || "新增失败", "danger");
      });
  });

  // 联动入口：从生命周期看板跳转而来时携带 ?tab=logs&keyword=<批次编号>，
  // 自动切换到操作日志页签并预填内容关键字，便于追溯该批次的操作记录。
  var params = new window.URLSearchParams(window.location.search);
  var preset_tab = params.get("tab");
  var preset_keyword = params.get("keyword");
  if (preset_tab === "logs") {
    document.getElementById("tab-logs").click();
    if (preset_keyword) {
      document.getElementById("lf-keyword").value = preset_keyword;
      log_state.keyword = preset_keyword;
      load_logs();
    }
  } else {
    load_accounts();
  }
})(window);
