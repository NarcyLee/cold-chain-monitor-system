<template>
  <view class="container">
    <view class="card">
      <view class="card-title">告警筛选</view>
      <input v-model="query.batch_no" class="field" placeholder="批次编号（可空）" />
      <picker :range="status_options" @change="on_status"><view class="field">状态：{{ status_label }}</view></picker>
      <picker :range="type_options" @change="on_type"><view class="field">类型：{{ type_label }}</view></picker>
      <button class="btn-primary" @click="load(1)">查询</button>
    </view>

    <view class="card">
      <view class="card-title">告警列表（{{ total }}）</view>
      <view v-for="row in list" :key="row.id" class="item">
        <view class="row"><text class="row-label">批次</text><text>{{ row.batch_no }}</text></view>
        <view class="row"><text class="row-label">类型</text><text>{{ row.alarm_type === "temp" ? "温度" : "湿度" }}</text></view>
        <view class="row"><text class="row-label">触发值 / 阈值</text><text>{{ row.trigger_value }} / {{ row.threshold }}</text></view>
        <view class="row"><text class="row-label">状态</text><text :class="['badge', row.status === 'pending' ? 'badge-danger' : 'badge-success']">{{ status_text(row.status) }}</text></view>
        <view class="row"><text class="row-label">触发时间</text><text>{{ fmt(row.triggered_at) }}</text></view>
        <view class="row"><text class="row-label">确认人</text><text>{{ row.confirmed_by || "-" }}</text></view>
        <view class="actions-row">
          <button size="mini" @click="go_trace(row.batch_no)">溯源</button>
          <button v-if="can_confirm && row.status === 'pending'" size="mini" @click="confirm_alarm(row)">确认</button>
        </view>
      </view>
      <view v-if="!list.length" class="empty">暂无告警</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页 / 共 {{ total }} 条</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { err_toast, toast, format_datetime, status_text } from "@/utils/ui.js";
import { role_allows } from "@/utils/menu.js";

export default {
  data() {
    const user = get_user() || {};
    return {
      page: 1,
      size: 10,
      total: 0,
      list: [],
      query: { batch_no: "", status: "", alarm_type: "" },
      status_options: ["", "pending", "confirmed"],
      status_labels: ["全部", "未处理", "已确认"],
      status_index: 0,
      type_options: ["", "temp", "humidity"],
      type_labels: ["全部", "温度", "湿度"],
      type_index: 0,
      can_confirm: role_allows(user.role, "operator,admin"),
    };
  },
  computed: {
    status_label() {
      return this.status_labels[this.status_index] || "全部";
    },
    type_label() {
      return this.type_labels[this.type_index] || "全部";
    },
  },
  onShow() {
    this.load(1);
  },
  methods: {
    fmt: format_datetime,
    status_text,
    on_status(e) {
      this.status_index = Number(e.detail.value);
      this.query.status = this.status_options[this.status_index];
    },
    on_type(e) {
      this.type_index = Number(e.detail.value);
      this.query.alarm_type = this.type_options[this.type_index];
    },
    async load(page) {
      this.page = page;
      const q = Object.assign({ page, page_size: this.size }, this.query);
      Object.keys(q).forEach((k) => {
        if (!q[k]) delete q[k];
      });
      try {
        const data = await api.get("/alarms", q);
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "告警加载失败");
      }
    },
    confirm_alarm(row) {
      uni.showModal({
        title: "确认告警 #" + row.id,
        editable: true,
        placeholderText: "告警处理备注（可选，最多 200 字）",
        confirmText: "确认处理",
        success: async (res) => {
          if (!res.confirm) {
            return;
          }
          const remark = String(res.content || "").trim().slice(0, 200);
          try {
            await api.post("/alarms/" + row.id + "/confirm", { remark: remark });
            toast("告警已确认", "success");
            this.load(this.page);
          } catch (err) {
            err_toast(err, "确认失败");
          }
        },
      });
    },
    go_trace(batch_no) {
      uni.navigateTo({ url: "/pages/trace/trace?batch_no=" + encodeURIComponent(batch_no || "") });
    },
  },
};
</script>
