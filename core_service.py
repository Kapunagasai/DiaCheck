# ═══════════════════════════════════════════════════════════════════════════════
# SERVICE 3 — Core API Service
# Port : 8003
# Responsibility: User authentication, session management, reports CRUD,
#                 report creation (calls ML Service internally), and profile.
# ═══════════════════════════════════════════════════════════════════════════════

from fastapi import FastAPI, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime
from contextlib import asynccontextmanager
import os
import httpx

from shared_db import (
    apply_cors, get_db, get_user_from_session, create_session, delete_session,
    User, UserAuth, Report,
    UserCreate, UserLogin, UserResponse, SessionResponse,
    ReportCreate, ReportResponse
)
from rag_engine import get_rag_engine

# ── ML Service URL ─────────────────────────────────────────────────────────────
ML_SERVICE_URL = os.getenv("ML_SERVICE_URL", "http://127.0.0.1:8001")

# ── Lifespan handler ───────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print(f"[Core API Service] Started on port 8003")
    print(f"[Core API Service] ML Service URL: {ML_SERVICE_URL}")
    
    yield
    
    # Shutdown
    print("[Core API Service] Shutting down...")

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Core API Service",
    description="Handles authentication, session management, and reports CRUD.",
    version="1.0.0",
    lifespan=lifespan
)
apply_cors(app)

# ── Auth dependency ────────────────────────────────────────────────────────────
def get_current_user(session_id: Optional[str] = Query(None), db: Session = Depends(get_db)):
    if not session_id:
        raise HTTPException(status_code=401, detail="No session provided")
    user = get_user_from_session(session_id, db)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return user

# ── Root ───────────────────────────────────────────────────────────────────────
@app.get("/")
def root():
    return {"service": "Core API Service", "port": 8003}

@app.get("/health")
def health():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}

# ── Auth Routes ────────────────────────────────────────────────────────────────
@app.post("/api/auth/register", response_model=SessionResponse)
def register(user: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == user.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    try:
        db_user = User(full_name=user.full_name, email=user.email)
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
        db_auth = UserAuth(user_id=db_user.id, password_hash=user.password)
        db.add(db_auth)
        db.commit()
        session_id = create_session(db_user.id, db)
        return {"session_id": session_id, "user": UserResponse.model_validate(db_user)}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Registration Error: {str(e)}")

@app.post("/api/auth/login", response_model=SessionResponse)
def login(credentials: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == credentials.email).first()
    if not user or user.auth.password_hash != credentials.password:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    session_id = create_session(user.id, db)
    return {"session_id": session_id, "user": UserResponse.model_validate(user)}

@app.post("/api/auth/logout")
def logout(session_id: Optional[str] = None, db: Session = Depends(get_db)):
    if session_id:
        delete_session(session_id, db)
    return {"message": "Logged out successfully"}

# ── Profile ────────────────────────────────────────────────────────────────────
@app.get("/api/user/profile", response_model=UserResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)

# ── Reports ────────────────────────────────────────────────────────────────────
@app.get("/api/reports", response_model=List[ReportResponse])
def get_reports(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    reports = (
        db.query(Report)
        .filter(Report.user_id == current_user.id)
        .order_by(Report.created_at.desc())
        .all()
    )
    return [ReportResponse.model_validate(r) for r in reports]

@app.get("/api/reports/{report_id}", response_model=ReportResponse)
def get_report(report_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    report = db.query(Report).filter(
        Report.id == report_id,
        Report.user_id == current_user.id
    ).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return ReportResponse.model_validate(report)

@app.post("/api/reports", response_model=ReportResponse)
def create_report(
    report_data: ReportCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new diabetes assessment report.
    Calls the ML Service (port 8001) synchronously to get the prediction.
    """
    # ── Call ML Service ────────────────────────────────────────────────────────
    try:
        with httpx.Client(timeout=30.0) as client:
            ml_response = client.post(
                f"{ML_SERVICE_URL}/ml/predict",
                json={
                    "pregnancies": report_data.pregnancies,
                    "glucose": report_data.glucose,
                    "blood_pressure": report_data.blood_pressure,
                    "skin_thickness": report_data.skin_thickness,
                    "insulin": report_data.insulin,
                    "bmi": report_data.bmi,
                    "dpf": report_data.dpf,
                    "age": report_data.age,
                }
            )
        if ml_response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail=f"ML Service error ({ml_response.status_code}): {ml_response.text}"
            )
        ml_result = ml_response.json()
        prediction = ml_result["prediction"]
        probability = float(ml_result["probability"])
        explanation = ml_result["explanation"]
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail=f"ML Service unavailable at {ML_SERVICE_URL}. Ensure ml_service.py is running on port 8001."
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ML Service call failed: {str(e)}")

    # ── Save to database ───────────────────────────────────────────────────────
    db_report = Report(
        user_id=current_user.id,
        pregnancies=report_data.pregnancies,
        glucose=report_data.glucose,
        blood_pressure=report_data.blood_pressure,
        skin_thickness=report_data.skin_thickness,
        insulin=report_data.insulin,
        bmi=report_data.bmi,
        dpf=report_data.dpf,
        age=report_data.age,
        prediction=prediction,
        probability=probability,
        explanation=explanation
    )
    db.add(db_report)
    db.commit()
    db.refresh(db_report)

    # ── Index into Pinecone (non-blocking) ────────────────────────────────────
    try:
        rag = get_rag_engine()
        rag.index_report(db_report)
    except Exception as e:
        print(f"[Core] ⚠️  Pinecone indexing skipped: {e}")
        # Never block report creation due to Pinecone issues

    return ReportResponse.model_validate(db_report)

@app.put("/api/reports/{report_id}", response_model=ReportResponse)
def update_report(
    report_id: int, 
    report_data: ReportCreate,
    current_user: User = Depends(get_current_user), 
    db: Session = Depends(get_db)
):
    """Update an existing report and re-run ML prediction"""
    report = db.query(Report).filter(
        Report.id == report_id,
        Report.user_id == current_user.id
    ).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    # Update report fields
    report.pregnancies = report_data.pregnancies
    report.glucose = report_data.glucose
    report.blood_pressure = report_data.blood_pressure
    report.skin_thickness = report_data.skin_thickness
    report.insulin = report_data.insulin
    report.bmi = report_data.bmi
    report.dpf = report_data.dpf
    report.age = report_data.age
    
    # Re-run ML prediction with updated data
    try:
        with httpx.Client(timeout=30.0) as client:
            ml_response = client.post(
                f"{ML_SERVICE_URL}/ml/predict",
                json={
                    "pregnancies": report_data.pregnancies,
                    "glucose": report_data.glucose,
                    "blood_pressure": report_data.blood_pressure,
                    "skin_thickness": report_data.skin_thickness,
                    "insulin": report_data.insulin,
                    "bmi": report_data.bmi,
                    "dpf": report_data.dpf,
                    "age": report_data.age,
                }
            )
        if ml_response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail=f"ML Service error ({ml_response.status_code}): {ml_response.text}"
            )
        ml_result = ml_response.json()
        report.prediction = ml_result["prediction"]
        report.probability = ml_result["probability"]
        report.explanation = ml_result["explanation"]
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail=f"ML Service unavailable at {ML_SERVICE_URL}. Ensure ml_service.py is running on port 8001."
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ML Service call failed: {str(e)}")
    
    db.commit()
    db.refresh(report)
    
    # Re-index in Pinecone with updated data
    try:
        rag = get_rag_engine()
        rag.index_report(report)
    except Exception as e:
        print(f"[Core] ⚠️  Pinecone re-indexing skipped: {e}")
    
    return ReportResponse.model_validate(report)

@app.delete("/api/reports/{report_id}")
def delete_report(report_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    report = db.query(Report).filter(
        Report.id == report_id,
        Report.user_id == current_user.id
    ).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    # Delete from Pinecone first
    try:
        rag = get_rag_engine()
        vector_id = f"report_{report.id}"
        rag.index.delete(ids=[vector_id])
        print(f"[Core] ✅ Deleted report {report_id} from Pinecone")
    except Exception as e:
        print(f"[Core] ⚠️  Pinecone deletion skipped: {e}")
    
    # Delete from database
    db.delete(report)
    db.commit()
    return {"message": f"Report {report_id} deleted successfully"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("core_service:app", host="127.0.0.1", port=8003, reload=True)
