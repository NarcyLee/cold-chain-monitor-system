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

  load_profile();
})(window);
