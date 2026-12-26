# OweKay

**OweKay** — a Splitwise-style group expense backend with a fintech twist: paise-safe splits, heap-based settle-up, two-sided payment confirmation, cross-group netting, UPI QR and signed WhatsApp pay links.

Inspired by Splitwise / Settle Up.

---

## Live Demo

- **Swagger UI:** https://settleup-08bq.onrender.com/apidocs
- **Health Check:** https://settleup-08bq.onrender.com/api/health

> **Note:** Hosted on Render's free tier, so the service sleeps when idle—the first request after inactivity can take ~1 minute to wake up. The URL still says `settleup` from the original project name before the rebrand to **OweKay**.

---

## Features

- **Paise-safe expense splits:** Supports `equal`, `exact`, and `percentage` splits using exact integer paise (no floating-point rounding drift).
- **Real-time group balances:** Computed via SQL `GROUP BY` + `SUM` aggregations across expenses and confirmed settlements.
- **Debt simplification (`heapq`):** Two-heap greedy algorithm reduces $n$-person group debts to at most $n - 1$ payments, showing `before_count` vs `after_count`.
- **Idempotent settlements:** `Idempotency-Key` header prevents duplicate payment records on retries or concurrent requests (`201` created, `200` replay, `409` conflict).
- **Two-sided payment confirmation:** Settlements start as `PENDING` and only affect net balances after the receiver (`to_user`) confirms (`CONFIRMED` / `REJECTED`) using a race-safe conditional `UPDATE`.
- **Cross-group settle-up:** Nets debts across all shared groups into one net transfer between two users, backed by linked per-group `PENDING` settlements (`batch_id`) with all-or-nothing batch confirmation.
- **JWT auth & membership guard:** `401` (missing/invalid/expired token) → `404` (missing group) → `403` (not a group member) enforced via `@require_group_member`.
- **Consistent JSON errors:** Every `/api/*` error returns `{"error": "<message>", "code": <status>}`, while `/pay/*` renders friendly HTML error pages.
- **UPI deep links & QR codes:** Generates `upi://pay?...` links and in-memory PNG base64 QR codes for receivers with a saved `upi_id`.
- **Public signed pay page & WhatsApp nudge:** Expiring HMAC-signed `/pay/<token>` pages (`itsdangerous`) with an `"I've paid"` form (`POST /pay/<token>/paid`) and URL-encoded WhatsApp `wa.me` links.
- **Activity feed & category summary:** Atomic per-group activity logs and `GROUP BY` category spending breakdowns.
- **Interactive Swagger docs & pytest suite:** Full OpenAPI 2.0 docs at `/apidocs` and unit tests in `tests/`.

---

## Screenshots

| Swagger API Docs |
| --- | --- |
| ![Swagger UI](screenshots/swagger.png)<br>*Interactive OpenAPI docs at `/apidocs` with Bearer auth and Goa Trip examples.* | 

| Group Settle-Up Plan |
![Settle-Up Response](screenshots/settle-up.png)<br>*Simplified settle-up payments with `before_count`, `after_count`, UPI links, QR codes, and `pay_url`.* |

| Public Signed Pay Page | Two-Sided Confirmation |
| --- | --- |
| ![Pay Page](screenshots/pay-page.png)<br>*Mobile-first `/pay/<token>` page with scannable QR, "Pay with UPI" button, and "I've paid" form.* | ![Confirm Settlement](screenshots/confirm.png)<br>*Receiver confirming a `PENDING` settlement via conditional `UPDATE`.* |

| Cross-Group Netting | WhatsApp Nudge |
| --- | --- |
| ![Cross-Group Settle-Up](screenshots/cross-group.png)<br>*Netting debts across multiple shared groups into a single transfer.* | ![WhatsApp Nudge](screenshots/whatsapp.png)<br>*Pre-filled WhatsApp reminder containing the signed `https://` pay link.* |

---

## How a Payment Flows

> **Disclaimer:** OweKay never holds, transfers, or settles real money—payments happen directly in the user's own UPI app.

1. **Add expense:** A member logs an expense (`POST /api/groups/<id>/expenses`), splitting it in integer paise.
2. **View balances:** `GET /api/groups/<id>/balances` aggregates `paid - owed + confirmed_sent - confirmed_received`.
3. **Get settle-up plan:** `GET /api/groups/<id>/settle-up` simplifies debts and returns a `pay_url` and `whatsapp_link` for each payment.
4. **Open pay page:** The debtor opens `/pay/<token>` (no login required) and sees the QR code, `"Pay with UPI"` button, and receiver's UPI ID.
5. **Pay in UPI app:** The debtor pays directly in GPay, PhonePe, Paytm, or any UPI app.
6. **Mark as paid (`PENDING`):** The debtor submits `"I've paid"` (`POST /pay/<token>/paid`, optionally with a UTR reference) or calls `POST /api/groups/<id>/settlements`, creating a `PENDING` settlement.
7. **Receiver confirms (`CONFIRMED`):** The receiver verifies the credit in their UPI app and calls `POST .../confirm` (or batch `.../confirm`).
8. **Balances update:** Only `CONFIRMED` settlements count toward `net_paise` and `before_count`, updating the group's balances.

---

## Architecture

```text
HTTP Request
   │
   ▼
app/routes/        (Blueprints, @jwt_required, @require_group_member, JSON validation)
   │
   ▼
app/services/      (Business rules, orchestration, pure domain helpers)
   │
   ▼
app/repositories/  (SQLAlchemy queries, GROUP BY aggregations, atomic commits/rollbacks)
   │
   ▼
app/models/        (ORM tables: users, expense_groups, group_members, expenses,
                    expense_splits, activities, settlements)
   │
   ▼
MySQL / TiDB Cloud

Pure Modules (zero Flask / SQLAlchemy imports):
  - app/services/split_calculator.py
  - app/services/settle_up.py
  - app/services/settlement_states.py
  - app/services/cross_group.py
  - app/utils/upi.py
  - app/utils/pay_token.py
  - app/utils/money.py
```

Separating `routes → services → repositories → models` keeps HTTP parsing, business rules, and SQL queries cleanly decoupled. Extracting math, state transitions, token signing, and UPI formatting into pure modules lets `pytest` verify edge cases in milliseconds without a database or web server.

---

## Key Design Decisions

- **Integer paise instead of `float`:** Binary floats cause rounding drift (`0.1 + 0.2 != 0.3`), so storing ₹100.50 as `10050` paise keeps all ledger math exact.
- **Leftover paise to payer first:** When an amount doesn't divide evenly, remainder paise are handed out 1 each starting with the payer and then ascending by `user_id`, ensuring `sum(splits) == amount_paise` deterministically.
- **Greedy two-heap (`≤ n - 1` payments):** Using `heapq` runs in $O(n \log n)$ and guarantees at most $n - 1$ payments; finding the absolute theoretical minimum across subsets is NP-hard.
- **`Idempotency-Key` + `UNIQUE` constraint:** Prevents duplicate settlements from network retries or concurrent double-clicks (`IntegrityError` rolls back and returns the existing record with `200`).
- **State machine in `settlement_states.py`:** `can_transition(current, new)` enforces `PENDING → CONFIRMED | REJECTED` only, blocking re-confirming or reversing final states.
- **Conditional `UPDATE` against double confirms:** `UPDATE ... WHERE id = :id AND status = 'PENDING'` (and `WHERE batch_id = :b AND status = 'PENDING'` checking `rows_updated == len(batch)`) guarantees at most one concurrent request succeeds.
- **Server-recomputed cross-group amounts:** `POST /api/me/settle-up-all` only accepts `counterparty_user_id` and recomputes all `CONFIRMED`-only group plans server-side so clients cannot tamper with amounts.
- **Signed expiring pay links (`itsdangerous`):** Prevents modifying amounts or payees on public `/pay/<token>` URLs and expires links after 7 days while loading the receiver's latest `upi_id` from the DB at view time.
- **Uniform `401` login error:** Returning `"Invalid email or password"` for both unknown emails and wrong passwords prevents user enumeration.

---

## API Reference

| Method | Path | Auth | What it does |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Health check (`{"status": "ok"}`) |
| `POST` | `/api/auth/login` | Public | Log in and get a 1-hour Bearer JWT |
| `POST` | `/api/users/register` | Public | Register a new user account |
| `GET` | `/api/users` | JWT | List all users |
| `GET` | `/api/users/<int:user_id>` | JWT | Get one user by ID |
| `GET` | `/api/me` | JWT | Get current user profile (incl. `upi_id`) |
| `PATCH` | `/api/me` | JWT | Update current user's `upi_id` |
| `GET` | `/api/me/groups` | JWT | List groups the current user belongs to |
| `GET` | `/api/me/settle-up-all` | JWT | Preview cross-group netted balances |
| `POST` | `/api/me/settle-up-all` | JWT | Create a `PENDING` cross-group settlement batch |
| `POST` | `/api/me/settle-up-all/<batch_id>/confirm` | JWT | Confirm all settlements in a batch (other party only) |
| `POST` | `/api/me/settle-up-all/<batch_id>/reject` | JWT | Reject all settlements in a batch (other party only) |
| `POST` | `/api/groups` | JWT | Create a group and add creator as first member |
| `GET` | `/api/groups/<int:group_id>` | JWT + Member | Get group details and members |
| `POST` | `/api/groups/<int:group_id>/members` | JWT + Member | Add a user to a group |
| `POST` | `/api/groups/<int:group_id>/expenses` | JWT + Member | Add an `equal`, `exact`, or `percentage` expense |
| `GET` | `/api/groups/<int:group_id>/expenses` | JWT + Member | List group expenses (newest first) |
| `GET` | `/api/groups/<int:group_id>/balances` | JWT + Member | Get member balances (`paid`, `owed`, `net`, `pending_*`) |
| `GET` | `/api/groups/<int:group_id>/activity` | JWT + Member | Get group activity feed (`?limit=1..100`) |
| `GET` | `/api/groups/<int:group_id>/summary` | JWT + Member | Get category spending totals & percentages |
| `GET` | `/api/groups/<int:group_id>/settle-up` | JWT + Member | Get simplified payments, UPI/QR/WhatsApp/`pay_url`, & `pending_settlements` |
| `POST` | `/api/groups/<int:group_id>/settlements` | JWT + Member | Record a `PENDING` settlement (requires `Idempotency-Key`) |
| `GET` | `/api/groups/<int:group_id>/settlements` | JWT + Member | List settlements (optional `?status=PENDING\|CONFIRMED\|REJECTED`) |
| `POST` | `/api/groups/<int:group_id>/settlements/<int:settlement_id>/confirm` | JWT + Member | Confirm a `PENDING` non-batch settlement (`to_user` only) |
| `POST` | `/api/groups/<int:group_id>/settlements/<int:settlement_id>/reject` | JWT + Member | Reject a `PENDING` non-batch settlement (`to_user` only) |
| `GET` | `/pay/<token>` | Public (signed) | Render HTML pay page with QR, UPI button, and `"I've paid"` form |
| `POST` | `/pay/<token>/paid` | Public (signed) | Record a `PENDING` settlement from the pay page form |

---

## Tech Stack

- **Backend:** Python, Flask, Gunicorn
- **Database & ORM:** MySQL / TiDB Cloud, Flask-SQLAlchemy, PyMySQL, cryptography
- **Auth & Signing:** Flask-JWT-Extended, Werkzeug password hashing, `itsdangerous`
- **Utilities & Docs:** `qrcode[pil]`, Pillow, Flasgger (Swagger/OpenAPI 2.0), `python-dotenv`
- **Testing:** `pytest`

---

## Run Locally (Windows)

1. **Clone the repository:**
   ```powershell
   git clone https://github.com/Soundharya-GP/project-settleup.git
   cd project-settleup
   ```
2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
4. **Create MySQL database and user:**
   ```sql
   CREATE DATABASE settleup;
   CREATE USER 'settleup_user'@'localhost' IDENTIFIED BY 'your_db_password_here';
   GRANT ALL PRIVILEGES ON settleup.* TO 'settleup_user'@'localhost';
   FLUSH PRIVILEGES;
   ```
5. **Configure `.env`:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Fill in your local `DB_*`, `JWT_SECRET_KEY`, `SECRET_KEY`, and `PUBLIC_BASE_URL` values in `.env`.
6. **Start the development server:**
   ```powershell
   python run.py
   ```
7. **Open Swagger UI:** Visit `http://127.0.0.1:5000/apidocs`
8. **Run unit tests:**
   ```powershell
   pytest -v
   ```

---

## Deployment

- **App Hosting:** Render Web Service running:
  ```bash
  gunicorn "app:create_app()"
  ```
- **Database:** TiDB Cloud Starter (MySQL-compatible, TLS enabled via `DB_SSL_CA`).
- **Required Environment Variables (names only — configure in Render):**
  - `DB_USER`
  - `DB_PASSWORD`
  - `DB_HOST`
  - `DB_PORT`
  - `DB_NAME`
  - `DB_SSL_CA`
  - `JWT_SECRET_KEY`
  - `SECRET_KEY`
  - `PUBLIC_BASE_URL`
- **Schema updates:** Since `db.create_all()` only creates new tables and does not modify existing ones, adding columns to existing tables requires running `ALTER TABLE` on the hosted database.

---

## Testing

- `tests/test_split_calculator.py` — Equal splits (payer-first remainder, parametrized sum checks), exact splits, and percentage splits.
- `tests/test_settle_up.py` — Greedy `simplify()` outputs, tie-breaking, zero/empty cases, non-zero sum errors, and 6-person invariants.
- `tests/test_upi.py` — `upi://pay` link formatting, in-memory PNG base64 QR generation, and WhatsApp nudge encoding.
- `tests/test_pay_token.py` — Token round-trip, tampering (first/last character, wrong secret), expiry, and garbage input handling.
- `tests/test_settlement_states.py` — Parametrized state transitions for `can_transition(current, new)`.
- `tests/test_cross_group.py` — Cross-group netting across same/opposite/zero/unrelated payments.
- **Postman:** Import `postman/OweKay.postman_collection.json` to test the full API end-to-end.

---

## Known Limitations / Next Steps

- **No schema migration tool yet:** Uses `db.create_all()` + manual `ALTER TABLE`; adding Flask-Migrate (Alembic) would version schema changes cleanly.
- **Free-tier cold starts:** Render's free instance sleeps after inactivity, causing a ~1-minute delay on the first request.
- **Minimal UI:** Only the public `/pay/<token>` pages have HTML/CSS; the rest of the app is a JSON API.
- **Manual payment confirmation:** OweKay never connects to bank/UPI APIs, so receivers must manually confirm after checking their UPI app.

---

## Author

**Soundharya G P** — B.Tech IT, PSG College of Technology  
GitHub: [github.com/Soundharya-GP](https://github.com/Soundharya-GP)
