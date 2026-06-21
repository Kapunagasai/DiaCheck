# ═══════════════════════════════════════════════════════════════════════════════
# SERVICE 2 — Chatbot Service  (Port 8002)
# ─────────────────────────────────────────────────────────────────────────────
# RAG-powered: Facebook BART NLI classifies intent → Pinecone retrieves
# relevant patient records → Groq generates a focused, personalised answer.
# General questions skip Pinecone entirely for speed and efficiency.
# ═══════════════════════════════════════════════════════════════════════════════

from fastapi import FastAPI, HTTPException, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime
from contextlib import asynccontextmanager
import os
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from shared_db import apply_cors, get_db, get_user_from_session, User, Report
from rag_engine import get_rag_engine

# ── Groq ───────────────────────────────────────────────────────────────────────
try:
    from groq import Groq
    HAS_GROQ = True
except ImportError:
    HAS_GROQ = False

GROQ_CHATBOT_API_KEY = os.getenv("GROQ_CHATBOT_API_KEY")

# ── Lifespan handler ───────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print("[Chatbot Service] Warming up RAG engine...")
    try:
        rag = get_rag_engine()
        print("[Chatbot Service] ✅ RAG engine ready.")
    except Exception as e:
        print(f"[Chatbot Service] ⚠️  RAG initialisation failed: {e}")
    key_status = "LOADED ✅" if GROQ_CHATBOT_API_KEY else "MISSING ❌"
    print(f"[Chatbot Service] Groq API Key: {key_status}")
    
    yield
    
    # Shutdown
    print("[Chatbot Service] Shutting down...")

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Chatbot Service",
    description="RAG-powered Women's Health AI chatbot with Pinecone + Facebook BART NLI.",
    version="2.0.0",
    lifespan=lifespan
)
apply_cors(app)

# ── Schemas ────────────────────────────────────────────────────────────────────
class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[ChatMessage]

# ── Routes ─────────────────────────────────────────────────────────────────────
@app.get("/")
def root():
    return {"service": "Chatbot Service", "port": 8002, "rag": "enabled"}

@app.get("/health")
def health():
    groq_ok = HAS_GROQ and bool(GROQ_CHATBOT_API_KEY)
    return {"status": "ok", "groq_ready": groq_ok, "rag": "enabled", "timestamp": datetime.utcnow().isoformat()}

@app.post("/api/chatbot")
def chatbot_response(
    request: ChatRequest,
    session_id: Optional[str] = Query(None),
    report_id: Optional[int] = Query(None),
    db: Session = Depends(get_db)
):
    print(f"[Chatbot] Request received — session: {session_id}, report_id: {report_id}")

    if not HAS_GROQ or not GROQ_CHATBOT_API_KEY:
        raise HTTPException(status_code=503, detail="Groq API not configured.")

    # ── Get the latest user message ────────────────────────────────────────────
    user_messages = [m for m in request.messages if m.role == "user"]
    latest_question = user_messages[-1].content if user_messages else ""

    # ── Identify current user (via database session) ────────────────────────────────────────
    current_user = None
    if session_id:
        current_user = get_user_from_session(session_id, db)

    user_info = (
        f"Patient: {current_user.full_name} "
        f"(Email: {current_user.email}, Joined: {current_user.created_at.date()})"
        if current_user else "Non-registered User"
    )

    # ── RAG: Always retrieve for logged-in users ─────────────────────────
    rag = get_rag_engine()
    print(f"[Chatbot] User session present: {session_id is not None}")
    if current_user:
        print(f"[Chatbot] Current user: {current_user.full_name} (id={current_user.id})")
    else:
        print("[Chatbot] No current user found (non-registered)")

    if current_user:
        # Logged-in user: query Pinecone for relevant patient records
        if report_id:
            # Specific report requested - fetch only that report
            specific_report = db.query(Report).filter(
                Report.id == report_id,
                Report.user_id == current_user.id
            ).first()
            if specific_report:
                retrieved_context = rag._report_to_text(specific_report)
                context_label = f"SPECIFIC REPORT (ID: {report_id})"
                print(f"[Chatbot] Analyzing specific report ID: {report_id}")
            else:
                retrieved_context = "Report not found."
                context_label = "ERROR"
        else:
            # General question - retrieve semantically relevant reports
            retrieved_context = rag.retrieve(latest_question, current_user.id, db, top_k=3)
            context_label = "RETRIEVED PATIENT RECORDS (selected by semantic relevance)"
    else:
        # Non-registered user: use general medical knowledge
        retrieved_context = (
            "This is a general medical question. "
            "Answer from your medical knowledge without referencing personal records."
        )
        context_label = "GENERAL MEDICAL QUERY — No personal records needed"

    print(f"[Chatbot] Using context: {context_label}")
    print(f"[Chatbot] Context preview: {retrieved_context[:120]}...")

    # ── Build system prompt ────────────────────────────────────────────────────
    system_instruction = (
    "You are a Lead Clinician AI Specialist. **STRICT LIMITATION**: Only answer health, medical, or wellness questions.\n"
    "**FORMATTING RULE**: Never use numbering (1, 2, 3) in your lists. Use only clean bullet points (•).\n\n"

    "*Disclaimer: Educational guidance only. Consult your physician.*\n\n"
    
    f"**Patient Context**: {user_info}\n"
    f"**Clinical Data**: {retrieved_context}\n"

    )

    # ── Build Groq messages ────────────────────────────────────────────────────
    valid_roles = {'user', 'assistant'}
    groq_messages = [{"role": "system", "content": system_instruction}]
    for msg in request.messages:
        role = msg.role if msg.role in valid_roles else 'user'
        content = msg.content.strip() if msg.content else ''
        if content:
            groq_messages.append({"role": role, "content": content})

    # Groq requires last message to be from 'user'
    non_system = [m for m in groq_messages if m["role"] != "system"]
    if not non_system or non_system[-1]["role"] != "user":
        return {"response": "Please send a message to start the conversation."}

    # ── Call Groq with retry logic ─────────────────────────────────────────────
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((Exception,)),
        reraise=True
    )
    def call_groq_with_retry(messages):
        client = Groq(api_key=GROQ_CHATBOT_API_KEY)
        return client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=messages,
            max_tokens=800
        )
    
    try:
        completion = call_groq_with_retry(groq_messages)
        response_text = completion.choices[0].message.content.strip()
        print(f"[Chatbot] ✅ Response generated.")
        return {
            "response": response_text,
            "rag_used": current_user is not None
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("chatbot_service:app", host="127.0.0.1", port=8002, reload=True)
