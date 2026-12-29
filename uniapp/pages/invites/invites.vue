<template>
  <view class="container">
    <view class="card">
      <view class="card-title">企业信息</view>
      <view class="row"><text class="row-label">企业名称</text><text>{{ info.name || "-" }}</text></view>
      <view class="row"><text class="row-label">联系人</text><text>{{ info.contact_person || "-" }}</text></view>
      <view class="row"><text class="row-label">联系电话</text><text>{{ info.contact_phone || "-" }}</text></view>
    </view>

    <view class="card">
      <view class="card-title">生成邀请码</view>
      <picker :range="role_labels" @change="on_role"><view class="field">目标角色：{{ role_labels[role_index] }}</view></picker>
      <input v-model="expires_hours" class="field" type="number" placeholder="有效期小时（默认 24）" />
      <button class="btn-primary" @click="gen_invite">生成邀请码</button>
      <view v-if="created_text" class="created">{{ created_text }}</view>
    </view>

    <view class="card">
      <view class="card-title">邀请码列表</view>
      <view v-for="(row, i) in invites" :key="i" class="item">
        <view class="row"><text class="row-label">邀请码</text><text>{{ row.invite_code }}</text></view>
        <view class="row"><text class="row-label">目标角色 / 状态</text><text>{{ role_text(row.target_role) }} / {{ row.consumed ? "已使用" : "未使用" }}</text></view>
        <view class="row"><text class="row-label">过期时间</text><text>{{ fmt(row.expires_at) }}</text></view>
        <view class="row"><text class="row-label">使用人</text><text>{{ row.consumed_by || "-" }}</text></view>
        <view class="row"><text class="row-label">生成人 / 创建时间</text><text>{{ row.created_by || "-" }} · {{ fmt(row.created_at) }}</text></view>
      </view>
      <view v-if="!invites.length" class="empty">暂无邀请码</view>
    </view>

    <view class="card">
      <view class="card-title">本企业成员（{{ total }}）</view>
      <input v-model="member_keyword" class="field" placeholder="按账号搜索（可空）" />
      <button class="btn-primary" @click="load_members(1)">搜索</button>
      <view v-for="row in members" :key="row.id" class="item">
        <view class="row"><text class="row-label">账号</text><text>{{ row.username }}</text></view>
        <view class="row"><text class="row-label">角色</text><text>{{ role_text(row.role) }}</text></view>
        <view class="row"><text class="row-label">状态</text><text :class="['badge', row.status === 1 ? 'badge-success' : 'badge-muted']">{{ row.status === 1 ? "启用" : "禁用" }}</text></view>
        <view class="row"><text class="row-label">创建时间</text><text>{{ fmt(row.created_at) }}</text></view>
        <view v-if="can_manage_member(row)" class="actions-row">
          <button size="mini" @click="toggle_member(row)">{{ row.status === 1 ? "禁用" : "启用" }}</button>
          <button size="mini" @click="reset_member(row)">重置密码</button>
          <button v-if="row.role === 'operator' || row.role === 'inspector'" size="mini" @click="change_role(row)">{{ row.role === "operator" ? "转为质检员" : "转为操作员" }}</button>
        </view>
      </view>
      <view v-if="!members.length" class="empty">暂无成员</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load_members(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load_members(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { err_toast, toast, prompt_box, format_datetime } from "@/utils/ui.js";

const ROLE_TEXT = {
  operator: "仓库操作员",
  inspector: "质检员",
  enterprise_admin: "企业管理员",
  enterprise_owner: "企业负责人",
};

export default {
  data() {
    const user = get_user() || {};
    const is_owner = user.role === "enterprise_owner";
    const roles = is_owner ? ["enterprise_admin", "operator", "inspector"] : ["operator", "inspector"];
    return {
      user,
      info: {},
      invites: [],
      members: [],
      created_text: "",
      role_values: roles,
      role_labels: roles.map((r) => ROLE_TEXT[r]),
      role_index: 0,
      expires_hours: "24",
      member_keyword: "",
      page: 1,
      size: 10,
      total: 0,
    };
  },
  onLoad() {
    if (this.user.role !== "enterprise_admin" && this.user.role !== "enterprise_owner") {
      toast("仅企业负责人或企业管理员可访问本页");
      uni.reLaunch({ url: "/pages/dashboard/dashboard" });
    }
  },
  onShow() {
    this.load_info();
    this.load_invites();
    this.load_members(1);
  },
  methods: {
    fmt: format_datetime,
    role_text(role) {
      return ROLE_TEXT[role] || role || "-";
    },
    on_role(e) {
      this.role_index = Number(e.detail.value);
    },
    can_manage_member(row) {
      if (row.role === "enterprise_owner") return false;
      if (this.user.role === "enterprise_owner") return true;
      if (this.user.role === "enterprise_admin") {
        return row.role === "operator" || row.role === "inspector";
      }
      return false;
    },
    async load_info() {
      try {
        this.info = await api.get("/enterprise/info");
      } catch (err) {
        err_toast(err, "企业信息加载失败");
      }
    },
    async load_invites() {
      try {
        this.invites = (await api.get("/enterprise/invites")) || [];
      } catch (err) {
        err_toast(err, "邀请码加载失败");
      }
    },
    async load_members(page) {
      this.page = page;
      const q = { page, page_size: this.size };
      if (this.member_keyword) q.username = this.member_keyword;
      try {
        const data = await api.get("/enterprise/members", q);
        this.members = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "成员加载失败");
      }
    },
    async gen_invite() {
      const payload = {
        target_role: this.role_values[this.role_index],
        expires_hours: Number(this.expires_hours || 24),
      };
      try {
        const data = await api.post("/enterprise/invites", payload);
        this.created_text =
          "邀请码已生成：" + (data.invite_code || "") +
          "（" + this.role_text(data.target_role) + "，过期时间 " +
          this.fmt(data.expires_at) + "，一次性使用）";
        toast("生成成功", "success");
        this.load_invites();
      } catch (err) {
        err_toast(err, "生成失败");
      }
    },
    async toggle_member(row) {
      try {
        await api.put("/enterprise/members/" + row.id, { status: row.status === 1 ? 0 : 1 });
        toast("成员状态已更新", "success");
        this.load_members(this.page);
      } catch (err) {
        err_toast(err, "操作失败");
      }
    },
    async reset_member(row) {
      const pwd = await prompt_box("为成员 " + row.username + " 设置新密码", "新密码（8~64 位）");
      if (pwd === null) return;
      if (pwd.length < 8) {
        toast("密码不少于 8 位");
        return;
      }
      try {
        await api.post("/enterprise/members/" + row.id + "/reset-password", { new_password: pwd });
        toast("密码已重置", "success");
      } catch (err) {
        err_toast(err, "重置密码失败");
      }
    },
    async change_role(row) {
      const next = row.role === "operator" ? "inspector" : "operator";
      try {
        await api.put("/enterprise/members/" + row.id, { role: next });
        toast("成员角色已更新", "success");
        this.load_members(this.page);
      } catch (err) {
        err_toast(err, "角色修改失败");
      }
    },
  },
};
</script>

<style scoped>
.created { color: #2b7a3d; font-size: 26rpx; margin-top: 12rpx; word-break: break-all; }
</style>
