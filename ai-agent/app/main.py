import asyncio
import logging

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.agent import get_history, run_agent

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
    verification: dict | None = None


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    verification = None
    try:
        result = await asyncio.wait_for(
            run_agent(req.patient_id, req.message, req.session_id),
            timeout=45,
        )
        response = result.response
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
        verification=verification,
    )


@app.get("/api/chat/history")
async def chat_history(
    session_id: str = Query(...),
    patient_id: str = Query(...),
):
    messages = await get_history(patient_id, session_id)
    return messages
