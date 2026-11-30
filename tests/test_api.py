import os, tempfile
from fastapi.testclient import TestClient

os.environ["DB_PATH"] = os.path.join(tempfile.gettempdir(), "test_job_board.db")
if os.path.exists(os.environ["DB_PATH"]):
    os.remove(os.environ["DB_PATH"])

from backend.main import app, init_db
init_db()
client = TestClient(app)

def test_health():
    assert client.get("/health").status_code == 200

def test_flow():
    emp = client.post("/auth/register", json={"email":"hr@test.ru","password":"password123","role":"employer","full_name":"ООО Тест"})
    assert emp.status_code == 201
    vac = client.post("/vacancies", headers={"Authorization":f"Bearer {emp.json()['access_token']}"}, json={"title":"Python Dev","description":"FastAPI","salary_from":150000,"city":"Москва","category":"IT"})
    assert vac.status_code == 201
