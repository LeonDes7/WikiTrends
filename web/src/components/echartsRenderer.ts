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
const muted = "#9aa5b8",
  border = "#263247";
export function tooltipRows(data: ChartData, index: number) {
  return data.series.map(({ topic, values, raw, complete, summary }) => {
    const score =
      data.mode === "normalized" ? " · " + (values[index]?.toFixed(1) ?? MISSING) + " / 100" : "";
    const flag = complete[index] === false ? " (incomplete period)" : "";
    const peak = summary.peakDate === data.dates[index] ? " · Peak" : "";
    return topic.label + " · " + formatInteger(raw[index]) + " views" + score + flag + peak;
  });
}
export function mount(node: HTMLDivElement, data: ChartData, colors: string[], showLegend = true) {
  const chart = init(node, undefined, { renderer: "canvas" });
  const normalized = data.mode === "normalized";
  const lines: LineSeriesOption[] = data.series.map(({ topic, summary, values }, i) => {
    const peakIndex = data.dates.indexOf(summary.peakDate ?? "");
    const peak = values[peakIndex];
    return {
      name: topic.label,
      id: topic.slug,
      type: "line",
      data: values,
      connectNulls: false,
      symbol: "circle",
      showAllSymbol: true,
      symbolSize: (_v, p) =>
        values.length <= 35 || (values[p.dataIndex - 1] == null && values[p.dataIndex + 1] == null)
          ? 5
          : 0,
      lineStyle: { width: 2, type: i === 0 ? "solid" : i === 1 ? "dashed" : "dotted" },
      ...(data.series.length === 1 && peak != null
        ? {
            markPoint: {
              symbol: "circle",
              symbolSize: 10,
              itemStyle: { borderColor: "#e5e9f0", borderWidth: 2 },
              label: { show: false },
              data: [{ name: "Peak", coord: [peakIndex, peak] }],
            },
          }
        : {}),
    };
  });
  chart.setOption({
    animation: false,
    color: colors,
    backgroundColor: "#111827",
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
      backgroundColor: "#0b1120",
      borderColor: border,
      textStyle: { color: "#e5e9f0" },
      formatter: (params: { dataIndex: number }[]) => {
        const index = params[0]?.dataIndex ?? 0;
        const box = document.createElement("div");
        box.style.cssText = "white-space:normal;max-width:min(320px,65vw);overflow-wrap:anywhere";
        const title = document.createElement("strong");
        title.textContent = formatDate(data.dates[index]) + " UTC";
        box.append(title);
        tooltipRows(data, index).forEach((text, i) => {
          const row = document.createElement("div");
          row.style.color = colors[i] ?? muted;
          row.textContent = text;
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
      splitLine: { lineStyle: { color: border } },
    },
    series: lines,
  });
  const observer = new ResizeObserver(() => chart.resize());
  observer.observe(node);
  return () => {
    observer.disconnect();
    chart.dispose();
  };
}
