"""
经验沉淀库 - 将问答对沉淀为 Markdown，支持相似问题直接命中

机制:
1. 每次用户提问+获得回答后，保存到 experience.md
2. 下次有相似问题时，先查经验库，命中则直接返回（跳过 RAG）
3. experience.md 可人工编辑优化，也会被模型自动优化
4. 用 embedding 余弦相似度做匹配，阈值可调
5. 用户可以通过点赞/差评反馈答案质量
6. 差评答案会被标记，下次遇到相似问题会重新走 RAG 而不是复用

文件格式 (experience.md):
---
## Q: 用户问题
**关键词**: keyword1, keyword2
**优化次数**: 3
**评分**: 👍 5 / 👎 1
**最后更新**: 2026-06-03

用户问的是...答案是...

---

反馈日志 (feedback_log.md):
记录所有用户反馈，供人工审阅和模型优化参考
"""

import hashlib
import os
import re
import time
import uuid
from dataclasses import dataclass
from datetime import date, datetime

from agents.knowledge_base.embedding import get_embeddings


@dataclass(frozen=True)
class ExperienceEntry:
    question: str
    keywords: list[str]
    answer: str
    optimize_count: int
    last_updated: str
    entry_hash: str
    likes: int = 0
    dislikes: int = 0


EXPERIENCE_DIR = os.getenv(
    "EXPERIENCE_STORE_DIR",
    os.path.join(os.path.dirname(__file__), "..", "..", "data", "experience"),
)
EXPERIENCE_FILE = os.path.join(EXPERIENCE_DIR, "experience.md")
SIMILARITY_THRESHOLD = float(os.getenv("EXPERIENCE_MATCH_THRESHOLD", "0.88"))


def _ensure_dir():
    os.makedirs(EXPERIENCE_DIR, exist_ok=True)


def _hash_question(q: str) -> str:
    normalized = re.sub(r"\s+", "", q.strip().lower())
    return hashlib.md5(normalized.encode()).hexdigest()[:12]


def parse_experience_file() -> list[ExperienceEntry]:
    """解析 experience.md，返回所有经验条目"""
    if not os.path.exists(EXPERIENCE_FILE):
        return []

    with open(EXPERIENCE_FILE, "r", encoding="utf-8") as f:
        content = f.read()

    entries = []
    blocks = re.split(r"\n---\s*\n", content)

    for block in blocks:
        block = block.strip()
        if not block:
            continue

        q_match = re.search(r"^##\s*Q:\s*(.+)$", block, re.MULTILINE)
        if not q_match:
            continue

        question = q_match.group(1).strip()

        kw_match = re.search(r"\*\*关键词\*\*:\s*(.+)$", block, re.MULTILINE)
        keywords = [k.strip() for k in kw_match.group(1).split(",") if k.strip()] if kw_match else []

        count_match = re.search(r"\*\*优化次数\*\*:\s*(\d+)", block)
        optimize_count = int(count_match.group(1)) if count_match else 0

        score_match = re.search(r"\*\*评分\*\*:.*?👍\s*(\d+).*?👎\s*(\d+)", block)
        likes = int(score_match.group(1)) if score_match else 0
        dislikes = int(score_match.group(2)) if score_match else 0

        date_match = re.search(r"\*\*最后更新\*\*:\s*(.+)$", block, re.MULTILINE)
        last_updated = date_match.group(1).strip() if date_match else ""

        # 答案是 metadata 行之后的内容
        lines = block.split("\n")
        answer_lines = []
        past_metadata = False
        for line in lines:
            if past_metadata:
                answer_lines.append(line)
            elif line.startswith("**最后更新**"):
                past_metadata = True

        answer = "\n".join(answer_lines).strip()
        if not answer:
            continue

        entries.append(ExperienceEntry(
            question=question,
            keywords=keywords,
            answer=answer,
            optimize_count=optimize_count,
            last_updated=last_updated,
            entry_hash=_hash_question(question),
            likes=likes,
            dislikes=dislikes,
        ))

    return entries


def save_experience_entry(question: str, answer: str, keywords: list[str] | None = None):
    """保存一条新的经验，或更新已有条目"""
    _ensure_dir()
    entries = parse_experience_file()

    new_hash = _hash_question(question)
    today = date.today().isoformat()

    existing_idx = None
    for i, entry in enumerate(entries):
        if entry.entry_hash == new_hash:
            existing_idx = i
            break

    if existing_idx is not None:
        old = entries[existing_idx]
        updated = ExperienceEntry(
            question=question,
            keywords=keywords or old.keywords,
            answer=answer,
            optimize_count=old.optimize_count + 1,
            last_updated=today,
            entry_hash=new_hash,
            likes=old.likes,
            dislikes=old.dislikes,
        )
        entries[existing_idx] = updated
    else:
        entries.append(ExperienceEntry(
            question=question,
            keywords=keywords or [],
            answer=answer,
            optimize_count=0,
            last_updated=today,
            entry_hash=new_hash,
            likes=0,
            dislikes=0,
        ))

    _write_experience_file(entries)


def _write_experience_file(entries: list[ExperienceEntry]):
    """将所有条目写回 experience.md"""
    _ensure_dir()
    blocks = []
    for entry in entries:
        kw_str = ", ".join(entry.keywords) if entry.keywords else "待补充"
        block = (
            f"## Q: {entry.question}\n"
            f"**关键词**: {kw_str}\n"
            f"**优化次数**: {entry.optimize_count}\n"
            f"**评分**: 👍 {entry.likes} / 👎 {entry.dislikes}\n"
            f"**最后更新**: {entry.last_updated}\n\n"
            f"{entry.answer}"
        )
        blocks.append(block)

    content = "\n\n---\n\n".join(blocks)
    if content:
        content += "\n"

    with open(EXPERIENCE_FILE, "w", encoding="utf-8") as f:
        f.write(content)


async def find_similar_experience(query: str) -> ExperienceEntry | None:
    """
    用 embedding 相似度匹配经验库中的问题。
    超过阈值则返回命中的条目，否则返回 None。
    差评过多的条目（👎 > 👍 且 👎 >= 2）不会被命中，强制重新走 RAG。
    """
    entries = parse_experience_file()
    if not entries:
        return None

    # 过滤掉差评过多的条目
    eligible = [e for e in entries if not (e.dislikes >= 2 and e.dislikes > e.likes)]
    if not eligible:
        return None

    try:
        all_texts = [query] + [e.question for e in eligible]
        embeddings = await get_embeddings(all_texts)
    except Exception:
        return None

    query_emb = embeddings[0]
    best_score = 0.0
    best_entry = None

    for i, entry in enumerate(eligible):
        entry_emb = embeddings[i + 1]
        score = _cosine_similarity(query_emb, entry_emb)
        if score > best_score:
            best_score = score
            best_entry = entry

    if best_score >= SIMILARITY_THRESHOLD and best_entry is not None:
        return best_entry

    return None


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def generate_feedback_id(question: str) -> str:
    """为一次问答生成 feedback_id，用于前端回传反馈"""
    return f"{_hash_question(question)}_{uuid.uuid4().hex[:6]}"


def record_feedback(question: str, feedback: str, answer_snippet: str = ""):
    """
    记录用户反馈。

    feedback: "like" 或 "dislike"
    同时更新 experience.md 中对应条目的评分，并追加到 feedback_log.md。
    """
    _ensure_dir()
    entries = parse_experience_file()
    q_hash = _hash_question(question)

    # 更新 experience.md 中的评分
    for i, entry in enumerate(entries):
        if entry.entry_hash == q_hash:
            new_likes = entry.likes + (1 if feedback == "like" else 0)
            new_dislikes = entry.dislikes + (1 if feedback == "dislike" else 0)
            entries[i] = ExperienceEntry(
                question=entry.question,
                keywords=entry.keywords,
                answer=entry.answer,
                optimize_count=entry.optimize_count,
                last_updated=entry.last_updated,
                entry_hash=entry.entry_hash,
                likes=new_likes,
                dislikes=new_dislikes,
            )
            _write_experience_file(entries)
            break

    # 追加到 feedback_log.md（人工审阅用）
    log_file = os.path.join(EXPERIENCE_DIR, "feedback_log.md")
    emoji = "👍" if feedback == "like" else "👎"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    snippet = answer_snippet[:100] if answer_snippet else ""

    log_entry = f"- [{timestamp}] {emoji} **{question}**"
    if snippet:
        log_entry += f"\n  > {snippet}..."
    log_entry += "\n"

    with open(log_file, "a", encoding="utf-8") as f:
        f.write(log_entry)


def get_disliked_context(query: str) -> list[str]:
    """
    获取与当前 query 相似的差评答案片段，用于提示 LLM 避免类似回答。
    """
    entries = parse_experience_file()
    disliked = [e for e in entries if e.dislikes > e.likes and e.dislikes >= 2]
    if not disliked:
        return []
    return [f"以下回答被用户标记为无用，请避免类似表述: {e.answer[:200]}" for e in disliked[:3]]
