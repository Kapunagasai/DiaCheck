# Microservices Architecture — Women's Diabetes AI Portal

## Overview

The backend has been split into **3 independent microservices**, each with a unique port.

```mermaid
flowchart TD
    Browser["🌐 Browser\nlocalhost:4200"]
    Proxy["⚡ Angular Proxy\n(proxy.conf.json)"]
    ML["🧠 ML Service\nPort 8001\nml_service.py"]
    Chat["💬 Chatbot Service\nPort 8002\nchatbot_service.py"]
    Core["🔑 Core API Service\nPort 8003\ncore_service.py"]
    DB[("🗄️ PostgreSQL\nShared DB")]
    Groq["🤖 Groq Cloud\nLLaMA 3.3 70B"]

    Browser -->|"/api/chatbot"| Proxy
    Browser -->|"/api/auth, /api/reports"| Proxy
    Browser -->|"/ml/*"| Proxy

    Proxy -->|"Port 8002"| Chat
    Proxy -->|"Port 8003"| Core
    Proxy -->|"Port 8001"| ML

    Core -->|"POST /ml/predict"| ML
    Chat --> DB
    Core --> DB
    ML --> DB
    Chat --> Groq
```

## Services

| Service | File | Port | Responsibility |
|---|---|---|---|
| ML Prediction | [ml_service.py](file:///d:/Project/Diabetes_Final_System/ml_service.py) | **8001** | Train ensemble (XGB + ExtraTrees + RF), run predictions, return probability + explanation |
| Chatbot | [chatbot_service.py](file:///d:/Project/Diabetes_Final_System/chatbot_service.py) | **8002** | Groq LLM chatbot with patient history context, strict medical boundaries |
| Core API | [core_service.py](file:///d:/Project/Diabetes_Final_System/core_service.py) | **8003** | Auth, sessions, user profile, reports CRUD — calls ML Service for predictions |

## Shared Module

[shared_db.py](file:///d:/Project/Diabetes_Final_System/shared_db.py) — imported by all 3 services:
- SQLAlchemy ORM models ([User](file:///d:/Project/Diabetes_Final_System/main_api.py#49-60), [UserAuth](file:///d:/Project/Diabetes_Final_System/shared_db.py#49-54), [Report](file:///d:/Project/Diabetes_Final_System/main_api.py#70-90))
- Pydantic schemas ([UserCreate](file:///d:/Project/Diabetes_Final_System/main_api.py#103-107), [ReportResponse](file:///d:/Project/Diabetes_Final_System/main_api.py#140-157), etc.)
- Session store (`active_sessions` dict)
- [create_session()](file:///d:/Project/Diabetes_Final_System/main_api.py#205-212) / [get_user_from_session()](file:///d:/Project/Diabetes_Final_System/main_api.py#213-227) helpers
- [get_db()](file:///d:/Project/Diabetes_Final_System/shared_db.py#105-111) dependency
- [apply_cors()](file:///d:/Project/Diabetes_Final_System/shared_db.py#164-172) helper

## Proxy Routing (proxy.conf.json)

| URL Pattern | Forwards to |
|---|---|
| `/api/chatbot` | Port **8002** |
| `/api/auth/**` | Port **8003** |
| `/api/reports/**` | Port **8003** |
| `/api/user/**` | Port **8003** |
| `/ml/**` | Port **8001** |

## How to Start

### Option A — One click
```
Double-click: start_services.bat
```

### Option B — Manual (separate terminals)
```bash
# Terminal 1 — ML Service
python ml_service.py

# Terminal 2 — Chatbot Service
python chatbot_service.py

# Terminal 3 — Core API Service
python core_service.py

# Terminal 4 — Frontend
cd frontend && ng serve
```

## Key Design Decisions

- **Core → ML**: When a user submits a diabetes assessment, [core_service.py](file:///d:/Project/Diabetes_Final_System/core_service.py) makes an HTTP POST to `ml_service.py/ml/predict`. If ML service is down, Core returns HTTP 503.
- **No fallbacks**: ML Service is the single source of truth for predictions — no Groq fallback, no random numbers.
- **Chatbot isolation**: Chatbot has its own Groq key (`GROQ_CHATBOT_API_KEY`) and never touches the ML model.
- **Shared DB**: All 3 services connect to the same PostgreSQL DB via [shared_db.py](file:///d:/Project/Diabetes_Final_System/shared_db.py).
- **Session store**: Currently in-memory per-service. For production, replace with Redis for cross-service session sharing.
