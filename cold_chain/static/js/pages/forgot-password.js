/** P23 忘记密码页（FR-24）：手机号获取模拟验证码，校验通过后重置密码。 */
(function (window) {
  "use strict";

  var form = document.getElementById("forgot-form");
  var error_box = document.getElementById("forgot-error");
  var success_box = document.getElementById("forgot-success");
  var submit = document.getElementById("forgot-submit");
  var code_btn = document.getElementById("reset-code-btn");
  var code_hint = document.getElementById("reset-code-hint");

  function show_error(message) {
    success_box.classList.add("d-none");
    error_box.textContent = message;
    error_box.classList.remove("d-none");
  }

  code_btn.addEventListener("click", function () {
    error_box.classList.add("d-none");
    var phone = document.getElementById("reset-phone").value.trim();
    if (!/^1[3-9][0-9]{9}$/.test(phone)) {
      show_error("请输入正确的 11 位手机号");
      return;
    }
    code_btn.disabled = true;
    window.api
      .post("/auth/sms-code", { phone: phone, scene: "reset_password" })
      .then(function (data) {
        code_hint.textContent = "模拟验证码（课设演示）：" + data.dev_code + "，5 分钟内有效";
        document.getElementById("reset-code").value = data.dev_code || "";
      })
      .catch(function (err) {
        show_error(err.message || "验证码发送失败");
      })
      .finally(function () {
        code_btn.disabled = false;
      });
  });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    error_box.classList.add("d-none");
    success_box.classList.add("d-none");
    var phone = document.getElementById("reset-phone").value.trim();
    var code = document.getElementById("reset-code").value.trim();
    var new_password = document.getElementById("new-password").value;
    if (!/^1[3-9][0-9]{9}$/.test(phone) || !/^[0-9]{6}$/.test(code)) {
      show_error("请输入 11 位手机号与 6 位验证码");
      return;
    }
    if (new_password.length < 8) {
      show_error("新密码长度不能少于 8 位");
      return;
    }
    submit.disabled = true;
    window.api
      .post("/auth/reset-password", {
        phone: phone,
        code: code,
        new_password: new_password,
      })
      .then(function () {
        success_box.textContent = "密码重置成功，即将返回登录页";
        success_box.classList.remove("d-none");
        window.setTimeout(function () {
          window.location.href = "/login";
        }, 1200);
      })
      .catch(function (err) {
        show_error(err.message || "重置密码失败");
      })
      .finally(function () {
        submit.disabled = false;
      });
  });
})(window);
