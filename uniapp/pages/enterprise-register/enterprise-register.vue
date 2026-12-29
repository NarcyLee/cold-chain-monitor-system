<template>
  <view class="container">
    <view class="card">
      <view class="card-title">企业注册</view>
      <view class="desc">
        注册企业后将自动生成该企业的超级管理员账号，初始密码仅在注册成功时展示一次。
      </view>

      <view class="field-label">企业名称</view>
      <input
        v-model="form.enterprise_name"
        class="field"
        maxlength="128"
        placeholder="请输入企业名称"
      />

      <view class="field-label">联系人</view>
      <input
        v-model="form.contact_person"
        class="field"
        maxlength="64"
        placeholder="请输入联系人姓名"
      />

      <view class="field-label">联系电话</view>
      <input
        v-model="form.contact_phone"
        class="field"
        maxlength="32"
        placeholder="请输入联系电话（可含 + - 空格）"
      />

      <view class="field-label">负责人账号（自定义，可选）</view>
      <input
        v-model="form.admin_username"
        class="field"
        maxlength="32"
        placeholder="字母开头，3~32 位；不填由系统生成"
      />

      <view class="field-label">负责人初始密码（可选）</view>
      <input
        v-model="form.admin_password"
        class="field"
        maxlength="64"
        password
        placeholder="8~64 位；不填由系统生成"
      />

      <view v-if="error" class="error">{{ error }}</view>
      <button class="btn-primary" :disabled="loading" @click="submit">
        {{ loading ? "注册中..." : "注册企业" }}
      </button>
      <view class="link" @click="back_login">返回登录 ›</view>
    </view>

    <view v-if="result" class="card result-card">
      <view class="card-title">注册成功</view>
      <view class="row">
        <text class="row-label">企业名称</text>
        <text>{{ result.enterprise.name }}</text>
      </view>
      <view class="row">
        <text class="row-label">负责人账号</text>
        <text class="strong">{{ result.admin.username }}</text>
      </view>
      <view class="row">
        <text class="row-label">初始密码</text>
        <text class="strong">{{ result.admin.password }}</text>
      </view>
      <view class="tip">请立即记录账号与密码；首次登录须修改账号名称与密码，本端与 Web 管理端均可登录。</view>
      <button class="btn-primary" @click="back_login">去登录</button>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";

export default {
  data() {
    return {
      form: {
        enterprise_name: "",
        contact_person: "",
        contact_phone: "",
        admin_username: "",
        admin_password: "",
      },
      error: "",
      loading: false,
      result: null,
    };
  },
  methods: {
    async submit() {
      this.error = "";
      this.result = null;
      const name = String(this.form.enterprise_name || "").trim();
      const person = String(this.form.contact_person || "").trim();
      const phone = String(this.form.contact_phone || "").trim();
      const admin_username = String(this.form.admin_username || "").trim();
      const admin_password = String(this.form.admin_password || "");
      if (!name || !person || !phone) {
        this.error = "企业名称、联系人、联系电话均为必填";
        return;
      }
      if (name.length < 2) {
        this.error = "企业名称至少 2 个字符";
        return;
      }
      if (phone.length < 5) {
        this.error = "请输入正确的联系电话";
        return;
      }
      this.loading = true;
      try {
        const data = await api.post("/enterprise/register", {
          enterprise_name: name,
          contact_person: person,
          contact_phone: phone,
          admin_username,
          admin_password,
        });
        this.result = data;
        this.form = {
          enterprise_name: "",
          contact_person: "",
          contact_phone: "",
          admin_username: "",
          admin_password: "",
        };
        uni.showToast({ title: "企业注册成功", icon: "success" });
      } catch (err) {
        this.error = (err && err.message) || "企业注册失败";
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
