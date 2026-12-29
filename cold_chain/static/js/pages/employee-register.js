/** 员工注册页：企业名称 + 密码 + 邀请码 + 可选昵称；账号由后端按企业ID+角色标识+4位流水号自动生成。 */
(function (window) {
  "use strict";

  var ROLE_TEXT = {
    operator: "仓库操作员",
    inspector: "质检员",
    enterprise_admin: "企业管理员",
  };
  var form = document.getElementById("employee-register-form");
  var error_box = document.getElementById("register-error");
  var result_box = document.getElementById("register-result");
  var submit = document.getElementById("register-submit");

  function show_error(message) {
    error_box.textContent = message;
    error_box.classList.remove("d-none");
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    error_box.classList.add("d-none");
    result_box.classList.add("d-none");

    var payload = {
      enterprise_name: document.getElementById("staff-enterprise-name").value.trim(),
      nickname: document.getElementById("staff-nickname").value.trim(),
      password: document.getElementById("staff-password").value,
      invite_code: document.getElementById("invite-code").value.trim(),
    };
    if (!payload.enterprise_name || !payload.password || !payload.invite_code) {
      show_error("企业名称、密码与邀请码均为必填");
      return;
    }
    if (payload.password.length < 8) {
      show_error("密码长度不能小于 8 位");
      return;
    }
    submit.disabled = true;
    window.api
      .post("/enterprise/employee-register", payload)
      .then(function (data) {
        form.reset();
        result_box.textContent =
          "注册成功！系统自动生成账号 " + (data.username || "-") +
          " 已加入企业，角色：" + (ROLE_TEXT[data.role] || data.role) +
          "，请前往登录页登录。";
        result_box.classList.remove("d-none");
      })
      .catch(function (err) {
        show_error(err.message || "员工注册失败");
      })
      .finally(function () {
        submit.disabled = false;
      });
  });
})(window);
