"use client";

import { Card, Button, Steps, Typography, Tag } from "antd";
import { PlayCircleOutlined } from "@ant-design/icons";
import { useState } from "react";

const { Text } = Typography;

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

interface WorkflowEvent {
  event: string;
  agent_id?: string;
  data?: Record<string, unknown>;
}

export default function WorkflowPage() {
  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState<WorkflowEvent[]>([]);
  const [currentStep, setCurrentStep] = useState(-1);

  const runWorkflow = async () => {
    setRunning(true);
    setEvents([]);
    setCurrentStep(0);

    try {
      const res = await fetch(`${API_BASE}/api/workflow/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          workflow_type: "full_pipeline",
          params: { query: "山东省明日电价预测", province: "山东" },
        }),
      });

      const reader = res.body?.getReader();
      if (!reader) return;

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            try {
              const event = JSON.parse(line.slice(6));
              setEvents((prev) => [...prev, event]);
              if (event.event === "start") {
                setCurrentStep((prev) => prev + 1);
              }
            } catch {
              // skip
            }
          }
        }
      }
    } catch {
      setEvents((prev) => [...prev, { event: "error", data: { message: "连接失败" } }]);
    } finally {
      setRunning(false);
    }
  };

  const steps = [
    { title: "电价预测", content: "调用预测模型" },
    { title: "知识库检索", content: "RAG 检索相关政策" },
    { title: "策略生成", content: "综合分析出报价建议" },
  ];

  return (
    <div>
      <Card
        title="工作流执行"
        extra={
          <Button
            type="primary"
            icon={<PlayCircleOutlined />}
            onClick={runWorkflow}
            loading={running}
          >
            运行完整 Pipeline
          </Button>
        }
      >
        <Steps current={currentStep} items={steps} style={{ marginBottom: 24 }} />

        <Card type="inner" title="执行日志" style={{ maxHeight: 400, overflow: "auto" }}>
          {events.length === 0 ? (
            <Text type="secondary">点击"运行完整 Pipeline"开始执行</Text>
          ) : (
            events.map((evt, i) => (
              <div key={i} style={{ marginBottom: 8, fontFamily: "monospace", fontSize: 13 }}>
                <Tag color={evt.event === "error" ? "red" : evt.event === "complete" ? "green" : "blue"}>
                  {evt.event}
                </Tag>
                {evt.agent_id && <Text code>{evt.agent_id}</Text>}
                {evt.data && (
                  <pre style={{ margin: "4px 0 0 24px", fontSize: 12, color: "#666" }}>
                    {JSON.stringify(evt.data, null, 2).slice(0, 500)}
                  </pre>
                )}
              </div>
            ))
          )}
        </Card>
      </Card>
    </div>
  );
}
