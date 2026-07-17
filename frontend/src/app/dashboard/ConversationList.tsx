"use client";

import { useState } from "react";
import { Button, Input, Popconfirm } from "antd";
import {
  PlusOutlined,
  EditOutlined,
  DeleteOutlined,
  CheckOutlined,
  CloseOutlined,
  MessageOutlined,
} from "@ant-design/icons";
import { tokens } from "@/styles/design-tokens";

interface Conversation {
  id: string;
  title: string;
  agent: string;
  createdAt: number;
  updatedAt: number;
}

interface ConversationListProps {
  conversations: Conversation[];
  activeId: string;
  onSelect: (id: string) => void;
  onCreate: () => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
}

export default function ConversationList({
  conversations,
  activeId,
  onSelect,
  onCreate,
  onRename,
  onDelete,
}: ConversationListProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");

  const startRename = (id: string, currentTitle: string) => {
    setEditingId(id);
    setEditValue(currentTitle);
  };

  const confirmRename = () => {
    if (editingId && editValue.trim()) {
      onRename(editingId, editValue.trim());
    }
    setEditingId(null);
  };

  const cancelRename = () => {
    setEditingId(null);
  };

  const formatTime = (ts: number) => {
    const d = new Date(ts);
    const now = new Date();
    if (d.toDateString() === now.toDateString()) {
      return d.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
    }
    return d.toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" });
  };

  return (
    <div
      style={{
        width: 260,
        borderRight: `1px solid ${tokens.color.borderCard}`,
        display: "flex",
        flexDirection: "column",
        height: "100%",
        backgroundColor: "#fff",
      }}
    >
      <div style={{ padding: "16px 12px 12px" }}>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={onCreate}
          block
          style={{ borderRadius: tokens.radius.input, height: 38 }}
        >
          新建对话
        </Button>
      </div>

      <div style={{ flex: 1, overflow: "auto", padding: "0 8px 8px" }}>
        {conversations.map((conv) => (
          <div
            key={conv.id}
            className="conv-item"
            onClick={() => onSelect(conv.id)}
            style={{
              padding: "10px 12px",
              borderRadius: tokens.radius.input,
              marginBottom: 4,
              cursor: "pointer",
              backgroundColor: conv.id === activeId ? tokens.color.primaryLight : "transparent",
              border: conv.id === activeId ? `1px solid ${tokens.color.primary}33` : "1px solid transparent",
              transition: "all 0.2s ease",
            }}
          >
            {editingId === conv.id ? (
              <div style={{ display: "flex", gap: 4, alignItems: "center" }}>
                <Input
                  size="small"
                  value={editValue}
                  onChange={(e) => setEditValue(e.target.value)}
                  onPressEnter={confirmRename}
                  onKeyDown={(e) => e.key === "Escape" && cancelRename()}
                  autoFocus
                  style={{ flex: 1 }}
                />
                <CheckOutlined
                  onClick={(e) => { e.stopPropagation(); confirmRename(); }}
                  style={{ color: tokens.color.success, fontSize: 12 }}
                />
                <CloseOutlined
                  onClick={(e) => { e.stopPropagation(); cancelRename(); }}
                  style={{ color: tokens.color.textSecondary, fontSize: 12 }}
                />
              </div>
            ) : (
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <MessageOutlined style={{ color: conv.id === activeId ? tokens.color.primary : tokens.color.textTertiary, fontSize: 14, flexShrink: 0 }} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div
                    style={{
                      fontSize: 13,
                      fontWeight: conv.id === activeId ? 500 : 400,
                      color: conv.id === activeId ? tokens.color.textPrimary : tokens.color.textSecondary,
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {conv.title}
                  </div>
                  <div style={{ fontSize: 11, color: tokens.color.textTertiary, marginTop: 2 }}>
                    {formatTime(conv.updatedAt)}
                  </div>
                </div>
                <div
                  style={{ display: "flex", gap: 4, opacity: conv.id === activeId ? 1 : 0, transition: "opacity 0.2s" }}
                  className="conv-actions"
                >
                  <EditOutlined
                    onClick={(e) => { e.stopPropagation(); startRename(conv.id, conv.title); }}
                    style={{ fontSize: 12, color: tokens.color.textSecondary }}
                  />
                  <Popconfirm
                    title="确定删除此对话？"
                    onConfirm={(e) => { e?.stopPropagation(); onDelete(conv.id); }}
                    onCancel={(e) => e?.stopPropagation()}
                    okText="删除"
                    cancelText="取消"
                  >
                    <DeleteOutlined
                      onClick={(e) => e.stopPropagation()}
                      style={{ fontSize: 12, color: tokens.color.danger }}
                    />
                  </Popconfirm>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
