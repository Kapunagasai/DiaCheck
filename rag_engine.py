# ═══════════════════════════════════════════════════════════════════════════════
# RAG Engine — Pinecone + sentence-transformers + Facebook BART NLI
# ───────────────────────────────────────────────────────────────────────────────
# Responsibilities:
#   1. classify_intent()  – Facebook BART zero-shot NLI decides if a question
#                           needs personal patient data or is general knowledge
#   2. index_report()     – Embed a patient report and upsert into Pinecone
#   3. retrieve()         – Embed user question, query Pinecone, return context
#   4. backfill()         – Index all existing DB reports on first run
# ═══════════════════════════════════════════════════════════════════════════════

import os
import time
from typing import Optional

# ── Sentence Transformers (embedding model) ────────────────────────────────────
from sentence_transformers import SentenceTransformer

# ── Pinecone ───────────────────────────────────────────────────────────────────
from pinecone import Pinecone, ServerlessSpec

# ── Shared DB (for backfill) ────────────────────────────────────────────────────────
from shared_db import load_env

load_env()

PINECONE_API_KEY    = os.getenv("PINECONE_API_KEY", "")
PINECONE_INDEX_NAME = os.getenv("PINECONE_INDEX_NAME", "diabetes-reports")

# Embedding dimensions must match the model
EMBEDDING_DIM = 384   # all-MiniLM-L6-v2 output size


class RAGEngine:
    """
    Simplified RAG pipeline:
      - all-MiniLM-L6-v2 for fast, accurate 384-dim embeddings
      - Pinecone serverless for vector storage and semantic retrieval
      - Always retrieves personal records for logged-in users
    """

    def __init__(self):
        print("[RAG] Initialising embedding model (all-MiniLM-L6-v2)...")
        self.embed_model = SentenceTransformer("all-MiniLM-L6-v2")
        print("[RAG] ✅ Embedding model ready.")

        print("[RAG] Connecting to Pinecone...")
        self._init_pinecone()
        print("[RAG] ✅ Pinecone connected.")

    # ── Pinecone initialisation ────────────────────────────────────────────────
    def _init_pinecone(self):
        pc = Pinecone(api_key=PINECONE_API_KEY)

        existing = [idx.name for idx in pc.list_indexes()]
        if PINECONE_INDEX_NAME not in existing:
            print(f"[RAG] Creating Pinecone index '{PINECONE_INDEX_NAME}'...")
            pc.create_index(
                name=PINECONE_INDEX_NAME,
                dimension=EMBEDDING_DIM,
                metric="cosine",
                spec=ServerlessSpec(cloud="aws", region="us-east-1")
            )
            # Wait for index to initialise
            while not pc.describe_index(PINECONE_INDEX_NAME).status["ready"]:
                time.sleep(1)
            print(f"[RAG] ✅ Index '{PINECONE_INDEX_NAME}' created.")
        else:
            print(f"[RAG] Index '{PINECONE_INDEX_NAME}' already exists.")

        self.index = pc.Index(PINECONE_INDEX_NAME)


    # ── Report → Text Chunk ────────────────────────────────────────────────────
    def _report_to_text(self, report) -> str:
        """
        Converts a patient DB report object into a rich, descriptive text chunk
        that captures all clinical information for semantic embedding.
        """
        return (
            f"Diabetes assessment on {report.created_at}. "
            f"Diagnosis: {report.prediction} with {report.probability:.1%} probability. "
            f"Blood glucose: {report.glucose} mg/dL. "
            f"Body Mass Index (BMI): {report.bmi} kg/m². "
            f"Blood Pressure: {report.blood_pressure} mmHg. "
            f"Insulin level: {report.insulin} μU/mL. "
            f"Patient age: {report.age} years. "
            f"Number of pregnancies: {int(report.pregnancies)}. "
            f"Skin thickness: {report.skin_thickness} mm. "
            f"Diabetes Pedigree Function: {report.dpf}. "
            f"Clinical AI summary: {report.explanation}"
        )

    # ── Index a Single Report into Pinecone ────────────────────────────────────
    def index_report(self, report) -> None:
        """
        Called immediately after a report is saved to PostgreSQL.
        Embeds the report text and upserts the vector into Pinecone.
        Pinecone failure does NOT block the report creation in Postgres.
        """
        try:
            text = self._report_to_text(report)
            embedding = self.embed_model.encode(text).tolist()

            self.index.upsert(vectors=[{
                "id": f"report_{report.id}",
                "values": embedding,
                "metadata": {
                    "user_id": int(report.user_id),
                    "date": str(report.created_at),
                    "prediction": str(report.prediction),
                    "probability": float(report.probability),
                    "glucose": float(report.glucose),
                    "bmi": float(report.bmi)
                }
            }])
            print(f"[RAG] ✅ Indexed report_{report.id} into Pinecone.")
        except Exception as e:
            print(f"[RAG] ⚠️  Pinecone indexing failed for report {report.id}: {e}")
            # Don't raise — Postgres is the source of truth

    # ── Retrieve Relevant Reports for a Query ─────────────────────────────────
    def retrieve(self, question: str, user_id: int, db, top_k: int = 3) -> str:
        """
        1. Embeds the user's question
        2. Queries Pinecone filtered strictly to this user's reports
        3. Fetches full records from PostgreSQL using matched IDs
        4. Returns a formatted context string ready to inject into Groq prompt

        Only called when classify_intent() returns "PERSONAL".
        """
        from shared_db import Report  # lazy import to avoid circular deps

        try:
            # Embed the question
            q_embedding = self.embed_model.encode(question).tolist()
            print(f"[RAG] Query embedding for user_id={user_id}: {question[:60]}...")

            # Semantic search in Pinecone — filtered to this user only
            results = self.index.query(
                vector=q_embedding,
                top_k=top_k,
                filter={"user_id": {"$eq": int(user_id)}},
                include_metadata=True
            )
            print(f"[RAG] Pinecone returned {len(results.matches)} match(es) for user_id={user_id}")
            for i, m in enumerate(results.matches):
                print(f"[RAG]   Match {i+1}: id={m.id}, score={m.score:.3f}, user_id={m.metadata.get('user_id')}")

            if not results.matches:
                print(f"[RAG] No matches in Pinecone for user_id={user_id} — falling back to generic response")
                return "No relevant personal medical records found for this query."

            # Extract report IDs from vector IDs ("report_47" → 47)
            report_ids = []
            for match in results.matches:
                try:
                    rid = int(match.id.replace("report_", ""))
                    report_ids.append(rid)
                except ValueError:
                    pass

            # Fetch full records from PostgreSQL
            reports = db.query(Report).filter(Report.id.in_(report_ids)).all()

            # Sort by similarity score (Pinecone returns highest first)
            id_to_score = {
                int(m.id.replace("report_", "")): m.score
                for m in results.matches
            }
            reports.sort(key=lambda r: id_to_score.get(r.id, 0), reverse=True)

            # Format retrieved context
            lines = ["RETRIEVED PATIENT RECORDS (ranked by relevance to your question):"]
            for i, r in enumerate(reports, 1):
                score = id_to_score.get(r.id, 0)
                lines.append(
                    f"\n[Record {i} | Relevance: {score:.0%} | Date: {r.created_at}]\n"
                    f"Diagnosis: {r.prediction} | Probability: {r.probability:.2%}\n"
                    f"Vitals → Glucose: {r.glucose} mg/dL, BMI: {r.bmi}, "
                    f"BP: {r.blood_pressure} mmHg, Insulin: {r.insulin} μU/mL, "
                    f"Age: {r.age} yrs\n"
                    f"Clinical Summary: {r.explanation}"
                )

            context = "\n".join(lines)
            print(f"[RAG] ✅ Retrieved {len(reports)} relevant record(s) for user {user_id}.")
            return context

        except Exception as e:
            print(f"[RAG] ⚠️  Retrieval failed: {e}")
            return "Could not retrieve personal records at this time."

    # ── Single Report Indexing & Retrieval Only ────────────────────────────────
    # Backfill complete. New reports are indexed via index_report()


# ── Singleton instance shared across chatbot_service.py and core_service.py ────
_rag_engine: Optional[RAGEngine] = None

def get_rag_engine() -> RAGEngine:
    """Returns the singleton RAGEngine, initialising it on first call."""
    global _rag_engine
    if _rag_engine is None:
        _rag_engine = RAGEngine()
    return _rag_engine
