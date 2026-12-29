/** 企业注册页：提交企业名称/联系人/联系电话与可选自定义负责人账号密码，成功后展示负责人初始凭据。 */
(function (window) {
  "use strict";

  var form = document.getElementById("enterprise-register-form");
  var error_box = document.getElementById("register-error");
  var result_box = document.getElementById("register-result");
  var submit = document.getElementById("register-submit");

  function show_error(message) {
    error_box.textContent = message;
    error_box.classList.remove("d-none");
  }

  function show_result(data) {
    var admin = (data && data.admin) || {};
    var ent = (data && data.enterprise) || {};
    result_box.textContent =
      "企业「" + (ent.name || "") + "」注册成功！企业超级管理员账号：" +
      (admin.username || "-") + "，初始密码：" + (admin.password || "-") +
      "（请立即记录并登录后修改密码）。";
    result_box.classList.remove("d-none");
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    error_box.classList.add("d-none");
    result_box.classList.add("d-none");

    var payload = {
      enterprise_name: document.getElementById("enterprise-name").value.trim(),
      contact_person: document.getElementById("contact-person").value.trim(),
      contact_phone: document.getElementById("contact-phone").value.trim(),
      admin_username: document.getElementById("owner-username").value.trim(),
      admin_password: document.getElementById("owner-password").value,
    };
    if (!payload.enterprise_name || !payload.contact_person || !payload.contact_phone) {
      show_error("企业名称、联系人、联系电话均为必填");
      return;
    }
    submit.disabled = true;
    window.api
      .post("/enterprise/register", payload)
      .then(function (data) {
        form.reset();
        show_result(data);
      })
      .catch(function (err) {
        show_error(err.message || "企业注册失败");
      })
      .finally(function () {
        submit.disabled = false;
      });
  });
})(window);
