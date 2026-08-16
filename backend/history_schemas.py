from pydantic import BaseModel
from typing import List, Optional

class InterviewHistoryItem(BaseModel):
    interview_id: int
    job_title: Optional[str]
    created_at: str
    total_questions: int
    answered_questions: int
    average_score: float

class InterviewHistoryResponse(BaseModel):
    items: List[InterviewHistoryItem]
