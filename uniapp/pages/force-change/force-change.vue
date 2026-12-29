<template>
  <view class="container">
    <view class="notice warn">
      首次登录须先修改账号名称与登录密码，完成前无法进入系统业务页面。
    </view>

    <view class="card">
      <view class="card-title">企业负责人首次登录信息修改</view>
      <view class="row">
        <text class="row-label">当前账号</text>
        <text>{{ current_username }}</text>
      </view>
      <view class="field-label">新账号名称</view>
      <input v-model="username" class="field" maxlength="32" placeholder="字母开头，3~32 位字母/数字/下划线" />
      <view class="field-label">新密码</view>
      <input v-model="new_password" class="field" password maxlength="64" placeholder="8~64 位字符" />
      <view class="field-label">确认新密码</view>
      <input v-model="confirm_password" class="field" password maxlength="64" placeholder="再次输入新密码" />
      <view class="field-label">显示昵称（可选）</view>
      <input v-model="nickname" class="field" maxlength="64" placeholder="用于个人中心展示" />
      <view v-if="error" class="error">{{ error }}</view>
      <button class="btn-primary" :disabled="loading" @click="submit">
        {{ loading ? "保存中..." : "保存并进入系统" }}
      </button>
    </view>

    <view class="foot">ColdTrace · Web 镜像版移动端</view>
  </view>
</template>

<script>
import { api, get_user, set_session } from "@/utils/request.js";

export default {
  data() {
    return {
      current_username: "",
      username: "",
      new_password: "",
      confirm_password: "",
      nickname: "",
      error: "",
      loading: false,
    };
  },
  onLoad() {
    const user = get_user() || {};
    this.current_username = user.username || "-";
    this.username = user.username || "";
  },
  methods: {
    async submit() {
      this.error = "";
      const name = String(this.username || "").trim();
      const pwd = this.new_password || "";
      if (!/^[A-Za-z][A-Za-z0-9_]{2,31}$/.test(name)) {
        this.error = "账号须以字母开头，仅含字母、数字、下划线，长度 3~32";
        return;
      }
      if (pwd.length < 8) {
        this.error = "新密码长度不能少于 8 位";
        return;
      }
      if (pwd !== this.confirm_password) {
        this.error = "两次输入的新密码不一致";
        return;
      }
      this.loading = true;
      try {
        const body = { username: name, new_password: pwd };
        if (this.nickname) {
          body.nickname = this.nickname.trim();
        }
        const data = await api.post("/auth/force-change", body);
        const user = Object.assign({}, data.user || {}, { must_change: 0 });
        set_session(data.token, user);
        uni.reLaunch({ url: "/pages/home/home" });
      } catch (err) {
        this.error = (err && err.message) || "修改失败，请重试";
      } finally {
        this.loading = false;
      }
    },
  },
};
</script>

<style scoped>
.notice {
  background: #fff7e6;
  border: 1rpx solid #ffe0a3;
  color: #8a5a00;
  border-radius: 10rpx;
  padding: 16rpx 20rpx;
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

.error {
  color: #d9534f;
  margin-bottom: 16rpx;
  font-size: 26rpx;
}

.foot {
  margin-top: 28rpx;
  text-align: center;
  color: #8a94a6;
  font-size: 22rpx;
}
</style>
