<template>
  <view class="container">
    <view class="card">
      <input v-model="keyword" class="field" placeholder="按批次编号查询（可空）" />
      <button class="btn-primary" @click="load(1)">查询</button>
    </view>

    <view v-for="item in list" :key="item.id" class="card">
      <view class="row">
        <text class="row-label">批次编号</text>
        <text>{{ item.batch_no }}</text>
      </view>
      <view class="row">
        <text class="row-label">品名</text>
        <text>{{ item.product_name }}</text>
      </view>
      <view class="row">
        <text class="row-label">状态</text>
        <text :class="['badge', batch_status_class(item.status)]">
          {{ batch_status_text(item.status) }}
        </text>
      </view>
      <view class="actions">
        <button size="mini" @click="go_monitor(item.batch_no)">温湿度</button>
        <button size="mini" @click="go_trace(item.batch_no)">溯源</button>
      </view>
    </view>

    <view v-if="!list.length" class="empty">暂无数据</view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import { batch_status_class, batch_status_text } from "@/utils/format.js";

export default {
  data() {
    return { keyword: "", list: [] };
  },
  onShow() {
    this.load(1);
  },
  methods: {
    batch_status_text,
    batch_status_class,
    async load(page) {
      try {
        const data = await api.get("/batches", {
          page,
          page_size: 20,
          batch_no: this.keyword,
        });
        this.list = data.list || [];
      } catch (err) {
        uni.showToast({ title: (err && err.message) || "加载失败", icon: "none" });
      }
    },
    go_monitor(batch_no) {
      uni.navigateTo({
        url: "/pages/monitor/monitor?batch_no=" + encodeURIComponent(batch_no),
      });
    },
    go_trace(batch_no) {
      uni.navigateTo({
        url: "/pages/trace/trace?batch_no=" + encodeURIComponent(batch_no),
      });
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

.actions {
  display: flex;
  gap: 16rpx;
  margin-top: 16rpx;
}
</style>
