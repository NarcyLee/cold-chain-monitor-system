/** P01 登录页逻辑：账号密码 / 手机号验证码双模式，成功后保存会话并按 must_change 分流。 */
(function (window) {
  "use strict";

  var form = document.getElementById("login-form");
  var error_box = document.getElementById("login-error");
  var submit = document.getElementById("login-submit");
  var sms_form = document.getElementById("sms-login-form");
  var sms_error = document.getElementById("sms-login-error");
  var sms_submit = document.getElementById("sms-login-submit");
  var sms_code_btn = document.getElementById("sms-code-btn");
  var sms_code_hint = document.getElementById("sms-code-hint");

  function show_error(box, message) {
    box.textContent = message;
    box.classList.remove("d-none");
  }

  function hide_error(box) {
    box.classList.add("d-none");
  }

  // 已登录直接进入系统（若负责人尚未完成首次强制修改，则进入强制修改页）
  if (window.session.get_token()) {
    var existing_user = window.session.get_user();
    window.location.href = existing_user && existing_user.must_change === 1
      ? "/force-change"
      : "/batches";
    return;
  }

  function after_login(data) {
    window.session.set_session(data.token, data.user);
    // FR-24：企业负责人首次登录必须修改账号名称与新密码，不修改无法进入系统
    if (data.user && data.user.must_change === 1) {
      window.location.href = "/force-change";
    } else {
      window.location.href = "/batches";
    }
  }

  // 标签切换
  Array.prototype.forEach.call(
    document.querySelectorAll("#login-tabs [data-mode]"),
    function (tab) {
      tab.addEventListener("click", function () {
        Array.prototype.forEach.call(
          document.querySelectorAll("#login-tabs [data-mode]"),
          function (item) {
            item.classList.toggle("active", item === tab);
          }
        );
        var is_sms = tab.getAttribute("data-mode") === "sms";
        form.classList.toggle("d-none", is_sms);
        sms_form.classList.toggle("d-none", !is_sms);
        hide_error(error_box);
        hide_error(sms_error);
      });
    }
  );

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    hide_error(error_box);

    var username = document.getElementById("username").value.trim();
    var password = document.getElementById("password").value;
    if (!username || !password) {
      show_error(error_box, "请输入账号与密码");
      return;
    }

    submit.disabled = true;
    window.api
      .post("/auth/login", { username: username, password: password })
      .then(after_login)
      .catch(function (err) {
        show_error(error_box, err.message || "登录失败");
      })
      .finally(function () {
        submit.disabled = false;
      });
  });

  // 获取模拟验证码（scene=login），演示环境直接回显 dev_code
  sms_code_btn.addEventListener("click", function () {
    hide_error(sms_error);
    var phone = document.getElementById("sms-phone").value.trim();
    if (!/^1[3-9][0-9]{9}$/.test(phone)) {
      show_error(sms_error, "请输入正确的 11 位手机号");
      return;
    }
    sms_code_btn.disabled = true;
    window.api
      .post("/auth/sms-code", { phone: phone, scene: "login" })
      .then(function (data) {
        sms_code_hint.textContent = "模拟验证码（课设演示）：" + data.dev_code + "，5 分钟内有效";
        document.getElementById("sms-code").value = data.dev_code || "";
      })
      .catch(function (err) {
        show_error(sms_error, err.message || "验证码发送失败");
      })
      .finally(function () {
        sms_code_btn.disabled = false;
      });
  });

  sms_form.addEventListener("submit", function (event) {
    event.preventDefault();
    hide_error(sms_error);
    var phone = document.getElementById("sms-phone").value.trim();
    var code = document.getElementById("sms-code").value.trim();
    if (!/^1[3-9][0-9]{9}$/.test(phone) || !/^[0-9]{6}$/.test(code)) {
      show_error(sms_error, "请输入 11 位手机号与 6 位验证码");
      return;
    }
    sms_submit.disabled = true;
    window.api
      .post("/auth/sms-login", { phone: phone, code: code })
      .then(after_login)
      .catch(function (err) {
        show_error(sms_error, err.message || "验证码登录失败");
      })
      .finally(function () {
        sms_submit.disabled = false;
      });
  });
})(window);
