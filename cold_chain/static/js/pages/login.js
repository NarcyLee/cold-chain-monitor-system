/** P01 登录页逻辑：提交账号密码，成功后保存会话并跳转批次页。 */
(function (window) {
  "use strict";

  var form = document.getElementById("login-form");
  var error_box = document.getElementById("login-error");
  var submit = document.getElementById("login-submit");

  function show_error(message) {
    error_box.textContent = message;
    error_box.classList.remove("d-none");
  }

  // 已登录直接进入系统
  if (window.session.get_token()) {
    window.location.href = "/batches";
    return;
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    error_box.classList.add("d-none");

    var username = document.getElementById("username").value.trim();
    var password = document.getElementById("password").value;
    if (!username || !password) {
      show_error("请输入账号与密码");
      return;
    }

    submit.disabled = true;
    window.api
      .post("/auth/login", { username: username, password: password })
      .then(function (data) {
        window.session.set_session(data.token, data.user);
        window.location.href = "/batches";
      })
      .catch(function (err) {
        show_error(err.message || "登录失败");
      })
      .finally(function () {
        submit.disabled = false;
      });
  });
})(window);
