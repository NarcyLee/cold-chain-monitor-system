<template>
  <view class="container">
    <view class="card">
      <view class="card-title">忘记密码</view>
      <view class="tip">通过已绑定手机号接收模拟验证码，校验通过后重置密码。</view>
      <view class="field-label">已绑定手机号</view>
      <input v-model="phone" class="field" type="tel" maxlength="11" placeholder="请输入 11 位手机号" />
      <view class="field-label">验证码</view>
      <view class="code-row">
        <input v-model="code" class="field code-input" maxlength="6" placeholder="6 位模拟验证码" />
        <button class="btn-code" :disabled="sending" @click="send_code">
          {{ sending ? "发送中" : "获取验证码" }}
        </button>
      </view>
      <view v-if="sms_hint" class="sms-hint">{{ sms_hint }}</view>
      <view class="field-label">新密码</view>
      <input v-model="new_password" class="field" password maxlength="64" placeholder="8~64 位字符" />
      <view v-if="error" class="error">{{ error }}</view>
      <button class="btn-primary" :disabled="loading" @click="submit">
        {{ loading ? "重置中..." : "重置密码" }}
      </button>
      <view class="link" @click="back_login">返回登录 ›</view>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";

export default {
  data() {
    return {
      phone: "",
      code: "",
      new_password: "",
      sms_hint: "",
      error: "",
      sending: false,
      loading: false,
    };
  },
  methods: {
    async send_code() {
      this.error = "";
      const p = String(this.phone || "").trim();
      if (!/^1[3-9][0-9]{9}$/.test(p)) {
        this.error = "请输入正确的 11 位手机号";
        return;
      }
      this.sending = true;
      try {
        const data = await api.post("/auth/sms-code", {
          phone: p,
          scene: "reset_password",
        });
        this.sms_hint = "模拟验证码（课设演示）：" + data.dev_code + "，5 分钟内有效";
        this.code = data.dev_code || "";
      } catch (err) {
        this.error = (err && err.message) || "验证码发送失败";
      } finally {
        this.sending = false;
      }
    },
    async submit() {
      this.error = "";
      const p = String(this.phone || "").trim();
      const c = String(this.code || "").trim();
      if (!/^1[3-9][0-9]{9}$/.test(p) || !/^[0-9]{6}$/.test(c)) {
        this.error = "请输入 11 位手机号与 6 位验证码";
        return;
      }
      if (String(this.new_password || "").length < 8) {
        this.error = "新密码长度不能少于 8 位";
        return;
      }
      this.loading = true;
      try {
        await api.post("/auth/reset-password", {
          phone: p,
          code: c,
          new_password: this.new_password,
        });
        uni.showToast({ title: "密码重置成功", icon: "success" });
        setTimeout(() => {
          uni.navigateBack({ delta: 1 });
        }, 1000);
      } catch (err) {
        this.error = (err && err.message) || "重置密码失败";
      } finally {
        this.loading = false;
      }
    },
    back_login() {
      uni.navigateBack({ delta: 1 });
    },
  },
};
</script>

<style scoped>
.notice {
  background: #eef5ff;
  border: 1rpx solid #d6e6ff;
  color: #365a8a;
  border-radius: 10rpx;
  padding: 16rpx 20rpx;
  font-size: 24rpx;
  line-height: 1.5;
  margin-bottom: 20rpx;
}

.tip {
  color: #8a94a6;
  font-size: 24rpx;
  line-height: 1.5;
  margin-bottom: 20rpx;
}

.field-label {
  margin-bottom: 8rpx;
  color: #4a5568;
  font-size: 26rpx;
}

.field {
  border: 1rpx solid #dfe4ec;
  border-radius: 10rpx;
  padding: 18rpx;
  margin-bottom: 16rpx;
  background: #ffffff;
}

.code-row {
  display: flex;
  align-items: center;
}

.code-input {
  flex: 1;
  margin-right: 16rpx;
}

.btn-code {
  background: #eef5ff;
  color: #1f6feb;
  border: 1rpx solid #cfe0ff;
  border-radius: 10rpx;
  font-size: 24rpx;
  margin-bottom: 16rpx;
  padding: 0 20rpx;
  height: 82rpx;
  line-height: 82rpx;
}

.sms-hint {
  color: #2b7a3d;
  font-size: 24rpx;
  margin-bottom: 12rpx;
}

.error {
  color: #d9534f;
  margin-bottom: 16rpx;
  font-size: 26rpx;
}

.link {
  margin-top: 24rpx;
  text-align: center;
  color: #1f6feb;
  font-size: 26rpx;
}
</style>
