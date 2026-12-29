<template>
  <view class="ct-login-body">
    <view class="ct-login-card">
      <view class="ct-login-head">
        <view class="ct-login-title">ColdTrace</view>
        <view class="ct-login-sub">冷链两段溯源监测系统</view>
      </view>
      <view class="ct-login-form">
        <view class="login-tabs">
          <view :class="['login-tab', tab === 'password' ? 'active' : '']" @click="switch_tab('password')">账号密码登录</view>
          <view :class="['login-tab', tab === 'sms' ? 'active' : '']" @click="switch_tab('sms')">手机号验证码登录</view>
        </view>

        <view v-if="tab === 'password'">
          <view class="form-label">账号</view>
          <input v-model="username" class="form-control ct-input-user" type="text" placeholder="请输入账号" />
          <view class="form-label">密码</view>
          <input v-model="password" class="form-control ct-input-lock" password placeholder="请输入密码" />
          <view v-if="error" class="login-error">{{ error }}</view>
          <button class="btn-primary btn-login" :disabled="loading" @click="submit">
            {{ loading ? "登录中..." : "登 录" }}
          </button>
        </view>

        <view v-else>
          <view class="form-label">已绑定手机号</view>
          <input v-model="sms_phone" class="form-control" type="tel" maxlength="11" placeholder="请输入 11 位手机号" />
          <view class="form-label">验证码</view>
          <view class="input-group">
            <input v-model="sms_code" class="form-control code-control" type="text" maxlength="6" placeholder="6 位模拟验证码" />
            <button class="btn-code" :disabled="sms_sending" @click="send_code">
              {{ sms_sending ? "发送中" : "获取验证码" }}
            </button>
          </view>
          <view class="form-text">{{ sms_hint || "课设模拟验证码：点击「获取验证码」后在此显示演示验证码。" }}</view>
          <view v-if="error" class="login-error">{{ error }}</view>
          <button class="btn-primary btn-login" :disabled="loading" @click="submit">
            {{ loading ? "登录中..." : "验证码登录" }}
          </button>
        </view>

        <view class="login-links">
          <text class="link" @click="go_enterprise_register">企业注册</text>
          <text class="divider">|</text>
          <text class="link" @click="go_employee_register">员工邀请码注册</text>
          <text class="divider">|</text>
          <text class="link" @click="go_forgot_password">忘记密码</text>
        </view>
        <button class="btn-guest" @click="go_guest_preview">游客预览（只读示例数据）</button>
      </view>
    </view>
  </view>
</template>

<script>
import { api, get_token, set_session } from "@/utils/request.js";

export default {
  data() {
    return {
      tab: "password",
      username: "",
      password: "",
      sms_phone: "",
      sms_code: "",
      sms_sending: false,
      sms_hint: "",
      error: "",
      loading: false,
    };
  },
  onLoad() {
    if (get_token()) {
      uni.reLaunch({ url: "/pages/home/home" });
    }
  },
  methods: {
    switch_tab(name) {
      this.tab = name;
      this.error = "";
    },
    // 发送模拟验证码（scene=login），课设演示环境回显 dev_code
    async send_code() {
      this.error = "";
      const phone = String(this.sms_phone || "").trim();
      if (!/^1[3-9][0-9]{9}$/.test(phone)) {
        this.error = "请输入 11 位手机号";
        return;
      }
      this.sms_sending = true;
      try {
        const data = await api.post("/auth/sms-code", { phone: phone, scene: "login" });
        this.sms_hint = "课设模拟验证码：" + data.dev_code + "，5 分钟内有效";
        this.sms_code = data.dev_code || "";
      } catch (err) {
        this.error = (err && err.message) || "验证码发送失败";
      } finally {
        this.sms_sending = false;
      }
    },
    // 与 Web 端一致：登录成功后按 must_change 分流
    after_login(data) {
      set_session(data.token, data.user);
      if (data.user && data.user.must_change === 1) {
        uni.reLaunch({ url: "/pages/force-change/force-change" });
      } else {
        uni.reLaunch({ url: "/pages/home/home" });
      }
    },
    async submit() {
      this.error = "";
      this.loading = true;
      try {
        let data;
        if (this.tab === "password") {
          if (!this.username || !this.password) {
            this.error = "请输入账号与密码";
            return;
          }
          data = await api.post("/auth/login", {
            username: this.username,
            password: this.password,
          });
        } else {
          const phone = String(this.sms_phone || "").trim();
          const code = String(this.sms_code || "").trim();
          if (!/^1[3-9][0-9]{9}$/.test(phone) || !/^[0-9]{6}$/.test(code)) {
            this.error = "请输入 11 位手机号与 6 位验证码";
            return;
          }
          data = await api.post("/auth/sms-login", { phone: phone, code: code });
        }
        this.after_login(data);
      } catch (err) {
        this.error = (err && err.message) || "登录失败";
      } finally {
        this.loading = false;
      }
    },
    go_enterprise_register() {
      uni.navigateTo({ url: "/pages/enterprise-register/enterprise-register" });
    },
    go_employee_register() {
      uni.navigateTo({ url: "/pages/employee-register/employee-register" });
    },
    go_forgot_password() {
      uni.navigateTo({ url: "/pages/forgot-password/forgot-password" });
    },
    go_guest_preview() {
      uni.navigateTo({ url: "/pages/guest-preview/guest-preview" });
    },
  },
};
</script>

<style scoped>
/* 布局严格复刻 Web 原版 cold_chain/templates/login.html + coldtrace-theme.css 登录页段落：
 * 卡片 max-width(420px / 92vw)、大屏居中、小屏自动收窄；标签与输入框左对齐、宽度随卡片自适应；
 * 仅增加移动端适配（全屏弹性流式背景、safe-area、溢出时纵向滚动；软键盘聚焦定位由 App.vue 全局提供）。
 * 尺寸沿用原版 px 值，不自行估算比例；文案、配色、按钮顺序、业务流程均不变。 */

/* 与原版 body.ct-login-body 同背景/内边距，改用 flex column + 卡片 margin:auto：
 * 内容不足一屏时卡片居中，内容溢出（如软键盘弹出）时从顶部正常滚动、不裁切。 */
.ct-login-body {
  display: flex;
  flex-direction: column;
  width: 100%;
  max-width: 100%;
  min-height: 100vh;
  margin: 0;
  padding: calc(24px + env(safe-area-inset-top)) 0
    calc(24px + env(safe-area-inset-bottom));
  box-sizing: border-box;
  overflow-x: hidden;
  background: linear-gradient(135deg, #16568c 0%, #1f6fb2 55%, #3d8fd1 100%);
  font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans SC",
    Arial, sans-serif;
  font-size: 14px;
  color: #333333;
}

/* 与原版 .ct-login-card 一致：420px 宽、92vw 上限、白色圆角卡片 */
.ct-login-card {
  width: 420px;
  max-width: 92vw;
  margin: auto;
  box-sizing: border-box;
  overflow: hidden;
  background: #ffffff;
  border-radius: 6px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.24);
}

.ct-login-head {
  padding: 28px 24px;
  text-align: center;
  border-bottom: 1px solid #e3e9ef;
}

.ct-login-title {
  margin: 0 0 6px;
  color: #16568c;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: 1px;
  line-height: 1.4;
}

.ct-login-sub {
  margin: 0;
  color: #777777;
  font-size: 13px;
}

.ct-login-form {
  padding: 26px 30px 30px;
}

/* 标签、输入框按原版左对齐，宽度随卡片自适应 */
.form-label {
  display: block;
  margin-bottom: 4px;
  color: #555555;
  font-size: 12px;
  font-weight: 400;
  text-align: left;
}

.form-control {
  display: block;
  width: 100%;
  min-height: 42px;
  margin-bottom: 16px;
  padding: 0 12px 0 38px;
  background-color: #ffffff;
  border: 1px solid #d3d9df;
  border-radius: 3px;
  color: #555555;
  font-size: 14px;
  box-sizing: border-box;
}

.form-control:focus-within {
  border-color: #1f6fb2;
  box-shadow: 0 0 0 0.15rem rgba(31, 111, 178, 0.16);
}

/* 占位文字保持原版 .form-control::placeholder 样式 */
.form-control :deep(.uni-input-placeholder) {
  color: #a8a8a8;
}

.ct-input-user {
  background: url("/static/img/user.png") no-repeat 10px 11px #ffffff;
}

.ct-input-lock {
  background: url("/static/img/lock.png") no-repeat 10px 11px #ffffff;
}

/* 标签页复刻 Web 原版 .nav-tabs + 主题覆盖 */
.login-tabs {
  display: flex;
  width: 100%;
  margin-bottom: 16px;
  border-bottom: 1px solid #dce6ef;
}

.login-tab {
  padding: 8px 18px;
  color: #555555;
  background: #f4f9fd;
  border: 1px solid #e0eaf2;
  border-bottom: none;
  border-radius: 3px 3px 0 0;
  font-size: 13px;
  text-align: center;
}

.login-tab.active {
  color: #ffffff;
  background: #1f6fb2;
  border-color: #1f6fb2;
}

.input-group {
  display: flex;
  align-items: stretch;
  width: 100%;
}

.code-control {
  flex: 1;
  min-width: 0;
  margin-bottom: 0;
  border-top-right-radius: 0;
  border-bottom-right-radius: 0;
}

.btn-code {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  padding: 6px 12px;
  margin: 0 0 16px 0;
  color: #1f6fb2;
  background: #ffffff;
  border: 1px solid #1f6fb2;
  border-left: none;
  border-radius: 0 3px 3px 0;
  font-size: 14px;
  line-height: 1.5;
}

.btn-code::after {
  border: none;
}

.form-text {
  margin-top: 4px;
  margin-bottom: 0;
  color: #6c757d;
  font-size: 12px;
  line-height: 1.45;
}

/* 对应 Web 原版 .alert.alert-danger.py-2 */
.login-error {
  margin-bottom: 12px;
  padding: 8px 12px;
  color: #842029;
  background: #f8d7da;
  border: 1px solid #f5c2c7;
  border-radius: 4px;
  font-size: 13px;
  line-height: 1.5;
}

/* 对应 Web 原版 #login-submit（btn btn-primary w-100） */
.btn-login {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 42px;
  margin: 4px 0 0;
  padding: 10px 16px;
  color: #ffffff;
  background: #1f6fb2;
  border: none;
  border-radius: 3px;
  font-size: 15px;
  line-height: 1.5;
  box-sizing: border-box;
}

.btn-login::after {
  border: none;
}

/* 对应 Web 原版底部链接 p.text-center.mt-3.mb-0.small */
.login-links {
  display: block;
  margin-top: 16px;
  text-align: center;
  font-size: 13px;
}

.link {
  color: #1f6fb2;
  padding: 0 4px;
}

.divider {
  color: #6c757d;
}

/* 对应 Web 原版 .d-grid.mt-3 > a.btn.btn-outline-primary */
.btn-guest {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 42px;
  margin: 16px 0 0;
  padding: 8px 12px;
  color: #1f6fb2;
  background: #ffffff;
  border: 1px solid #1f6fb2;
  border-radius: 3px;
  font-size: 14px;
  line-height: 1.5;
  box-sizing: border-box;
}

.btn-guest::after {
  border: none;
}
</style>
