<template>
  <view class="container">
    <view v-if="can_edit" class="card">
      <view class="card-title">新增运输路线</view>
      <input v-model="form.batch_no" class="field" placeholder="批次编号" />
      <input v-model="form.origin" class="field" placeholder="起点" />
      <input v-model="form.destination" class="field" placeholder="终点" />
      <input v-model="form.waypoints" class="field" placeholder="途经点（可空）" />
      <input v-model="form.planned_departure" class="field" placeholder="计划出发时间（可空，如 2026-12-29 10:00:00）" />
      <input v-model="form.planned_arrival" class="field" placeholder="计划到达时间（可空）" />
      <input v-model="form.remark" class="field" placeholder="备注（可空）" />
      <button class="btn-primary" @click="create_route">新增路线</button>
    </view>

    <view class="card">
      <view class="card-title">路线筛选</view>
      <input v-model="filters.batch_no" class="field" placeholder="批次编号（可空）" />
      <picker :range="filter_status_labels" @change="on_filter_status"><view class="field">状态：{{ filter_status_labels[filter_status_index] }}</view></picker>
      <button class="btn-primary" @click="load(1)">查询</button>
    </view>

    <view class="card">
      <view class="card-title">路线列表（{{ total }}）</view>
      <view v-for="row in list" :key="row.id" class="item">
        <view class="row"><text class="row-label">批次</text><text>{{ row.batch_no }}</text></view>
        <view class="row"><text class="row-label">起止</text><text>{{ row.origin }} → {{ row.destination }}</text></view>
        <view class="row"><text class="row-label">途经点</text><text>{{ row.waypoints || "-" }}</text></view>
        <view class="row"><text class="row-label">状态</text><text>{{ status_text(row.status) }}</text></view>
        <view class="row"><text class="row-label">创建人</text><text>{{ row.created_by || "-" }}</text></view>
        <view v-if="can_edit" class="actions-row">
          <picker :range="status_labels" @change="change_status(row, $event)">
            <view class="picker-btn">修改状态</view>
          </picker>
        </view>
      </view>
      <view v-if="!list.length" class="empty">暂无数据</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api, get_user } from "@/utils/request.js";
import { err_toast, toast, status_text } from "@/utils/ui.js";

const STATUS_VALUES = ["planned", "in_progress", "completed"];
const STATUS_LABELS = ["计划", "运输中", "已完成"];
const FILTER_STATUS_VALUES = ["", "planned", "in_progress", "completed"];
const FILTER_STATUS_LABELS = ["全部", "计划", "运输中", "已完成"];

export default {
  data() {
    const user = get_user() || {};
    const role = user.role;
    return {
      page: 1,
      size: 10,
      total: 0,
      list: [],
      filters: { batch_no: "", status: "" },
      filter_status_index: 0,
      filter_status_labels: FILTER_STATUS_LABELS,
      status_labels: STATUS_LABELS,
      can_edit: role === "operator" || role === "admin" || role === "enterprise_owner",
      form: {
        batch_no: "",
        origin: "",
        destination: "",
        waypoints: "",
        planned_departure: "",
        planned_arrival: "",
        remark: "",
      },
    };
  },
  onShow() {
    this.load(1);
  },
  methods: {
    status_text,
    on_filter_status(e) {
      this.filter_status_index = Number(e.detail.value);
      this.filters.status = FILTER_STATUS_VALUES[this.filter_status_index];
    },
    async load(page) {
      this.page = page;
      const q = { page, page_size: this.size };
      if (this.filters.batch_no) q.batch_no = this.filters.batch_no;
      if (this.filters.status) q.status = this.filters.status;
      try {
        const data = await api.get("/routes", q);
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "路线加载失败");
      }
    },
    async create_route() {
      const payload = {
        batch_no: String(this.form.batch_no || "").trim(),
        origin: String(this.form.origin || "").trim(),
        destination: String(this.form.destination || "").trim(),
        waypoints: String(this.form.waypoints || "").trim(),
        planned_departure: this.form.planned_departure || "",
        planned_arrival: this.form.planned_arrival || "",
        remark: String(this.form.remark || "").trim(),
      };
      if (!payload.batch_no || !payload.origin || !payload.destination) {
        toast("批次编号、起点、终点必填");
        return;
      }
      try {
        await api.post("/routes", payload);
        toast("新增成功", "success");
        this.form = {
          batch_no: "",
          origin: "",
          destination: "",
          waypoints: "",
          planned_departure: "",
          planned_arrival: "",
          remark: "",
        };
        this.load(1);
      } catch (err) {
        err_toast(err, "新增失败");
      }
    },
    async change_status(row, e) {
      const idx = Number(e.detail.value);
      const status = STATUS_VALUES[idx];
      if (!status) return;
      try {
        await api.put("/routes/" + row.id + "/status", { status });
        toast("状态已更新", "success");
        this.load(this.page);
      } catch (err) {
        err_toast(err, "更新失败");
      }
    },
  },
};
</script>

<style scoped>
.picker-btn {
  padding: 0 24rpx;
  height: 52rpx;
  line-height: 52rpx;
  font-size: 24rpx;
  color: #1f6feb;
  border: 1rpx solid #1f6feb;
  border-radius: 8rpx;
  background: #ffffff;
}
</style>
