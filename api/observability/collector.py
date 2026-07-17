"""
MetricsCollector 单例 — 线程安全的 in-memory 指标采集器
"""

import threading
import time
from collections import Counter, deque
from dataclasses import dataclass, field


@dataclass
class ExecutionNode:
    name: str
    status: str  # "pending" | "running" | "done" | "error"
    duration_ms: int
    start_time: float


@dataclass
class AgentTrace:
    trace_id: str
    agent_id: str
    agent_name: str
    nodes: list[ExecutionNode]
    total_duration_ms: int
    status: str  # "success" | "error"
    error: str | None
    timestamp: float


@dataclass
class AgentStats:
    agent_id: str
    agent_name: str
    status: str = "空闲"  # "空闲" | "运行中" | "离线"
    total_requests: int = 0
    today_requests: int = 0
    total_errors: int = 0
    latencies: list = field(default_factory=list)  # 保留最近 500 个延迟样本
    total_tokens: int = 0
    start_time: float = 0
    last_request_time: float | None = None
    is_running: bool = False
    running_until: float = 0  # "运行中"状态最少持续到的时间戳


@dataclass
class ObservabilitySnapshot:
    agents: list[dict]
    recent_traces: list[dict]
    error_rate: float
    concurrent_connections: int
    request_log: list[dict]
    hot_queries: list[dict]


class MetricsCollector:
    _instance: "MetricsCollector | None" = None
    _lock = threading.Lock()

    def __init__(self):
        self._traces: deque[AgentTrace] = deque(maxlen=200)
        self._errors: deque[dict] = deque(maxlen=50)
        self._request_log: deque[dict] = deque(maxlen=500)
        self._agent_stats: dict[str, AgentStats] = {}
        self._hot_queries: Counter = Counter()
        self._start_time = time.time()
        self._active_connections = 0

    @classmethod
    def get_instance(cls) -> "MetricsCollector":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def register_agent(self, agent_id: str, agent_name: str):
        if agent_id not in self._agent_stats:
            self._agent_stats[agent_id] = AgentStats(
                agent_id=agent_id,
                agent_name=agent_name,
                start_time=time.time(),
            )

    def record_trace(self, trace: AgentTrace):
        self._traces.append(trace)

        stats = self._agent_stats.get(trace.agent_id)
        if stats is None:
            return

        stats.total_requests += 1
        stats.today_requests += 1
        stats.last_request_time = trace.timestamp
        stats.latencies.append(trace.total_duration_ms)
        if len(stats.latencies) > 500:
            stats.latencies.pop(0)

        stats.is_running = False
        # "运行中"至少保持3秒，确保轮询能捕获到状态变化
        stats.running_until = time.time() + 3

        if trace.status == "error":
            stats.total_errors += 1
            stats.status = "离线"
        else:
            stats.status = "空闲"

    def record_error(self, agent_id: str, error: str):
        self._errors.append({
            "agent_id": agent_id,
            "error": error,
            "timestamp": time.time(),
        })

        stats = self._agent_stats.get(agent_id)
        if stats:
            stats.total_errors += 1

    def log_request(self, entry: dict):
        self._request_log.append(entry)

    def record_query(self, query: str):
        self._hot_queries[query] += 1

    def set_agent_running(self, agent_id: str, running: bool):
        stats = self._agent_stats.get(agent_id)
        if stats:
            stats.is_running = running
            if running:
                stats.status = "运行中"

    def set_active_connections(self, count: int):
        self._active_connections = count

    def get_snapshot(self) -> ObservabilitySnapshot:
        now = time.time()
        agents = []

        for agent_id, stats in self._agent_stats.items():
            uptime = int(now - stats.start_time) if stats.start_time > 0 else 0

            # 计算延迟分位数
            avg_lat = 0
            p50_lat = 0
            p95_lat = 0
            p99_lat = 0
            if stats.latencies:
                sorted_lats = sorted(stats.latencies)
                n = len(sorted_lats)
                avg_lat = sum(sorted_lats) // n
                p50_lat = sorted_lats[n // 2]
                p95_idx = int(n * 0.95)
                p99_idx = int(n * 0.99)
                p95_lat = sorted_lats[min(p95_idx, n - 1)]
                p99_lat = sorted_lats[min(p99_idx, n - 1)]

            # 状态判定: 运行中(含最小保持时间) > 离线(有错误) > 空闲
            if stats.is_running or (stats.running_until > 0 and now < stats.running_until):
                health = "运行中"
            elif stats.total_errors > 0:
                health = "离线"
            else:
                health = "空闲"

            agents.append({
                "agent_id": stats.agent_id,
                "agent_name": stats.agent_name,
                "status": health,
                "total_requests": stats.total_requests,
                "today_requests": stats.today_requests,
                "total_errors": stats.total_errors,
                "avg_latency_ms": avg_lat,
                "regular_latency_ms": p50_lat,
                "slow_latency_ms": p95_lat,
                "tail_latency_ms": p99_lat,
                "total_tokens": stats.total_tokens,
                "uptime_seconds": uptime,
                "last_request_time": stats.last_request_time,
            })

        # 错误率
        total_req = sum(s.total_requests for s in self._agent_stats.values())
        total_err = sum(s.total_errors for s in self._agent_stats.values())
        error_rate = (total_err / total_req) if total_req > 0 else 0.0

        # traces 转 dict
        recent_traces = []
        for t in self._traces:
            recent_traces.append({
                "trace_id": t.trace_id,
                "agent_id": t.agent_id,
                "agent_name": t.agent_name,
                "nodes": [
                    {"name": n.name, "status": n.status, "duration_ms": n.duration_ms}
                    for n in t.nodes
                ],
                "total_duration_ms": t.total_duration_ms,
                "status": t.status,
                "error": t.error,
                "timestamp": t.timestamp,
            })

        # hot queries top 10
        hot_queries = [
            {"query": q, "count": c}
            for q, c in self._hot_queries.most_common(10)
        ]

        # request log (最近 20 条)
        request_log = list(self._request_log)[-20:]

        return ObservabilitySnapshot(
            agents=agents,
            recent_traces=recent_traces,
            error_rate=round(error_rate, 4),
            concurrent_connections=self._active_connections,
            request_log=request_log,
            hot_queries=hot_queries,
        )


def get_collector() -> MetricsCollector:
    return MetricsCollector.get_instance()
