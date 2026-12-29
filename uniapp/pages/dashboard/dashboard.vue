<template>
  <view class="container">
    <view class="card">
      <view class="card-title">状态分布（批次总数 {{ summary.total || 0 }}）</view>
      <view v-for="item in summary.items || []" :key="item.status" class="row">
        <text class="row-label">{{ status_text(item.status) }}</text>
        <text>{{ item.count }}</text>
      </view>
      <view v-if="!(summary.items || []).length" class="empty">暂无状态数据</view>
    </view>

    <view class="card">
      <view class="card-title">批次筛选</view>
      <input v-model="query.batch_no" class="field" placeholder="批次编号（可空）" />
      <input v-model="query.product_name" class="field" placeholder="品名（可空）" />
      <picker :range="status_labels" @change="on_status">
        <view class="field">状态：{{ status_labels[status_index] }}</view>
      </picker>
      <input v-model="query.start_time" class="field" placeholder="开始时间（可空，如 2026-12-01 00:00:00）" />
      <input v-model="query.end_time" class="field" placeholder="结束时间（可空）" />
      <button class="btn-primary" @click="load_list(1)">查询</button>
    </view>

    <view class="card">
      <view class="card-title">批次列表（{{ total }}）</view>
      <view v-for="row in list" :key="row.id" class="item">
        <view class="row"><text class="row-label">批次编号</text><text>{{ row.batch_no }}</text></view>
        <view class="row"><text class="row-label">品名</text><text>{{ row.product_name }}</text></view>
        <view class="row"><text class="row-label">状态</text><text :class="['badge', batch_status_class(row.status)]">{{ batch_status_text(row.status) }}</text></view>
        <view class="row"><text class="row-label">创建人</text><text>{{ row.created_by }}</text></view>
        <view class="row"><text class="row-label">创建时间</text><text>{{ fmt(row.created_at) }}</text></view>
        <view class="actions-row">
          <button size="mini" @click="timeline(row.batch_no)">时间线</button>
          <button size="mini" @click="go_trace(row.batch_no)">溯源</button>
          <button v-if="can_log" size="mini" @click="go_logs(row.batch_no)">操作日志</button>
        </view>
      </view>
      <view v-if="!list.length" class="empty">暂无数据</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load_list(page - 1)">上一页</button><text>第 {{ page }} 页 / 共 {{ total }} 条</text><button size="mini" :disabled="page * size >= total" @click="load_list(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { err_toast, format_datetime, status_text } from "@/utils/ui.js";
import { batch_status_class, batch_status_text } from "@/utils/format.js";
import { role_allows } from "@/utils/menu.js";

const STATUS_VALUES = ["", "new", "in_storage", "in_transit"];
const STATUS_LABELS = ["全部", "新建", "在库", "转运中"];
const EVENT_TYPE_TEXT = { new: "新建", inbound: "入库", outbound: "出库转运" };

export default {
  data() {
    const user = get_user() || {};
    return {
      summary: {},
      page: 1,
      size: 10,
      total: 0,
      list: [],
      status_index: 0,
      status_labels: STATUS_LABELS,
      query: { batch_no: "", product_name: "", status: "", start_time: "", end_time: "" },
      can_log: role_allows(user.role, "admin"),
    };
  },
  onShow() {
    this.load_summary();
    this.load_list(1);
  },
  methods: {
    status_text,
    batch_status_class,
    batch_status_text,
    fmt: format_datetime,
    on_status(e) {
      this.status_index = Number(e.detail.value);
      this.query.status = STATUS_VALUES[this.status_index];
    },
    async load_summary() {
      try {
        this.summary = await api.get("/batches/board/summary");
      } catch (err) {
        err_toast(err, "看板汇总加载失败");
      }
    },
    async load_list(page) {
      this.page = page;
      const q = Object.assign({ page, page_size: this.size }, this.query);
      Object.keys(q).forEach((k) => {
        if (!q[k]) delete q[k];
      });
      try {
        const data = await api.get("/batches/board/list", q);
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "看板列表加载失败");
      }
    },
    async timeline(batch_no) {
      try {
        const data = await api.get("/batches/board/timeline", { batch_no });
        const events = data.events || [];
        const content = events.length
          ? events
              .map((e) => {
                const parts = [
                  (EVENT_TYPE_TEXT[e.type] || e.type || "-") + " → " + batch_status_text(e.status),
                  "时间：" + format_datetime(e.time),
                  "操作人：" + (e.operator || "-"),
                ];
                if (e.location) parts.push("地点：" + e.location);
                if (e.vehicle_id) parts.push("车辆 ID：" + e.vehicle_id);
                return parts.join("\n");
              })
              .join("\n\n")
          : "暂无时间线数据";
        uni.showModal({ title: "状态时间线 · " + batch_no, content, showCancel: false, confirmText: "关闭" });
      } catch (err) {
        err_toast(err, "时间线加载失败");
      }
    },
    go_trace(batch_no) {
      uni.navigateTo({ url: "/pages/trace/trace?batch_no=" + encodeURIComponent(batch_no || "") });
    },
    go_logs(batch_no) {
      uni.navigateTo({ url: "/pages/accounts/accounts?tab=logs&keyword=" + encodeURIComponent(batch_no || "") });
    },
  },
};
</script>
