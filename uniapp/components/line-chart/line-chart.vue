<template>
  <view class="chart-wrap">
    <canvas class="chart-canvas" :canvas-id="canvas_id" :id="canvas_id"></canvas>
    <view v-if="!series.length" class="empty">暂无数据</view>
  </view>
</template>

<script>
// 轻量折线组件：canvas 手绘温度/湿度双系列，不依赖第三方图表库。
export default {
  name: "LineChart",
  props: {
    canvas_id: { type: String, default: "line-chart" },
    series: { type: Array, default: () => [] },
  },
  watch: {
    series() {
      this.draw();
    },
  },
  mounted() {
    this.draw();
  },
  methods: {
    draw() {
      const data = this.series || [];
      const ctx = uni.createCanvasContext(this.canvas_id, this);
      const width = 320;
      const height = 220;
      const padding = { left: 36, right: 36, top: 20, bottom: 28 };
      const plot_w = width - padding.left - padding.right;
      const plot_h = height - padding.top - padding.bottom;

      ctx.clearRect(0, 0, width, height);

      // 坐标轴
      ctx.setStrokeStyle("#dfe4ec");
      ctx.beginPath();
      ctx.moveTo(padding.left, padding.top);
      ctx.lineTo(padding.left, height - padding.bottom);
      ctx.lineTo(width - padding.right, height - padding.bottom);
      ctx.stroke();

      if (!data.length) {
        ctx.draw();
        return;
      }

      const temps = data.map((item) => Number(item.temperature));
      const hums = data.map((item) => Number(item.humidity));
      const t_min = Math.min.apply(null, temps);
      const t_max = Math.max.apply(null, temps);
      const h_min = Math.min.apply(null, hums);
      const h_max = Math.max.apply(null, hums);
      const t_range = t_max - t_min || 1;
      const h_range = h_max - h_min || 1;
      const step_x = data.length > 1 ? plot_w / (data.length - 1) : 0;

      const point = (index, value, min, range) => ({
        x: padding.left + step_x * index,
        y: padding.top + plot_h - ((value - min) / range) * plot_h,
      });

      this.draw_line(ctx, hums, h_min, h_range, point, "#1f6feb");
      this.draw_line(ctx, temps, t_min, t_range, point, "#d9534f");

      // 图例
      ctx.setFillStyle("#d9534f");
      ctx.fillText("温度", padding.left, 14);
      ctx.setFillStyle("#1f6feb");
      ctx.fillText("湿度", padding.left + 80, 14);
      ctx.draw();
    },
    draw_line(ctx, values, min, range, point, color) {
      ctx.setStrokeStyle(color);
      ctx.setLineWidth(2);
      ctx.beginPath();
      values.forEach((value, index) => {
        const pos = point(index, value, min, range);
        if (index === 0) {
          ctx.moveTo(pos.x, pos.y);
        } else {
          ctx.lineTo(pos.x, pos.y);
        }
      });
      ctx.stroke();
    },
  },
};
</script>

<style scoped>
.chart-wrap {
  position: relative;
  width: 100%;
}

.chart-canvas {
  width: 100%;
  height: 220px;
}
</style>
