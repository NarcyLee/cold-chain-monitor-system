<template>
  <view class="container">
    <view class="card">
      <view class="card-title">通知统计</view>
      <view class="row"><text class="row-label">未读</text><text>{{ stats.unread || 0 }}</text></view>
      <view class="row"><text class="row-label">告警分类 / 质检分类</text><text>{{ category_count("alarm") }} / {{ category_count("quality") }}</text></view>
      <view class="row"><text class="row-label">高优先级</text><text>{{ priority_count("high") }}</text></view>
      <view class="actions-row">
        <button size="mini" @click="mark_selected">标记所选已读</button>
        <button class="btn-primary" @click="read_all">一键全部已读</button>
      </view>
    </view>

    <view class="card">
      <view class="card-title">通知筛选</view>
      <picker :range="read_labels" @change="on_read"><view class="field">状态：{{ read_labels[read_index] }}</view></picker>
      <picker :range="category_labels" @change="on_category"><view class="field">分类：{{ category_labels[category_index] }}</view></picker>
      <picker :range="priority_labels" @change="on_priority"><view class="field">优先级：{{ priority_labels[priority_index] }}</view></picker>
      <button class="btn-primary" @click="load(1)">查询</button>
    </view>

    <view class="card">
      <view class="card-title">站内通知（{{ total }}）</view>
      <view v-for="row in list" :key="row.id" class="item">
        <view class="row"><text class="row-label">标题</text><text>{{ row.title }}</text></view>
        <view class="row"><text class="row-label">状态 / 分类 / 优先级</text><text>{{ row.is_read ? "已读" : "未读" }} / {{ category_text(row.category) }} / {{ priority_text(row.priority) }}</text></view>
        <view class="row"><text class="row-label">内容</text><text>{{ row.content }}</text></view>
        <view class="row"><text class="row-label">批次</text><text>{{ row.batch_no || "-" }}</text></view>
        <view class="row"><text class="row-label">创建 / 已读时间</text><text>{{ fmt(row.created_at) }} / {{ fmt(row.read_at) }}</text></view>
        <view v-if="!row.is_read" class="actions-row">
          <button size="mini" @click="toggle_select(row)">{{ is_selected(row.id) ? "取消选择" : "选择" }}</button>
          <button size="mini" @click="read_one(row)">标记已读</button>
        </view>
      </view>
      <view v-if="!list.length" class="empty">暂无通知</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import { confirm_box, err_toast, toast, format_datetime } from "@/utils/ui.js";

const READ_VALUES = ["", "0", "1"];
const READ_LABELS = ["全部", "未读", "已读"];
const CATEGORY_VALUES = ["", "alarm", "quality", "system"];
const CATEGORY_LABELS = ["全部", "告警", "质检", "系统"];
const CATEGORY_TEXT = { alarm: "告警", quality: "质检", system: "系统" };
const PRIORITY_VALUES = ["", "high", "normal", "low"];
const PRIORITY_LABELS = ["全部", "高", "中", "低"];
const PRIORITY_TEXT = { high: "高", normal: "中", low: "低" };

export default {
  data() {
    return {
      stats: {},
      page: 1,
      size: 10,
      total: 0,
      list: [],
      selected: [],
      query: { is_read: "", category: "", priority: "" },
      read_values: READ_VALUES,
      read_labels: READ_LABELS,
      read_index: 0,
      category_values: CATEGORY_VALUES,
      category_labels: CATEGORY_LABELS,
      category_index: 0,
      priority_values: PRIORITY_VALUES,
      priority_labels: PRIORITY_LABELS,
      priority_index: 0,
    };
  },
  onShow() {
    this.load_stats();
    this.load(1);
  },
  methods: {
    fmt: format_datetime,
    category_text(value) {
      return CATEGORY_TEXT[value] || value || "-";
    },
    priority_text(value) {
      return PRIORITY_TEXT[value] || value || "-";
    },
    category_count(name) {
      const hit = (this.stats.by_category || []).filter((x) => x.category === name)[0];
      return hit ? hit.count : 0;
    },
    priority_count(name) {
      const hit = (this.stats.by_priority || []).filter((x) => x.priority === name)[0];
      return hit ? hit.count : 0;
    },
    on_read(e) {
      this.read_index = Number(e.detail.value);
      this.query.is_read = READ_VALUES[this.read_index];
    },
    on_category(e) {
      this.category_index = Number(e.detail.value);
      this.query.category = CATEGORY_VALUES[this.category_index];
    },
    on_priority(e) {
      this.priority_index = Number(e.detail.value);
      this.query.priority = PRIORITY_VALUES[this.priority_index];
    },
    is_selected(id) {
      return this.selected.indexOf(id) !== -1;
    },
    toggle_select(row) {
      const idx = this.selected.indexOf(row.id);
      if (idx === -1) {
        this.selected.push(row.id);
      } else {
        this.selected.splice(idx, 1);
      }
    },
    async load_stats() {
      try {
        this.stats = await api.get("/notifications/stats");
      } catch (err) {
        err_toast(err, "统计加载失败");
      }
    },
    async load(page) {
      this.page = page;
      const q = { page, page_size: this.size };
      if (this.query.is_read !== "") q.is_read = this.query.is_read;
      if (this.query.category) q.category = this.query.category;
      if (this.query.priority) q.priority = this.query.priority;
      try {
        const data = await api.get("/notifications/v2", q);
        this.list = data.list || [];
        this.total = data.total || 0;
        this.selected = [];
      } catch (err) {
        err_toast(err, "通知加载失败");
      }
    },
    async read_one(row) {
      try {
        await api.put("/notifications/" + row.id + "/read", {});
        toast("已标记为已读", "success");
        this.load_stats();
        this.load(this.page);
      } catch (err) {
        err_toast(err, "标记失败");
      }
    },
    async mark_selected() {
      if (!this.selected.length) {
        toast("请先选择未读通知");
        return;
      }
      try {
        const data = await api.put("/notifications/read", { ids: this.selected });
        toast("已标记 " + ((data && data.updated) || 0) + " 条通知", "success");
        this.load_stats();
        this.load(this.page);
      } catch (err) {
        err_toast(err, "批量标记失败");
      }
    },
    async read_all() {
      const ok = await confirm_box("一键全部已读", "确认将本人全部未读通知标记为已读？");
      if (!ok) return;
      try {
        const data = await api.put("/notifications/read-all", {});
        toast("已全部标记，共 " + ((data && data.updated) || 0) + " 条", "success");
        this.load_stats();
        this.load(1);
      } catch (err) {
        err_toast(err, "一键已读失败");
      }
    },
  },
};
</script>
