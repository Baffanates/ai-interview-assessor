import os
import json
from google import genai

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

def _extract_json(text: str) -> str:
    text = text.strip()

    # remove ```json ... ``` wrappers if present
    if text.startswith("```"):
        text = text.split("\n", 1)[1]  # drop first line
        if text.endswith("```"):
            text = text.rsplit("```", 1)[0]
        text = text.strip()

    # try to cut to the first JSON array/object
    first_brace = text.find("{")
    first_bracket = text.find("[")
    start = min([i for i in [first_brace, first_bracket] if i != -1], default=-1)
    if start > 0:
        text = text[start:].strip()

    return text

def generate_questions_from_resume(resume_text: str, job_title: str | None, difficulty: str, num_questions: int):
    jt = job_title or "Software Engineer"

    prompt = f"""
Return ONLY valid JSON (no markdown, no extra text) in this format:
[
  {{"question_text":"...", "category":"technical|behavioral", "difficulty":"{difficulty}" }}
]

Rules:
- Generate exactly {num_questions} questions
- Tailor to the resume
- Mix technical and behavioral
- For a {difficulty} candidate applying for: {jt}

Resume:
{resume_text[:8000]}
""".strip()

    try:
        resp = client.models.generate_content(
            model="gemini-1.5-flash",
            contents=prompt,
        )

        raw = (resp.text or "").strip()
        cleaned = _extract_json(raw)

        # DEBUG (temporarily)
        print("GEMINI RAW:", raw[:300])
        print("GEMINI CLEANED:", cleaned[:300])

        return json.loads(cleaned)

    except Exception as e:
        print("[GEMINI QUESTIONS ERROR]", repr(e))
        return [
            {"question_text": "Tell me about yourself.", "category": "behavioral", "difficulty": difficulty},
            {"question_text": "Explain a challenging bug you fixed.", "category": "technical", "difficulty": difficulty},
        ]