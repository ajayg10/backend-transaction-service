import os
import sqlite3
import time
from datetime import datetime
from collections import defaultdict
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from db import init_db, get_db_connection

app = FastAPI()

if not os.path.exists("transactions.db"):
    init_db()

class TransactionRequest(BaseModel):
    """
    Pydantic model representing a transaction request payload.
    Validates user ID, transaction ID format, and ensures amount is positive.
    """
    userId: str = Field(..., min_length=3, max_length=50, pattern="^[a-zA-Z0-9_-]+$")
    transactionId: str = Field(..., min_length=3, max_length=100, pattern="^[a-zA-Z0-9_-]+$")
    amount: float = Field(..., gt=0.0)

class RateLimiter:
    """
    Simple in-memory rate limiter using a sliding window algorithm.
    """
    def __init__(self, limit: int, window: int):
        self.limit = limit
        self.window = window
        # Stores timestamps of requests for each key (e.g., IP address)
        self.history = defaultdict(list)

    def check_rate_limit(self, key: str):
        """
        Check if the request associated with the key exceeds the rate limit.
        Returns True if allowed, False if rate limited.
        """
        now = time.time()
        self.history[key] = [t for t in self.history[key] if now - t < self.window]
        if len(self.history[key]) >= self.limit:
            return False
        self.history[key].append(now)
        return True

limiter = RateLimiter(limit=15, window=10)

@app.middleware("http")
async def rate_limiting_middleware(request: Request, call_next):
    """
    Middleware to apply rate limiting to all /transaction routes based on client IP.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    if request.url.path.startswith("/transaction"):
        if not limiter.check_rate_limit(client_ip):
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many requests. Please try again later."}
            )
    response = await call_next(request)
    return response

@app.post("/transaction")
async def create_transaction(req: TransactionRequest):
    """
    Endpoint to process a new transaction.
    Handles deduplication of transaction IDs and updates user statistics.
    """
    conn = get_db_connection()
    try:
        # Use BEGIN IMMEDIATE to lock the database early and prevent concurrency issues
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT user_id, amount FROM transactions WHERE transaction_id = ?", 
            (req.transactionId,)
        )
        existing = cursor.fetchone()
        
        if existing:
            conn.rollback()
            # If it's an exact duplicate, return success (idempotent)
            if existing["user_id"] == req.userId and abs(existing["amount"] - req.amount) < 1e-9:
                return {
                    "status": "success", 
                    "message": "Duplicate transaction ignored", 
                    "transactionId": req.transactionId
                }
            else:
                # If transaction ID exists but details differ, it's a conflict
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, 
                    detail="Transaction ID already exists with different details"
                )
        
        cursor.execute(
            "SELECT total_volume, transaction_count FROM users WHERE user_id = ?", 
            (req.userId,)
        )
        user = cursor.fetchone()
        now_str = datetime.utcnow().isoformat()
        
        if user:
            # Update existing user record
            new_vol = user["total_volume"] + req.amount
            new_count = user["transaction_count"] + 1
            cursor.execute(
                "UPDATE users SET total_volume = ?, transaction_count = ?, last_updated = ? WHERE user_id = ?",
                (new_vol, new_count, now_str, req.userId)
            )
        else:
            # Create new user record
            cursor.execute(
                "INSERT INTO users (user_id, total_volume, transaction_count, last_updated) VALUES (?, ?, ?, ?)",
                (req.userId, req.amount, 1, now_str)
            )
            
        # Insert the transaction record
        cursor.execute(
            "INSERT INTO transactions (transaction_id, user_id, amount, timestamp) VALUES (?, ?, ?, ?)",
            (req.transactionId, req.userId, req.amount, now_str)
        )
        
        conn.commit()
        return {
            "status": "success", 
            "message": "Transaction processed successfully", 
            "transactionId": req.transactionId
        }
    except sqlite3.OperationalError:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, 
            detail="Database busy, please retry"
        )
    except Exception as e:
        conn.rollback()
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
            detail=str(e)
        )
    finally:
        conn.close()

@app.get("/summary/{userId}")
async def get_summary(userId: str):
    """
    Endpoint to retrieve transaction summary for a specific user.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT total_volume, transaction_count, last_updated FROM users WHERE user_id = ?", 
        (userId,)
    )
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        return {
            "userId": userId,
            "totalVolume": 0.0,
            "transactionCount": 0,
            "averageTransactionValue": 0.0,
            "lastUpdated": None
        }
        
    avg_val = user["total_volume"] / user["transaction_count"] if user["transaction_count"] > 0 else 0.0
    return {
        "userId": userId,
        "totalVolume": user["total_volume"],
        "transactionCount": user["transaction_count"],
        "averageTransactionValue": avg_val,
        "lastUpdated": user["last_updated"]
    }

@app.get("/ranking")
async def get_ranking():
    """
    Endpoint to retrieve users ranked by a computed score based on volume and transaction count.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, total_volume, transaction_count FROM users")
    users = cursor.fetchall()
    conn.close()
    
    # Calculate score and build ranking list
    ranked_users = []
    for u in users:
        # Score calculation: 70% weight to volume, 30% weight to scaled transaction count
        score = (u["total_volume"] * 0.7) + (u["transaction_count"] * 10 * 0.3)
        ranked_users.append({
            "userId": u["user_id"],
            "totalVolume": u["total_volume"],
            "transactionCount": u["transaction_count"],
            "score": round(score, 2)
        })
        
    # Sort users by score in descending order
    ranked_users.sort(key=lambda x: x["score"], reverse=True)
    return ranked_users

os.makedirs("static", exist_ok=True)
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
