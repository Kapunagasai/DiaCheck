# shared_db.py
# Shared database models, session factory, and utilities
# Imported by all 3 microservices

from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship
from pydantic import BaseModel, EmailStr, ConfigDict
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
from typing import Optional
import os, uuid

# ── Load .env ──────────────────────────────────────────────────────────────────
def load_env():
    env_path = os.path.join(os.path.dirname(__file__), '.env')
    if os.path.exists(env_path):
        with open(env_path, 'r') as f:
            for line in f:
                if '=' in line and not line.startswith('#'):
                    parts = line.strip().split('=', 1)
                    if len(parts) == 2:
                        key, val = parts
                        os.environ[key.replace('"', '').strip()] = val.replace('"', '').strip()

load_env()

# ── Database ───────────────────────────────────────────────────────────────────
DATABASE_URL = (
    f"postgresql://{os.getenv('DB_USER','postgres')}:"
    f"{os.getenv('DB_PASSWORD','password')}@"
    f"{os.getenv('DB_HOST','localhost')}:"
    f"{os.getenv('DB_PORT','5432')}/"
    f"{os.getenv('DB_NAME','diabetes')}"
)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ── ORM Models ─────────────────────────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    auth = relationship("UserAuth", back_populates="user", uselist=False)
    reports = relationship("Report", back_populates="user")

class UserAuth(Base):
    __tablename__ = "user_auth"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    password_hash = Column(String(255), nullable=False)
    user = relationship("User", back_populates="auth")

class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    pregnancies = Column(Float)
    glucose = Column(Float)
    blood_pressure = Column(Float)
    skin_thickness = Column(Float)
    insulin = Column(Float)
    bmi = Column(Float)
    dpf = Column(Float)
    age = Column(Float)
    prediction = Column(String(50))
    probability = Column(Float)
    explanation = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    user = relationship("User", back_populates="reports")

class SessionStore(Base):
    __tablename__ = "sessions"
    session_id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)

# Create tables (safe, idempotent)
try:
    Base.metadata.create_all(bind=engine)
except Exception as e:
    print(f"[shared_db] Table creation warning: {e}")

# ── Session helpers (Database-backed for cross-service sharing) ───────────────
from datetime import timedelta

def create_session(user_id: int, db: Session = None) -> str:
    """Create session in database for cross-service access"""
    session_id = str(uuid.uuid4())
    expires_at = datetime.utcnow() + timedelta(hours=24)
    
    if db:
        # Store in database
        session = SessionStore(
            session_id=session_id,
            user_id=user_id,
            expires_at=expires_at
        )
        db.add(session)
        db.commit()
    
    return session_id

def get_user_from_session(session_id: str, db: Session) -> Optional[User]:
    """Retrieve user from database-backed session"""
    session = db.query(SessionStore).filter(
        SessionStore.session_id == session_id
    ).first()
    
    if session:
        # Check if expired
        if datetime.utcnow() < session.expires_at:
            return db.query(User).filter(User.id == session.user_id).first()
        else:
            # Clean up expired session with proper error handling
            try:
                db.delete(session)
                db.commit()
            except Exception:
                db.rollback()
            return None
    
    return None

def delete_session(session_id: str, db: Session) -> None:
    """Delete session from database"""
    session = db.query(SessionStore).filter(
        SessionStore.session_id == session_id
    ).first()
    if session:
        db.delete(session)
        db.commit()

# ── DB Dependency ──────────────────────────────────────────────────────────────
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ── Pydantic Schemas ───────────────────────────────────────────────────────────
class UserCreate(BaseModel):
    full_name: str
    email: EmailStr
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class SessionResponse(BaseModel):
    session_id: str
    user: UserResponse

class ReportCreate(BaseModel):
    pregnancies: float
    glucose: float
    blood_pressure: float
    skin_thickness: float
    insulin: float
    bmi: float
    dpf: float
    age: float

class ReportResponse(BaseModel):
    id: int
    user_id: int
    pregnancies: float
    glucose: float
    blood_pressure: float
    skin_thickness: float
    insulin: float
    bmi: float
    dpf: float
    age: float
    prediction: str
    probability: float
    explanation: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

# ── CORS helper ────────────────────────────────────────────────────────────────
def apply_cors(app: FastAPI):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
