import json
import httpx
from app.config import settings


INTENT_PROMPT = """You are a TikTok creator outreach assistant for a UK brand.
Analyze this message from a TikTok creator. Classify their intent as:
- "positive": they express interest, willingness to collaborate, or say yes
- "neutral": generic reply, asking for more info, not clearly yes or no
- "negative": they decline, say no, or express disinterest
- "question": they are asking a specific question about the collaboration

Respond with JSON only: {{"intent": "<intent>", "summary": "<one-line summary in English>"}}

Creator message: {message}"""


MATCH_PROMPT = """You are matching a creator's reply to the best response template.
Available templates:
{templates}

The creator said: {message}
Their intent was: {intent}

Choose the best matching template scene name, or return "none" if none fit.
Respond with JSON only: {{"scene": "<scene_name or 'none'>", "suggested_reply": "<actual reply text>"}}"""


async def detect_intent(message: str) -> dict:
    if not settings.deepseek_api_key:
        return {"intent": "unknown", "summary": "API key not configured"}

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{settings.deepseek_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.deepseek_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": INTENT_PROMPT.format(message=message)}],
                "temperature": 0.1,
                "max_tokens": 200,
            },
            timeout=15,
        )
        data = resp.json()
        content = data["choices"][0]["message"]["content"].strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return {"intent": "unknown", "summary": content}


async def match_template(message: str, intent: str, templates: list[dict]) -> dict:
    if not settings.deepseek_api_key:
        return {"scene": "none", "suggested_reply": ""}

    template_text = "\n".join(
        f"- scene: {t['scene']}, content: {t['content']}" for t in templates
    )

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{settings.deepseek_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.deepseek_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "deepseek-chat",
                "messages": [{
                    "role": "user",
                    "content": MATCH_PROMPT.format(message=message, intent=intent, templates=template_text)
                }],
                "temperature": 0.3,
                "max_tokens": 300,
            },
            timeout=15,
        )
        data = resp.json()
        content = data["choices"][0]["message"]["content"].strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return {"scene": "none", "suggested_reply": ""}
