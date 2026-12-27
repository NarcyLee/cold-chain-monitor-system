/** P24 企业负责人首次登录强制修改页（FR-24）：修改账号名与新密码，成功后重签登录态。 */
(function (window) {
  "use strict";

  var error_box = document.getElementById("fc-error");
  var submit = document.getElementById("fc-submit");

  function show_error(message) {
    error_box.textContent = message;
    error_box.classList.remove("d-none");
  }

  if (!window.session.get_token()) {
    window.location.href = "/login";
    return;
  }

  var user = window.session.get_user();
  document.getElementById("fc-current").value = user.username || "-";
  document.getElementById("fc-username").value = user.username || "";

  document.getElementById("force-change-form").addEventListener("submit", function (event) {
    event.preventDefault();
    error_box.classList.add("d-none");
    var username = document.getElementById("fc-username").value.trim();
    var new_password = document.getElementById("fc-password").value;
    var confirm = document.getElementById("fc-confirm").value;
    var nickname = document.getElementById("fc-nickname").value.trim();
    if (!/^[A-Za-z][A-Za-z0-9_]{2,31}$/.test(username)) {
      show_error("账号须以字母开头，仅含字母、数字、下划线，长度 3~32");
      return;
    }
    if (new_password.length < 8) {
      show_error("新密码长度不能少于 8 位");
      return;
    }
    if (new_password !== confirm) {
      show_error("两次输入的新密码不一致");
      return;
    }
    var body = { username: username, new_password: new_password };
    if (nickname) {
      body.nickname = nickname;
    }
    submit.disabled = true;
    window.api
      .post("/auth/force-change", body)
      .then(function (data) {
        // 后端清除 must_change 并重新签发 token，更新本地会话后进入系统
        var updated_user = data.user || {};
        updated_user.must_change = 0;
        window.session.set_session(data.token, updated_user);
        window.location.href = "/batches";
      })
      .catch(function (err) {
        show_error(err.message || "修改失败，请重试");
      })
      .finally(function () {
        submit.disabled = false;
      });
  });
})(window);
