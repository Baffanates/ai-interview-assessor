from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
import os
import shutil
from sqlalchemy.orm import Session
from auth import get_current_user

from database import engine, get_db
from models import Base, User
from schemas import UserCreate, UserOut
from security import hash_password
from security import verify_password, create_access_token
from interview_schemas import CreateInterviewRequest, CreateInterviewResponse, QuestionOut
from llm_questions import generate_questions_from_resume
from models import Interview, Question, Resume

from answer_schemas import SubmitAnswerRequest, SubmitAnswerResponse
from llm_assess import assess_answer
from models import Answer, Question

from sqlalchemy import func
from history_schemas import InterviewHistoryResponse, InterviewHistoryItem
from models import Interview, Question, Answer
from interview_detail_schemas import InterviewDetailResponse
from sqlalchemy import desc
from interview_detail_schemas import InterviewDetailResponse
from sqlalchemy import desc
from next_question_schema import NextQuestionResponse
from fastapi.middleware.cors import CORSMiddleware

from dotenv import load_dotenv
load_dotenv()

app = FastAPI()

# allow frontend dev server CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.post("/auth/register", response_model=UserOut)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password)
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@app.post("/auth/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # form_data.username is what Swagger calls "username" (you are using email there)
    user = db.query(User).filter(User.email == form_data.username).first()

    if not user:
        raise HTTPException(status_code=400, detail="Invalid credentials")

    if not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Invalid credentials")

    access_token = create_access_token({"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/me")
def read_me(current_user: User = Depends(get_current_user)):
    """
    What this does:
    - Only works if token is valid
    - Returns the logged-in user's basic info
    """
    return {"id": current_user.id, "email": current_user.email}

@app.post("/interviews/create", response_model=CreateInterviewResponse)
def create_interview(
    payload: CreateInterviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    What this endpoint does:
    1) Ensures the resume belongs to the logged-in user
    2) Creates an Interview row
    3) Calls the LLM to generate questions
    4) Saves questions in the DB
    5) Returns interview_id + saved questions
    """
    resume = db.query(Resume).filter(
        Resume.id == payload.resume_id,
        Resume.user_id == current_user.id
    ).first()

    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    interview = Interview(
        user_id=current_user.id,
        resume_id=resume.id,
        job_title=payload.job_title
    )
    db.add(interview)
    db.commit()
    db.refresh(interview)

    items = generate_questions_from_resume(
        resume_text=resume.extracted_text,
        job_title=payload.job_title,
        difficulty=payload.difficulty,
        num_questions=payload.num_questions,
    )

    saved_questions = []
    for q in items:
        question = Question(
            interview_id=interview.id,
            question_text=q["question_text"],
            category=q["category"],
            difficulty=q["difficulty"],
        )
        db.add(question)
        saved_questions.append(question)

    db.commit()

    # refresh ids
    for q in saved_questions:
        db.refresh(q)

    return {
        "interview_id": interview.id,
        "questions": saved_questions
    }


@app.post("/resumes/upload")
def upload_resume(file: UploadFile = File(...), current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Accepts a PDF or DOCX resume upload, extracts text and saves a Resume row.
    Returns the created resume record ID and filename.
    """
    # ensure uploads dir exists
    uploads_dir = os.path.join(os.getcwd(), "uploads")
    os.makedirs(uploads_dir, exist_ok=True)

    filename = file.filename
    dest_path = os.path.join(uploads_dir, filename)
    with open(dest_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # extract text using resume_parser
    try:
        from resume_parser import extract_text
        extracted = extract_text(dest_path)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to extract resume text: {e}")

    resume = Resume(user_id=current_user.id, filename=filename, extracted_text=extracted)
    db.add(resume)
    db.commit()
    db.refresh(resume)

    return {"resume_id": resume.id, "filename": filename}

@app.post("/answers/submit", response_model=SubmitAnswerResponse)
def submit_answer(
    payload: SubmitAnswerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    What this does:
    1) Checks the question exists
    2) Sends answer to LLM for scoring
    3) Saves answer + score JSON
    4) Returns score to frontend
    """
    question = db.query(Question).filter(Question.id == payload.question_id).first()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")

    score = assess_answer(question.question_text, payload.answer_text)

    answer = Answer(
        user_id=current_user.id,
        question_id=question.id,
        answer_text=payload.answer_text,
        score_json=score
    )
    db.add(answer)
    db.commit()
    db.refresh(answer)

    return {"answer_id": answer.id, "score": score}

@app.get("/history/interviews", response_model=InterviewHistoryResponse)
def interview_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    What this does:
    - Finds all interviews for the logged-in user
    - Counts questions per interview
    - Counts answers per interview
    - Computes average overall_score from Answer.score_json
    """
    interviews = db.query(Interview).filter(Interview.user_id == current_user.id).order_by(Interview.created_at.desc()).all()

    items = []
    for interview in interviews:
        total_questions = db.query(Question).filter(Question.interview_id == interview.id).count()

        # join answers -> questions to count only answers for this interview
        answered_questions = (
            db.query(Answer)
            .join(Question, Answer.question_id == Question.id)
            .filter(Question.interview_id == interview.id, Answer.user_id == current_user.id)
            .count()
        )

        # Average overall_score stored in score_json["overall_score"]
        # NOTE: JSON extraction in Postgres can be tricky; easiest safe approach:
        answers = (
            db.query(Answer)
            .join(Question, Answer.question_id == Question.id)
            .filter(Question.interview_id == interview.id, Answer.user_id == current_user.id)
            .all()
        )

        scores = []
        for a in answers:
            if isinstance(a.score_json, dict) and "overall_score" in a.score_json:
                scores.append(float(a.score_json["overall_score"]))

        average_score = round(sum(scores) / len(scores), 2) if scores else 0.0

        items.append({
            "interview_id": interview.id,
            "job_title": interview.job_title,
            "created_at": interview.created_at.isoformat(),
            "total_questions": total_questions,
            "answered_questions": answered_questions,
            "average_score": average_score
        })

    return {"items": items}

@app.get("/interviews/{interview_id}", response_model=InterviewDetailResponse)
def get_interview_detail(
    interview_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    What this does:
    1) Ensures interview belongs to the logged-in user
    2) Loads all questions in that interview
    3) For each question, loads the latest answer from this user (if any)
    4) Returns a full detail object for a UI detail page
    """
    interview = db.query(Interview).filter(
        Interview.id == interview_id,
        Interview.user_id == current_user.id
    ).first()

    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found")

    questions = db.query(Question).filter(Question.interview_id == interview.id).all()

    result_questions = []
    for q in questions:
        latest_answer = db.query(Answer).filter(
            Answer.question_id == q.id,
            Answer.user_id == current_user.id
        ).order_by(desc(Answer.created_at)).first()

        answer_obj = None
        if latest_answer:
            answer_obj = {
                "answer_id": latest_answer.id,
                "answer_text": latest_answer.answer_text,
                "score": latest_answer.score_json,
                "created_at": latest_answer.created_at.isoformat(),
            }

        result_questions.append({
            "question_id": q.id,
            "question_text": q.question_text,
            "category": q.category,
            "difficulty": q.difficulty,
            "latest_answer": answer_obj
        })

    return {
        "interview_id": interview.id,
        "job_title": interview.job_title,
        "created_at": interview.created_at.isoformat(),
        "questions": result_questions
    }

@app.get("/interviews/{interview_id}", response_model=InterviewDetailResponse)
def get_interview_detail(
    interview_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    What this does:
    1) Ensures interview belongs to the logged-in user
    2) Loads all questions in that interview
    3) For each question, loads the latest answer from this user (if any)
    4) Returns a full detail object for a UI detail page
    """
    interview = db.query(Interview).filter(
        Interview.id == interview_id,
        Interview.user_id == current_user.id
    ).first()

    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found")

    questions = db.query(Question).filter(Question.interview_id == interview.id).all()

    result_questions = []
    for q in questions:
        latest_answer = db.query(Answer).filter(
            Answer.question_id == q.id,
            Answer.user_id == current_user.id
        ).order_by(desc(Answer.created_at)).first()

        answer_obj = None
        if latest_answer:
            answer_obj = {
                "answer_id": latest_answer.id,
                "answer_text": latest_answer.answer_text,
                "score": latest_answer.score_json,
                "created_at": latest_answer.created_at.isoformat(),
            }

        result_questions.append({
            "question_id": q.id,
            "question_text": q.question_text,
            "category": q.category,
            "difficulty": q.difficulty,
            "latest_answer": answer_obj
        })

    return {
        "interview_id": interview.id,
        "job_title": interview.job_title,
        "created_at": interview.created_at.isoformat(),
        "questions": result_questions
    }


@app.get("/interviews/{interview_id}/next-question", response_model=NextQuestionResponse)
def next_question(
    interview_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    What this does:
    1) Validates interview belongs to user
    2) Loads questions in order
    3) Finds the first question that has NO answer by this user
    4) Returns it as the next question
    """
    interview = db.query(Interview).filter(
        Interview.id == interview_id,
        Interview.user_id == current_user.id
    ).first()

    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found")

    questions = db.query(Question).filter(Question.interview_id == interview.id).order_by(Question.id.asc()).all()

    for q in questions:
        has_answer = db.query(Answer).filter(
            Answer.question_id == q.id,
            Answer.user_id == current_user.id
        ).first()

        if not has_answer:
            return {
                "interview_id": interview.id,
                "is_complete": False,
                "next_question_id": q.id,
                "question_text": q.question_text,
                "category": q.category,
                "difficulty": q.difficulty
            }

    return {
        "interview_id": interview.id,
        "is_complete": True,
        "next_question_id": None,
        "question_text": None,
        "category": None,
        "difficulty": None
    }
