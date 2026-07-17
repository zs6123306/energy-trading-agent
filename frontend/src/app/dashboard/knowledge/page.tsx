"use client";

import { Card, Input, Button, Tag, Space, Empty } from "antd";
import { SearchOutlined } from "@ant-design/icons";
import { useState } from "react";
import { tokens } from "@/styles/design-tokens";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

interface SearchResult {
  content: string;
  source: string;
  title: string;
  province: string;
  category: string;
  score: number;
}

export default function KnowledgePage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);

  const handleSearch = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setSearched(true);
    try {
      const res = await fetch(`${API_BASE}/api/workflow/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ workflow_type: "knowledge_query", params: { query, top_k: 5 } }),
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
              if (event.step === "knowledge_base" && event.result?.data?.results) {
                setResults(event.result.data.results);
              }
            } catch {
              // skip malformed SSE
            }
          }
        }
      }
    } catch {
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ maxWidth: 900 }}>
      <Card title="知识库检索" size="small">
        <Space.Compact style={{ width: "100%", marginBottom: 20 }}>
          <Input
            placeholder="输入检索问题，如：山东省电力市场现货交易规则"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onPressEnter={handleSearch}
            size="large"
          />
          <Button
            type="primary"
            icon={<SearchOutlined />}
            onClick={handleSearch}
            loading={loading}
            size="large"
          >
            检索
          </Button>
        </Space.Compact>

        {searched && results.length === 0 && !loading && (
          <Empty description="未找到相关结果（请确认知识库已向量化）" />
        )}

        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {results.map((item, index) => (
            <div
              key={index}
              style={{
                padding: 16,
                borderRadius: tokens.radius.card,
                border: `1px solid ${tokens.color.borderCard}`,
                background: "#fff",
                transition: "box-shadow 0.2s",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                <span style={{ fontSize: 14, fontWeight: 600, color: tokens.color.textPrimary }}>
                  {item.title || "未命名文档"}
                </span>
                {item.province && <Tag color="cyan">{item.province}</Tag>}
                {item.category && <Tag color="green">{item.category}</Tag>}
                <Tag style={{ marginLeft: "auto", borderRadius: tokens.radius.tag }}>
                  相关度: {(item.score * 100).toFixed(1)}%
                </Tag>
              </div>
              <p style={{
                whiteSpace: "pre-wrap",
                maxHeight: 120,
                overflow: "auto",
                margin: "0 0 8px",
                fontSize: 13,
                color: tokens.color.textSecondary,
                lineHeight: 1.7,
              }}>
                {item.content}
              </p>
              <span style={{ fontSize: 12, color: tokens.color.textTertiary }}>
                来源: {item.source}
              </span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
