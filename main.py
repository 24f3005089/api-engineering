from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from uuid import uuid4
import time

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

TOTAL_ORDERS = 58
RATE_LIMIT = 18
WINDOW = 10

orders = [{"id": i} for i in range(1, TOTAL_ORDERS + 1)]

idempotency_store = {}
client_requests = {}


class Order(BaseModel):
    item: str = "demo"


@app.post("/orders", status_code=201)
def create_order(
    order: Order,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    if idempotency_key in idempotency_store:
        return idempotency_store[idempotency_key]

    created = {
        "id": str(uuid4()),
        "item": order.item
    }

    idempotency_store[idempotency_key] = created
    return created


@app.get("/orders")
def list_orders(limit: int = 10, cursor: str | None = None):
    start = int(cursor) if cursor else 0

    items = orders[start:start + limit]

    next_cursor = None
    if start + limit < len(orders):
        next_cursor = str(start + limit)

    return {
        "items": items,
        "next_cursor": next_cursor
    }


from fastapi.responses import JSONResponse

@app.middleware("http")
async def rate_limit(request, call_next):
    if request.method == "OPTIONS":
        return await call_next(request)

    client = request.headers.get("X-Client-Id")

    if client:
        now = time.time()

        history = client_requests.get(client, [])
        history = [t for t in history if now - t < WINDOW]

        if len(history) >= RATE_LIMIT:
            retry = max(1, int(WINDOW - (now - history[0])))
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded"},
                headers={"Retry-After": str(retry)},
            )

        history.append(now)
        client_requests[client] = history

    return await call_next(request)