/** P20 个人中心页（FR-23）：展示/修改本人昵称、上传头像；未上传头像时展示默认头像。 */
(function (window) {
  "use strict";

  var App = window.App;
  var DEFAULT_AVATAR = "/static/img/default-avatar.svg";
  var ROLE_TEXT = {
    admin: "系统管理员",
    operator: "仓库操作员",
    inspector: "质检员",
    enterprise_admin: "企业超级管理员",
  };

  function render(profile) {
    document.getElementById("profile-nickname").textContent = profile.nickname || profile.username;
    document.getElementById("profile-username").textContent = "账号：" + profile.username;
    document.getElementById("profile-role").textContent = ROLE_TEXT[profile.role] || profile.role;
    document.getElementById("nickname-input").value = profile.nickname || "";
    document.getElementById("profile-avatar").src = profile.avatar_url || DEFAULT_AVATAR;

    // 企业展示：区分无企业的老存量账号（FR-24）
    var ent_box = document.getElementById("profile-enterprise-box");
    var legacy_hint = document.getElementById("profile-legacy-hint");
    var has_enterprise = profile.has_enterprise === true ||
      (profile.enterprise_id !== null && profile.enterprise_id !== undefined);
    ent_box.classList.toggle("d-none", !has_enterprise);
    legacy_hint.classList.toggle("d-none", has_enterprise);
    if (has_enterprise) {
      document.getElementById("profile-enterprise-name").textContent =
        profile.enterprise_name || "-";
      document.getElementById("profile-enterprise-id").textContent =
        profile.enterprise_id === null || profile.enterprise_id === undefined
          ? "-"
          : String(profile.enterprise_id);
    }

    document.getElementById("profile-phone-current").textContent =
      "当前手机号：" + (profile.phone || "未绑定");
  }

  function load_profile() {
    window.api.get("/profile").then(render).catch(function (err) {
      App.toast(err.message || "个人资料加载失败", "danger");
    });
  }

  document.getElementById("nickname-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var nickname = document.getElementById("nickname-input").value.trim();
    if (!nickname) {
      App.toast("昵称不能为空", "warning");
      return;
    }
    window.api.put("/profile", { nickname: nickname }).then(function (data) {
      render(data);
      App.toast("昵称已保存", "success");
    }).catch(function (err) {
      App.toast(err.message || "保存昵称失败", "danger");
    });
  });

  document.getElementById("avatar-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var input = document.getElementById("avatar-input");
    if (!input.files || !input.files.length) {
      App.toast("请选择头像文件", "warning");
      return;
    }
    var form_data = new window.FormData();
    form_data.append("file", input.files[0]);
    window.api.upload("/profile/avatar", form_data).then(function (data) {
      render(data);
      input.value = "";
      App.toast("头像上传成功", "success");
    }).catch(function (err) {
      App.toast(err.message || "头像上传失败", "danger");
    });
  });

  // 获取绑定手机号的模拟验证码（scene=bind_phone）
  document.getElementById("phone-code-btn").addEventListener("click", function () {
    var phone = document.getElementById("phone-input").value.trim();
    var hint = document.getElementById("phone-code-hint");
    if (!/^1[3-9][0-9]{9}$/.test(phone)) {
      App.toast("请输入正确的 11 位手机号", "warning");
      return;
    }
    window.api
      .post("/auth/sms-code", { phone: phone, scene: "bind_phone" })
      .then(function (data) {
        hint.textContent = "模拟验证码（课设演示）：" + data.dev_code;
        document.getElementById("phone-code-input").value = data.dev_code || "";
      })
      .catch(function (err) {
        App.toast(err.message || "验证码发送失败", "danger");
      });
  });

  document.getElementById("phone-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var phone = document.getElementById("phone-input").value.trim();
    var code = document.getElementById("phone-code-input").value.trim();
    if (!/^1[3-9][0-9]{9}$/.test(phone) || !/^[0-9]{6}$/.test(code)) {
      App.toast("请输入 11 位手机号与 6 位验证码", "warning");
      return;
    }
    window.api
      .post("/profile/phone", { phone: phone, code: code })
      .then(function (data) {
        render(data);
        document.getElementById("phone-code-hint").textContent = "";
        App.toast("手机号绑定成功", "success");
      })
      .catch(function (err) {
        App.toast(err.message || "手机号绑定失败", "danger");
      });
  });

  load_profile();
})(window);
