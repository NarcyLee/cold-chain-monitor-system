/** P03 基础档案页：冷库 / 车辆档案的查询、新增与编辑（含阈值大小校验）。 */
(function (window) {
  "use strict";

  var App = window.App;
  var user = window.session.get_user();
  // 车辆/冷库档案维护：企业负责人、企业管理员、系统管理员可编辑；操作员/质检员只读
  var can_edit =
    user.role === "admin" ||
    user.role === "enterprise_admin" ||
    user.role === "enterprise_owner";
  var PAGE_SIZE = 10;
  var cold = { page: 1, edit_id: null, cache: [] };
  var vehicle = { page: 1, edit_id: null, cache: [] };
  var modals = {};

  function get_modal(id) {
    if (!modals[id]) {
      modals[id] = new window.bootstrap.Modal(document.getElementById(id));
    }
    return modals[id];
  }

  function val(id) {
    return document.getElementById(id).value.trim();
  }

  function num(id) {
    var raw = document.getElementById(id).value.trim();
    return raw === "" ? NaN : Number(raw);
  }

  function fill(ids, row) {
    ids.forEach(function (pair) {
      document.getElementById(pair[0]).value = row[pair[1]] != null ? row[pair[1]] : "";
    });
  }

  var COLD_IDS = [
    ["cold-code", "code"],
    ["cold-name", "name"],
    ["cold-category", "category"],
    ["cold-remark", "remark"],
    ["cold-temp-upper", "alarm_upper"],
    ["cold-temp-lower", "hysteresis_lower"],
    ["cold-hum-upper", "humidity_upper"],
    ["cold-hum-lower", "humidity_lower"],
  ];
  var VEHICLE_IDS = [
    ["vehicle-plate", "plate_no"],
    ["vehicle-carrier", "carrier"],
    ["vehicle-type", "vehicle_type"],
    ["vehicle-remark", "remark"],
    ["vehicle-temp-upper", "alarm_upper"],
    ["vehicle-temp-lower", "hysteresis_lower"],
    ["vehicle-hum-upper", "humidity_upper"],
    ["vehicle-hum-lower", "humidity_lower"],
  ];

  function load_cold() {
    window.api
      .get("/cold-storages", { page: cold.page, page_size: PAGE_SIZE })
      .then(function (data) {
        cold.cache = data.list || [];
        render_cold(cold.cache);
        App.pagination(
          document.getElementById("cold-pagination"),
          data.total || 0,
          cold.page,
          PAGE_SIZE,
          function (p) {
            cold.page = p;
            load_cold();
          }
        );
      })
      .catch(function (err) {
        App.toast(err.message || "加载冷库失败", "danger");
      });
  }

  function render_cold(rows) {
    var body = document.getElementById("cold-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="8" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
      .map(function (r) {
        var action = can_edit
          ? '<button class="btn btn-sm btn-outline-primary" data-cold-edit="' + r.id + '">编辑</button>'
          : "-";
        return (
          "<tr><td>" + App.escape_html(r.code) + "</td><td>" + App.escape_html(r.name) +
          "</td><td>" + App.escape_html(r.category) + "</td><td>" + App.escape_html(r.alarm_upper) +
          "</td><td>" + App.escape_html(r.hysteresis_lower) + "</td><td>" +
          App.escape_html(r.humidity_upper) + "</td><td>" + App.escape_html(r.humidity_lower) +
          '</td><td class="text-end">' + action + "</td></tr>"
        );
      })
      .join("");
  }

  function load_vehicle() {
    window.api
      .get("/vehicles", { page: vehicle.page, page_size: PAGE_SIZE })
      .then(function (data) {
        vehicle.cache = data.list || [];
        render_vehicle(vehicle.cache);
        App.pagination(
          document.getElementById("vehicle-pagination"),
          data.total || 0,
          vehicle.page,
          PAGE_SIZE,
          function (p) {
            vehicle.page = p;
            load_vehicle();
          }
        );
      })
      .catch(function (err) {
        App.toast(err.message || "加载车辆失败", "danger");
      });
  }

  function render_vehicle(rows) {
    var body = document.getElementById("vehicle-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="9" class="empty-hint">暂无数据</td></tr>';
      return;
    }
    body.innerHTML = rows
      .map(function (r) {
        var action = can_edit
          ? '<button class="btn btn-sm btn-outline-primary" data-vehicle-edit="' + r.id + '">编辑</button>'
          : "-";
        return (
          "<tr><td>" + App.escape_html(r.plate_no) + "</td><td>" + App.escape_html(r.carrier) +
          "</td><td>" + App.escape_html(r.vehicle_type) + "</td><td>" +
          App.escape_html(r.alarm_upper) + "</td><td>" + App.escape_html(r.hysteresis_lower) +
          "</td><td>" + App.escape_html(r.humidity_upper) + "</td><td>" +
          App.escape_html(r.humidity_lower) + "</td><td>" +
          App.status_badge(r.status, "vehicle") +
          '</td><td class="text-end">' + action + "</td></tr>"
        );
      })
      .join("");
  }

  function open_cold_create() {
    cold.edit_id = null;
    document.getElementById("cold-modal-title").textContent = "新增冷库";
    document.getElementById("cold-code").disabled = false;
    fill(COLD_IDS, {});
    get_modal("cold-modal").show();
  }

  function open_cold_edit(id) {
    var row = cold.cache.filter(function (x) {
      return String(x.id) === String(id);
    })[0];
    if (!row) {
      return;
    }
    cold.edit_id = id;
    document.getElementById("cold-modal-title").textContent = "编辑冷库";
    document.getElementById("cold-code").disabled = true;
    fill(COLD_IDS, row);
    get_modal("cold-modal").show();
  }

  function open_vehicle_create() {
    vehicle.edit_id = null;
    document.getElementById("vehicle-modal-title").textContent = "新增车辆";
    document.getElementById("vehicle-plate").disabled = false;
    fill(VEHICLE_IDS, {});
    get_modal("vehicle-modal").show();
  }

  function open_vehicle_edit(id) {
    var row = vehicle.cache.filter(function (x) {
      return String(x.id) === String(id);
    })[0];
    if (!row) {
      return;
    }
    vehicle.edit_id = id;
    document.getElementById("vehicle-modal-title").textContent = "编辑车辆";
    document.getElementById("vehicle-plate").disabled = true;
    fill(VEHICLE_IDS, row);
    get_modal("vehicle-modal").show();
  }

  function thresholds_valid(payload) {
    var nums = [
      payload.alarm_upper,
      payload.hysteresis_lower,
      payload.humidity_upper,
      payload.humidity_lower,
    ];
    if (nums.some(isNaN)) {
      App.toast("温度、湿度阈值均为必填数值", "warning");
      return false;
    }
    if (payload.alarm_upper <= payload.hysteresis_lower) {
      App.toast("温度滞环解除阈值须小于告警上限", "warning");
      return false;
    }
    if (payload.humidity_upper <= payload.humidity_lower) {
      App.toast("湿度滞环解除阈值须小于告警上限", "warning");
      return false;
    }
    return true;
  }

  document.getElementById("cold-create-btn").addEventListener("click", open_cold_create);
  document.getElementById("vehicle-create-btn").addEventListener("click", open_vehicle_create);

  document.getElementById("cold-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-cold-edit]");
    if (btn) {
      open_cold_edit(btn.getAttribute("data-cold-edit"));
    }
  });

  document.getElementById("vehicle-body").addEventListener("click", function (event) {
    var btn = event.target.closest("button[data-vehicle-edit]");
    if (btn) {
      open_vehicle_edit(btn.getAttribute("data-vehicle-edit"));
    }
  });

  document.getElementById("cold-submit").addEventListener("click", function () {
    var payload = {
      code: val("cold-code"),
      name: val("cold-name"),
      category: val("cold-category"),
      remark: val("cold-remark"),
      alarm_upper: num("cold-temp-upper"),
      hysteresis_lower: num("cold-temp-lower"),
      humidity_upper: num("cold-hum-upper"),
      humidity_lower: num("cold-hum-lower"),
    };
    if (!payload.code || !payload.name) {
      App.toast("冷库编号与名称必填", "warning");
      return;
    }
    if (!thresholds_valid(payload)) {
      return;
    }
    var req = cold.edit_id
      ? window.api.put("/cold-storages/" + cold.edit_id, payload)
      : window.api.post("/cold-storages", payload);
    req
      .then(function () {
        get_modal("cold-modal").hide();
        App.toast("保存成功", "success");
        load_cold();
      })
      .catch(function (err) {
        App.toast(err.message || "保存失败", "danger");
      });
  });

  document.getElementById("vehicle-submit").addEventListener("click", function () {
    var payload = {
      plate_no: val("vehicle-plate"),
      carrier: val("vehicle-carrier"),
      vehicle_type: val("vehicle-type"),
      remark: val("vehicle-remark"),
      alarm_upper: num("vehicle-temp-upper"),
      hysteresis_lower: num("vehicle-temp-lower"),
      humidity_upper: num("vehicle-hum-upper"),
      humidity_lower: num("vehicle-hum-lower"),
    };
    if (!payload.plate_no) {
      App.toast("车牌号必填", "warning");
      return;
    }
    if (!thresholds_valid(payload)) {
      return;
    }
    var req = vehicle.edit_id
      ? window.api.put("/vehicles/" + vehicle.edit_id, payload)
      : window.api.post("/vehicles", payload);
    req
      .then(function () {
        get_modal("vehicle-modal").hide();
        App.toast("保存成功", "success");
        load_vehicle();
      })
      .catch(function (err) {
        App.toast(err.message || "保存失败", "danger");
      });
  });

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
    document.getElementById("tab-cold").classList.toggle("d-none", tab !== "cold");
    document.getElementById("tab-vehicle").classList.toggle("d-none", tab !== "vehicle");
    if (tab === "vehicle") {
      load_vehicle();
    }
  });

  if (!can_edit) {
    document.getElementById("cold-create-btn").classList.add("d-none");
    document.getElementById("vehicle-create-btn").classList.add("d-none");
  }

  load_cold();
})(window);
