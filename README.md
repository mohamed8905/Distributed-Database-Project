# Banking project (bankdb): command cheat-sheet

All commands are **PowerShell**, run from the project folder (the one that contains `docker-compose.yml`).
Docker Desktop must be running.

## What runs

| Service | What it is | Where to reach it |
|---|---|---|
| `cockroach1`, `cockroach2`, `cockroach3` | the 3 database nodes | DB Console: http://localhost:8081 / :8082 / :8083 |
| `haproxy` | load balancer in front of the nodes | SQL on `localhost:26257`, stats page http://localhost:8404 |
| `api` | the FastAPI program | http://localhost:8000/docs |
| `cluster-init` | runs **once**: `cockroach init` + creates the tables from `sql/schema.sql`, then exits | `Exited (0)` is normal |

Database: `bank`, tables: `accounts`, `transfers`.

```
your test script -> API -> HAProxy -> cockroach1 / cockroach2 / cockroach3
```

> `docker compose ...` commands use the **service name** (`cockroach1`).
> Plain `docker ...` commands use the **container name** (`bankdb-cockroach1-1`).

## Project layout

```
docker-compose.yml        the whole stack
scripts/init-cluster.sh   used by cluster-init
sql/schema.sql            the tables (this is your init SQL)
haproxy/haproxy.cfg       load balancer settings
app/                      the API code
test/                     your Python tests (stress.py is the main one)
docs/                     architecture.png, bankERD.png, bankSchema.png
```

Docker only reads `scripts/`, `sql/`, `haproxy/` and `app/`. Keep those folder and file names.
`docs/` and `test/` can be renamed or changed freely.

---

## 1. First start (new cluster)

```powershell
# 1. build and start everything
docker compose up -d --build

# 2. wait ~1 minute, then check: 5 containers Up, cluster-init Exited (0)
docker compose ps -a

# 3. the init job should end with "schema ready"
docker compose logs cluster-init

# 4. check the cluster: 3 rows, is_live = true, addresses cockroach1:26257 etc.
docker compose exec cockroach1 ./cockroach node status --insecure --host=cockroach1:26257

# 5. to test scripts install this
pip install httpx
```

**You do not run** `cockroach init` **or load** `schema.sql` **yourself.** The `cluster-init` container does both automatically.
Open http://localhost:8000/docs to confirm the API answers.

---

## 2. Start, stop, reset

| Goal | Command |
|---|---|
| Start | `docker compose up -d` |
| Status | `docker compose ps -a` |
| Pause everything | `docker compose stop` |
| Resume after `stop` | `docker compose start` |
| Stop and remove containers | `docker compose down` |
| **Wipe everything** | `docker compose down -v` |
| Rebuild after changing `app/` | `docker compose up -d --build` |

After `down -v`, run `docker compose up -d --build` again. The tables are recreated automatically,
but your accounts are gone, so run `python test\stress.py seed` again.

Logs: `docker compose logs api`, `docker compose logs cockroach2 --tail 30`, `docker compose logs -f api` (live, Ctrl+C to leave).

---

## 3. Write SQL and look at the database

Open the SQL shell (through node 1):

```powershell
docker compose exec cockroach1 ./cockroach sql --insecure --host=cockroach1:26257 -d bank
```

Type SQL, **end every statement with** `;`, leave with `\q`.

| SQL | What it shows |
|---|---|
| `SHOW TABLES;` | `accounts`, `transfers` |
| `SHOW COLUMNS FROM accounts;` | columns and types |
| `SELECT * FROM accounts ORDER BY account_id;` | all accounts and balances |
| `SELECT * FROM transfers ORDER BY created_at DESC LIMIT 10;` | the last 10 transfers |
| `SELECT count(*) FROM transfers;` | number of transfers |
| `SELECT sum(balance) FROM accounts;` | total money, **must not change** after transfers |
| `SHOW RANGES FROM TABLE accounts;` | which nodes hold the data (`replicas`, `lease_holder`) |
| `\q` | quit |

Re-apply the schema by hand (safe, it only creates what is missing):

```powershell
Get-Content -Raw .\sql\schema.sql | docker compose exec -T cockroach1 ./cockroach sql --insecure --host=cockroach1:26257
```

From your own computer (DBeaver, Python) connect to `localhost`, port `26257`, user `root`, database `bank`, no password, SSL off.
Only port 26257 (HAProxy) is open to your computer; nodes 2 and 3 have no SQL port of their own.

---

## 4. Tests

### 4a. By hand in the browser (http://localhost:8000/docs)

| Test             | Request                                                                                         | Expected                                  |
| ---------------- | ----------------------------------------------------------------------------------------------- | ----------------------------------------- |
| Create accounts  | `POST /accounts` `{"owner_name":"mos3ad", "initial_balance":"5000"}`                            | `201`                                     |
| Transfer         | `POST /transfers` `{"transfer_id":900001,"from_account_id":1,"to_account_id":2,"amount":"100"}` | `201`, `replayed: false`                  |
| Idempotency      | send the exact same request again                                                               | `200`, `replayed: true`, money moved once |
| Reused id        | same `transfer_id`, different `amount`                                                          | `409`                                     |
| Not enough money | amount bigger than the balance                                                                  | `422`                                     |

### 4b. Stress test (many users at once)

```powershell
python test\stress.py seed --accounts 50
python test\stress.py run --threads 32 --seconds 60
```

- `seed --accounts 50`: creates 50 accounts with 1000 each (total 50000).
- `--threads 32`: 32 virtual users sending transfers at the same time.
- It prints one line per second and ends with `PASS` when no money was lost or created and every
duplicate transfer was replayed.
- For more conflicts and retries use few accounts: `seed --accounts 5`.

### 4c. Node failure while the test runs

**Window 1:**

```powershell
python test\stress.py run --threads 32 --seconds 90
```

**Window 2** (after about 15 seconds):

```powershell
docker compose stop cockroach3
```

`ok/s` dips for a few seconds, then recovers on 2 nodes. After about 40 more seconds:

```powershell
docker compose start cockroach3
```

http://localhost:8404 (cockroach3 red, then green), http://localhost:8081.

Stopping **two** nodes leaves no majority: requests hang instead of failing, and `ok/s` drops to 0.
Bring them back with `docker compose start cockroach2 cockroach3` and wait about 30 seconds.

### 4d. All nodes are used

While `stress.py run` is going, open http://localhost:8404: every server shows sessions.
In the DB Console (http://localhost:8081) open Metrics, then the SQL dashboard.

---