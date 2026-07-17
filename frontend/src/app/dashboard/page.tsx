"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { Input, Button, Select, Avatar, Spin, Card, DatePicker, Tag, message as antMessage } from "antd";
import {
  SendOutlined,
  RobotOutlined,
  UserOutlined,
  ThunderboltOutlined,
  SearchOutlined,
  LineChartOutlined,
  BulbOutlined,
  LikeOutlined,
  DislikeOutlined,
  LikeFilled,
  DislikeFilled,
} from "@ant-design/icons";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import dayjs from "dayjs";
import dynamic from "next/dynamic";
import ConversationList from "./ConversationList";
import { tokens } from "@/styles/design-tokens";

const PriceChart = dynamic(() => import("./PriceChart"), { ssr: false });

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
const STORAGE_KEY = "yuanyou_conversations";

interface ChartData {
  predict_date: string;
  prices: number[];
  p_base: number;
}

interface Message {
  id: string;
  role: "user" | "assistant" | "thinking";
  content: string;
  agent?: string;
  chartData?: ChartData;
  timestamp: Date;
  feedbackQuestion?: string;
  feedback?: "like" | "dislike" | null;
  experienceHit?: boolean;
}

interface Conversation {
  id: string;
  title: string;
  agent: string;
  messages: Message[];
  createdAt: number;
  updatedAt: number;
}

const AGENTS = [
  { value: "knowledge_base", label: "知识库检索", icon: <SearchOutlined /> },
  { value: "price_forecast", label: "电价预测", icon: <LineChartOutlined /> },
  { value: "full_pipeline", label: "全流程分析", icon: <ThunderboltOutlined /> },
];

const WELCOME_MESSAGE: Message = {
  id: "welcome",
  role: "assistant",
  content: "",
  timestamp: new Date(),
};

const QUICK_PROMPTS = [
  { text: "山东省电力市场最新政策有哪些？", agent: "knowledge_base" },
  { text: "预测明天的电价走势", agent: "price_forecast" },
  { text: "分析当前市场供需形势", agent: "full_pipeline" },
];

function createConversation(): Conversation {
  return {
    id: Date.now().toString(),
    title: "新对话",
    agent: "knowledge_base",
    messages: [WELCOME_MESSAGE],
    createdAt: Date.now(),
    updatedAt: Date.now(),
  };
}

function loadConversations(): Conversation[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as Conversation[];
    return parsed.map((c) => ({
      ...c,
      messages: c.messages.map((m) => ({ ...m, timestamp: new Date(m.timestamp) })),
    }));
  } catch {
    return [];
  }
}

function saveConversations(conversations: Conversation[]) {
  if (typeof window === "undefined") return;
  localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations));
}

function WelcomeGuide({ onQuickPrompt }: { onQuickPrompt: (text: string, agent: string) => void }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", flex: 1, padding: "40px 20px" }}>
      <div style={{ marginBottom: 24 }}>
        <Avatar
          size={64}
          style={{ background: tokens.color.primaryGradient }}
          icon={<ThunderboltOutlined style={{ fontSize: 28 }} />}
        />
      </div>
      <h2 style={{ fontSize: 22, fontWeight: 700, color: tokens.color.textPrimary, margin: "0 0 8px" }}>
        缘有智网 Agent 助手
      </h2>
      <p style={{ fontSize: 14, color: tokens.color.textSecondary, margin: "0 0 32px", textAlign: "center", maxWidth: 400 }}>
        面向能源行业的多智能体协同平台，支持政策检索、电价预测、市场分析
      </p>

      <div style={{ display: "flex", gap: 12, flexWrap: "wrap", justifyContent: "center", maxWidth: 640 }}>
        {QUICK_PROMPTS.map((prompt, i) => (
          <Card
            key={i}
            hoverable
            size="small"
            onClick={() => onQuickPrompt(prompt.text, prompt.agent)}
            style={{
              width: 190,
              borderRadius: tokens.radius.card,
              border: `1px solid ${tokens.color.borderCard}`,
              cursor: "pointer",
              transition: "all 0.2s ease",
            }}
            styles={{ body: { padding: "14px 16px" } }}
          >
            <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
              <BulbOutlined style={{ color: tokens.color.primary, fontSize: 16, marginTop: 2 }} />
              <span style={{ fontSize: 13, color: tokens.color.textPrimary, lineHeight: 1.5 }}>
                {prompt.text}
              </span>
            </div>
          </Card>
        ))}
      </div>

      <div style={{ marginTop: 32, display: "flex", gap: 8 }}>
        {AGENTS.map((agent) => (
          <Tag
            key={agent.value}
            style={{
              padding: "4px 12px",
              borderRadius: tokens.radius.tag,
              border: `1px solid ${tokens.color.borderCard}`,
              color: tokens.color.textSecondary,
              fontSize: 12,
            }}
          >
            {agent.icon} <span style={{ marginLeft: 4 }}>{agent.label}</span>
          </Tag>
        ))}
      </div>
    </div>
  );
}

export default function DashboardPage() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string>("");
  const [input, setInput] = useState("");
  const [selectedAgent, setSelectedAgent] = useState("knowledge_base");
  const [loading, setLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const loaded = loadConversations();
    if (loaded.length === 0) {
      const first = createConversation();
      setConversations([first]);
      setActiveId(first.id);
    } else {
      setConversations(loaded);
      setActiveId(loaded[0].id);
    }
  }, []);

  const activeConversation = conversations.find((c) => c.id === activeId);
  const messages = activeConversation?.messages ?? [WELCOME_MESSAGE];
  const isWelcomeState = messages.length === 1 && messages[0].id === "welcome";

  const persist = useCallback((updated: Conversation[]) => {
    setConversations(updated);
    saveConversations(updated);
  }, []);

  const updateMessages = useCallback((updater: (prev: Message[]) => Message[]) => {
    setConversations((prev) => {
      const updated = prev.map((c) =>
        c.id === activeId
          ? { ...c, messages: updater(c.messages), updatedAt: Date.now() }
          : c
      );
      saveConversations(updated);
      return updated;
    });
  }, [activeId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleCreateConversation = () => {
    const newConv = createConversation();
    const updated = [newConv, ...conversations];
    persist(updated);
    setActiveId(newConv.id);
    setSelectedAgent("knowledge_base");
  };

  const handleSelectConversation = (id: string) => {
    setActiveId(id);
    const conv = conversations.find((c) => c.id === id);
    if (conv) setSelectedAgent(conv.agent);
  };

  const handleRenameConversation = (id: string, title: string) => {
    const updated = conversations.map((c) =>
      c.id === id ? { ...c, title, updatedAt: Date.now() } : c
    );
    persist(updated);
  };

  const handleDeleteConversation = (id: string) => {
    const remaining = conversations.filter((c) => c.id !== id);
    if (remaining.length === 0) {
      const newConv = createConversation();
      persist([newConv]);
      setActiveId(newConv.id);
    } else {
      persist(remaining);
      if (activeId === id) {
        setActiveId(remaining[0].id);
      }
    }
  };

  const handleSend = async (overrideText?: string, overrideAgent?: string) => {
    const text = (overrideText || input).trim();
    const agent = overrideAgent || selectedAgent;
    if (!text || loading) return;

    if (overrideAgent) setSelectedAgent(overrideAgent);

    const userMsg: Message = {
      id: Date.now().toString(),
      role: "user",
      content: text,
      timestamp: new Date(),
    };
    updateMessages((prev) => {
      const filtered = prev.filter((m) => m.id !== "welcome");
      return [...filtered, userMsg];
    });
    setInput("");
    setLoading(true);

    setConversations((prev) => {
      const updated = prev.map((c) =>
        c.id === activeId ? { ...c, agent } : c
      );
      saveConversations(updated);
      return updated;
    });

    const thinkingId = `thinking-${Date.now()}`;
    updateMessages((prev) => [
      ...prev,
      { id: thinkingId, role: "thinking", content: "正在思考...", agent, timestamp: new Date() },
    ]);

    try {
      const res = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, agent }),
      });

      const reader = res.body?.getReader();
      if (!reader) return;

      const decoder = new TextDecoder();
      let buffer = "";
      let assistantContent = "";
      let thinkingContent = "";

      while (true) {
        const { done, value } = await reader.read();
        if (value) {
          buffer += decoder.decode(value, { stream: !done });
        }

        const lines = buffer.split("\n");
        buffer = done ? "" : (lines.pop() || "");

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const event = JSON.parse(line.slice(6));

            if (event.type === "thinking") {
              thinkingContent += event.content;
              updateMessages((prev) =>
                prev.map((m) => (m.id === thinkingId ? { ...m, content: thinkingContent } : m))
              );
            } else if (event.type === "experience_hit") {
              updateMessages((prev) =>
                prev.map((m) => (m.id === thinkingId ? { ...m, content: `命中经验库（原问: ${event.original_question}，已优化 ${event.optimize_count} 次）` } : m))
              );
            } else if (event.type === "chart") {
              const chartInfo = event.data as ChartData;
              updateMessages((prev) => {
                const withoutThinking = prev.filter((m) => m.id !== thinkingId);
                return [
                  ...withoutThinking,
                  {
                    id: `chart-${thinkingId}`,
                    role: "assistant" as const,
                    content: "",
                    agent,
                    chartData: chartInfo,
                    timestamp: new Date(),
                  },
                ];
              });
            } else if (event.type === "content") {
              assistantContent += event.content;
              updateMessages((prev) => {
                const existingAnswer = prev.find((m) => m.id === `answer-${thinkingId}`);
                if (existingAnswer) {
                  return prev.map((m) =>
                    m.id === `answer-${thinkingId}` ? { ...m, content: assistantContent } : m
                  );
                }
                const withoutThinking = prev.filter((m) => m.id !== thinkingId);
                return [
                  ...withoutThinking,
                  {
                    id: `answer-${thinkingId}`,
                    role: "assistant" as const,
                    content: assistantContent,
                    agent,
                    timestamp: new Date(),
                    feedbackQuestion: text,
                    feedback: null,
                  },
                ];
              });
            } else if (event.type === "error") {
              updateMessages((prev) =>
                prev.map((m) => (m.id === thinkingId ? { ...m, role: "assistant" as const, content: `错误: ${event.content}` } : m))
              );
            } else if (event.type === "feedback_prompt") {
              updateMessages((prev) =>
                prev.map((m) =>
                  m.id === `answer-${thinkingId}`
                    ? { ...m, feedbackQuestion: event.question, feedback: null }
                    : m
                )
              );
            }
          } catch {
            // skip malformed SSE
          }
        }
        if (done) break;
      }

      if (!assistantContent) {
        updateMessages((prev) => prev.filter((m) => m.id !== thinkingId));
      }

      setConversations((prev) => {
        const conv = prev.find((c) => c.id === activeId);
        if (conv && conv.title === "新对话") {
          const title = text.length > 20 ? text.slice(0, 20) + "..." : text;
          const updated = prev.map((c) =>
            c.id === activeId ? { ...c, title } : c
          );
          saveConversations(updated);
          return updated;
        }
        return prev;
      });
    } catch {
      updateMessages((prev) =>
        prev.map((m) =>
          m.id === thinkingId ? { ...m, role: "assistant" as const, content: "连接失败，请确认后端服务已启动。" } : m
        )
      );
    } finally {
      setLoading(false);
    }
  };

  const agentLabel = (value: string) => AGENTS.find((a) => a.value === value)?.label || value;

  const handleFeedback = async (msgId: string, question: string, feedback: "like" | "dislike", answerSnippet: string) => {
    updateMessages((prev) =>
      prev.map((m) => (m.id === msgId ? { ...m, feedback } : m))
    );
    try {
      await fetch(`${API_BASE}/api/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          feedback,
          answer_snippet: answerSnippet,
        }),
      });
      antMessage.success(feedback === "like" ? "感谢反馈，答案已记录" : "已记录，后续会优化该类回答");
    } catch {
      antMessage.error("反馈提交失败");
    }
  };

  return (
    <div style={{ display: "flex", height: "calc(100vh - 120px)", borderRadius: tokens.radius.card, overflow: "hidden", background: "#fff", boxShadow: tokens.shadow.card }}>
      <ConversationList
        conversations={conversations}
        activeId={activeId}
        onSelect={handleSelectConversation}
        onCreate={handleCreateConversation}
        onRename={handleRenameConversation}
        onDelete={handleDeleteConversation}
      />

      <div style={{ flex: 1, display: "flex", flexDirection: "column", background: tokens.color.pageBg }}>
        {isWelcomeState ? (
          <WelcomeGuide onQuickPrompt={(text, agent) => handleSend(text, agent)} />
        ) : (
          <div
            style={{
              flex: 1,
              overflow: "auto",
              padding: "24px 32px",
              display: "flex",
              flexDirection: "column",
              gap: 20,
            }}
          >
            {messages.filter((m) => m.id !== "welcome").map((msg) => (
              <div
                key={msg.id}
                style={{
                  display: "flex",
                  gap: 12,
                  flexDirection: msg.role === "user" ? "row-reverse" : "row",
                  alignItems: "flex-start",
                  animation: "fadeSlideIn 0.3s ease",
                }}
              >
                <Avatar
                  size={36}
                  icon={msg.role === "user" ? <UserOutlined /> : <RobotOutlined />}
                  style={{
                    background: msg.role === "user" ? tokens.color.primaryGradient : tokens.color.brandGradient,
                    flexShrink: 0,
                    boxShadow: "0 2px 8px rgba(14, 165, 233, 0.2)",
                  }}
                />
                <div
                  style={{
                    maxWidth: msg.chartData ? "95%" : "72%",
                    minWidth: msg.chartData ? 600 : undefined,
                    padding: "12px 18px",
                    borderRadius: msg.role === "user" ? "16px 16px 4px 16px" : "16px 16px 16px 4px",
                    backgroundColor: msg.role === "user"
                      ? tokens.color.primary
                      : msg.role === "thinking"
                        ? tokens.color.primaryLight
                        : "#fff",
                    color: msg.role === "user" ? "#fff" : tokens.color.textPrimary,
                    border: msg.role === "user" ? "none" : `1px solid ${tokens.color.borderCard}`,
                    boxShadow: msg.role === "user" ? "0 2px 8px rgba(14, 165, 233, 0.25)" : tokens.shadow.card,
                    lineHeight: 1.7,
                  }}
                >
                  {msg.role === "thinking" && (
                    <div style={{ color: tokens.color.primary, fontSize: 12, marginBottom: 6, fontWeight: 500 }}>
                      <Spin size="small" /> <span style={{ marginLeft: 6 }}>{agentLabel(msg.agent || "")} 思考中...</span>
                    </div>
                  )}
                  {msg.agent && msg.role === "assistant" && (
                    <div style={{ fontSize: 11, marginBottom: 6, color: tokens.color.textTertiary }}>
                      {agentLabel(msg.agent)}
                    </div>
                  )}
                  {msg.role === "user" ? (
                    <span style={{ whiteSpace: "pre-wrap" }}>{msg.content}</span>
                  ) : msg.chartData ? (
                    <PriceChart
                      predictDate={msg.chartData.predict_date}
                      prices={msg.chartData.prices}
                      pBase={msg.chartData.p_base}
                    />
                  ) : (
                    <div className="markdown-body">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                    </div>
                  )}
                  {msg.role === "assistant" && msg.feedbackQuestion && msg.agent === "knowledge_base" && (
                    <div style={{ display: "flex", gap: 8, marginTop: 10, paddingTop: 8, borderTop: `1px solid ${tokens.color.borderSubtle}` }}>
                      <Button
                        type="text"
                        size="small"
                        icon={msg.feedback === "like" ? <LikeFilled style={{ color: tokens.color.primary }} /> : <LikeOutlined />}
                        onClick={() => handleFeedback(msg.id, msg.feedbackQuestion!, "like", msg.content.slice(0, 100))}
                        disabled={msg.feedback !== null && msg.feedback !== undefined}
                        style={{ fontSize: 12, color: msg.feedback === "like" ? tokens.color.primary : tokens.color.textTertiary }}
                      >
                        有用
                      </Button>
                      <Button
                        type="text"
                        size="small"
                        icon={msg.feedback === "dislike" ? <DislikeFilled style={{ color: "#f5222d" }} /> : <DislikeOutlined />}
                        onClick={() => handleFeedback(msg.id, msg.feedbackQuestion!, "dislike", msg.content.slice(0, 100))}
                        disabled={msg.feedback !== null && msg.feedback !== undefined}
                        style={{ fontSize: 12, color: msg.feedback === "dislike" ? "#f5222d" : tokens.color.textTertiary }}
                      >
                        无用
                      </Button>
                    </div>
                  )}
                </div>
              </div>
            ))}
            <div ref={messagesEndRef} />
          </div>
        )}

        {/* Input Area */}
        <div style={{ padding: "16px 24px", borderTop: `1px solid ${tokens.color.borderSubtle}`, background: "#fff" }}>
          <div
            style={{
              display: "flex",
              gap: 10,
              alignItems: "center",
              padding: "8px 12px",
              borderRadius: tokens.radius.card,
              border: `1px solid ${tokens.color.borderCard}`,
              background: tokens.color.pageBg,
              boxShadow: tokens.shadow.input,
              transition: "border-color 0.2s, box-shadow 0.2s",
            }}
          >
            <Select
              value={selectedAgent}
              onChange={setSelectedAgent}
              options={AGENTS}
              style={{ width: 130 }}
              variant="borderless"
            />
            {selectedAgent === "price_forecast" && (
              <DatePicker
                placeholder="选择日期"
                variant="borderless"
                style={{ width: 140 }}
                onChange={(date) => {
                  if (date) {
                    const dateStr = dayjs(date).format("YYYY-MM-DD");
                    setInput((prev) => {
                      const cleaned = prev.replace(/\d{4}-\d{2}-\d{2}/g, "").trim();
                      return cleaned ? `${cleaned} ${dateStr}` : dateStr;
                    });
                  }
                }}
              />
            )}
            <Input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onPressEnter={() => handleSend()}
              placeholder={selectedAgent === "price_forecast" ? "选择日期后按回车查询电价预测..." : "输入你的问题..."}
              variant="borderless"
              style={{ flex: 1 }}
              disabled={loading}
            />
            <Button
              type="primary"
              icon={<SendOutlined />}
              onClick={() => handleSend()}
              loading={loading}
              shape="circle"
              size="large"
              style={{
                background: tokens.color.primaryGradient,
                border: "none",
                boxShadow: "0 2px 8px rgba(14, 165, 233, 0.3)",
              }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
