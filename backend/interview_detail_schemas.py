from pydantic import BaseModel
from typing import Optional, Dict, List

class AnswerDetail(BaseModel):
    answer_id: int
    answer_text: str
    score: Dict
    created_at: str

class QuestionDetail(BaseModel):
    question_id: int
    question_text: str
    category: str
    difficulty: str
    latest_answer: Optional[AnswerDetail] = None

class InterviewDetailResponse(BaseModel):
    interview_id: int
    job_title: Optional[str]
    created_at: str
    questions: List[QuestionDetail]
