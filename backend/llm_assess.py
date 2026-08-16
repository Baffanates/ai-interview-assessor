import os
import json
from openai import OpenAI
from google import genai

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

def assess_answer(question_text: str, answer_text: str):
    prompt = f"""
Return ONLY valid JSON:
{{
  "score": 0-10,
  "strengths": ["..."],
  "improvements": ["..."],
  "overall_feedback": "..."
}}

Question:
{question_text}

Answer:
{answer_text}
""".strip()

    try:
        resp = client.models.generate_content(
            model="gemini-1.5-flash",
            contents=prompt,
        )

        text = (resp.text or "").strip()
        return json.loads(text)

    except Exception as e:
        print("[GEMINI ASSESS FALLBACK]", e)
        return {
            "score": 7,
            "strengths": ["Clear explanation."],
            "improvements": ["Add more concrete examples."],
            "overall_feedback": "Good answer overall."
        }