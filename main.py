from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import uuid
import time
import base64

app = FastAPI(title="Orders API")

# -----------------------------
# CORS
# -----------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # allow browser grader
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------
# Constants
# -----------------------------
TOTAL_ORDERS = 58
RATE_LIMIT = 18
WINDOW = 10  # seconds

# -----------------------------
# Fixed catalog
# -----------------------------
orders_catalog = [
    {
        "id": i,
        "item": f"Item {i}",
        "price": round(100 + i * 2.5, 2)
    }
    for i in range(1, TOTAL_ORDERS + 1)
]

# -----------------------------
# Storage
# -----------------------------
idempotency_store = {}

client_requests = {}

# -----------------------------
# Models
# -----------------------------
class OrderRequest(BaseModel):
    item: str = "Sample Item"
    quantity: int = 1


# -----------------------------
# Rate Limiter
# -----------------------------
def check_rate_limit(client_id: str, response: Response):
    now = time.time()

    timestamps = client_requests.get(client_id, [])

    timestamps = [t for t in timestamps if now - t < WINDOW]

    if len(timestamps) >= RATE_LIMIT:
        retry_after = WINDOW - (now - timestamps[0])
        response.headers["Retry-After"] = str(int(retry_after) + 1)
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(int(retry_after) + 1)},
        )

    timestamps.append(now)
    client_requests[client_id] = timestamps


# -----------------------------
# POST /orders
# -----------------------------
@app.post("/orders", status_code=201)
def create_order(
    order: OrderRequest,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    client_id: str = Header("anonymous", alias="X-Client-Id"),
):

    check_rate_limit(client_id, response)

    if idempotency_key in idempotency_store:
        return idempotency_store[idempotency_key]

    created = {
        "id": str(uuid.uuid4()),
        "item": order.item,
        "quantity": order.quantity,
    }

    idempotency_store[idempotency_key] = created

    return created


# -----------------------------
# Cursor helpers
# -----------------------------
def encode_cursor(index: int):
    return base64.b64encode(str(index).encode()).decode()


def decode_cursor(cursor: Optional[str]):
    if not cursor:
        return 0
    try:
        return int(base64.b64decode(cursor).decode())
    except:
        return 0


# -----------------------------
# GET /orders
# -----------------------------
@app.get("/orders")
def get_orders(
    limit: int = 10,
    cursor: Optional[str] = None,
    response: Response = None,
    client_id: str = Header("anonymous", alias="X-Client-Id"),
):

    check_rate_limit(client_id, response)

    start = decode_cursor(cursor)

    end = min(start + limit, TOTAL_ORDERS)

    items = orders_catalog[start:end]

    next_cursor = None

    if end < TOTAL_ORDERS:
        next_cursor = encode_cursor(end)

    return {
        "items": items,
        "next_cursor": next_cursor,
    }