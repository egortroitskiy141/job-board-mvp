import os, sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional
import bcrypt, jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

SECRET_KEY = os.getenv("JWT_SECRET", "super-secret-job-board-key-2026")
ALGORITHM = "HS256"
DB_PATH = os.getenv("DB_PATH", "data/job_board.db")

app = FastAPI(title="Job Board MVP", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def get_db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('seeker', 'employer')), full_name TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS vacancies (id INTEGER PRIMARY KEY AUTOINCREMENT, employer_id INTEGER NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, salary_from INTEGER, salary_to INTEGER, city TEXT NOT NULL, category TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, FOREIGN KEY (employer_id) REFERENCES users(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS resumes (id INTEGER PRIMARY KEY AUTOINCREMENT, seeker_id INTEGER NOT NULL, title TEXT NOT NULL, skills TEXT NOT NULL, experience TEXT NOT NULL, expected_salary INTEGER, city TEXT NOT NULL, created_at TEXT NOT NULL, FOREIGN KEY (seeker_id) REFERENCES users(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS applications (id INTEGER PRIMARY KEY AUTOINCREMENT, vacancy_id INTEGER NOT NULL, resume_id INTEGER NOT NULL, seeker_id INTEGER NOT NULL, cover_letter TEXT, status TEXT NOT NULL DEFAULT 'new', created_at TEXT NOT NULL, UNIQUE(vacancy_id, seeker_id), FOREIGN KEY (vacancy_id) REFERENCES vacancies(id) ON DELETE CASCADE, FOREIGN KEY (resume_id) REFERENCES resumes(id) ON DELETE CASCADE, FOREIGN KEY (seeker_id) REFERENCES users(id) ON DELETE CASCADE);
    """)
    conn.commit()
    conn.close()

init_db()
class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5)
    password: str = Field(..., min_length=8)
    role: str = Field(..., pattern="^(seeker|employer)$")
    full_name: str = Field(..., min_length=2)

class LoginRequest(BaseModel):
    email: str
    password: str

class VacancyCreate(BaseModel):
    title: str = Field(..., min_length=3)
    description: str = Field(..., min_length=5)
    salary_from: Optional[int] = Field(None, ge=0)
    salary_to: Optional[int] = Field(None, ge=0)
    city: str = Field(..., min_length=2)
    category: str = Field(..., min_length=2)

class ResumeCreate(BaseModel):
    title: str = Field(..., min_length=3)
    skills: str = Field(..., min_length=2)
    experience: str = Field(..., min_length=2)
    expected_salary: Optional[int] = Field(None, ge=0)
    city: str = Field(..., min_length=2)

class ApplicationCreate(BaseModel):
    vacancy_id: int
    resume_id: int
    cover_letter: Optional[str] = ""

def hash_password(p: str) -> str:
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()

def verify_password(p: str, h: str) -> bool:
    return bcrypt.checkpw(p.encode(), h.encode())

def create_token(user_id: int, role: str) -> str:
    return jwt.encode({"sub": str(user_id), "role": role, "exp": datetime.now(timezone.utc) + timedelta(hours=24)}, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    try:
        payload = jwt.decode(authorization.split(" ", 1)[1], SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail="Недействительный токен")
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    if not user:
        raise HTTPException(status_code=401, detail="Пользователь не найден")
    return dict(user)

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.post("/auth/register", status_code=201)
def register(data: RegisterRequest):
    conn = get_db()
    try:
        now = datetime.now(timezone.utc).isoformat()
        cur = conn.execute("INSERT INTO users (email, password_hash, role, full_name, created_at) VALUES (?, ?, ?, ?, ?)", (data.email.lower().strip(), hash_password(data.password), data.role, data.full_name.strip(), now))
        conn.commit()
        user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=409, detail="Email уже зарегистрирован")
    conn.close()
    return {"access_token": create_token(user_id, data.role), "token_type": "bearer", "user": {"id": user_id, "email": data.email, "role": data.role, "full_name": data.full_name}}

@app.post("/auth/login")
def login(data: LoginRequest):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE email = ?", (data.email.lower().strip(),)).fetchone()
    conn.close()
    if not user or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Неверный email или пароль")
    return {"access_token": create_token(user["id"], user["role"]), "token_type": "bearer", "user": {"id": user["id"], "email": user["email"], "role": user["role"], "full_name": user["full_name"]}}
@app.get("/vacancies")
def list_vacancies(q: Optional[str] = Query(None), city: Optional[str] = Query(None), category: Optional[str] = Query(None)):
    conn = get_db()
    rows = conn.execute("SELECT v.*, u.full_name AS employer_name, u.email AS employer_email FROM vacancies v JOIN users u ON v.employer_id = u.id WHERE v.is_active = 1 ORDER BY v.created_at DESC").fetchall()
    conn.close()
    res = [dict(r) for r in rows]
    if q:
        res = [r for r in res if q.lower() in r["title"].lower() or q.lower() in r["description"].lower()]
    if city:
        res = [r for r in res if city.lower() in r["city"].lower()]
    if category:
        res = [r for r in res if category.lower() in r["category"].lower()]
    return res

@app.post("/vacancies", status_code=201)
def create_vacancy(data: VacancyCreate, user=Depends(get_current_user)):
    if user["role"] != "employer":
        raise HTTPException(status_code=403, detail="Только для работодателей")
    conn = get_db()
    cur = conn.execute("INSERT INTO vacancies (employer_id, title, description, salary_from, salary_to, city, category, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)", (user["id"], data.title, data.description, data.salary_from, data.salary_to, data.city, data.category, datetime.now(timezone.utc).isoformat()))
    conn.commit()
    row = conn.execute("SELECT v.*, u.full_name AS employer_name, u.email AS employer_email FROM vacancies v JOIN users u ON v.employer_id = u.id WHERE v.id = ?", (cur.lastrowid,)).fetchone()
    conn.close()
    return dict(row)

@app.delete("/vacancies/{vacancy_id}")
def delete_vacancy(vacancy_id: int, user=Depends(get_current_user)):
    conn = get_db()
    vac = conn.execute("SELECT * FROM vacancies WHERE id = ?", (vacancy_id,)).fetchone()
    if not vac or vac["employer_id"] != user["id"]:
        conn.close()
        raise HTTPException(status_code=403, detail="Нет прав")
    conn.execute("DELETE FROM vacancies WHERE id = ?", (vacancy_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted"}

@app.get("/resumes")
def list_resumes(q: Optional[str] = Query(None), city: Optional[str] = Query(None)):
    conn = get_db()
    sql = "SELECT r.*, u.full_name AS seeker_name, u.email AS seeker_email FROM resumes r JOIN users u ON r.seeker_id = u.id WHERE 1=1"
    params = []
    if q:
        sql += " AND (LOWER(r.title) LIKE ? OR LOWER(r.skills) LIKE ?)"
        params.extend([f"%{q.lower()}%", f"%{q.lower()}%"])
    if city:
        sql += " AND LOWER(r.city) = ?"
        params.append(city.lower())
    rows = conn.execute(sql + " ORDER BY r.created_at DESC", params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.post("/resumes", status_code=201)
def create_resume(data: ResumeCreate, user=Depends(get_current_user)):
    if user["role"] != "seeker":
        raise HTTPException(status_code=403, detail="Только для соискателей")
    conn = get_db()
    cur = conn.execute("INSERT INTO resumes (seeker_id, title, skills, experience, expected_salary, city, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (user["id"], data.title, data.skills, data.experience, data.expected_salary, data.city, datetime.now(timezone.utc).isoformat()))
    conn.commit()
    row = conn.execute("SELECT * FROM resumes WHERE id = ?", (cur.lastrowid,)).fetchone()
    conn.close()
    return dict(row)

@app.post("/applications", status_code=201)
def create_application(data: ApplicationCreate, user=Depends(get_current_user)):
    if user["role"] != "seeker":
        raise HTTPException(status_code=403, detail="Только для соискателей")
    conn = get_db()
    try:
        cur = conn.execute("INSERT INTO applications (vacancy_id, resume_id, seeker_id, cover_letter, status, created_at) VALUES (?, ?, ?, ?, 'new', ?)", (data.vacancy_id, data.resume_id, user["id"], data.cover_letter or "", datetime.now(timezone.utc).isoformat()))
        conn.commit()
        app_id = cur.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=409, detail="Уже откликались")
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    conn.close()
    return dict(row)

@app.get("/applications/my")
def my_applications(user=Depends(get_current_user)):
    conn = get_db()
    if user["role"] == "seeker":
        rows = conn.execute("SELECT a.*, v.title AS vacancy_title, r.title AS resume_title FROM applications a JOIN vacancies v ON a.vacancy_id = v.id JOIN resumes r ON a.resume_id = r.id WHERE a.seeker_id = ? ORDER BY a.created_at DESC", (user["id"],)).fetchall()
    else:
        rows = conn.execute("SELECT a.*, v.title AS vacancy_title, r.title AS resume_title, u.full_name AS seeker_name, u.email AS seeker_email FROM applications a JOIN vacancies v ON a.vacancy_id = v.id JOIN resumes r ON a.resume_id = r.id JOIN users u ON a.seeker_id = u.id WHERE v.employer_id = ? ORDER BY a.created_at DESC", (user["id"],)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.delete("/applications/{app_id}")
def delete_application(app_id: int, user=Depends(get_current_user)):
    conn = get_db()
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if not row or row["seeker_id"] != user["id"]:
        conn.close()
        raise HTTPException(status_code=403, detail="Нет прав или отклик не найден")
    conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted"}
frontend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))
if os.path.isdir(frontend_dir):
    app.mount("/app-ui", StaticFiles(directory=frontend_dir, html=True), name="frontend")

@app.get("/")
def root():
    idx = os.path.join(frontend_dir, "index.html")
    return FileResponse(idx) if os.path.isfile(idx) else {"status": "ok"}
