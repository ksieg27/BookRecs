import os
import sys
import uuid
import psycopg2
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
from dotenv import load_dotenv

sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'recommender'))

from agent import recommend, semantic_search
from collaborative import recommend_for_user
from knowledge_graph import recommend_from_graph

load_dotenv()

app = FastAPI(title="BookRecs API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins = ["*"],
    allow_methods = ["*"],
    allow_headers = ["*"]
)

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "database": "bookrec",
    "user": "postgres",
    "password": os.getenv("DB_PASSWORD")
}

def get_connection():
    return psycopg2.connect(**DB_CONFIG)

class OnboardRequest(BaseModel):
    genre_weights: dict = {}
    axis_prefs: dict = {}
    loved_tropes: List[str] = []
    seed_ratings: dict = {}
    
class RecommendRequest(BaseModel):
    query: str
    user_id: Optional[str] = None
    seed_book_id: Optional[str] = None
    k: int = 5
    
class EventRequest(BaseModel):
    user_id: str
    book_id: str
    event_type: str
    signal_strength: float
    
class RecommendResponse(BaseModel):
    title: str
    author: str
    combined_score: float
    sources: List[str]
    explanation: str
    
@app.get("/health")
def health():
    return {"status": "ok", "service": "BookRec API"}

@app.post("/onboard")
def onboard(request: OnboardRequest):
    """Create a new user and store their explicit preference profile."""
    user_id = str(uuid.uuid4())
    conn = get_connection()
    cur = conn.cursor()
    
    try:
        cur.execute(
            "INSERT INTO users (user_id) VALUES (%s)",
            (user_id,)
        )
        cur.execute("""
            INSERT INTO user_profiles
                (user_id, genre_weights, axis_prefs, loved_tropes)
            VALUES (%s, %s, %s, %s)
        """, (
            user_id,
            psycopg2.extras.Json(request.genre_weights),
            psycopg2.extras.Json(request.axis_prefs),
            request.loved_tropes
        ))
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close()
        conn.close()
        
    return {"user_id": user_id, "status": "created"}

@app.post("/recommend", response_model=List[RecommendResponse])
def get_recommendations(request: RecommendRequest):
    """Get book recommendations for a query and optional user context."""
    try:
        results = recommend(
            query=request.query,
            user_id=request.user_id,
            seed_book_id=request.seed_book_id,
            k=request.k
        )
        return [
            RecommendResponse(
                title=r["title"],
                author=r["author"],
                combined_score=r["combined_score"],
                sources=r["sources"],
                explanation=r["explanation"]
            )
            for r in results
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.post("/event")
def log_event(request: EventRequest):
    """Log a user interaction event."""
    conn = get_connection()
    cur = conn.cursor()
    
    try:
        cur.execute("""
            INSERT INTO interaction_events
                (event_id, user_id, book_id, event_type, signal_strength)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            str(uuid.uuid4()),
            request.user_id,
            request.book_id,
            request.event_type,
            request.signal_strength
        ))
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close()
        conn.close()
        
    return {"status": "logged"}

@app.get("/profile/{user_id}")
def get_profile(user_id: str):
    """Get a user's preference profile."""
    conn = get_connection()
    cur = conn.cursor()
    
    cur.execute("""
        SELECT genre_weights, axis_prefs, loved_tropes, updated_at
        FROM user_profiles
        WHERE user_id = %s
    """, (user_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    
    return {
        "user_id": user_id,
        "genre_weights": row[0],
        "axis_prefs": row[1],
        "loved_tropes": row[2],
        "updated_at": str(row[3])
    }
    
@app.get("/books/search")
def search_books(q: str, k: int = 10):
    """Semantic search endpoint for the frontend book search bar."""
    results = semantic_search(q, k=k)
    return results