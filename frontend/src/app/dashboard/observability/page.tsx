"use client";

import { useState, useEffect, useCallback } from "react";
import type { ReactNode, CSSProperties } from "react";
import { Card, Tag, Steps, Table, Spin, Empty } from "antd";
import {
  CheckCircleFilled,
  CloseCircleFilled,
  LoadingOutlined,
  ClockCircleFilled,
  ThunderboltOutlined,
  ApiOutlined,
  FieldTimeOutlined,
  AlertOutlined,
} from "@ant-design/icons";
import dynamic from "next/dynamic";
import { tokens } from "@/styles/design-tokens";

const Column = dynamic(
  () => import("@ant-design/charts").then((m) => m.Column),
  { ssr: false }
);
const Bar = dynamic(
  () => import("@ant-design/charts").then((m) => m.Bar),
  { ssr: false }
);
const Pie = dynamic(
  () => import("@ant-design/charts").then((m) => m.Pie),
  { ssr: false }
);

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

interface AgentInfo {
  agent_id: string;
  agent_name: string;
  status: string;
  total_requests: number;
  today_requests: number;
  total_errors: number;
  avg_latency_ms: number;
  regular_latency_ms: number;
  slow_latency_ms: number;
  tail_latency_ms: number;
  total_tokens: number;
  uptime_seconds: number;
  last_request_time: number | null;
}

interface TraceNode {
  name: string;
  status: string;
  duration_ms: number;
}

interface AgentTrace {
  trace_id: string;
  agent_id: string;
  agent_name: string;
  nodes: TraceNode[];
  total_duration_ms: number;
  status: string;
  error: string | null;
  timestamp: number;
}

interface Snapshot {
  agents: AgentInfo[];
  recent_traces: AgentTrace[];
  error_rate: number;
  concurrent_connections: number;
  request_log: RequestLogEntry[];
  hot_queries: { query: string; count: number }[];
}

interface RequestLogEntry {
  trace_id: string;
  agent_id: string;
  agent_name: string;
  duration_ms: number;
  status: string;
  error?: string;
  timestamp: number;
}

const STATUS_MAP: Record<string, { color: string; bg: string; text: string }> = {
  "空闲": { color: tokens.color.success, bg: tokens.color.successLight, text: "空闲" },
  "运行中": { color: tokens.color.primary, bg: tokens.color.primaryLight, text: "运行中" },
  "离线": { color: tokens.color.danger, bg: tokens.color.dangerLight, text: "离线" },
};

// ─── 柱状图统一视觉（参考自定义设计稿）──────────────────────────────────────
// 顶部实色 → 底部透明的绿色渐变；浅色实线网格；细柱、平顶；隐藏 Y 轴线/刻度/标签
// 注意：@ant-design/charts v2 (G2 v5) 使用 CSS linear-gradient 语法，但角度采用
//       数学坐标系（从 x 轴正向顺时针）：0deg=水平(左→右)，90deg=垂直(上→下)。
//       这与 CSS 标准不同！要"顶绿底透明"必须用 90deg，顶=0% 底=100%。
//       柱宽用 style.maxWidth 控制（columnWidthRatio 在 v5 不生效）。
const COLUMN_FILL =
  "linear-gradient(90deg, #10B981 0%, #10B981 18%, rgba(16,185,129,0) 100%)";

const COLUMN_STYLE = {
  fill: COLUMN_FILL,
  radius: 0,
  maxWidth: 30,
};

// X 轴：仅保留灰色分类标签，去掉轴线与刻度
const AXIS_X_CLEAN = {
  title: null,
  line: false,
  tick: false,
  labelAutoRotate: false,
  labelFill: tokens.color.textSecondary,
  labelFontSize: 13,
} as const;

// Y 轴：保留浅色实线水平网格，隐藏轴线/刻度/标签/标题
const AXIS_Y_GRID = {
  title: null,
  line: false,
  tick: false,
  label: false,
  grid: true,
  gridStroke: tokens.color.borderSubtle,
  gridLineWidth: 1,
  gridLineDash: [0, 0],
  tickCount: 8,
} as const;

// 顶部数值标签：深色加粗
const TOP_LABEL_STYLE = {
  fontSize: 13,
  fontWeight: 600,
  fill: tokens.color.textPrimary,
  textBaseline: "bottom" as const,
  dy: -12, // 以文字底边为锚点上提，使数值浮在柱顶上方留出空隙
} as const;

// 统一白卡容器：与「Agent 运行状态」卡片完全一致的边距/圆角/边框/阴影
function Panel({
  title,
  extra,
  children,
  style,
}: {
  title?: ReactNode;
  extra?: ReactNode;
  children: ReactNode;
  style?: CSSProperties;
}) {
  return (
    <div
      style={{
        padding: tokens.spacing.cardPadding,
        borderRadius: tokens.radius.card,
        background: tokens.color.cardBg,
        border: `1px solid ${tokens.color.borderCard}`,
        boxShadow: tokens.shadow.card,
        ...style,
      }}
    >
      {title && (
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            marginBottom: 16,
          }}
        >
          <div style={{ fontSize: 15, fontWeight: 600, color: tokens.color.textPrimary }}>
            {title}
          </div>
          {extra}
        </div>
      )}
      {children}
    </div>
  );
}

function formatUptime(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m`;
  return `${seconds}s`;
}

function formatTime(ts: number): string {
  const d = new Date(ts * 1000);
  return d.toLocaleTimeString("zh-CN", { hour12: false });
}

// ─── Top Metrics Summary ──────────────────────────────────────────────────────

function MetricsSummary({ agents, errorRate, connections }: { agents: AgentInfo[]; errorRate: number; connections: number }) {
  const totalRequests = agents.reduce((sum, a) => sum + a.total_requests, 0);
  const todayRequests = agents.reduce((sum, a) => sum + a.today_requests, 0);
  const avgLatency = agents.length > 0
    ? Math.round(agents.reduce((sum, a) => sum + a.regular_latency_ms, 0) / agents.length)
    : 0;

  const metrics = [
    {
      title: "今日请求",
      value: todayRequests,
      icon: <ThunderboltOutlined />,
      color: tokens.color.primary,
      bg: tokens.color.primaryLight,
    },
    {
      title: "累计请求",
      value: totalRequests,
      icon: <ApiOutlined />,
      color: "#8B5CF6",
      bg: "#F0F9FF",
    },
    {
      title: "平均延迟",
      value: avgLatency,
      suffix: "ms",
      icon: <FieldTimeOutlined />,
      color: tokens.color.warning,
      bg: tokens.color.warningLight,
    },
    {
      title: "错误率",
      value: Math.round(errorRate * 10000) / 100,
      suffix: "%",
      icon: <AlertOutlined />,
      color: errorRate < 0.05 ? tokens.color.success : tokens.color.danger,
      bg: errorRate < 0.05 ? tokens.color.successLight : tokens.color.dangerLight,
    },
  ];

  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16 }}>
      {metrics.map((m) => (
        <div
          key={m.title}
          style={{
            padding: "20px 24px",
            borderRadius: tokens.radius.card,
            background: "#fff",
            border: `1px solid ${tokens.color.borderCard}`,
            display: "flex",
            alignItems: "center",
            gap: 16,
            boxShadow: tokens.shadow.card,
          }}
        >
          <div
            style={{
              width: 48,
              height: 48,
              borderRadius: 12,
              background: m.bg,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: 22,
              color: m.color,
            }}
          >
            {m.icon}
          </div>
          <div>
            <div style={{ fontSize: 12, color: tokens.color.textSecondary, marginBottom: 4 }}>{m.title}</div>
            <div style={{ fontSize: 24, fontWeight: 700, color: tokens.color.textPrimary }}>
              {m.value}
              {m.suffix && <span style={{ fontSize: 14, fontWeight: 400, color: tokens.color.textSecondary, marginLeft: 2 }}>{m.suffix}</span>}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

// ─── Agent Status Cards ──────────────────────────────────────────────────────

function AgentStatusCards({ agents }: { agents: AgentInfo[] }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))", gap: 16 }}>
      {agents.map((agent) => {
        const statusInfo = STATUS_MAP[agent.status] || STATUS_MAP["空闲"];
        return (
          <div
            key={agent.agent_id}
            style={{
              padding: 20,
              borderRadius: tokens.radius.card,
              background: "#fff",
              border: `1px solid ${tokens.color.borderCard}`,
              boxShadow: tokens.shadow.card,
              transition: "box-shadow 0.2s, transform 0.2s",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <div
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: "50%",
                    background: statusInfo.color,
                    boxShadow: `0 0 8px ${statusInfo.color}40`,
                  }}
                />
                <span style={{ fontSize: 16, fontWeight: 600, color: tokens.color.textPrimary }}>{agent.agent_name}</span>
              </div>
              <Tag style={{
                color: statusInfo.color,
                backgroundColor: statusInfo.bg,
                border: "none",
                fontWeight: 500,
                borderRadius: tokens.radius.tag,
              }}>
                {statusInfo.text}
              </Tag>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px 24px", fontSize: 13 }}>
              <div>
                <span style={{ color: tokens.color.textTertiary }}>今日服务</span>
                <div style={{ fontWeight: 600, color: tokens.color.textPrimary, marginTop: 2 }}>{agent.today_requests} 次</div>
              </div>
              <div>
                <span style={{ color: tokens.color.textTertiary }}>累计请求</span>
                <div style={{ fontWeight: 600, color: tokens.color.textPrimary, marginTop: 2 }}>{agent.total_requests}</div>
              </div>
              <div>
                <span style={{ color: tokens.color.textTertiary }}>错误数</span>
                <div style={{ fontWeight: 600, color: agent.total_errors > 0 ? tokens.color.danger : tokens.color.textPrimary, marginTop: 2 }}>{agent.total_errors}</div>
              </div>
              <div>
                <span style={{ color: tokens.color.textTertiary }}>运行时长</span>
                <div style={{ fontWeight: 600, color: tokens.color.textPrimary, marginTop: 2 }}>{formatUptime(agent.uptime_seconds)}</div>
              </div>
              <div style={{ gridColumn: "1 / -1" }}>
                <span style={{ color: tokens.color.textTertiary }}>响应延迟</span>
                <div style={{ display: "flex", gap: 16, marginTop: 4 }}>
                  <span style={{ fontSize: 12 }}>
                    <span style={{ color: tokens.color.success, fontWeight: 600 }}>{agent.regular_latency_ms}ms</span>
                    <span style={{ color: tokens.color.textTertiary, marginLeft: 4 }}>常规</span>
                  </span>
                  <span style={{ fontSize: 12 }}>
                    <span style={{ color: tokens.color.warning, fontWeight: 600 }}>{agent.slow_latency_ms}ms</span>
                    <span style={{ color: tokens.color.textTertiary, marginLeft: 4 }}>较慢</span>
                  </span>
                </div>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ─── Execution Path View ─────────────────────────────────────────────────────

function ExecutionPathView({ traces }: { traces: AgentTrace[] }) {
  const [selectedTrace, setSelectedTrace] = useState<AgentTrace | null>(
    // 默认选中节点最多的 trace，避免单节点 trace 让执行链路看起来"只有一条"
    traces.length > 0
      ? traces.reduce((a, b) => (b.nodes.length > a.nodes.length ? b : a), traces[0])
      : null
  );

  const nodeIcon = (status: string) => {
    switch (status) {
      case "done":
        return <CheckCircleFilled style={{ color: tokens.color.success }} />;
      case "error":
        return <CloseCircleFilled style={{ color: tokens.color.danger }} />;
      case "running":
        return <LoadingOutlined style={{ color: tokens.color.primary }} />;
      default:
        return <ClockCircleFilled style={{ color: tokens.color.textTertiary }} />;
    }
  };

  const traceColumns = [
    { title: "Agent", dataIndex: "agent_name", key: "agent_name", width: 140 },
    {
      title: "状态",
      dataIndex: "status",
      key: "status",
      width: 80,
      render: (s: string) => (
        <Tag style={{
          color: s === "success" ? tokens.color.success : tokens.color.danger,
          backgroundColor: s === "success" ? tokens.color.successLight : tokens.color.dangerLight,
          border: "none",
          fontWeight: 500,
          borderRadius: tokens.radius.tag,
        }}>
          {s === "success" ? "成功" : "失败"}
        </Tag>
      ),
    },
    {
      title: "耗时",
      dataIndex: "total_duration_ms",
      key: "duration",
      width: 90,
      render: (v: number) => <span style={{ fontWeight: 500 }}>{v}ms</span>,
    },
    {
      title: "时间",
      dataIndex: "timestamp",
      key: "time",
      render: (v: number) => <span style={{ color: tokens.color.textSecondary }}>{formatTime(v)}</span>,
    },
  ];

  // ── 选中 trace 的瀑布数据 ──
  const waterfallData = selectedTrace
    ? selectedTrace.nodes.map((n) => ({
        node: n.name,
        duration: n.duration_ms,
      }))
    : [];

  const waterfallConfig = {
    data: waterfallData,
    xField: "node",
    yField: "duration",
    height: 240,
    marginTop: 16,
    insetTop: 28,
    scale: { y: { domainMin: 0, nice: true } },
    axis: {
      x: AXIS_X_CLEAN,
      y: AXIS_Y_GRID,
    },
    style: COLUMN_STYLE,
    label: {
      text: "duration",
      position: "top" as const,
      style: TOP_LABEL_STYLE,
      formatter: (v: number) => `${v}ms`,
    },
    tooltip: {
      items: [{ field: "duration", name: "耗时", valueFormatter: (v: number) => `${v} ms` }],
    },
  };

  // ── 节点消耗聚合：所有 trace 中各节点平均耗时 ──
  const nodeAgg: Record<string, number[]> = {};
  const NODE_ORDER = ["意图识别", "向量嵌入", "向量检索", "重排序", "总耗时"];
  NODE_ORDER.forEach((name) => { nodeAgg[name] = []; });
  traces.forEach((t) => {
    t.nodes.forEach((n) => {
      if (!nodeAgg[n.name]) nodeAgg[n.name] = [];
      nodeAgg[n.name].push(n.duration_ms);
    });
  });
  // 对于没有独立 "总耗时" 节点的 trace，用 trace.total_duration_ms 填充
  if (nodeAgg["总耗时"].length === 0) {
    traces.forEach((t) => {
      nodeAgg["总耗时"].push(t.total_duration_ms);
    });
  }
  const nodeCostData = NODE_ORDER
    .filter((name) => nodeAgg[name] && nodeAgg[name].length > 0)
    .map((name) => {
      const durations = nodeAgg[name];
      const avg = Math.round(durations.reduce((a, b) => a + b, 0) / durations.length);
      return { stage: name, avg_ms: avg, count: durations.length };
    });

  const nodeCostConfig = {
    data: nodeCostData,
    xField: "stage",
    yField: "avg_ms",
    height: 320,
    marginTop: 16,
    insetTop: 30, // 数据区顶端留白，使最高柱不顶到上沿、数值标签可上浮
    scale: { y: { domainMin: 0, nice: true } },
    axis: {
      x: AXIS_X_CLEAN,
      y: AXIS_Y_GRID,
    },
    style: COLUMN_STYLE,
    label: {
      text: "avg_ms",
      position: "top" as const,
      style: TOP_LABEL_STYLE,
      formatter: (v: number) => `${v}ms`,
    },
    tooltip: {
      items: [
        { field: "avg_ms", name: "平均耗时", valueFormatter: (v: number) => `${v} ms` },
        { field: "count", name: "样本数" },
      ],
    },
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <Panel title="最近执行记录">
        <Table
          dataSource={traces.slice(0, 10)}
          columns={traceColumns}
          rowKey="trace_id"
          pagination={false}
          size="middle"
          onRow={(record) => ({
            onClick: () => setSelectedTrace(record),
            style: {
              background: selectedTrace?.trace_id === record.trace_id ? tokens.color.primaryLight : undefined,
              cursor: "pointer",
              transition: "background 0.2s",
            },
          })}
        />
      </Panel>
      {/* 节点耗时聚合：全部 trace 平均 */}
      {nodeCostData.length > 0 && (
        <Panel title="节点消耗（全部 Trace 均值）" extra={<span style={{ fontSize: 12, fontWeight: 600, color: tokens.color.textSecondary }}>平均耗时(ms)</span>}>
          <Column key={`node-cost-${traces.length}`} {...nodeCostConfig} />
        </Panel>
      )}
      {selectedTrace && (
        <>
          <Panel title="执行链路">
            <Steps
              orientation="horizontal"
              titlePlacement="vertical"
              size="small"
              current={-1}
              items={selectedTrace.nodes.map((n) => ({
                title: n.name,
                content: `${n.duration_ms}ms`,
                status: n.status === "error" ? "error" : n.status === "done" ? "finish" : "process",
                icon: nodeIcon(n.status),
              }))}
            />
          </Panel>
          <Panel title="节点耗时（选中 Trace）">
            {waterfallData.length > 0 ? (
              <Column key={`waterfall-${selectedTrace.trace_id}`} {...waterfallConfig} />
            ) : (
              <Empty description="无节点数据" />
            )}
          </Panel>
        </>
      )}
    </div>
  );
}

// ─── Service Statistics ──────────────────────────────────────────────────────

const CHART_COLORS = ["#0EA5E9", "#10B981", "#F59E0B"];
const PIE_COLORS = ["#0EA5E9", "#10B981", "#F59E0B", "#8B5CF6", "#EF4444", "#EC4899", "#06B6D4"];

function ChartEmpty() {
  return (
    <div style={{ padding: "40px 0", textAlign: "center", color: tokens.color.textTertiary, fontSize: 13 }}>
      数据积累中，发起几次请求即可查看
    </div>
  );
}

function ServiceStatistics({
  agents,
  traces,
  hotQueries,
}: {
  agents: AgentInfo[];
  traces: AgentTrace[];
  hotQueries: { query: string; count: number }[];
}) {
  const totalRequests = agents.reduce((sum, a) => sum + a.total_requests, 0);

  // ── 请求量趋势：按 24 小时展开，无请求的时段显示 0 ──
  const hourCounts: Record<string, number> = {};
  for (let i = 0; i < 24; i++) {
    hourCounts[`${String(i).padStart(2, "0")}:00`] = 0;
  }
  traces.forEach((t) => {
    const h = new Date(t.timestamp * 1000).getHours();
    const key = `${String(h).padStart(2, "0")}:00`;
    hourCounts[key] = (hourCounts[key] || 0) + 1;
  });
  const trendData = Object.entries(hourCounts)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([hour, count]) => ({ hour, count }));

  const trendConfig = {
    data: trendData,
    xField: "hour",
    yField: "count",
    height: 240,
    marginTop: 16,
    insetTop: 24,
    scale: { y: { domainMin: 0, nice: true } },
    axis: {
      x: { ...AXIS_X_CLEAN, labelFontSize: 11 },
      y: AXIS_Y_GRID,
    },
    style: { ...COLUMN_STYLE, columnWidthRatio: 0.55 },
    label: {
      text: "count",
      position: "top" as const,
      style: { ...TOP_LABEL_STYLE, fontSize: 11 },
      formatter: (v: number) => (v > 0 ? String(v) : ""),
    },
    tooltip: {
      items: [{ field: "count", name: "请求量", valueFormatter: (v: number) => `${v} 次` }],
    },
  };

  // ── Agent 请求占比：饼图/环形图，展示各 agent 请求量占比 ──
  const requestPieData = agents
    .filter((a) => a.total_requests > 0)
    .map((a) => ({
      agent: a.agent_name,
      requests: a.total_requests,
      label:
        totalRequests > 0
          ? `${a.agent_name}  ${Math.round((a.total_requests / totalRequests) * 100)}%`
          : a.agent_name,
    }));
  const requestPieConfig = {
    data: requestPieData,
    angleField: "requests",
    colorField: "agent",
    radius: 0.85,
    innerRadius: 0.6,
    height: 240,
    scale: { color: { range: PIE_COLORS } },
    style: { stroke: "#fff", lineWidth: 2 },
    label: {
      text: "label",
      position: "outside" as const,
      style: { fontSize: 12, fontWeight: 500, fill: tokens.color.textPrimary },
    },
    legend: { color: { position: "bottom" as const, layout: { justifyContent: "center" } } },
    tooltip: {
      items: [
        {
          field: "requests",
          name: "请求数",
          valueFormatter: (v: number) =>
            `${v.toLocaleString()} 次 (${totalRequests > 0 ? Math.round((v / totalRequests) * 100) : 0}%)`,
        },
      ],
    },
    interactions: [{ type: "element-active" }],
  };

  // ── 响应延迟分布：横向柱状图，左侧=类型，每类型内按 agent 分组 ──
  const latencyData = agents.flatMap((a) => [
    { type: "常规响应", agent: a.agent_name, ms: a.regular_latency_ms },
    { type: "较慢响应", agent: a.agent_name, ms: a.slow_latency_ms },
    { type: "长尾延迟", agent: a.agent_name, ms: a.tail_latency_ms },
  ]);

  const latencyConfig = {
    data: latencyData,
    // Bar = 转置 Column：xField=左侧竖轴分类(延迟类型)，yField=水平柱长(数值)
    xField: "type",
    yField: "ms",
    colorField: "agent",
    group: true,
    height: 360,
    insetRight: 190, // 右侧留白，容纳「agent名 + 数值」标签，避免裁切
    scale: {
      y: { domainMin: 0, nice: true },
      color: { range: CHART_COLORS },
    },
    axis: {
      // 分类轴（左侧竖轴）：保留竖轴线 + 类型标签，隐藏刻度
      x: {
        title: null,
        line: true,
        lineStroke: tokens.color.textSecondary,
        lineLineWidth: 1.5,
        tick: false,
        labelFill: tokens.color.textPrimary,
        labelFontSize: 13,
      },
      // 数值轴（底部横轴）：整体隐藏，单位提示放卡片右上角
      y: false as const,
    },
    style: { radius: 0, maxWidth: 16 },
    legend: false as const,
    label: {
      text: (d: { agent: string; ms: number }) => `${d.agent}   ${d.ms}ms`,
      position: "right" as const,
      dx: 8,
      style: {
        fontSize: 13,
        fill: tokens.color.textPrimary,
        textAlign: "start" as const,   // 从柱右端向右展开，短柱标签不再向左溢出
        textBaseline: "middle" as const,
      },
    },
    tooltip: {
      items: [{ field: "ms", name: "延迟", valueFormatter: (v: number) => `${v} ms` }],
    },
  };

  // ── Token 消耗：环形图，各 agent 占比 + 消耗量 ──
  const tokenData = agents
    .filter((a) => a.total_tokens > 0)
    .map((a) => ({ agent: a.agent_name, tokens: a.total_tokens }));
  const totalTokens = tokenData.reduce((s, d) => s + d.tokens, 0);
  const tokenPieData = tokenData.map((d) => ({
    ...d,
    label:
      totalTokens > 0
        ? `${d.agent}  ${d.tokens.toLocaleString()} (${Math.round((d.tokens / totalTokens) * 100)}%)`
        : d.agent,
  }));

  const tokenPieConfig = {
    data: tokenPieData,
    angleField: "tokens",
    colorField: "agent",
    radius: 0.85,
    innerRadius: 0.6,
    height: 240,
    scale: { color: { range: PIE_COLORS } },
    style: { stroke: "#fff", lineWidth: 2 },
    label: {
      text: "label",
      position: "outside" as const,
      style: { fontSize: 12, fontWeight: 500, fill: tokens.color.textPrimary },
    },
    legend: { color: { position: "bottom" as const, layout: { justifyContent: "center" } } },
    tooltip: {
      items: [
        {
          field: "tokens",
          name: "消耗",
          valueFormatter: (v: number) =>
            `${v.toLocaleString()} tokens (${totalTokens > 0 ? Math.round((v / totalTokens) * 100) : 0}%)`,
        },
      ],
    },
    interactions: [{ type: "element-active" }],
  };

  const hotColumns = [
    { title: "查询", dataIndex: "query", key: "query", ellipsis: true },
    { title: "次数", dataIndex: "count", key: "count", width: 70, render: (v: number) => <span style={{ fontWeight: 600 }}>{v}</span> },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {/* Row 1: 请求量趋势 + Agent 请求占比 */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <Panel title="请求量趋势（24h）">
          <Column key={`trend-${traces.length}`} {...trendConfig} />
        </Panel>
        <Panel title="Agent 请求占比">
          {requestPieData.length > 0 ? (
            <Pie key={`req-pie-${totalRequests}`} {...requestPieConfig} />
          ) : (
            <ChartEmpty />
          )}
        </Panel>
      </div>
      {/* Row 2: 响应延迟分布（整行宽，右侧需容纳长标签） */}
      <Panel
        title="响应延迟分布"
        extra={<span style={{ fontSize: 12, fontWeight: 600, color: tokens.color.textSecondary }}>延迟(ms)</span>}
      >
        {latencyData.some((d) => d.ms > 0) ? (
          <Bar key={`latency-${agents.reduce((s, a) => s + a.regular_latency_ms, 0)}`} {...latencyConfig} />
        ) : (
          <ChartEmpty />
        )}
      </Panel>
      {/* Row 3: Token 消耗 */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <Panel title="Token 消耗">
          {tokenData.length > 0 ? (
            <Pie key={`token-pie-${totalTokens}`} {...tokenPieConfig} />
          ) : (
            <ChartEmpty />
          )}
        </Panel>
        <Panel title="热门查询 Top 10">
          <Table
            dataSource={hotQueries}
            columns={hotColumns}
            rowKey="query"
            pagination={false}
            size="small"
          />
        </Panel>
      </div>
    </div>
  );
}

// ─── Real-Time Metrics ───────────────────────────────────────────────────────

function ErrorRingGauge({ errorRate }: { errorRate: number }) {
  const pct = Math.round(errorRate * 10000) / 100;
  const color = pct < 5 ? tokens.color.success : pct < 10 ? tokens.color.warning : tokens.color.danger;
  const radius = 50;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (Math.min(pct, 100) / 100) * circumference;

  return (
    <div style={{ textAlign: "center" }}>
      <svg width={140} height={140}>
        <circle cx={70} cy={70} r={radius} fill="none" stroke={tokens.color.borderSubtle} strokeWidth={12} />
        <circle
          cx={70} cy={70} r={radius} fill="none"
          stroke={color} strokeWidth={12}
          strokeDasharray={circumference} strokeDashoffset={offset}
          strokeLinecap="round" transform="rotate(-90 70 70)"
          style={{ transition: "stroke-dashoffset 0.6s ease" }}
        />
        <text x={70} y={65} textAnchor="middle" fontSize={24} fontWeight={700} fill={color}>{pct}%</text>
        <text x={70} y={88} textAnchor="middle" fontSize={12} fill={tokens.color.textSecondary}>错误率</text>
      </svg>
    </div>
  );
}

function RealTimeMetrics({
  errorRate,
  concurrentConnections,
  requestLog,
}: {
  errorRate: number;
  concurrentConnections: number;
  requestLog: RequestLogEntry[];
}) {
  const logColumns = [
    {
      title: "时间",
      dataIndex: "timestamp",
      key: "time",
      width: 80,
      render: (v: number) => <span style={{ color: tokens.color.textSecondary, fontSize: 12 }}>{formatTime(v)}</span>,
    },
    { title: "Agent", dataIndex: "agent_name", key: "agent", width: 130 },
    {
      title: "耗时",
      dataIndex: "duration_ms",
      key: "duration",
      width: 80,
      render: (v: number) => <span style={{ fontWeight: 500 }}>{v}ms</span>,
    },
    {
      title: "状态",
      dataIndex: "status",
      key: "status",
      width: 70,
      render: (s: string) => (
        <Tag style={{
          color: s === "success" ? tokens.color.success : tokens.color.danger,
          backgroundColor: s === "success" ? tokens.color.successLight : tokens.color.dangerLight,
          border: "none",
          fontWeight: 500,
          borderRadius: tokens.radius.tag,
        }}>
          {s === "success" ? "成功" : "失败"}
        </Tag>
      ),
    },
  ];

  return (
    <div style={{ display: "grid", gridTemplateColumns: "auto auto 1fr", gap: 16, alignItems: "stretch" }}>
      <Card size="small" style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
        <ErrorRingGauge errorRate={errorRate} />
      </Card>
      <Card size="small" style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
        <div style={{ textAlign: "center", padding: "16px 32px" }}>
          <div style={{ fontSize: 48, fontWeight: 700, color: tokens.color.primary, lineHeight: 1 }}>
            {concurrentConnections}
          </div>
          <div style={{ color: tokens.color.textSecondary, fontSize: 13, marginTop: 8 }}>活跃 SSE 连接</div>
        </div>
      </Card>
      <Card title="实时请求日志" size="small">
        <Table
          dataSource={requestLog.slice(-20)}
          columns={logColumns}
          rowKey="trace_id"
          pagination={false}
          size="small"
          scroll={{ y: 220 }}
        />
      </Card>
    </div>
  );
}

// ─── Main Page ──────────────────────────────────────────────────────────────

export default function ObservabilityPage() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchSnapshot = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/observability`);
      if (res.ok) {
        const data = await res.json();
        setSnapshot(data);
      }
    } catch {
      // backend not ready
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSnapshot();
    const timer = setInterval(fetchSnapshot, 2000);
    return () => clearInterval(timer);
  }, [fetchSnapshot]);

  if (loading) {
    return (
      <div style={{ textAlign: "center", padding: 120 }}>
        <Spin size="large" />
        <div style={{ marginTop: 16, color: tokens.color.textSecondary }}>加载看板数据...</div>
      </div>
    );
  }

  if (!snapshot) {
    return (
      <div style={{ textAlign: "center", padding: 120 }}>
        <Empty description="无法连接后端服务，请确认 API 已启动" />
      </div>
    );
  }

  const { agents, recent_traces, error_rate, concurrent_connections, request_log, hot_queries } = snapshot;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      {/* Top Metrics */}
      <MetricsSummary agents={agents} errorRate={error_rate} connections={concurrent_connections} />

      {/* Agent Status */}
      <div>
        <h3 style={{ fontSize: 16, fontWeight: 600, color: tokens.color.textPrimary, margin: "0 0 12px" }}>Agent 运行状态</h3>
        {agents.length > 0 ? (
          <AgentStatusCards agents={agents} />
        ) : (
          <Card><Empty description="暂无 Agent 数据，请先发送消息触发 Agent 调用" /></Card>
        )}
      </div>

      {/* Execution Path */}
      <div>
        <h3 style={{ fontSize: 16, fontWeight: 600, color: tokens.color.textPrimary, margin: "0 0 12px" }}>执行路径可视化</h3>
        {recent_traces.length > 0 ? (
          <ExecutionPathView traces={recent_traces} />
        ) : (
          <Panel><Empty description="暂无执行记录" /></Panel>
        )}
      </div>

      {/* Service Statistics */}
      <div>
        <h3 style={{ fontSize: 16, fontWeight: 600, color: tokens.color.textPrimary, margin: "0 0 12px" }}>服务统计</h3>
        <ServiceStatistics agents={agents} traces={recent_traces} hotQueries={hot_queries} />
      </div>

      {/* Real-Time */}
      <div>
        <h3 style={{ fontSize: 16, fontWeight: 600, color: tokens.color.textPrimary, margin: "0 0 12px" }}>实时监控</h3>
        <RealTimeMetrics
          errorRate={error_rate}
          concurrentConnections={concurrent_connections}
          requestLog={request_log}
        />
      </div>
    </div>
  );
}
