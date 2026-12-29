import { init, use } from "echarts/core";
import { LineChart, type LineSeriesOption } from "echarts/charts";
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkPointComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { ChartData as TopicChart } from "../lib/series";
type Line = TopicChart["series"][number];
type ChartData = Omit<TopicChart, "series"> & {
  series: (Omit<Line, "topic"> & { topic: Pick<Line["topic"], "label" | "slug"> })[];
};
import { formatDate, formatCompact, formatInteger, MISSING } from "../lib/format";

use([
  LineChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkPointComponent,
  CanvasRenderer,
]);

export function tooltipRows(data: ChartData, index: number) {
  return data.series.map(({ topic, values, raw, complete, summary }) => {
    const score =
      data.mode === "normalized" ? " · " + (values[index]?.toFixed(1) ?? MISSING) + " / 100" : "";
    const flag = complete[index] === false ? " (incomplete period)" : "";
    const peak = summary.peakDate === data.dates[index] ? " · Peak" : "";
    return topic.label + " · " + formatInteger(raw[index]) + " views" + score + flag + peak;
  });
}
export function mount(
  node: HTMLDivElement,
  data: ChartData,
  colors: string[],
  showLegend = true,
  theme: "classic" | "arcade" = "classic",
) {
  const arcade = theme === "arcade";
  const animate = arcade && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const muted = arcade ? "#d5bfde" : "#9aa5b8";
  const border = arcade ? "#513257" : "#263247";
  const chart = init(node, undefined, { renderer: "canvas" });
  const normalized = data.mode === "normalized";
  const lines: LineSeriesOption[] = data.series.map(({ topic, summary, values }, i) => {
    const peakIndex = data.dates.indexOf(summary.peakDate ?? "");
    const peak = values[peakIndex];
    const comparing = arcade && data.series.length > 1;
    // Fan out coincident stars (especially shared 100s on normalized charts).
    const ties =
      comparing && peak != null
        ? data.series.filter(
            (line) => line.summary.peakDate === summary.peakDate && line.values[peakIndex] === peak,
          )
        : [];
    const offset =
      ties.length > 1
        ? (ties.findIndex((line) => line.topic.slug === topic.slug) - (ties.length - 1) / 2) * 15
        : 0;
    return {
      name: topic.label,
      id: topic.slug,
      type: "line",
      data: values,
      connectNulls: false,
      ...(arcade
        ? {
            emphasis: {
              scale: 1.6,
              lineStyle: { shadowBlur: 9, shadowColor: colors[i] ?? muted, width: 4 },
              itemStyle: { shadowBlur: 10, shadowColor: colors[i] ?? muted },
            },
          }
        : {}),
      symbol: arcade ? (["rect", "diamond", "circle"][i] ?? "circle") : "circle",
      showAllSymbol: true,
      symbolSize: (_v, p) =>
        values.length <= 35 || (values[p.dataIndex - 1] == null && values[p.dataIndex + 1] == null)
          ? 5
          : 0,
      ...(arcade && data.series.length === 1
        ? {
            areaStyle: {
              color: {
                type: "linear" as const,
                x: 0,
                y: 0,
                x2: 0,
                y2: 1,
                colorStops: [
                  { offset: 0, color: colors[i] ?? muted },
                  { offset: 1, color: "transparent" },
                ],
              },
              opacity: 0.32,
            },
          }
        : {}),
      lineStyle: { width: arcade ? 3 : 2, type: i === 0 ? "solid" : i === 1 ? "dashed" : "dotted" },
      ...((arcade || data.series.length === 1) && peak != null
        ? {
            markPoint: {
              ...(animate
                ? {
                    animationDelay: 350,
                    animationDuration: 620,
                    animationEasing: "elasticOut" as const,
                  }
                : {}),
              symbol: arcade
                ? "path://M8 0H12V5H15V8H20V12H15V15H12V20H8V15H5V12H0V8H5V5H8Z"
                : "circle",
              symbolSize: comparing ? 16 : arcade ? 19 : 10,
              symbolOffset: [offset, 0],
              silent: true,
              itemStyle: {
                ...(arcade ? { color: comparing ? (colors[i] ?? "#ffe370") : "#ffe370" } : {}),
                ...(arcade
                  ? { shadowBlur: 7, shadowColor: comparing ? (colors[i] ?? muted) : "#ffc54b" }
                  : {}),
                borderColor: arcade ? "#401d43" : "#e5e9f0",
                borderWidth: 2,
              },
              label: { show: false },
              data: [{ name: "Peak", coord: [peakIndex, peak] }],
            },
          }
        : {}),
    };
  });
  chart.setOption({
    animation: animate,
    animationDuration: 470,
    animationEasing: "cubicOut",
    animationDurationUpdate: 0,
    color: colors,
    backgroundColor: arcade ? "transparent" : "#111827",
    grid: { left: 58, right: 26, top: showLegend ? 45 : 20, bottom: 38 },
    legend: {
      show: showLegend && lines.length > 1,
      top: 4,
      type: "plain",
      selectedMode: false,
      textStyle: { color: "#e5e9f0" },
    },
    tooltip: {
      trigger: "axis",
      confine: true,
      backgroundColor: arcade ? "#271334" : "#0b1120",
      borderColor: arcade ? "#cf9aff" : border,
      ...(arcade
        ? {
            borderWidth: 2,
            borderRadius: 3,
            transitionDuration: 0,
            extraCssText: "box-shadow:4px 4px 0 #110719;pointer-events:none;",
            axisPointer: {
              type: "line",
              lineStyle: { color: "#e9c9ff", type: "dashed", width: 2 },
            },
          }
        : {}),
      textStyle: { color: "#e5e9f0" },
      formatter: (params: { dataIndex: number }[]) => {
        const index = params[0]?.dataIndex ?? 0;
        const box = document.createElement("div");
        box.style.cssText = "white-space:normal;max-width:min(320px,65vw);overflow-wrap:anywhere";
        const title = document.createElement("strong");
        title.textContent = formatDate(data.dates[index]) + " UTC";
        if (arcade)
          title.style.cssText =
            "display:block;font: bold 13px monospace;color:#ffe789;border-bottom:1px solid #845596;padding-bottom:5px;margin-bottom:4px";
        box.append(title);
        tooltipRows(data, index).forEach((text, i) => {
          const row = document.createElement("div");
          row.style.color = colors[i] ?? muted;
          row.textContent = (arcade ? "▪ " : "") + text;
          box.append(row);
        });
        return box;
      },
    },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: data.dates,
      axisTick: { show: false },
      axisLine: { lineStyle: { color: border } },
      axisLabel: {
        color: muted,
        hideOverlap: true,
        alignMinLabel: "left",
        alignMaxLabel: "right",
        formatter: formatDate,
      },
    },
    yAxis: {
      type: "value",
      min: 0,
      max: normalized ? 100 : undefined,
      axisLabel: { color: muted, formatter: formatCompact },
      splitLine: { lineStyle: { color: border, type: arcade ? "dashed" : "solid" } },
    },
    series: lines,
  });
  const observer = new ResizeObserver(() => {
    if (node.clientWidth !== chart.getWidth() || node.clientHeight !== chart.getHeight())
      chart.resize();
  });
  observer.observe(node);
  return () => {
    observer.disconnect();
    chart.dispose();
  };
}
