<template>
  <view class="container">
    <view class="tabs">
      <view :class="['tab', tab === 'accounts' ? 'tab-active' : '']" @click="switch_tab('accounts')">账号管理</view>
      <view :class="['tab', tab === 'logs' ? 'tab-active' : '']" @click="switch_tab('logs')">操作日志</view>
    </view>

    <view v-if="tab === 'accounts'">
      <view class="card">
        <view class="card-title">新增账号</view>
        <input v-model="form.username" class="field" placeholder="账号" />
        <input v-model="form.password" class="field" password placeholder="密码（8~64 位）" />
        <picker :range="role_options" @change="on_role">
          <view class="field">角色：{{ role_text(form.role) }}</view>
        </picker>
        <button class="btn-primary" @click="create_account">新增账号</button>
      </view>

      <view class="card">
        <view class="card-title">账号筛选</view>
        <picker :range="filter_role_labels" @change="on_filter_role"><view class="field">角色：{{ filter_role_labels[filter_role_index] }}</view></picker>
        <picker :range="filter_status_labels" @change="on_filter_status"><view class="field">状态：{{ filter_status_labels[filter_status_index] }}</view></picker>
        <button class="btn-primary" @click="load(1)">查询</button>
      </view>

      <view class="card">
        <view class="card-title">账号列表（{{ total }}）</view>
        <view v-for="row in list" :key="row.id" class="item">
          <view class="row"><text class="row-label">账号</text><text>{{ row.username }}</text></view>
          <view class="row"><text class="row-label">角色</text><text>{{ role_text(row.role) }}</text></view>
          <view class="row"><text class="row-label">状态</text><text :class="['badge', row.status === 1 ? 'badge-success' : 'badge-muted']">{{ row.status === 1 ? "启用" : "禁用" }}</text></view>
          <view class="row"><text class="row-label">创建时间</text><text>{{ fmt(row.created_at) }}</text></view>
          <view class="actions-row">
            <button size="mini" @click="toggle_status(row)">{{ row.status === 1 ? "禁用" : "启用" }}</button>
            <button v-if="row.username !== current_username" size="mini" @click="change_role(row)">改角色</button>
            <button size="mini" @click="reset_password(row)">重置密码</button>
          </view>
        </view>
        <view v-if="!list.length" class="empty">暂无数据</view>
        <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
      </view>
    </view>

    <view v-else>
      <view class="card">
        <view class="card-title">日志筛选</view>
        <input v-model="log_query.operator" class="field" placeholder="操作人（可空）" />
        <input v-model="log_query.operation_type" class="field" placeholder="类型（可空，如 login）" />
        <input v-model="log_query.keyword" class="field" placeholder="内容关键字（可空）" />
        <button class="btn-primary" @click="load_logs(1)">查询日志</button>
      </view>
      <view class="card">
        <view class="card-title">操作日志（{{ log_total }}）</view>
        <view v-for="row in logs" :key="row.id" class="item">
          <view class="row"><text class="row-label">操作人</text><text>{{ row.operator }}</text></view>
          <view class="row"><text class="row-label">时间</text><text>{{ fmt(row.created_at) }}</text></view>
          <view class="row"><text class="row-label">类型</text><text>{{ row.operation_type }}</text></view>
          <view class="row"><text class="row-label">内容</text><text>{{ row.content }}</text></view>
          <view class="row"><text class="row-label">IP</text><text>{{ row.ip }}</text></view>
        </view>
        <view v-if="!logs.length" class="empty">暂无日志</view>
        <view class="pager"><button size="mini" :disabled="log_page <= 1" @click="load_logs(log_page - 1)">上一页</button><text>第 {{ log_page }} 页</text><button size="mini" :disabled="log_page * size >= log_total" @click="load_logs(log_page + 1)">下一页</button></view>
      </view>
    </view>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { confirm_box, err_toast, toast, prompt_box, format_datetime } from "@/utils/ui.js";

const ROLE_VALUES = ["admin", "operator", "inspector"];
const ROLE_TEXT = { admin: "系统管理员", operator: "仓库操作员", inspector: "质检员" };
const FILTER_ROLE_VALUES = ["", "admin", "operator", "inspector"];
const FILTER_ROLE_LABELS = ["全部", "系统管理员", "仓库操作员", "质检员"];
const FILTER_STATUS_VALUES = ["", "1", "0"];
const FILTER_STATUS_LABELS = ["全部", "启用", "禁用"];

export default {
  data() {
    const user = get_user() || {};
    return {
      tab: "accounts",
      current_username: user.username || "",
      size: 10,
      page: 1,
      total: 0,
      list: [],
      filter_role_index: 0,
      filter_role_labels: FILTER_ROLE_LABELS,
      filter_status_index: 0,
      filter_status_labels: FILTER_STATUS_LABELS,
      account_filter: { role: "", status: "" },
      log_page: 1,
      log_total: 0,
      logs: [],
      log_query: { operator: "", operation_type: "", keyword: "" },
      role_options: ROLE_VALUES.map((r) => ROLE_TEXT[r]),
      form: { username: "", password: "", role: "operator" },
    };
  },
  onLoad(query) {
    if (query && query.tab === "logs") {
      this.tab = "logs";
      if (query.keyword) {
        this.log_query.keyword = decodeURIComponent(query.keyword);
      }
    }
  },
  onShow() {
    if (this.tab === "logs") {
      this.load_logs(1);
    } else {
      this.load(1);
    }
  },
  methods: {
    fmt: format_datetime,
    role_text(role) {
      return ROLE_TEXT[role] || role || "-";
    },
    on_role(e) {
      this.form.role = ROLE_VALUES[Number(e.detail.value)];
    },
    on_filter_role(e) {
      this.filter_role_index = Number(e.detail.value);
      this.account_filter.role = FILTER_ROLE_VALUES[this.filter_role_index];
    },
    on_filter_status(e) {
      this.filter_status_index = Number(e.detail.value);
      this.account_filter.status = FILTER_STATUS_VALUES[this.filter_status_index];
    },
    switch_tab(name) {
      this.tab = name;
      if (name === "logs") {
        this.load_logs(1);
      } else {
        this.load(1);
      }
    },
    async load(page) {
      this.page = page;
      const q = { page, page_size: this.size };
      if (this.account_filter.role) q.role = this.account_filter.role;
      if (this.account_filter.status !== "") q.status = this.account_filter.status;
      try {
        const data = await api.get("/accounts", q);
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "账号列表加载失败");
      }
    },
    async load_logs(page) {
      this.log_page = page;
      const q = { page, page_size: this.size };
      if (this.log_query.operator) q.operator = this.log_query.operator;
      if (this.log_query.operation_type) q.operation_type = this.log_query.operation_type;
      if (this.log_query.keyword) q.keyword = this.log_query.keyword;
      try {
        const data = await api.get("/logs", q);
        this.logs = data.list || [];
        this.log_total = data.total || 0;
      } catch (err) {
        err_toast(err, "日志加载失败");
      }
    },
    async create_account() {
      const username = String(this.form.username || "").trim();
      const password = this.form.password || "";
      if (!username || !password) {
        toast("账号与密码必填");
        return;
      }
      if (password.length < 8) {
        toast("密码不少于 8 位");
        return;
      }
      try {
        await api.post("/accounts", { username, password, role: this.form.role });
        toast("新增成功", "success");
        this.form.username = "";
        this.form.password = "";
        this.load(1);
      } catch (err) {
        err_toast(err, "新增失败");
      }
    },
    async toggle_status(row) {
      const ok = await confirm_box("切换账号状态", "确认切换该账号状态？");
      if (!ok) return;
      try {
        await api.put("/accounts/" + row.id, { status: row.status === 1 ? 0 : 1 });
        toast("状态已更新", "success");
        this.load(this.page);
      } catch (err) {
        err_toast(err, "更新失败");
      }
    },
    change_role(row) {
      uni.showActionSheet({
        itemList: ROLE_VALUES.map((r) => ROLE_TEXT[r]),
        success: async (res) => {
          const picked = ROLE_VALUES[res.tapIndex];
          if (!picked || picked === row.role) return;
          try {
            await api.put("/accounts/" + row.id, { role: picked });
            toast("角色已更新", "success");
            this.load(this.page);
          } catch (err) {
            err_toast(err, "改角色失败");
          }
        },
      });
    },
    async reset_password(row) {
      const pwd = await prompt_box("重置 " + row.username + " 密码", "新密码（8~64 位）");
      if (pwd === null) return;
      if (pwd.length < 8) {
        toast("密码不少于 8 位");
        return;
      }
      try {
        await api.post("/accounts/" + row.id + "/reset-password", { new_password: pwd });
        toast("密码已重置", "success");
      } catch (err) {
        err_toast(err, "重置失败");
      }
    },
  },
};
</script>
