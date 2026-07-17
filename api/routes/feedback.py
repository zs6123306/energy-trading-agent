"""
用户反馈端点 - 接收点赞/差评，沉淀到经验库
"""

import json

from fastapi import APIRouter
from pydantic import BaseModel

from agents.knowledge_base.experience_store import record_feedback

router = APIRouter()


class FeedbackRequest(BaseModel):
    question: str
    feedback: str  # "like" or "dislike"
    answer_snippet: str = ""


@router.post("/feedback")
async def submit_feedback(request: FeedbackRequest):
    """接收用户对回答的反馈（点赞/差评）"""
    if request.feedback not in ("like", "dislike"):
        return {"status": "error", "message": "feedback must be 'like' or 'dislike'"}

    try:
        record_feedback(
            question=request.question,
            feedback=request.feedback,
            answer_snippet=request.answer_snippet,
        )
        return {"status": "success", "message": "反馈已记录"}
    except Exception as e:
        return {"status": "error", "message": str(e)}
