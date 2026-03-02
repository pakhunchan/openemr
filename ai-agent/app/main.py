import asyncio
import json
import logging
import os

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

import httpx

from app.agent import get_history, run_agent, run_agent_stream

logger = logging.getLogger(__name__)

app = FastAPI(title="OpenEMR Clinical Intelligence Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    patient_id: str
    message: str
    session_id: str = "default"


class ChatResponse(BaseModel):
    response: str
    session_id: str
    run_id: str | None = None
    verification: dict | None = None


class FeedbackRequest(BaseModel):
    run_id: str
    score: int  # 1 = thumbs up, 0 = thumbs down


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    verification = None
    run_id = None
    try:
        result = await asyncio.wait_for(
            run_agent(req.patient_id, req.message, req.session_id),
            timeout=45,
        )
        response = result.response
        run_id = result.run_id
        verification = result.verification or None
    except asyncio.TimeoutError:
        response = (
            "Analysis timed out after 45 seconds. "
            "Please try a more specific question."
        )
    except Exception:
        logger.exception("Agent error")
        return JSONResponse(
            status_code=500,
            content={"detail": "Agent failed to process request"},
        )
    return ChatResponse(
        response=response,
        session_id=req.session_id,
        run_id=run_id,
        verification=verification,
    )


@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest):
    async def event_generator():
        try:
            async with asyncio.timeout(50):
                async for event in run_agent_stream(req.patient_id, req.message, req.session_id):
                    yield f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
        except TimeoutError:
            error_event = {
                "type": "done",
                "response": "Analysis timed out after 45 seconds. Please try a more specific question.",
                "run_id": None,
                "verification": {},
            }
            yield f"event: done\ndata: {json.dumps(error_event)}\n\n"
        except Exception:
            logger.exception("Agent stream error")
            error_event = {
                "type": "done",
                "response": "An error occurred while processing your request.",
                "run_id": None,
                "verification": {},
            }
            yield f"event: done\ndata: {json.dumps(error_event)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/feedback")
async def feedback(req: FeedbackRequest):
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://api.smith.langchain.com/api/v1/feedback",
            headers={
                "X-Api-Key": os.environ.get("LANGCHAIN_API_KEY", ""),
                "Content-Type": "application/json",
            },
            json={
                "run_id": req.run_id,
                "key": "user_feedback",
                "score": req.score,
            },
            timeout=10,
        )
    return {"success": resp.status_code == 200}


@app.get("/api/chat/history")
async def chat_history(
    session_id: str = Query(...),
    patient_id: str = Query(...),
):
    messages = await get_history(patient_id, session_id)
    return messages
