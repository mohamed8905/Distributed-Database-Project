"""Banking transfer API on CockroachDB: retry on serialization failure, idempotent transfers, connection failover."""
import os
import random
import time
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Response
from psycopg import errors
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout
from pydantic import BaseModel, Field

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://root@localhost:26257/bank?sslmode=disable&connect_timeout=3")

# Connection failover: the pool checks a connection before using it, drops broken ones and keeps
# reconnecting (through HAProxy, which only routes to live nodes).
pool = ConnectionPool(
    DATABASE_URL, min_size=4, max_size=20, open=False,
    kwargs={"autocommit": True, "row_factory": dict_row},
    check=ConnectionPool.check_connection, max_lifetime=300, reconnect_timeout=60, timeout=10,
)


def run_transaction(fn, max_retries=10):
    """Run fn(conn) in one transaction. Retries serialization failures (SQLSTATE 40001) and lost
    connections with exponential backoff + jitter. fn must be safe to run twice (ours is idempotent)."""
    for attempt in range(max_retries + 1):
        try:
            with pool.connection() as conn:          # fresh connection each attempt
                with conn.transaction():
                    return fn(conn)
        except (errors.SerializationFailure, psycopg.OperationalError, psycopg.InterfaceError, PoolTimeout):
            if attempt == max_retries:
                raise
            time.sleep(min(2.0, 0.05 * 2 ** attempt) * random.uniform(0.5, 1.0))


@asynccontextmanager
async def lifespan(_):
    pool.open(wait=False)
    yield
    pool.close()


app = FastAPI(title="Banking API (CockroachDB)", lifespan=lifespan)


class AccountIn(BaseModel):
    owner_name: str = Field(min_length=1)
    initial_balance: Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)] = Decimal("0")


class TransferIn(BaseModel):
    transfer_id: int = Field(gt=0)      # chosen by the client; also the idempotency key
    from_account_id: int
    to_account_id: int
    amount: Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2)]


def out(row: dict) -> dict:
    return {k: str(v) if isinstance(v, Decimal) else v for k, v in row.items()}   # money as string, not float


@app.exception_handler(Exception)
async def db_unavailable(_, exc: Exception):
    from fastapi.responses import JSONResponse
    if isinstance(exc, (psycopg.OperationalError, psycopg.InterfaceError, PoolTimeout)):
        return JSONResponse({"error": "database unavailable, retry with the same transfer_id"},
                            status_code=503, headers={"Retry-After": "2"})
    return JSONResponse({"error": "internal error"}, status_code=500)


@app.get("/health")
def health():
    """Shows which database node served the request."""
    row = run_transaction(lambda c: c.execute("SELECT crdb_internal.node_id() AS node").fetchone())
    return {"status": "ok", "node": row["node"]}


@app.post("/accounts", status_code=201)
def create_account(body: AccountIn):
    return out(run_transaction(lambda c: c.execute(
        "INSERT INTO accounts (owner_name, balance) VALUES (%s, %s) RETURNING account_id, owner_name, balance",
        (body.owner_name, body.initial_balance)).fetchone()))


@app.get("/accounts/{account_id}")
def get_account(account_id: int):
    row = run_transaction(lambda c: c.execute(
        "SELECT account_id, owner_name, balance FROM accounts WHERE account_id = %s", (account_id,)).fetchone())
    if row is None:
        raise HTTPException(404, "account not found")
    return out(row)


COLS = "transfer_id, from_account_id, to_account_id, amount"


def do_transfer(conn, tid, src, dst, amount):
    # 1. Idempotency: claim the transfer_id. If it already exists, return the stored transfer, move nothing.
    row = conn.execute(
        f"""INSERT INTO transfers (transfer_id, from_account_id, to_account_id, amount)
            VALUES (%s, %s, %s, %s) ON CONFLICT (transfer_id) DO NOTHING RETURNING {COLS}""",
        (tid, src, dst, amount)).fetchone()
    if row is None:
        old = conn.execute(f"SELECT {COLS} FROM transfers WHERE transfer_id = %s", (tid,)).fetchone()
        if (old["from_account_id"], old["to_account_id"], old["amount"]) != (src, dst, amount):
            raise HTTPException(409, "this transfer_id was already used for a different transfer")
        return old, True
    # 2. Lock both accounts in a fixed order (no deadlocks between A->B and B->A).
    locked = {a["account_id"]: a for a in conn.execute(
        "SELECT account_id, balance FROM accounts WHERE account_id = ANY(%s::INT[]) ORDER BY account_id FOR UPDATE",
        ([src, dst],)).fetchall()}
    if len(locked) != 2:
        raise HTTPException(404, "account not found")
    if locked[src]["balance"] < amount:
        raise HTTPException(422, "insufficient funds")      # rolls back everything, including the transfer_id claim
    # 3. Move the money.
    conn.execute("UPDATE accounts SET balance = balance - %s WHERE account_id = %s", (amount, src))
    conn.execute("UPDATE accounts SET balance = balance + %s WHERE account_id = %s", (amount, dst))
    return row, False


@app.post("/transfers", status_code=201)
def create_transfer(body: TransferIn, response: Response):
    """Send money. Re-sending the same transfer_id returns the original transfer (HTTP 200), money moves once."""
    row, replayed = run_transaction(lambda c: do_transfer(
        c, body.transfer_id, body.from_account_id, body.to_account_id, body.amount))
    if replayed:
        response.status_code = 200
    return {**out(row), "replayed": replayed}
