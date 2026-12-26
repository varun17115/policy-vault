# PolicyVault AI — Insurance Policy Management & Document Intelligence System

Internal enterprise portal for insurance agencies to upload, classify, extract (OCR), search, verify, and securely download insurance policies and quotations.

## Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Axios, React Hook Form, Zod, Recharts
- **Backend**: Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, PyMySQL
- **Database**: MySQL 8.4 LTS (InnoDB, UTF8MB4, JSON columns)
- **Background Processing**: Redis + Celery (with `CELERY_TASK_ALWAYS_EAGER=true` fallback for local dev without Redis)
- **OCR & PDF**: PyMuPDF, pdfplumber, OpenCV, Tesseract OCR

---

## 1. MySQL 8.4 LTS Setup & MySQL Workbench Connection

### Database Creation (SQL)
```sql
CREATE DATABASE IF NOT EXISTS insurance_management
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

### Connecting via MySQL Workbench / phpMyAdmin / CLI
- **Hostname**: `localhost`
- **Port**: `3306`
- **Username**: `root` (or your least-privilege application user)
- **Default Schema**: `insurance_management`

Configure `backend/.env` (copy from `backend/.env.example`):
```env
DB_HOST=localhost
DB_PORT=3306
DB_NAME=insurance_management
DB_USER=root
DB_PASSWORD=
```

---

## 2. Backend Setup, Migrations & Initialization

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# Run Alembic migrations
.\.venv\Scripts\alembic.exe upgrade head

# Seed roles, permissions, insurers, categories, settings & default admin
.\.venv\Scripts\python.exe scripts/init_db.py
```

Default seeded admin credentials (change immediately in production):
- **Email**: `admin@policyportal.com`
- **Password**: `Admin@123456`

### Start Backend
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

### Start Redis & Celery Worker (Production / Async Mode)
Set `CELERY_TASK_ALWAYS_EAGER=false` in `backend/.env`, start Redis, then run:
```powershell
cd backend
.\.venv\Scripts\celery.exe -A app.workers.celery_app.celery_app worker --loglevel=info
```

---

## 3. Frontend Setup & Start

```powershell
cd frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:5173` and proxies `/api/*` to `http://127.0.0.1:8000`.

---

## 4. Docker Compose (Full Stack: MySQL + Redis + Backend + Celery + Frontend)

```bash
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python scripts/init_db.py
```

---

## 5. Automated Testing Commands

### Backend Tests (`pytest` + `httpx`)
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v app/tests
```

### Frontend Unit Tests (`Vitest` + `React Testing Library`)
```powershell
cd frontend
npm test
```

### End-to-End Tests (`Playwright`)
```powershell
cd frontend
npx playwright test
```

---

## 6. Production Deployment, Backup & Storage Migration

### Database Backup & Recovery
```bash
# Backup
mysqldump -u root -p --single-transaction --routines --triggers insurance_management > backup_$(date +%F).sql

# Restore
mysql -u root -p insurance_management < backup_2026-12-17.sql
```

### Private Storage Migration (Local -> AWS S3 / Cloudflare R2)
All PDFs are accessed through `app.services.storage_service.StorageBackend`. To migrate to S3 or R2:
1. Implement `S3StorageBackend(StorageBackend)` using `boto3` with private bucket ACLs and server-side encryption (`AES256` / `aws:kms`).
2. Sync `backend/storage/policies/` to your private bucket preserving the `YYYY/MM/<uuid>.pdf` key structure.
3. Set `STORAGE_BACKEND=s3` in `.env` and return `S3StorageBackend()` in `get_storage_backend()`.

---

## 7. Adding a New Insurer or Policy Format

1. **Add Insurer & Alias Profile**: Open [insurer_profiles.json](file:///d:/projects/Policy-holder/backend/app/services/ocr/insurer_profiles.json) and add the insurer's `code`, `name`, and regex `patterns` under `"insurers"`, plus any new label synonyms under `"field_aliases"`.
2. **Seed in Database**: Add the insurer to `DEFAULT_INSURERS` in `backend/scripts/init_db.py` (or insert into `insurers` table) and run `python scripts/init_db.py`.
3. **Add Evaluation Fixture**: Add the new PDF and expected fields to `backend/app/tests/evaluation_dataset.json` and run `pytest -v app/tests/test_ocr_evaluation.py`.
