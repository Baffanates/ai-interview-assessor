from pydantic import BaseModel
from typing import Dict

class SubmitAnswerRequest(BaseModel):
    question_id: int
    answer_text: str

class SubmitAnswerResponse(BaseModel):
    answer_id: int
    score: Dict
