/** 员工注册页：企业名称 + 账号 + 密码 + 邀请码，企业名与邀请码所属企业一致且校验通过后归属对应企业与角色。 */
(function (window) {
  "use strict";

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
      username: document.getElementById("staff-username").value.trim(),
      password: document.getElementById("staff-password").value,
      invite_code: document.getElementById("invite-code").value.trim(),
    };
    if (!payload.enterprise_name || !payload.username || !payload.password || !payload.invite_code) {
      show_error("企业名称、账号、密码与邀请码均为必填");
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
          "注册成功！账号 " + (data.username || payload.username) +
          " 已加入企业，角色：" + (data.role === "inspector" ? "质检员" : "仓库操作员") +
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
