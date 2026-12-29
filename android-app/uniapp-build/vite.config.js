import { defineConfig } from "vite";
import uni from "@dcloudio/vite-plugin-uni";

// 兼容性说明：默认构建目标为 ES2020（Chrome 87+），旧版 Android System WebView
// 解析可选链等语法会整包报 SyntaxError 导致白屏；这里降到 ES2015 + Chrome 61，
// 由 esbuild 降级语法，确保老旧 WebView 也能执行入口脚本。
export default defineConfig({
  plugins: [uni()],
  build: {
    target: ["es2015", "chrome61"],
    cssTarget: "chrome61",
    // 产物输出目录由 build_web.py 通过 UNI_OUTPUT_DIR 指定为每次独立时间戳目录，
    // 关闭 emptyOutDir 避免 Vite 清理旧目录触发环境批量删除拦截
    emptyOutDir: false,
  },
});
