# ═══════════════════════════════════════════════════════════════════════════════
# SERVICE 1 — ML Prediction Service   (Port 8001)
# Responsibility: Train the ensemble model on startup and serve predictions.
# ═══════════════════════════════════════════════════════════════════════════════

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional
from contextlib import asynccontextmanager
from datetime import datetime
import os

from shared_db import apply_cors
from model_engine import DiabetesPredictor

predictor = DiabetesPredictor()
ML_AVAILABLE = False

# ── Lifespan handler ───────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    global ML_AVAILABLE
    csv_path = 'diabetes.csv'
    if not os.path.exists(csv_path):
        csv_path = 'Diabetes_Final_System/diabetes.csv'
    print(f"[ML Service] Training ensemble model from {csv_path}...")
    try:
        predictor.train(csv_path)
        ML_AVAILABLE = True
        print("[ML Service] Ensemble model ready.")
    except Exception as e:
        ML_AVAILABLE = False
        print(f"[ML Service] Training failed: {e}")
    
    yield
    
    # Shutdown
    print("[ML Service] Shutting down...")

app = FastAPI(
    title="ML Prediction Service",
    description="Ensemble model (XGB + ExtraTrees + RF) diabetes risk prediction.",
    version="1.0.0",
    lifespan=lifespan
)
apply_cors(app)

# ── Schemas ────────────────────────────────────────────────────────────────────
class PredictRequest(BaseModel):
    pregnancies: float
    glucose: float
    blood_pressure: float
    skin_thickness: float
    insulin: float
    bmi: float
    dpf: float
    age: float

class PredictResponse(BaseModel):
    prediction: str
    probability: float
    explanation: str

# ── Routes ─────────────────────────────────────────────────────────────────────
@app.get("/")
def root():
    return {"service": "ML Prediction Service", "port": 8001, "ml_available": ML_AVAILABLE}

@app.get("/health")
def health():
    return {"status": "ok", "ml_available": ML_AVAILABLE, "timestamp": datetime.utcnow().isoformat()}

@app.post("/ml/predict", response_model=PredictResponse)
def predict(req: PredictRequest):
    """Run ensemble prediction — the ONLY prediction source. No fallbacks."""
    if not ML_AVAILABLE:
        raise HTTPException(
            status_code=503,
            detail="ML model not loaded. Restart and ensure diabetes.csv is present."
        )
    try:
        features = {
            'Pregnancies': req.pregnancies,
            'Glucose': req.glucose,
            'BloodPressure': req.blood_pressure,
            'SkinThickness': req.skin_thickness,
            'Insulin': req.insulin,
            'BMI': req.bmi,
            'DiabetesPedigreeFunction': req.dpf,
            'Age': req.age
        }
        result = predictor.predict(features)
        return PredictResponse(
            prediction="POSSIBLE DIABETIC" if result["prediction"] == 1 else "NON-DIABETIC",
            probability=float(result["probability"]),
            explanation=str(result["explanation"])
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ensemble prediction error: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("ml_service:app", host="127.0.0.1", port=8001, reload=True)
