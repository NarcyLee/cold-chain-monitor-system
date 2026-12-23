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
</script>

<style>
page {
  background-color: #f5f7fa;
  color: #2b3445;
  font-size: 28rpx;
}

.container {
  padding: 24rpx;
}

.card {
  background-color: #ffffff;
  border-radius: 12rpx;
  padding: 24rpx;
  margin-bottom: 20rpx;
  box-shadow: 0 2rpx 8rpx rgba(18, 38, 63, 0.06);
}

.card-title {
  font-size: 30rpx;
  font-weight: 600;
  margin-bottom: 16rpx;
}

.row {
  display: flex;
  justify-content: space-between;
  padding: 10rpx 0;
  border-bottom: 1rpx solid #eef1f6;
}

.row-label {
  color: #6b7688;
}

.badge {
  padding: 2rpx 14rpx;
  border-radius: 999rpx;
  font-size: 22rpx;
  color: #ffffff;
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

.btn-primary {
  background-color: #1f6feb;
  color: #ffffff;
  border-radius: 10rpx;
}

.empty {
  text-align: center;
  color: #8a94a6;
  padding: 40rpx 0;
}
</style>
