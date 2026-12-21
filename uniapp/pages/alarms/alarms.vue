<template>
  <view class="container">
    <view class="card">
      <picker :range="status_options" @change="on_status">
        <view class="field">状态：{{ status_label }}</view>
      </picker>
      <button class="btn-primary" @click="load">查询</button>
    </view>

    <view v-for="item in list" :key="item.id" class="card">
      <view class="row">
        <text class="row-label">批次</text>
        <text>{{ item.batch_no }}</text>
      </view>
      <view class="row">
        <text class="row-label">类型</text>
        <text>{{ alarm_type_text(item.alarm_type) }}</text>
      </view>
      <view class="row">
        <text class="row-label">触发值 / 阈值</text>
        <text>{{ item.trigger_value }} / {{ item.threshold }}</text>
      </view>
      <view class="row">
        <text class="row-label">状态</text>
        <text :class="['badge', alarm_status_class(item.status)]">
          {{ alarm_status_text(item.status) }}
        </text>
      </view>
    </view>

    <view v-if="!list.length" class="empty">暂无数据</view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import {
  alarm_status_class,
  alarm_status_text,
  alarm_type_text,
} from "@/utils/format.js";

export default {
  data() {
    return {
      status: "",
      status_index: 0,
      status_options: ["全部", "未处理", "已确认"],
      status_values: ["", "pending", "confirmed"],
      list: [],
    };
  },
  computed: {
    status_label() {
      return this.status_options[this.status_index];
    },
  },
  onShow() {
    this.load();
  },
  methods: {
    alarm_status_text,
    alarm_status_class,
    alarm_type_text,
    on_status(event) {
      this.status_index = Number(event.detail.value);
      this.status = this.status_values[this.status_index];
    },
    async load() {
      try {
        const data = await api.get("/alarms", {
          status: this.status,
          page: 1,
          page_size: 20,
        });
        this.list = data.list || [];
      } catch (err) {
        uni.showToast({ title: (err && err.message) || "加载失败", icon: "none" });
      }
    },
  },
};
</script>

<style scoped>
.field {
  border: 1rpx solid #dfe4ec;
  border-radius: 10rpx;
  padding: 18rpx;
  margin-bottom: 16rpx;
}
</style>
