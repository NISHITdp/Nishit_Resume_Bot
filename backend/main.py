from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import sqlite3
import requests
import uuid
from datetime import datetime
from fastapi.responses import JSONResponse
import os

from dotenv import load_dotenv
load_dotenv()

app = FastAPI()

# Allow frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- DATABASE SETUP ----
conn = sqlite3.connect("tracking.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS events (
    id TEXT,
    event_type TEXT,
    question TEXT,
    timestamp TEXT,
    ip TEXT,
    user_agent TEXT
)
""")
conn.commit()


# ---- TRACK OPEN ----
@app.post("/track-open")
async def track_open(request: Request):
    data = await request.json()
    
    session_id = str(uuid.uuid4())
    ip = request.client.host
    user_agent = request.headers.get("user-agent")

    cursor.execute("""
    INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)
    """, (session_id, "open", None, str(datetime.now()), ip, user_agent))
    conn.commit()

    return {"session_id": session_id}


# ---- CHAT + TRACK QUESTION ----
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

@app.post("/chat")
async def chat(request: Request):
    try:
        data = await request.json()

        question = data.get("message")
        session_id = data.get("session_id")
        system_prompt = data.get("system_prompt", "")
        conversation_history = data.get("conversation_history", [])

        print("DEBUG question:", repr(question))
        print("DEBUG session_id:", repr(session_id))
        print("DEBUG conversation_history:", conversation_history)
        print("DEBUG history_length:", len(conversation_history))
        

        ip = request.client.host
        user_agent = request.headers.get("user-agent")

        cursor.execute("""
        INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)
        """, (session_id, "question", question, str(datetime.now()), ip, user_agent))
        conn.commit()

        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 1000,
                "system": system_prompt,
                "messages": conversation_history
            },
            timeout=30
        )

        return JSONResponse(status_code=response.status_code, content=response.json())

    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error": {"type": "backend_error", "message": str(e)}}
        )
    

@app.get("/stats")
def get_stats():
    cursor.execute("SELECT COUNT(*) FROM events WHERE event_type='open'")
    opens = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM events WHERE event_type='question'")
    questions = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(DISTINCT id) FROM events")
    users = cursor.fetchone()[0]

    return {
        "total_opens": opens,
        "total_questions": questions,
        "unique_sessions": users
    }


@app.get("/logs")
def get_logs():
    cursor.execute("""
    SELECT id, event_type, question, timestamp, ip, user_agent
    FROM events
    ORDER BY timestamp DESC
    LIMIT 50
    """)
    rows = cursor.fetchall()

    return {
        "logs": rows
    }