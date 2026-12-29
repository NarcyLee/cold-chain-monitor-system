<template>
  <view class="container">
    <view class="card">
      <view class="card-title">网关状态</view>
      <view class="row" v-for="item in status_items" :key="item.label"><text class="row-label">{{ item.label }}</text><text>{{ item.value }}</text></view>
    </view>

    <view class="card">
      <view class="card-title">访问日志筛选</view>
      <input v-model="query.ip" class="field" placeholder="IP（可空）" />
      <input v-model="query.status_code" class="field" type="number" placeholder="状态码（可空，如 200）" />
      <button class="btn-primary" @click="load(1)">查询</button>
      <button size="mini" @click="reset_filters">重置</button>
    </view>

    <view class="card">
      <view class="card-title">访问日志（{{ total }}）</view>
      <view v-for="row in list" :key="row.id" class="item">
        <view class="row"><text class="row-label">时间</text><text>{{ fmt(row.created_at) }}</text></view>
        <view class="row"><text class="row-label">追踪 ID</text><text>{{ row.request_id || "-" }}</text></view>
        <view class="row"><text class="row-label">方法 / 路径</text><text>{{ row.method || "-" }} {{ row.path || "-" }}</text></view>
        <view class="row"><text class="row-label">来源 IP</text><text>{{ row.ip || "-" }}</text></view>
        <view class="row"><text class="row-label">状态码 / 耗时</text><text>{{ row.status_code }} / {{ row.cost_ms || 0 }} ms</text></view>
      </view>
      <view v-if="!list.length" class="empty">暂无访问日志（访问日志默认关闭）</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api } from "@/utils/request.js";
import { err_toast, format_datetime } from "@/utils/ui.js";

export default {
  data() {
    return {
      status: {},
      page: 1,
      size: 20,
      total: 0,
      list: [],
      query: { ip: "", status_code: "" },
    };
  },
  computed: {
    status_items() {
      const s = this.status;
      return [
        { label: "网关启用", value: s.enabled ? "开启" : "关闭" },
        { label: "全局限流", value: s.rate_limit_enabled ? "开启" : "关闭" },
        { label: "安全响应头", value: s.security_headers_enabled ? "开启" : "关闭" },
        { label: "访问日志", value: s.access_log_enabled ? "开启" : "关闭" },
        { label: "请求追踪响应头", value: s.request_id_header || "-" },
        { label: "限流阈值", value: s.rate_limit_max + " / " + s.rate_limit_window_seconds + "s" },
        { label: "请求体上限", value: this.format_bytes(s.max_content_length) },
        { label: "黑名单数量", value: s.blacklist_size || 0 },
      ];
    },
  },
  onShow() {
    this.load_status();
    this.load(1);
  },
  methods: {
    fmt: format_datetime,
    format_bytes(n) {
      if (!n || n <= 0) return "-";
      if (n >= 1024 * 1024) return (n / 1024 / 1024).toFixed(1) + " MB";
      if (n >= 1024) return (n / 1024).toFixed(1) + " KB";
      return n + " B";
    },
    async load_status() {
      try {
        this.status = await api.get("/gateway/status");
      } catch (err) {
        err_toast(err, "网关状态加载失败");
      }
    },
    reset_filters() {
      this.query.ip = "";
      this.query.status_code = "";
      this.load(1);
    },
    async load(page) {
      this.page = page;
      const q = { page, page_size: this.size };
      if (this.query.ip) q.ip = this.query.ip;
      if (this.query.status_code !== "") q.status_code = this.query.status_code;
      try {
        const data = await api.get("/gateway/access-logs", q);
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        err_toast(err, "访问日志加载失败");
      }
    },
  },
};
</script>
