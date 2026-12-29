<template>
  <view class="container">
    <view v-if="can_submit" class="card">
      <view class="card-title">提交质检</view>
      <view class="scan-row">
        <input v-model="form.batch_no" class="field scan-input" placeholder="批次编号（可扫码填充）" />
        <button class="btn-scan" @click="scan_batch">扫码</button>
      </view>
      <view class="link" @click="go_trace">查看批次全量信息 ›</view>
      <view v-if="scanned_info" class="scanned-card">
        <view class="row">
          <text class="row-label">品名</text>
          <text>{{ scanned_info.product_name || '-' }}</text>
        </view>
        <view class="row">
          <text class="row-label">状态</text>
          <text>{{ batch_status_text(scanned_info.status) }}</text>
        </view>
        <view class="row">
          <text class="row-label">创建时间</text>
          <text>{{ format_datetime(scanned_info.created_at) }}</text>
        </view>
      </view>
      <picker :range="result_options" @change="on_result">
        <view class="field">结论：{{ result_label }}</view>
      </picker>
      <textarea
        v-model="form.remark"
        class="field area"
        placeholder="备注（存在未处理告警且判合格时必填）"
      ></textarea>
      <!-- 质检照片：拍照/选图，随质检一并上传 -->
      <view class="photo-picker">
        <button class="btn-mini" @click="choose_photo('camera')">拍照</button>
        <button class="btn-mini" @click="choose_photo('album')">从相册选</button>
        <text v-if="photo_path" class="photo-name">{{ photo_name }}</text>
      </view>
      <view v-if="photo_path" class="row">
        <text class="row-label">照片</text>
        <button class="btn-mini" @click="upload_photo">上传照片</button>
      </view>
      <button class="btn-primary" @click="submit">提交</button>
      <view class="link" @click="go_threshold">查看批次生效阈值 ›</view>
    </view>

    <!-- 离线队列：本地缓存 + 网络恢复补传 -->
    <view v-if="queue_stats.total > 0" class="card">
      <view class="card-title">
        离线队列（{{ queue_stats.pending }} 待传 / {{ queue_stats.failed }} 重试 /
        {{ queue_stats.conflict }} 冲突）
      </view>
      <view v-for="rec in offline_queue" :key="rec.id" class="offline-item">
        <view class="row">
          <text class="row-label">批次</text>
          <text>{{ rec.payload.batch_no }}</text>
        </view>
        <view class="row">
          <text class="row-label">结论</text>
          <text>{{ quality_result_text(rec.payload.result) }}</text>
        </view>
        <view class="row">
          <text class="row-label">状态</text>
          <text>{{ queue_status_text(rec.status) }}</text>
        </view>
        <view v-if="rec.last_error" class="row">
          <text class="row-label">原因</text>
          <text class="err-text">{{ rec.last_error.message }}</text>
        </view>
        <view class="offline-actions">
          <button
            v-if="rec.status === 'failed' || rec.status === 'conflict'"
            class="btn-mini"
            @click="retry_one(rec.id)"
          >
            重试
          </button>
          <button class="btn-mini btn-mini-danger" @click="remove_one(rec.id)">
            删除
          </button>
        </view>
      </view>
      <button class="btn-primary" @click="flush_offline">立即补传</button>
    </view>

    <!-- 已上传质检照片（按当前批次筛选） -->
    <view class="card">
      <view class="card-title">质检照片（{{ photos.length }}）</view>
      <view v-if="!photos.length" class="empty">该批次暂无照片</view>
      <view v-for="p in photos" :key="p.id" class="photo-item">
        <image class="photo-thumb" :src="photo_url(p.file_path)" mode="aspectFill"></image>
        <view class="photo-meta">
          <text class="photo-time">{{ format_datetime(p.created_at) }}</text>
          <text class="photo-size">{{ p.size_bytes || '-' }} 字节</text>
        </view>
      </view>
    </view>

    <view class="card">
      <view class="card-title">质检单记录（{{ total }}）</view>
      <button v-if="can_export_pdf" size="mini" @click="export_pdf">导出质检报告PDF</button>
      <view v-for="item in list" :key="item.id" class="item">
        <view class="row">
          <text class="row-label">批次</text>
          <text>{{ item.batch_no }}</text>
        </view>
        <view class="row">
          <text class="row-label">结论</text>
          <text>{{ quality_result_text(item.result) }}</text>
        </view>
        <view class="row">
          <text class="row-label">备注</text>
          <text>{{ item.remark || '-' }}</text>
        </view>
        <view class="row">
          <text class="row-label">质检员</text>
          <text>{{ item.inspector || '-' }}</text>
        </view>
        <view class="row">
          <text class="row-label">提交时间</text>
          <text>{{ format_datetime(item.created_at) }}</text>
        </view>
      </view>
      <view v-if="!list.length" class="empty">暂无质检记录</view>
      <view class="pager"><button size="mini" :disabled="page <= 1" @click="load(page - 1)">上一页</button><text>第 {{ page }} 页</text><button size="mini" :disabled="page * size >= total" @click="load(page + 1)">下一页</button></view>
    </view>
  </view>
</template>

<script>
import { api, get_base_url, get_user } from "@/utils/request.js";
import {
  batch_status_text,
  format_datetime,
  quality_result_text,
} from "@/utils/format.js";
import {
  buildLookupPath,
  normalizeLookup,
  parseScanCode,
} from "@/utils/scan.js";
import {
  enqueue,
  flushQueue,
  getActiveQueue,
  getQueueStats,
  removeRecord,
  retryRecord,
} from "@/utils/offline-store.js";
import { isRetryableError } from "@/utils/offline-queue.js";
import {
  buildPhotoForm,
  isSupportedExt,
  photoUrl,
} from "@/utils/photo.js";

export default {
  data() {
    const user = get_user() || {};
    const can_submit = user.role === "inspector" || user.role === "enterprise_owner";
    const can_export_pdf =
      user.role === "admin" ||
      user.role === "enterprise_admin" ||
      user.role === "enterprise_owner";
    return {
      form: { batch_no: "", result: "pass", remark: "" },
      result_index: 0,
      result_options: ["合格", "不合格"],
      result_values: ["pass", "fail"],
      page: 1,
      size: 10,
      total: 0,
      list: [],
      can_submit,
      can_export_pdf,
      scanned_info: null,
      // 离线队列：本地缓存 + 网络恢复补传，复用现有质检提交接口
      offline_queue: [],
      queue_stats: {
        total: 0,
        pending: 0,
        submitting: 0,
        done: 0,
        failed: 0,
        conflict: 0,
      },
      flushing: false,
      // 质检照片：本地选择的临时路径 + 当前批次已上传照片
      photo_path: "",
      photo_name: "",
      photos: [],
    };
  },
  computed: {
    result_label() {
      return this.result_options[this.result_index];
    },
  },
  onLoad() {
    // 网络状态监听：由断网恢复为联网时自动补传离线队列
    this._on_network_change = (res) => {
      if (res && res.isConnected) {
        this.flush_offline();
      }
    };
    // 部分编译环境不提供该 API，容错降级
    if (typeof uni.onNetworkStatusChange === "function") {
      uni.onNetworkStatusChange(this._on_network_change);
    }
    this.refresh_queue();
  },
  onUnload() {
    if (
      this._on_network_change &&
      typeof uni.offNetworkStatusChange === "function"
    ) {
      uni.offNetworkStatusChange(this._on_network_change);
    }
  },
  onShow() {
    this.load(1);
    this.refresh_queue();
  },
  methods: {
    quality_result_text,
    format_datetime,
    batch_status_text,
    // 读取本地队列与概况，供页面展示角标与列表
    refresh_queue() {
      this.offline_queue = getActiveQueue(uni);
      this.queue_stats = getQueueStats(uni);
    },
    go_threshold() {
      uni.navigateTo({ url: "/pages/thresholds/thresholds" });
    },
    async scan_batch() {
      // #ifdef H5
      // H5 / 安卓 WebView 打包环境无原生扫码能力，提示手动输入批次编号
      uni.showToast({ title: "当前环境暂不支持扫码，请手动输入批次编号", icon: "none" });
      return;
      // #endif
      // #ifndef H5
      // 扫码质检：调用设备扫码 → 解析批次编号 → 精确查询批次 → 填充表单。
      // 解析/归一化逻辑在 utils/scan.js，便于单测；失败仅提示，不改动已有数据。
      // eslint-disable-next-line no-unreachable
      uni.scanCode({
        onlyFromCamera: false,
        success: async (scanRes) => {
          const batchNo = parseScanCode(scanRes && scanRes.result);
          if (!batchNo) {
            uni.showToast({ title: "未识别到有效批次编号", icon: "none" });
            return;
          }
          try {
            const data = await api.get(buildLookupPath(batchNo));
            const info = normalizeLookup(data);
            if (!info) {
              uni.showToast({ title: "批次信息无效", icon: "none" });
              return;
            }
            this.form.batch_no = info.batch_no;
            this.scanned_info = info;
            this.load_photos();
          } catch (err) {
            uni.showToast({
              title: (err && err.message) || "批次查询失败",
              icon: "none",
            });
          }
        },
        fail: () => {
          // 用户主动取消扫码不提示；其他失败给出提示
        },
      });
      // #endif
    },
    on_result(event) {
      this.result_index = Number(event.detail.value);
      this.form.result = this.result_values[this.result_index];
    },
    async submit() {
      if (!this.form.batch_no) {
        uni.showToast({ title: "请输入批次编号", icon: "none" });
        return;
      }
      const payload = {
        batch_no: this.form.batch_no,
        result: this.form.result,
        remark: this.form.remark,
      };
      // 备注是否强制以后端 5001 校验为准，前端仅提示
      try {
        await api.post("/quality-checks", payload);
        uni.showToast({ title: "提交成功", icon: "success" });
        this.clear_form();
        this.load(1);
      } catch (err) {
        const code = err && err.code;
        if (isRetryableError(code)) {
          // 网络异常 / 服务端错误 / 限流：入队，联网后自动补传
          const res = enqueue(uni, payload, Date.now());
          if (res.ok) {
            uni.showToast({ title: "已离线保存，联网后自动提交", icon: "none" });
            this.clear_form();
            this.refresh_queue();
          } else {
            uni.showToast({ title: "离线队列已满，请稍后重试", icon: "none" });
          }
        } else {
          // 业务冲突（如 5001 备注必填、3005 批次不存在）：提示用户修正
          uni.showToast({
            title: (err && err.message) || "提交失败，请检查数据",
            icon: "none",
          });
        }
      }
    },
    clear_form() {
      this.form.batch_no = "";
      this.form.remark = "";
      this.scanned_info = null;
      this.photos = [];
    },
    // 联网补传：复用现有提交接口，按结果转换队列状态并提示
    async flush_offline() {
      if (this.flushing) {
        return;
      }
      this.flushing = true;
      this.refresh_queue();
      try {
        if (this.queue_stats.pending + this.queue_stats.failed > 0) {
          const summary = await flushQueue({ uni, api }, Date.now());
          if (summary.succeeded > 0) {
            uni.showToast({
              title: "已补传 " + summary.succeeded + " 条离线记录",
              icon: "success",
            });
            this.load(this.page);
          }
        }
      } finally {
        this.flushing = false;
        this.refresh_queue();
      }
    },
    // 手动重试失败/冲突记录：重置为待传，联网时立即补传
    async retry_one(id) {
      retryRecord(uni, id, Date.now());
      this.refresh_queue();
      uni.showToast({ title: "已重置为待传", icon: "none" });
      await this.flush_offline();
    },
    // 删除指定离线记录
    remove_one(id) {
      removeRecord(uni, id, Date.now());
      this.refresh_queue();
      uni.showToast({ title: "已删除", icon: "none" });
    },
    // 队列状态文案
    queue_status_text(status) {
      const map = {
        pending: "待传",
        submitting: "提交中",
        failed: "重试中",
        conflict: "冲突待修正",
      };
      return map[status] || status;
    },
    // 拍照/从相册选图：本地临时路径，前端仅做扩展名体验层预校验
    choose_photo(source) {
      uni.chooseImage({
        count: 1,
        sourceType: [source],
        success: (res) => {
          const path = res && res.tempFilePaths && res.tempFilePaths[0];
          if (!path) {
            return;
          }
          if (!isSupportedExt(path)) {
            uni.showToast({ title: "仅支持 jpg/png/gif/webp 图片", icon: "none" });
            return;
          }
          this.photo_path = path;
          this.photo_name = path.split("/").pop().split("\\").pop();
        },
        fail: () => {
          // 用户取消选择，不提示
        },
      });
    },
    // 上传照片到当前批次：复用接口 71，batch_no 取扫码/输入值
    async upload_photo() {
      if (!this.photo_path) {
        uni.showToast({ title: "请先选择照片", icon: "none" });
        return;
      }
      if (!this.form.batch_no) {
        uni.showToast({ title: "请先填写或扫码批次编号", icon: "none" });
        return;
      }
      const form = buildPhotoForm(this.form.batch_no, null);
      try {
        await api.upload("/quality-photos", this.photo_path, form, "file");
        uni.showToast({ title: "照片上传成功", icon: "success" });
        this.photo_path = "";
        this.photo_name = "";
        this.load_photos();
      } catch (err) {
        uni.showToast({ title: (err && err.message) || "照片上传失败", icon: "none" });
      }
    },
    // 加载当前批次已上传照片（接口 72）
    async load_photos() {
      if (!this.form.batch_no) {
        this.photos = [];
        return;
      }
      try {
        const data = await api.get("/quality-photos", {
          batch_no: this.form.batch_no,
          page: 1,
          page_size: 20,
        });
        this.photos = data.list || [];
      } catch (err) {
        // 照片列表加载失败不打断质检主流程
        this.photos = [];
      }
    },
    photo_url(filePath) {
      return photoUrl(filePath, get_base_url());
    },
    async load(page) {
      this.page = page || 1;
      try {
        const data = await api.get("/quality-checks", { page: this.page, page_size: this.size });
        this.list = data.list || [];
        this.total = data.total || 0;
      } catch (err) {
        uni.showToast({ title: (err && err.message) || "加载失败", icon: "none" });
      }
    },
    go_trace() {
      const no = String(this.form.batch_no || "").trim();
      uni.navigateTo({
        url: "/pages/trace/trace" + (no ? "?batch_no=" + encodeURIComponent(no) : ""),
      });
    },
    export_pdf() {
      uni.showModal({
        title: "导出质检报告 PDF",
        editable: true,
        placeholderText: "请输入批次编号（必填）",
        content: String(this.form.batch_no || ""),
        success: async (res) => {
          if (!res.confirm) return;
          const no = String(res.content || "").trim();
          if (!no) {
            uni.showToast({ title: "请输入批次编号", icon: "none" });
            return;
          }
          try {
            await api.download("/reports/quality/pdf", { batch_no: no }, "quality-report.pdf");
            uni.showToast({ title: "质检报告已开始下载", icon: "success" });
          } catch (err) {
            uni.showToast({ title: (err && err.message) || "导出失败", icon: "none" });
          }
        },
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

.scan-row {
  display: flex;
  align-items: center;
}

.scan-input {
  flex: 1;
}

.btn-scan {
  margin: 0 0 16rpx 12rpx;
  padding: 0 28rpx;
  height: 60rpx;
  line-height: 60rpx;
  font-size: 26rpx;
  color: #1f6feb;
  border: 1rpx solid #1f6feb;
  border-radius: 10rpx;
  background: #ffffff;
}

.scanned-card {
  background: #f0f6ff;
  border-radius: 10rpx;
  padding: 12rpx 18rpx;
  margin-bottom: 16rpx;
}

.offline-item {
  border: 1rpx solid #e6e9ef;
  border-radius: 10rpx;
  padding: 12rpx 18rpx;
  margin-bottom: 16rpx;
}

.err-text {
  color: #d93025;
  flex: 1;
  text-align: right;
}

.offline-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8rpx;
}

.btn-mini {
  margin: 0 0 0 12rpx;
  padding: 0 24rpx;
  height: 52rpx;
  line-height: 52rpx;
  font-size: 24rpx;
  color: #1f6feb;
  border: 1rpx solid #1f6feb;
  border-radius: 8rpx;
  background: #ffffff;
}

.btn-mini-danger {
  color: #d93025;
  border-color: #d93025;
}

.photo-picker {
  display: flex;
  align-items: center;
  margin-bottom: 16rpx;
}

.photo-name {
  flex: 1;
  margin-left: 16rpx;
  font-size: 24rpx;
  color: #8a94a6;
  overflow: hidden;
}

.photo-item {
  display: flex;
  align-items: center;
  padding: 12rpx 0;
  border-bottom: 1rpx solid #f0f2f5;
}

.photo-thumb {
  width: 120rpx;
  height: 120rpx;
  border-radius: 8rpx;
  background: #f0f2f5;
}

.photo-meta {
  flex: 1;
  margin-left: 20rpx;
  display: flex;
  flex-direction: column;
}

.photo-time {
  font-size: 26rpx;
}

.photo-size {
  font-size: 22rpx;
  color: #8a94a6;
  margin-top: 8rpx;
}

.row {
  display: flex;
  justify-content: space-between;
  padding: 6rpx 0;
  font-size: 26rpx;
}

.row-label {
  color: #8a94a6;
}

.area {
  height: 120rpx;
}

.link {
  color: #1f6feb;
  font-size: 26rpx;
  margin-top: 16rpx;
  text-align: right;
}
</style>
