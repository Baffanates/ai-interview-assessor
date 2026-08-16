from pydantic import BaseModel
from typing import Optional

class NextQuestionResponse(BaseModel):
    interview_id: int
    is_complete: bool
    next_question_id: Optional[int] = None
    question_text: Optional[str] = None
    category: Optional[str] = None
    difficulty: Optional[str] = None
