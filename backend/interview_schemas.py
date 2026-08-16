from pydantic import BaseModel
from typing import Optional, List

class CreateInterviewRequest(BaseModel):
    resume_id: int
    job_title: Optional[str] = None
    difficulty: str = "junior"  # you can use "junior" / "mid"
    num_questions: int = 10

class QuestionOut(BaseModel):
    id: int
    question_text: str
    category: str
    difficulty: str

    class Config:
        from_attributes = True

class CreateInterviewResponse(BaseModel):
    interview_id: int
    questions: List[QuestionOut]
