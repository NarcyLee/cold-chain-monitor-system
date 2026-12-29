<template>
  <view class="container">
    <view class="card">
      <view class="card-title">账号与企业信息</view>
      <view class="row">
        <text class="row-label">账号</text>
        <text>{{ profile.username || "-" }}</text>
      </view>
      <view class="row">
        <text class="row-label">角色</text>
        <text>{{ role_label(profile.role) }}</text>
      </view>
      <view class="row">
        <text class="row-label">昵称</text>
        <text>{{ profile.nickname || "-" }}</text>
      </view>
      <view class="row">
        <text class="row-label">所属企业</text>
        <text>{{ profile.enterprise_name || "未归属企业（历史存量账号）" }}</text>
      </view>
      <view class="row">
        <text class="row-label">企业 ID</text>
        <text>{{ profile.enterprise_id || "无" }}</text>
      </view>
      <view v-if="profile.has_enterprise === false" class="legacy-tip">
        当前为历史存量账号，未归属任何企业，享有原有全量数据视图。
      </view>
      <view class="field-label">修改昵称</view>
      <input v-model="nickname" class="field" maxlength="64" placeholder="请输入昵称" />
      <button class="btn-mini" @click="save_nickname">保存昵称</button>
      <view class="avatar-row">
        <button class="btn-mini" @click="choose_avatar">上传头像</button>
        <image v-if="avatar_src" class="avatar-thumb" :src="avatar_src" mode="aspectFill"></image>
      </view>
    </view>

    <view class="card">
      <view class="card-title">绑定手机号</view>
      <view class="row">
        <text class="row-label">当前手机号</text>
        <text>{{ profile.phone || "未绑定" }}</text>
      </view>
      <view class="tip">绑定后可使用「手机号 + 验证码」登录或找回密码；手机号全局唯一。课设模拟验证码将直接显示。</view>
      <view class="field-label">手机号</view>
      <input v-model="phone" class="field" type="tel" maxlength="11" placeholder="请输入 11 位手机号" />
      <view class="field-label">验证码</view>
      <view class="code-row">
        <input v-model="code" class="field code-input" maxlength="6" placeholder="6 位模拟验证码" />
        <button class="btn-code" :disabled="sending" @click="send_code">
          {{ sending ? "发送中" : "获取验证码" }}
        </button>
      </view>
      <view v-if="sms_hint" class="sms-hint">{{ sms_hint }}</view>
      <button class="btn-primary" :disabled="binding" @click="bind_phone">
        {{ binding ? "绑定中..." : "绑定手机号" }}
      </button>
    </view>

  </view>
</template>

<script>
import { api, set_session, get_token, get_base_url } from "@/utils/request.js";
import { role_label } from "@/utils/menu.js";

export default {
  data() {
    return {
      profile: {},
      nickname: "",
      phone: "",
      code: "",
      sms_hint: "",
      sending: false,
      binding: false,
    };
  },
  computed: {
    // 后端 avatar_url 为站内相对路径（如 /uploads/avatars/xxx.jpg），
    // 移动端页面源与后端不同源，需拼接内置服务地址才能正常加载头像。
    avatar_src() {
      const url = this.profile.avatar_url;
      if (!url) {
        return "";
      }
      if (/^https?:\/\//.test(url)) {
        return url;
      }
      return get_base_url() + url;
    },
  },
  onShow() {
    this.load();
  },
  methods: {
    role_label,
    async load() {
      try {
        this.profile = await api.get("/profile");
        this.phone = this.profile.phone || "";
        this.nickname = this.profile.nickname || "";
      } catch (err) {
        uni.showToast({ title: (err && err.message) || "资料加载失败", icon: "none" });
      }
    },
    async save_nickname() {
      const name = String(this.nickname || "").trim();
      if (!name) { uni.showToast({ title: "请输入昵称", icon: "none" }); return; }
      try {
        this.profile = await api.put("/profile", { nickname: name });
        uni.showToast({ title: "昵称已更新", icon: "success" });
      } catch (err) {
        uni.showToast({ title: (err && err.message) || "更新失败", icon: "none" });
      }
    },
    choose_avatar() {
      uni.chooseImage({
        count: 1,
        success: (res) => {
          const path = res.tempFilePaths && res.tempFilePaths[0];
          if (!path) return;
          this.profile = Object.assign({}, this.profile);
          uni.showToast({ title: "已选择头像，上传中...", icon: "none" });
          api.upload("/profile/avatar", path, {}, "file").then((data) => {
            this.profile = data;
            uni.showToast({ title: "头像上传成功", icon: "success" });
          }).catch((err) => {
            uni.showToast({ title: (err && err.message) || "上传失败", icon: "none" });
          });
        },
      });
    },
    async send_code() {
      const p = String(this.phone || "").trim();
      if (!/^1[3-9][0-9]{9}$/.test(p)) {
        uni.showToast({ title: "请输入正确的 11 位手机号", icon: "none" });
        return;
      }
      this.sending = true;
      try {
        const data = await api.post("/auth/sms-code", { phone: p, scene: "bind_phone" });
        this.sms_hint = "模拟验证码（课设演示）：" + data.dev_code;
        this.code = data.dev_code || "";
      } catch (err) {
        uni.showToast({ title: (err && err.message) || "验证码发送失败", icon: "none" });
      } finally {
        this.sending = false;
      }
    },
    async bind_phone() {
      const p = String(this.phone || "").trim();
      const c = String(this.code || "").trim();
      if (!/^1[3-9][0-9]{9}$/.test(p) || !/^[0-9]{6}$/.test(c)) {
        uni.showToast({ title: "请输入手机号与 6 位验证码", icon: "none" });
        return;
      }
      this.binding = true;
      try {
        const data = await api.post("/profile/phone", { phone: p, code: c });
        this.profile = data;
        this.sms_hint = "";
        // 同步本地会话中的手机号 et al，保持角色等信息一致
        if (get_token()) {
          set_session(get_token(), Object.assign({}, this.profile));
        }
        uni.showToast({ title: "手机号绑定成功", icon: "success" });
      } catch (err) {
        uni.showToast({ title: (err && err.message) || "绑定失败", icon: "none" });
      } finally {
        this.binding = false;
      }
    },
  },
};
</script>

<style scoped>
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

.tip {
  color: #8a94a6;
  font-size: 24rpx;
  line-height: 1.5;
  margin: 12rpx 0 20rpx;
}

.legacy-tip {
  margin-top: 12rpx;
  background: #eef5ff;
  color: #365a8a;
  border-radius: 8rpx;
  padding: 12rpx 16rpx;
  font-size: 24rpx;
}

.field-label {
  margin: 16rpx 0 8rpx;
  color: #4a5568;
  font-size: 26rpx;
}

.avatar-row {
  display: flex;
  align-items: center;
  gap: 16rpx;
  margin-top: 16rpx;
}

.avatar-thumb {
  width: 72rpx;
  height: 72rpx;
  border-radius: 50%;
}

.notice {
  background: #f5f7fa;
  color: #6b7688;
  border-radius: 10rpx;
  padding: 16rpx 20rpx;
  font-size: 24rpx;
  line-height: 1.5;
}
</style>
