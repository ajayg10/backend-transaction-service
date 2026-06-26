# Transaction Hub Backend & Frontend

A backend system built with FastAPI and SQLite, featuring a frontend dashboard. The system manages user transaction volumes, handles concurrent requests safely, implements idempotency, and calculates a dynamic leaderboard.

## Features
- **Idempotency**: Prevents duplicate transaction processing.
- **Concurrency Safety**: Employs SQLite's immediate transactions (`BEGIN IMMEDIATE`) to prevent race conditions during updates.
- **Validation**: Strict schema checks via Pydantic.
- **IP-Based Rate Limiting**: Built-in sliding-window rate limiter for abuse prevention.
- **Multi-Factor Leaderboard**: Dynamic ranking using volume and frequency weights.

---

## Installation & Setup

1. **Clone or Extract** the project directory:
   ```bash
   cd Backendproblemsol
   ```

2. **Install Dependencies**:
   ```bash
   pip install fastapi uvicorn pydantic
   ```

3. **Start the Server**:
   ```bash
   python main.py
   ```
   *Note: If you run `python main.py`, the database will automatically initialize as `transactions.db` if it doesn't already exist.*

4. **Access the Frontend**:
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

---

## API Documentation

### 1. `POST /transaction`
Processes a financial transaction.
- **Request Body**:
  ```json
  {
    "userId": "user_abc",
    "amount": 150.75,
    "transactionId": "tx-12345"
  }
  ```
- **Validation Rules**:
  - `userId`: Alphanumeric, underscores, or hyphens (3-50 chars).
  - `transactionId`: Alphanumeric, underscores, or hyphens (3-100 chars).
  - `amount`: Floating point number strictly greater than `0.0`.
- **Response (New Transaction)**:
  ```json
  {
    "status": "success",
    "message": "Transaction processed successfully",
    "transactionId": "tx-12345"
  }
  ```
- **Response (Duplicate transactionId with same parameters)**:
  ```json
  {
    "status": "success",
    "message": "Duplicate transaction ignored",
    "transactionId": "tx-12345"
  }
  ```
- **Response (Duplicate transactionId with different parameters)**:
  - **Status Code**: `400 Bad Request`
  - **Body**: `{"detail": "Transaction ID already exists with different details"}`

---

### 2. `GET /summary/{userId}`
Retrieves total stats and average transaction sizes for a given user.
- **Response (Existing User)**:
  ```json
  {
    "userId": "user_abc",
    "totalVolume": 150.75,
    "transactionCount": 1,
    "averageTransactionValue": 150.75,
    "lastUpdated": "2026-06-26T11:45:00.123456"
  }
  ```
- **Response (Non-existent User)**:
  ```json
  {
    "userId": "user_nonexistent",
    "totalVolume": 0.0,
    "transactionCount": 0,
    "averageTransactionValue": 0.0,
    "lastUpdated": null
  }
  ```

---

### 3. `GET /ranking`
Generates a sorted leaderboard ranking of all users based on a multi-factor score.
- **Response**:
  ```json
  [
    {
      "userId": "user_abc",
      "totalVolume": 150.75,
      "transactionCount": 1,
      "score": 108.53
    }
  ]
  ```

---

## Technical Explanations

### How Duplicate Requests are Prevented (Idempotency)
- Each transaction requires a unique client-generated `transactionId`.
- In `main.py`, database records are queried before processing the transaction.
- If a matching `transactionId` is found, the system checks whether the `userId` and `amount` match the existing record:
  - If they match, it safely ignores the execution (returns `Duplicate transaction ignored`) and returns a success response. This allows clients to safely retry without inflating user statistics.
  - If the parameters differ, a `400 Bad Request` is returned to prevent collision tampering.

### Concurrency and Transaction Safety
- Under high loads, multiple threads might attempt to update the same user balance concurrently, leading to race conditions.
- SQLite is configured with a `30.0s` connection timeout to allow queueing.
- The system executes `BEGIN IMMEDIATE` at the start of a transaction block. This tells SQLite to immediately acquire a write lock on the database, preventing other connections from reading old state and attempting overlapping writes.
- All balance adjustments and transaction logging are executed within this single write-locked atomic transaction block, ensuring strict consistency.

### Leaderboard Ranking Logic
The leaderboard does not rank users strictly by volume, as it could be manipulated by a single massive transaction. It also does not rank solely by frequency, which could be abused by spamming small penny transactions.
Instead, a **weighted dual-factor scoring system** is applied:

$$\text{Score} = (\text{Total Volume} \times 0.7) + (\text{Transaction Count} \times 10 \times 0.3)$$

- **Volume weight (70%)**: Focuses on the core monetary activity.
- **Frequency weight (30%)**: Rewards active engagement (scaled by a factor of 10 to keep count values competitive with volume).

---

## Screen Recording Script & Guide (3-5 Minutes)

Use this structure when recording your video:

1. **Introduction (30s)**
   - *"Hello, my name is [Your Name]. Today I am demonstrating the ApexTx Transaction Hub. This is a transaction processing backend built using Python, FastAPI, and SQLite, paired with a glassmorphic dashboard frontend."*
   - Show the running terminal with the FastAPI server and the browser displaying the frontend.

2. **Backend API walk-through (60s)**
   - Explain the endpoints: `POST /transaction`, `GET /summary/{userId}`, and `GET /ranking`.
   - Talk about the validation: inputs are strictly verified using Pydantic schemas (validating alphanumeric User IDs, positive transaction amounts, and valid UUID formats).

3. **Demonstrating the Flow (60s)**
   - Fill out the transaction form on the frontend, submit it, and show the console log reflecting a `200` response.
   - Run a Query on the user's ID to show the live stats card updating.
   - Show the Leaderboard recalculating the scores using our dual-factor formula: `(Volume * 0.7) + (Count * 3)`.

4. **Handling Concurrency, Idempotency, and Fairness (60s)**
   - Explain how we handle concurrency: *"In sqlite, concurrent writes can trigger race conditions. We solve this by executing a SQL transaction with `BEGIN IMMEDIATE`. This locks the database for write access instantly, blocking concurrent threads until the current write completes."*
   - Click the **"Simulate Concurrency"** button on the frontend. Explain: *"I've just sent 5 identical requests at the exact same millisecond. In the request console, you can see the first request succeeded, and the subsequent 4 requests returned an idempotency response. The user's balance and count were only updated once."*
   - Explain the rate limiter: *"To prevent abuse, we have IP-based rate limiting built directly into the FastAPI middleware."*

5. **Trade-offs & Limitations (30s)**
   - *"For a larger scale system, SQLite can become a write bottleneck because it locks the entire file. A production system would transition to PostgreSQL with row-level locking (`SELECT ... FOR UPDATE`) and Redis for distributed rate-limiting and idempotency cache."*
   - Conclude the video.
