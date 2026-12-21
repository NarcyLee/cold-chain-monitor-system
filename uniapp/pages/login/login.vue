<template>
  <view class="container login">
    <view class="card">
      <view class="title">冷链溯源质检员端</view>
      <view class="subtitle">请使用质检员账号登录</view>
      <input v-model="username" class="field" placeholder="账号" />
      <input v-model="password" class="field" password placeholder="密码" />
      <view v-if="error" class="error">{{ error }}</view>
      <button class="btn-primary" :disabled="loading" @click="submit">登录</button>
    </view>
  </view>
</template>

<script>
import { api, get_token, set_session } from "@/utils/request.js";

export default {
  data() {
    return { username: "", password: "", error: "", loading: false };
  },
  onLoad() {
    if (get_token()) {
      uni.switchTab({ url: "/pages/batches/batches" });
    }
  },
  methods: {
    async submit() {
      this.error = "";
      if (!this.username || !this.password) {
        this.error = "请输入账号与密码";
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
          this.error = "当前移动端仅支持质检员登录";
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
  },
};
</script>

<style scoped>
.login {
  padding-top: 120rpx;
}

.title {
  font-size: 40rpx;
  font-weight: 700;
  margin-bottom: 8rpx;
}

.subtitle {
  color: #8a94a6;
  margin-bottom: 32rpx;
}

.field {
  border: 1rpx solid #dfe4ec;
  border-radius: 10rpx;
  padding: 20rpx;
  margin-bottom: 20rpx;
}

.error {
  color: #d9534f;
  margin-bottom: 16rpx;
}

.btn-primary {
  margin-top: 12rpx;
}
</style>
