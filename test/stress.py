#!/usr/bin/env python3
"""pip install httpx
  python test/stress.py seed --accounts 50
  python test/stress.py run  --threads 32 --seconds 30
Run it, and while it runs do:  docker compose stop cockroach3   (then: docker compose start cockroach3)
It prints one line per second, re-sends 10% of transfers with the SAME transfer_id (must be replayed, not applied
twice), retries 503/network errors with the same transfer_id, and at the end checks that no money was created or lost.
"""
import argparse, itertools, json, os, random, sys, threading, time
from collections import Counter
from decimal import Decimal
import httpx

BASE = os.getenv("API_URL", "http://localhost:8000")
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "accounts.json")


# transfer ids are plain ints; start from the clock so separate runs never reuse an id
NEXT_ID = itertools.count(int(time.time()) * 1000)


def send(c, src, dst, amount, tid):
    """POST a transfer, retrying the SAME transfer_id on 503 / network errors. Returns (status, replayed, retries)."""
    for attempt in range(8):
        try:
            r = c.post("/transfers", json={"transfer_id": tid, "from_account_id": src,
                                           "to_account_id": dst, "amount": str(amount)})
            if r.status_code in (200, 201):
                return r.status_code, r.json()["replayed"], attempt
            if r.status_code == 422:
                return 422, False, attempt
        except httpx.HTTPError:
            pass
        time.sleep(min(2, 0.1 * 2 ** attempt))
    return 0, False, 8


def seed(a):
    ids = []
    with httpx.Client(base_url=BASE, timeout=30) as c:
        for i in range(a.accounts):
            ids.append(c.post("/accounts", json={"owner_name": f"user{i}", "initial_balance": a.balance}).json()["account_id"])
    json.dump({"ids": ids, "total": str(Decimal(a.balance) * a.accounts)}, open(STATE, "w"))
    print(f"created {len(ids)} accounts, total money = {Decimal(a.balance) * a.accounts}")


def run(a):
    state = json.load(open(STATE))
    ids, stats, lock, stop = state["ids"], Counter(), threading.Lock(), time.time() + a.seconds

    def worker():
        with httpx.Client(base_url=BASE, timeout=30) as c:
            while time.time() < stop:
                src, dst = random.sample(ids, 2)
                amount, tid = random.randint(1, 20), next(NEXT_ID)
                status, _, tries = send(c, src, dst, amount, tid)
                with lock:
                    stats["ok" if status in (200, 201) else "insufficient" if status == 422 else "failed"] += 1
                    stats["retries"] += tries
                if status == 201 and random.random() < 0.1:          # duplicate send, same transfer_id
                    status2, replayed, _ = send(c, src, dst, amount, tid)
                    with lock:
                        stats["duplicates_sent"] += 1
                        stats["duplicates_replayed"] += int(status2 == 200 and replayed)

    threads = [threading.Thread(target=worker) for _ in range(a.threads)]
    [t.start() for t in threads]
    print("sec  ok/s  failed  client_retries      <- stop a node now")
    last = Counter()
    for sec in range(1, a.seconds + 1):
        time.sleep(1)
        with lock: cur = Counter(stats)
        print(f"{sec:>3}  {cur['ok']-last['ok']:>4}  {cur['failed']-last['failed']:>6}  {cur['retries']-last['retries']:>6}")
        last = cur
    [t.join() for t in threads]

    with httpx.Client(base_url=BASE, timeout=30) as c:
        total = sum(Decimal(c.get(f"/accounts/{i}").json()["balance"]) for i in ids)
    print("\nresults:", dict(stats))
    good = total == Decimal(state["total"]) and stats["duplicates_sent"] == stats["duplicates_replayed"]
    print(f"money before = {state['total']}, after = {total}")
    print("PASS: no money lost/created, every duplicate was replayed" if good else "FAIL: invariant broken")
    sys.exit(0 if good else 1)


p = argparse.ArgumentParser(); sub = p.add_subparsers(dest="cmd", required=True)
s = sub.add_parser("seed"); s.add_argument("--accounts", type=int, default=50); s.add_argument("--balance", default="1000")
r = sub.add_parser("run"); r.add_argument("--threads", type=int, default=32); r.add_argument("--seconds", type=int, default=30)
a = p.parse_args()
{"seed": seed, "run": run}[a.cmd](a)
