"use client";

import { Card, Form, Input, Button, Space, message, Descriptions, Tag, Spin } from "antd";
import { SaveOutlined, ApiOutlined, ReloadOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

interface Config {
  deepseek_api_key: string;
  deepseek_base_url: string;
  siliconflow_api_key: string;
  siliconflow_base_url: string;
  embedding_model: string;
  reranker_model: string;
  knowledge_base_path: string;
  price_model_path: string;
  chroma_persist_dir: string;
}

interface TestResult {
  siliconflow_embedding?: { status: string; dimension?: number; message?: string };
  deepseek_llm?: { status: string; model?: string; message?: string };
}

export default function ConfigPage() {
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(false);
  const [testing, setTesting] = useState(false);
  const [config, setConfig] = useState<Config | null>(null);
  const [testResult, setTestResult] = useState<TestResult | null>(null);

  const fetchConfig = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/config`);
      const data = await res.json();
      setConfig(data);
      form.setFieldsValue(data);
    } catch {
      message.error("无法连接后端服务");
    }
  };

  useEffect(() => {
    fetchConfig();
  }, []);

  const handleSave = async (values: Partial<Config>) => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/config`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(values),
      });
      const data = await res.json();
      message.success(`配置已更新: ${data.updated?.join(", ")}`);
      await fetchConfig();
    } catch {
      message.error("保存失败");
    } finally {
      setLoading(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await fetch(`${API_BASE}/api/config/test-connection`, { method: "POST" });
      const data = await res.json();
      setTestResult(data);
    } catch {
      message.error("测试请求失败");
    } finally {
      setTesting(false);
    }
  };

  return (
    <div style={{ maxWidth: 800 }}>
      <Card title="API 配置" extra={<Button icon={<ReloadOutlined />} onClick={fetchConfig}>刷新</Button>}>
        <Form form={form} layout="vertical" onFinish={handleSave}>
          <Card type="inner" title="DeepSeek LLM" style={{ marginBottom: 16 }}>
            <Form.Item label="API Key" name="deepseek_api_key">
              <Input.Password placeholder="sk-..." />
            </Form.Item>
            <Form.Item label="Base URL" name="deepseek_base_url">
              <Input placeholder="https://api.deepseek.com" />
            </Form.Item>
          </Card>

          <Card type="inner" title="硅基流动 (Embedding + Reranker)" style={{ marginBottom: 16 }}>
            <Form.Item label="API Key" name="siliconflow_api_key">
              <Input.Password placeholder="sk-..." />
            </Form.Item>
            <Form.Item label="Base URL" name="siliconflow_base_url">
              <Input placeholder="https://api.siliconflow.cn/v1" />
            </Form.Item>
            <Form.Item label="Embedding 模型" name="embedding_model">
              <Input placeholder="BAAI/bge-m3" />
            </Form.Item>
            <Form.Item label="Reranker 模型" name="reranker_model">
              <Input placeholder="BAAI/bge-reranker-v2-m3" />
            </Form.Item>
          </Card>

          <Card type="inner" title="数据路径" style={{ marginBottom: 16 }}>
            <Form.Item label="知识库路径" name="knowledge_base_path">
              <Input placeholder="/path/to/knowledge_base" />
            </Form.Item>
            <Form.Item label="电价预测模型路径" name="price_model_path">
              <Input placeholder="/path/to/v1/model" />
            </Form.Item>
          </Card>

          <Space>
            <Button type="primary" htmlType="submit" icon={<SaveOutlined />} loading={loading}>
              保存配置
            </Button>
            <Button icon={<ApiOutlined />} onClick={handleTest} loading={testing}>
              测试连接
            </Button>
          </Space>
        </Form>
      </Card>

      {testing && (
        <Card style={{ marginTop: 16, textAlign: "center" }}>
          <Spin tip="正在测试 API 连接..." />
        </Card>
      )}

      {testResult && (
        <Card title="连接测试结果" style={{ marginTop: 16 }}>
          <Descriptions column={1} bordered size="small">
            <Descriptions.Item label="硅基流动 Embedding">
              {testResult.siliconflow_embedding?.status === "ok" ? (
                <Tag color="green">正常 (维度: {testResult.siliconflow_embedding.dimension})</Tag>
              ) : (
                <Tag color="red">失败: {testResult.siliconflow_embedding?.message}</Tag>
              )}
            </Descriptions.Item>
            <Descriptions.Item label="DeepSeek LLM">
              {testResult.deepseek_llm?.status === "ok" ? (
                <Tag color="green">正常 (模型: {testResult.deepseek_llm.model})</Tag>
              ) : (
                <Tag color="red">失败: {testResult.deepseek_llm?.message}</Tag>
              )}
            </Descriptions.Item>
          </Descriptions>
        </Card>
      )}
    </div>
  );
}
