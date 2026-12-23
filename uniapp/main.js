import { createSSRApp } from "vue";
import App from "./App.vue";

export function createApp() {
  const app = createSSRApp(App);
  // 真机 chrome://inspect 调试：把 Vue 渲染/生命周期异常打印到控制台
  app.config.errorHandler = function (err, vm, info) {
    try {
      console.error("[ColdTrace] Vue error:", info, err && err.stack ? err.stack : err);
    } catch (e) {
      /* ignore */
    }
  };
  return { app };
}

try {
  console.log("[ColdTrace] app entry loaded", typeof navigator !== "undefined" ? navigator.userAgent : "");
} catch (e) {
  /* ignore */
}
