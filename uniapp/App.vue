<script>
export default {
  onLaunch() {
    // 启动不做强制跳转，登录态由请求层 1002 统一处理，避免与登录页循环跳转
  },
  onShow() {
    // 页面已显示：清除 index.html 中“白屏看门狗”错误提示，方便真机调试定位
    if (typeof window !== "undefined" && typeof window.__CT_BOOT_OK__ === "function") {
      try {
        window.__CT_BOOT_OK__();
      } catch (e) {
        /* ignore */
      }
      try {
        console.log("[ColdTrace] app onShow, page rendered");
      } catch (e) {
        /* ignore */
      }
    }
  },
};

// 输入法弹出时自动滚动定位到当前聚焦输入框（仅 H5/WebView 环境，一次性注册）。
// 采用 block:"nearest" 仅在输入框被键盘遮挡时滚动最小距离，不产生多余滚动。
if (typeof document !== "undefined") {
  (function () {
    var active = null;
    var timer = null;
    function reveal() {
      if (!active || !active.isConnected) {
        return;
      }
      try {
        active.scrollIntoView({ block: "nearest", behavior: "smooth" });
      } catch (e) {
        /* 旧 WebView 不支持 options，静默忽略 */
      }
    }
    document.addEventListener(
      "focusin",
      function (e) {
        var el = e && e.target;
        if (!el || (el.tagName !== "INPUT" && el.tagName !== "TEXTAREA")) {
          return;
        }
        active = el;
        if (timer) {
          clearTimeout(timer);
        }
        // 等待输入法弹出、视口收缩后再定位，避免过早滚动
        timer = setTimeout(reveal, 260);
      },
      true
    );
    // 视口高度变化（键盘弹出/收起）时再次定位当前输入框
    if (typeof window !== "undefined" && window.visualViewport) {
      window.visualViewport.addEventListener("resize", reveal);
    }
  })();
}
</script>

<style>
/* 手机原生流式布局：杜绝横向滚动、背景全屏铺满、仅在内容超出时出现纵向滚动 */
html,
body,
page {
  width: 100%;
  max-width: 100%;
  margin: 0;
  padding: 0;
  box-sizing: border-box;
  overflow-x: hidden;
  -webkit-text-size-adjust: 100%;
}

page {
  min-height: 100vh;
  background-color: #f5f7fa;
  color: #2b3445;
  font-size: 28rpx;
}

view,
input,
textarea,
button,
scroll-view {
  box-sizing: border-box;
  max-width: 100%;
}

.container {
  display: flex;
  flex-direction: column;
  width: 100%;
  max-width: 100%;
  padding: calc(20rpx + env(safe-area-inset-top)) 24rpx calc(28rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
  overflow-x: hidden;
}

.card {
  display: flex;
  flex-direction: column;
  width: 100%;
  max-width: 100%;
  flex-shrink: 0;
  background-color: #ffffff;
  border-radius: 16rpx;
  padding: 28rpx 24rpx;
  margin-bottom: 20rpx;
  box-shadow: 0 2rpx 8rpx rgba(18, 38, 63, 0.06);
  overflow: hidden;
}

.card-title {
  font-size: 31rpx;
  font-weight: 600;
  color: #1f2d3d;
  margin-bottom: 18rpx;
  padding-left: 16rpx;
  border-left: 6rpx solid #1f6feb;
  line-height: 1.4;
  text-align: left;
}

.row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8rpx 12rpx;
  padding: 14rpx 0;
  border-bottom: 1rpx solid #f0f3f8;
}

.row-label {
  color: #6b7688;
  flex-shrink: 0;
}

.row > text:last-child,
.row > view:last-child {
  min-width: 0;
  max-width: 100%;
  word-break: break-word;
  flex: 1;
  text-align: right;
}

.row > .badge:last-child {
  flex: 0 0 auto;
  display: inline-block;
}

.badge {
  padding: 6rpx 18rpx;
  border-radius: 999rpx;
  font-size: 22rpx;
  color: #ffffff;
  line-height: 1.4;
}

.badge-primary {
  background-color: #1f6feb;
}

.badge-success {
  background-color: #2fb344;
}

.badge-warning {
  background-color: #e8a33d;
}

.badge-danger {
  background-color: #d9534f;
}

.badge-muted {
  background-color: #8a94a6;
}

/* 主按钮通栏，次按钮紧凑规整，符合手机端触控习惯 */
button {
  margin: 0;
  font-size: 28rpx;
  border-radius: 12rpx;
  line-height: 84rpx;
  height: 84rpx;
}

.btn-primary {
  background-color: #1f6feb;
  color: #ffffff;
  border-radius: 12rpx;
  width: 100%;
  height: 84rpx;
  line-height: 84rpx;
  font-size: 30rpx;
  font-weight: 500;
  margin-bottom: 12rpx;
}

button[size="mini"] {
  height: 64rpx;
  line-height: 64rpx;
  font-size: 25rpx;
  padding: 0 24rpx;
  margin: 0;
}

.empty {
  text-align: center;
  color: #8a94a6;
  padding: 40rpx 0;
}

/* 全端统一基础控件样式（与 Web 端表单/卡片风格保持一致，各页复用不再重复定义） */
.field {
  border: 1rpx solid #dfe4ec;
  border-radius: 12rpx;
  padding: 16rpx 20rpx;
  margin-bottom: 16rpx;
  background: #ffffff;
  color: #2b3445;
  font-size: 28rpx;
  text-align: left;
  min-height: 96rpx;
  height: auto;
  line-height: 48rpx;
}

/* 覆盖 uni-input 默认 height:1.4em / overflow:hidden 导致的输入框塌陷、字体显示不全 */
uni-input.field {
  height: auto;
  min-height: 96rpx;
  line-height: 48rpx;
  text-align: left;
}

uni-input.field .uni-input-wrapper,
uni-input.field .uni-input-input,
uni-textarea.field .uni-textarea-textarea {
  min-height: 48rpx;
  line-height: 48rpx;
  text-align: left;
}

uni-input.field .uni-input-placeholder {
  text-align: left;
}

.field-label {
  margin: 8rpx 0 6rpx;
  color: #4a5568;
  font-size: 26rpx;
}

.area {
  width: 100%;
  min-height: 140rpx;
  height: 140rpx;
}

.tabs {
  display: flex;
  border-bottom: 1rpx solid #eef1f6;
  margin-bottom: 20rpx;
}

.tab {
  flex: 1;
  text-align: center;
  padding: 16rpx 0;
  color: #6b7688;
  font-size: 26rpx;
}

.tab-active {
  color: #1f6feb;
  font-weight: 600;
  border-bottom: 4rpx solid #1f6feb;
}

.item {
  border-bottom: 1rpx solid #eef1f6;
  padding: 14rpx 0;
}

.actions-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
  margin-top: 10rpx;
}

.pager {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 16rpx;
  font-size: 24rpx;
  color: #6b7688;
}

.tip {
  color: #8a94a6;
  font-size: 24rpx;
  line-height: 1.5;
  margin: 10rpx 0;
}

.link {
  color: #1f6feb;
  font-size: 26rpx;
}
</style>
