/**
 * 报表导出组件：弹窗收集"批次 + 时间范围"，调用 /api/reports/export 下载 CSV。
 * 依赖 request.js 的 window.api.download 与 common.js 的 window.App。
 * 看板页与批次页共用，避免两处重复实现筛选与下载逻辑。
 */
(function (window) {
  "use strict";

  var MODAL_ID = "report-export-modal";

  function ensure_modal() {
    var existing = document.getElementById(MODAL_ID);
    if (existing) {
      return existing;
    }
    var wrapper = document.createElement("div");
    wrapper.className = "modal fade";
    wrapper.id = MODAL_ID;
    wrapper.tabIndex = -1;
    wrapper.setAttribute("aria-hidden", "true");
    wrapper.innerHTML =
      '<div class="modal-dialog modal-dialog-centered"><div class="modal-content">' +
      '<div class="modal-header"><h5 class="modal-title">导出汇总报表</h5>' +
      '<button type="button" class="btn-close" data-bs-dismiss="modal" ' +
      'aria-label="关闭"></button></div>' +
      '<div class="modal-body">' +
      '<p class="text-muted small mb-3">导出内容包含批次基础信息、流转记录、' +
      "温湿度统计、告警记录与质检记录，文件格式为 CSV。</p>" +
      '<div class="mb-3"><label class="form-label" for="report-batch-no">' +
      "批次编号（留空则按时间范围导出）</label>" +
      '<input class="form-control" id="report-batch-no" maxlength="64"></div>' +
      '<div class="row g-2"><div class="col-6">' +
      '<label class="form-label" for="report-start">起始时间</label>' +
      '<input class="form-control" id="report-start" type="datetime-local"></div>' +
      '<div class="col-6"><label class="form-label" for="report-end">结束时间</label>' +
      '<input class="form-control" id="report-end" type="datetime-local"></div></div>' +
      '<div class="form-text mt-2">未填写批次时必须指定时间范围；' +
      "单次导出时间跨度不超过 90 天。</div>" +
      '<div class="alert alert-danger py-2 mt-3 d-none" id="report-error"></div>' +
      "</div>" +
      '<div class="modal-footer">' +
      '<button class="btn btn-secondary" type="button" data-bs-dismiss="modal">取消</button>' +
      '<button class="btn btn-primary" type="button" id="report-submit">开始导出</button>' +
      "</div></div></div>";
    document.body.appendChild(wrapper);
    return wrapper;
  }

  function show_error(modal_el, message) {
    var box = modal_el.querySelector("#report-error");
    box.textContent = message || "";
    box.classList.toggle("d-none", !message);
  }

  function open(defaults) {
    var modal_el = ensure_modal();
    var batch_input = modal_el.querySelector("#report-batch-no");
    var start_input = modal_el.querySelector("#report-start");
    var end_input = modal_el.querySelector("#report-end");
    var submit_btn = modal_el.querySelector("#report-submit");
    var modal = new window.bootstrap.Modal(modal_el);

    batch_input.value = (defaults && defaults.batchNo) || "";
    start_input.value = (defaults && defaults.startTime) || "";
    end_input.value = (defaults && defaults.endTime) || "";
    show_error(modal_el, "");
    submit_btn.disabled = false;
    submit_btn.textContent = "开始导出";

    submit_btn.onclick = function () {
      var query = {
        batch_no: batch_input.value.trim(),
        start_time: start_input.value,
        end_time: end_input.value,
      };
      if (!query.batch_no && !query.start_time && !query.end_time) {
        show_error(modal_el, "请填写批次编号或时间范围");
        return;
      }
      show_error(modal_el, "");
      submit_btn.disabled = true;
      submit_btn.textContent = "导出中…";
      window.api
        .download("/reports/export", query)
        .then(function () {
          submit_btn.disabled = false;
          submit_btn.textContent = "开始导出";
          modal.hide();
          window.App.toast("报表已开始下载", "success");
        })
        .catch(function (err) {
          show_error(modal_el, err.message || "导出失败");
          submit_btn.disabled = false;
          submit_btn.textContent = "开始导出";
        });
    };

    modal.show();
  }

  /**
   * 质检报告 PDF 导出弹窗：批次编号必填，调用 /api/reports/quality/pdf。
   * 权限由后端强制（管理员/操作员可导出，质检员 1003），前端按钮按角色显隐。
   */
  var PDF_MODAL_ID = "quality-pdf-export-modal";

  function ensure_pdf_modal() {
    var existing = document.getElementById(PDF_MODAL_ID);
    if (existing) {
      return existing;
    }
    var wrapper = document.createElement("div");
    wrapper.className = "modal fade";
    wrapper.id = PDF_MODAL_ID;
    wrapper.tabIndex = -1;
    wrapper.setAttribute("aria-hidden", "true");
    wrapper.innerHTML =
      '<div class="modal-dialog modal-dialog-centered"><div class="modal-content">' +
      '<div class="modal-header"><h5 class="modal-title">导出质检报告 PDF</h5>' +
      '<button type="button" class="btn-close" data-bs-dismiss="modal" ' +
      'aria-label="关闭"></button></div>' +
      '<div class="modal-body">' +
      '<p class="text-muted small mb-3">按批次编号导出质检报告，内容含批次信息、质检单明细与告警概况；' +
      "文件为 PDF，内存生成、不落地临时文件。</p>" +
      '<div class="mb-3"><label class="form-label" for="pdf-batch-no">批次编号（必填）</label>' +
      '<input class="form-control" id="pdf-batch-no" maxlength="64"></div>' +
      '<div class="row g-2"><div class="col-6">' +
      '<label class="form-label" for="pdf-start">起始时间（可选）</label>' +
      '<input class="form-control" id="pdf-start" type="datetime-local"></div>' +
      '<div class="col-6"><label class="form-label" for="pdf-end">结束时间（可选）</label>' +
      '<input class="form-control" id="pdf-end" type="datetime-local"></div></div>' +
      '<div class="alert alert-danger py-2 mt-3 d-none" id="pdf-error"></div>' +
      "</div>" +
      '<div class="modal-footer">' +
      '<button class="btn btn-secondary" type="button" data-bs-dismiss="modal">取消</button>' +
      '<button class="btn btn-primary" type="button" id="pdf-submit">导出 PDF</button>' +
      "</div></div></div>";
    document.body.appendChild(wrapper);
    return wrapper;
  }

  function show_pdf_error(modal_el, message) {
    var box = modal_el.querySelector("#pdf-error");
    box.textContent = message || "";
    box.classList.toggle("d-none", !message);
  }

  function openPdf(defaults) {
    var modal_el = ensure_pdf_modal();
    var batch_input = modal_el.querySelector("#pdf-batch-no");
    var start_input = modal_el.querySelector("#pdf-start");
    var end_input = modal_el.querySelector("#pdf-end");
    var submit_btn = modal_el.querySelector("#pdf-submit");
    var modal = new window.bootstrap.Modal(modal_el);

    batch_input.value = (defaults && defaults.batchNo) || "";
    start_input.value = (defaults && defaults.startTime) || "";
    end_input.value = (defaults && defaults.endTime) || "";
    show_pdf_error(modal_el, "");
    submit_btn.disabled = false;
    submit_btn.textContent = "导出 PDF";

    submit_btn.onclick = function () {
      var batch_no = batch_input.value.trim();
      if (!batch_no) {
        show_pdf_error(modal_el, "请填写批次编号");
        return;
      }
      var query = {
        batch_no: batch_no,
        start_time: start_input.value,
        end_time: end_input.value,
      };
      show_pdf_error(modal_el, "");
      submit_btn.disabled = true;
      submit_btn.textContent = "导出中…";
      window.api
        .download("/reports/quality/pdf", query)
        .then(function () {
          submit_btn.disabled = false;
          submit_btn.textContent = "导出 PDF";
          modal.hide();
          window.App.toast("质检报告 PDF 已开始下载", "success");
        })
        .catch(function (err) {
          show_pdf_error(modal_el, err.message || "导出失败");
          submit_btn.disabled = false;
          submit_btn.textContent = "导出 PDF";
        });
    };

    modal.show();
  }

  /**
   * 全链路溯源报告 PDF 导出弹窗：批次编号必填，调用 /api/reports/trace/pdf（接口 69）。
   * 与质检报告（openPdf）独立：本报告聚合批次/流转/温湿度/告警/质检/设备全链路数据。
   * 权限由后端强制（管理员/操作员可导出，质检员 1003），前端按钮按角色显隐。
   */
  var TRACE_PDF_MODAL_ID = "trace-pdf-export-modal";

  function ensure_trace_pdf_modal() {
    var existing = document.getElementById(TRACE_PDF_MODAL_ID);
    if (existing) {
      return existing;
    }
    var wrapper = document.createElement("div");
    wrapper.className = "modal fade";
    wrapper.id = TRACE_PDF_MODAL_ID;
    wrapper.tabIndex = -1;
    wrapper.setAttribute("aria-hidden", "true");
    wrapper.innerHTML =
      '<div class="modal-dialog modal-dialog-centered"><div class="modal-content">' +
      '<div class="modal-header"><h5 class="modal-title">导出全链路溯源报告 PDF</h5>' +
      '<button type="button" class="btn-close" data-bs-dismiss="modal" ' +
      'aria-label="关闭"></button></div>' +
      '<div class="modal-body">' +
      '<p class="text-muted small mb-3">按批次编号导出批次追溯报告，内容含批次信息、流转记录、' +
      "温湿度明细、告警记录、质检记录与关联设备，文件为 PDF（内存生成、不落地）。</p>" +
      '<div class="mb-3"><label class="form-label" for="trace-pdf-batch-no">批次编号（必填）</label>' +
      '<input class="form-control" id="trace-pdf-batch-no" maxlength="64"></div>' +
      '<div class="row g-2"><div class="col-6">' +
      '<label class="form-label" for="trace-pdf-start">起始时间（可选）</label>' +
      '<input class="form-control" id="trace-pdf-start" type="datetime-local"></div>' +
      '<div class="col-6"><label class="form-label" for="trace-pdf-end">结束时间（可选）</label>' +
      '<input class="form-control" id="trace-pdf-end" type="datetime-local"></div></div>' +
      '<div class="alert alert-danger py-2 mt-3 d-none" id="trace-pdf-error"></div>' +
      "</div>" +
      '<div class="modal-footer">' +
      '<button class="btn btn-secondary" type="button" data-bs-dismiss="modal">取消</button>' +
      '<button class="btn btn-primary" type="button" id="trace-pdf-submit">导出 PDF</button>' +
      "</div></div></div>";
    document.body.appendChild(wrapper);
    return wrapper;
  }

  function show_trace_pdf_error(modal_el, message) {
    var box = modal_el.querySelector("#trace-pdf-error");
    box.textContent = message || "";
    box.classList.toggle("d-none", !message);
  }

  function openTracePdf(defaults) {
    var modal_el = ensure_trace_pdf_modal();
    var batch_input = modal_el.querySelector("#trace-pdf-batch-no");
    var start_input = modal_el.querySelector("#trace-pdf-start");
    var end_input = modal_el.querySelector("#trace-pdf-end");
    var submit_btn = modal_el.querySelector("#trace-pdf-submit");
    var modal = new window.bootstrap.Modal(modal_el);

    batch_input.value = (defaults && defaults.batchNo) || "";
    start_input.value = (defaults && defaults.startTime) || "";
    end_input.value = (defaults && defaults.endTime) || "";
    show_trace_pdf_error(modal_el, "");
    submit_btn.disabled = false;
    submit_btn.textContent = "导出 PDF";

    submit_btn.onclick = function () {
      var batch_no = batch_input.value.trim();
      if (!batch_no) {
        show_trace_pdf_error(modal_el, "请填写批次编号");
        return;
      }
      var query = {
        batch_no: batch_no,
        start_time: start_input.value,
        end_time: end_input.value,
      };
      show_trace_pdf_error(modal_el, "");
      submit_btn.disabled = true;
      submit_btn.textContent = "导出中…";
      window.api
        .download("/reports/trace/pdf", query)
        .then(function () {
          submit_btn.disabled = false;
          submit_btn.textContent = "导出 PDF";
          modal.hide();
          window.App.toast("全链路溯源报告 PDF 已开始下载", "success");
        })
        .catch(function (err) {
          show_trace_pdf_error(modal_el, err.message || "导出失败");
          submit_btn.disabled = false;
          submit_btn.textContent = "导出 PDF";
        });
    };

    modal.show();
  }

  window.ReportExport = {
    open: open,
    openPdf: openPdf,
    openTracePdf: openTracePdf,
  };
})(window);
