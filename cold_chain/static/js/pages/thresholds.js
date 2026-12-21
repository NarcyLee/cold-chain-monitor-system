/** P11 品类阈值模板页：模板增删改（管理员）与批次生效阈值三级解析查询。 */
(function (window) {
  "use strict";

  var App = window.App;
  var PAGE_SIZE = 10;
  var state = { page: 1, edit_id: null, cache: [] };
  var modal = null;
  var SOURCE_TEXT = {
    batch_override: "批次覆盖",
    template: "品类模板",
    archive: "档案兜底",
  };

  function get_modal() {
    if (!modal) {
      modal = new window.bootstrap.Modal(document.getElementById("tpl-modal"));
    }
    return modal;
  }

  function val(id) {
    return document.getElementById(id).value.trim();
  }

  function num(id) {
    var raw = document.getElementById(id).value.trim();
    return raw === "" ? NaN : Number(raw);
  }

  var FIELDS = [
    ["tpl-category", "category"],
    ["tpl-remark", "remark"],
    ["tpl-temp-upper", "alarm_upper"],
    ["tpl-temp-lower", "hysteresis_lower"],
    ["tpl-hum-upper", "humidity_upper"],
    ["tpl-hum-lower", "humidity_lower"],
  ];

  function fill(row) {
    FIELDS.forEach(function (pair) {
      document.getElementById(pair[0]).value =
        row[pair[1]] != null ? row[pair[1]] : "";
    });
  }

  function load() {
    window.api
      .get("/threshold-templates", { page: state.page, page_size: PAGE_SIZE })
      .then(function (data) {
        state.cache = data.list || [];
        render(state.cache);
        App.pagination(
          document.getElementById("tpl-pagination"),
          data.total || 0,
          state.page,
          PAGE_SIZE,
          function (p) {
            state.page = p;
            load();
          }
        );
      })
      .catch(function (err) {
        App.toast(err.message || "加载模板失败", "danger");
      });
  }

  function render(rows) {
    var body = document.getElementById("tpl-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="7" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
      .map(function (r) {
        return (
          "<tr><td>" + App.escape_html(r.category) + "</td><td>" + App.escape_html(r.alarm_upper) +
          "</td><td>" + App.escape_html(r.hysteresis_lower) + "</td><td>" +
          App.escape_html(r.humidity_upper) + "</td><td>" + App.escape_html(r.humidity_lower) +
          "</td><td>" + App.escape_html(r.remark) +
          '</td><td class="text-end"><button class="btn btn-sm btn-outline-primary" data-tpl-edit="' +
          r.id + '">编辑</button></td></tr>'
        );
      })
      .join("");
  }

  function open_create() {
    state.edit_id = null;
    document.getElementById("tpl-modal-title").textContent = "新增模板";
    document.getElementById("tpl-category").disabled = false;
    fill({});
    get_modal().show();
  }

  function open_edit(id) {
    var row = state.cache.filter(function (x) {
      return String(x.id) === String(id);
    })[0];
    if (!row) {
      return;
    }
    state.edit_id = id;
    document.getElementById("tpl-modal-title").textContent = "编辑模板";
    document.getElementById("tpl-category").disabled = true;
    fill(row);
    get_modal().show();
  }

  function payload() {
    return {
      category: val("tpl-category"),
      remark: val("tpl-remark"),
      alarm_upper: num("tpl-temp-upper"),
      hysteresis_lower: num("tpl-temp-lower"),
      humidity_upper: num("tpl-hum-upper"),
      humidity_lower: num("tpl-hum-lower"),
    };
  }

  function thresholds_valid(data) {
    var nums = [
      data.alarm_upper,
      data.hysteresis_lower,
      data.humidity_upper,
      data.humidity_lower,
    ];
    if (nums.some(isNaN)) {
      App.toast("温度、湿度阈值均为必填数值", "warning");
      return false;
    }
    if (data.alarm_upper <= data.hysteresis_lower) {
      App.toast("温度滞环解除阈值须小于告警上限", "warning");
      return false;
    }
    if (data.humidity_upper <= data.humidity_lower) {
      App.toast("湿度滞环解除阈值须小于告警上限", "warning");
      return false;
    }
    return true;
  }

  function query_batch_threshold() {
    var batchNo = val("batch-no-input");
    var result = document.getElementById("batch-threshold-result");
    if (!batchNo) {
      App.toast("请输入批次编号", "warning");
      return;
    }
    window.api
      .get("/batches/" + encodeURIComponent(batchNo) + "/thresholds")
      .then(function (data) {
        var src = data.threshold_source || {};
        var part = function (label, field) {
          return (
            "<div>" + label + "：" + App.escape_html(String(data[field])) +
            " <span class=\"badge bg-secondary\">" +
            App.escape_html(SOURCE_TEXT[src[field]] || src[field] || "-") +
            "</span></div>"
          );
        };
        result.innerHTML =
          part("温度上限", "temp_upper") +
          part("温度滞环", "temp_lower") +
          part("湿度上限", "humidity_upper") +
          part("湿度滞环", "humidity_lower");
      })
      .catch(function (err) {
        result.innerHTML = "";
        App.toast(err.message || "查询失败", "danger");
      });
  }

  document.getElementById("tpl-create-btn").addEventListener("click", open_create);
  document.getElementById("batch-threshold-btn").addEventListener("click", query_batch_threshold);
  document.getElementById("tpl-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-tpl-edit]");
    if (btn) {
      open_edit(btn.getAttribute("data-tpl-edit"));
    }
  });
  document.getElementById("tpl-submit").addEventListener("click", function () {
    var data = payload();
    if (!data.category) {
      App.toast("品类必填", "warning");
      return;
    }
    if (!thresholds_valid(data)) {
      return;
    }
    var req = state.edit_id
      ? window.api.put("/threshold-templates/" + state.edit_id, data)
      : window.api.post("/threshold-templates", data);
    req
      .then(function () {
        get_modal().hide();
        App.toast("保存成功", "success");
        load();
      })
      .catch(function (err) {
        App.toast(err.message || "保存失败", "danger");
      });
  });

  load();
})(window);
