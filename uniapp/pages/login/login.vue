<template>
  <view class="container login">
    <view class="brand">
      <view class="brand-title">ColdTrace</view>
      <view class="brand-sub">冷链溯源质检员端</view>
    </view>

    <view class="card">
      <view class="field-label">服务器地址</view>
      <input
        v-model="server_url"
        class="field"
        placeholder="如 http://192.168.1.100:5000"
      />

      <view class="field-label">账号</view>
      <input v-model="username" class="field" placeholder="请输入质检员账号" />

      <view class="field-label">密码</view>
      <input v-model="password" class="field" password placeholder="请输入密码" />

      <view v-if="error" class="error">{{ error }}</view>
      <button class="btn-primary" :disabled="loading" @click="submit">
        {{ loading ? "登录中..." : "登录" }}
      </button>
      <view class="hint">演示账号：inspector01 / inspector01（质检员）</view>

      <view class="register-row">
        <view class="register-link" @click="go_enterprise_register">企业注册</view>
        <text class="divider">|</text>
        <view class="register-link" @click="go_employee_register">员工邀请码注册</view>
        <text class="divider">|</text>
        <view class="register-link" @click="go_guest_preview">游客预览</view>
      </view>
    </view>

    <view class="foot">仅对接 Flask 后端接口 · 数据实时来自服务器</view>
  </view>
</template>

<script>
import {
  api,
  get_base_url,
  get_token,
  set_base_url,
  set_session,
} from "@/utils/request.js";

export default {
  data() {
    return {
      server_url: "",
      username: "",
      password: "",
      error: "",
      loading: false,
    };
  },
  onLoad() {
    this.server_url = get_base_url();
    try {
      console.log("[ColdTrace] login page onLoad, base_url=" + (this.server_url || "(empty)"));
    } catch (e) {
      /* ignore */
    }
    if (get_token()) {
      uni.switchTab({ url: "/pages/batches/batches" });
    }
  },
  methods: {
    // 校验并保存服务器地址：返回规范化后的地址，非法返回空串
    save_server() {
      const text = set_base_url(this.server_url);
      this.server_url = text;
      if (!text) {
        return "";
      }
      if (!/^https?:\/\/[^\s/]+/i.test(text)) {
        return "";
      }
      return text;
    },
    async submit() {
      this.error = "";
      if (!this.username || !this.password) {
        this.error = "请输入账号与密码";
        return;
      }
      const base = this.save_server();
      if (!base) {
        this.error = "请填写正确的服务器地址，如 http://192.168.1.100:5000";
        return;
      }
      this.loading = true;
      try {
        const data = await api.post("/auth/login", {
          username: this.username,
          password: this.password,
        });
        // 移动端仅面向质检员，非质检员账号拒绝进入（业务权限仍由后端强制）
        if (data.user && data.user.role !== "inspector") {
          this.error = "当前移动端仅支持质检员登录，其他角色请使用 Web 管理端";
          return;
        }
        set_session(data.token, data.user);
        uni.switchTab({ url: "/pages/batches/batches" });
      } catch (err) {
        this.error = (err && err.message) || "登录失败";
      } finally {
        this.loading = false;
      }
    },
    go_enterprise_register() {
      this.save_server();
      uni.navigateTo({ url: "/pages/enterprise-register/enterprise-register" });
    },
    go_employee_register() {
      this.save_server();
      uni.navigateTo({ url: "/pages/employee-register/employee-register" });
    },
    go_guest_preview() {
      uni.navigateTo({ url: "/pages/guest-preview/guest-preview" });
    },
  },
};
</script>

<style scoped>
.login {
  padding-top: 80rpx;
}

.brand {
  text-align: center;
  margin-bottom: 40rpx;
}

.brand-title {
  font-size: 56rpx;
  font-weight: 700;
  color: #16568c;
  letter-spacing: 2rpx;
}

.brand-sub {
  margin-top: 8rpx;
  color: #6b7688;
  font-size: 26rpx;
}

.field-label {
  margin-bottom: 8rpx;
  color: #4a5568;
  font-size: 26rpx;
}

.field {
  border: 1rpx solid #dfe4ec;
  border-radius: 10rpx;
  padding: 20rpx;
  margin-bottom: 20rpx;
  background: #ffffff;
}

.error {
  color: #d9534f;
  margin-bottom: 16rpx;
  font-size: 26rpx;
}

.btn-primary {
  margin-top: 12rpx;
}

.hint {
  margin-top: 16rpx;
  color: #8a94a6;
  font-size: 24rpx;
  text-align: center;
}

.register-row {
  display: flex;
  align-items: center;
  justify-content: center;
  margin-top: 28rpx;
  padding-top: 24rpx;
  border-top: 1rpx solid #eef1f6;
  font-size: 26rpx;
}

.register-link {
  color: #1f6feb;
  padding: 8rpx 16rpx;
}

.divider {
  color: #c5ccd8;
}

.foot {
  margin-top: 28rpx;
  text-align: center;
  color: #8a94a6;
  font-size: 22rpx;
}
</style>
