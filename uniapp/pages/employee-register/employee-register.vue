<template>
  <view class="container">
    <view class="card">
      <view class="card-title">员工邀请码注册</view>
      <view class="desc">
        请输入企业名称与企业超级管理员生成的邀请码；企业名须与邀请码所属企业一致，注册成功后自动归属对应企业并分配邀请码指定角色。
      </view>

      <view class="field-label">企业名称</view>
      <input
        v-model="form.enterprise_name"
        class="field"
        maxlength="128"
        placeholder="须与邀请码所属企业一致"
      />

      <view class="field-label">账号</view>
      <input
        class="field"
        disabled
        placeholder="注册成功后由系统自动生成（企业ID_角色标识_4位流水号）"
      />

      <view class="field-label">昵称（可选）</view>
      <input
        v-model="form.nickname"
        class="field"
        maxlength="64"
        placeholder="允许重复，不填默认与自动账号一致"
      />

      <view class="field-label">密码</view>
      <input
        v-model="form.password"
        class="field"
        maxlength="64"
        password
        placeholder="8~64 位"
      />

      <view class="field-label">邀请码</view>
      <input
        v-model="form.invite_code"
        class="field"
        maxlength="64"
        placeholder="请输入企业邀请码"
      />

      <view v-if="error" class="error">{{ error }}</view>
      <button class="btn-primary" :disabled="loading" @click="submit">
        {{ loading ? "注册中..." : "注册员工账号" }}
      </button>
      <view class="link" @click="back_login">返回登录 ›</view>
    </view>

    <view v-if="result" class="card result-card">
      <view class="card-title">注册成功</view>
      <view class="row">
        <text class="row-label">账号</text>
        <text class="strong">{{ result.username }}</text>
      </view>
      <view class="row">
        <text class="row-label">角色</text>
        <text>{{ role_text(result.role) }}</text>
      </view>
      <view class="tip">{{ role_tip }}</view>
      <button class="btn-primary" @click="back_login">去登录</button>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";

export default {
  data() {
    return {
      form: { enterprise_name: "", nickname: "", password: "", invite_code: "" },
      error: "",
      loading: false,
      result: null,
    };
  },
  computed: {
    role_tip() {
      const role = this.result && this.result.role;
      if (role === "inspector") {
        return "质检员账号可直接返回登录页登录本端。";
      }
      if (role === "operator") {
        return "仓库操作员账号可返回登录页登录本端（与 Web 管理端功能一致）。";
      }
      return "企业管理员账号可返回登录页登录本端（与 Web 管理端功能一致）。";
    },
  },
  methods: {
    role_text(role) {
      if (role === "inspector") {
        return "质检员";
      }
      if (role === "operator") {
        return "仓库操作员";
      }
      if (role === "enterprise_admin") {
        return "企业管理员";
      }
      return role || "-";
    },
    async submit() {
      this.error = "";
      this.result = null;
      const enterprise_name = String(this.form.enterprise_name || "").trim();
      const nickname = String(this.form.nickname || "").trim();
      const password = String(this.form.password || "");
      const invite_code = String(this.form.invite_code || "").trim();
      if (!enterprise_name || !password || !invite_code) {
        this.error = "企业名称、密码与邀请码均为必填";
        return;
      }
      if (password.length < 8) {
        this.error = "密码长度不能小于 8 位";
        return;
      }
      this.loading = true;
      try {
        const data = await api.post("/enterprise/employee-register", {
          enterprise_name,
          nickname,
          password,
          invite_code,
        });
        this.result = data;
        this.form = { enterprise_name: "", nickname: "", password: "", invite_code: "" };
        uni.showToast({ title: "员工注册成功", icon: "success" });
      } catch (err) {
        this.error = (err && err.message) || "员工注册失败";
      } finally {
        this.loading = false;
      }
    },
    back_login() {
      uni.reLaunch({ url: "/pages/login/login" });
    },
  },
};
</script>

<style scoped>
.card-title {
  margin-bottom: 12rpx;
}

.desc {
  color: #6b7688;
  font-size: 24rpx;
  line-height: 1.7;
  margin-bottom: 24rpx;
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

.link {
  color: #1f6feb;
  font-size: 26rpx;
  margin-top: 20rpx;
  text-align: right;
}

.result-card {
  border: 1rpx solid #a7e3cf;
  background: #f3fbf8;
}

.strong {
  font-weight: 700;
  color: #16568c;
}

.tip {
  margin: 16rpx 0 8rpx;
  color: #8a5a00;
  font-size: 24rpx;
  line-height: 1.6;
}
</style>
