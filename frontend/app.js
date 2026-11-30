const state = { apiBase: window.location.origin, token: localStorage.getItem("jb_token"), user: JSON.parse(localStorage.getItem("jb_user") || "null"), authMode: "login", view: "vacancies", vacancies: [], resumes: [], apps: [] };
const $ = (id) => document.getElementById(id);

function toast(msg, err = false) {
  $("toast").textContent = msg; $("toast").className = err ? "toast error" : "toast";
  setTimeout(() => $("toast").classList.add("hidden"), 3000);
}

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(state.token ? { Authorization: `Bearer ${state.token}` } : {}) };
  const r = await fetch(state.apiBase + path, { ...opts, headers });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(Array.isArray(data.detail) ? data.detail[0].msg : (data.detail || "Ошибка запроса"));
  return data;
}

$("tabLogin").onclick = () => { state.authMode = "login"; $("tabLogin").classList.add("active"); $("tabRegister").classList.remove("active"); $("registerFields").classList.add("hidden"); $("authSubmit").textContent = "Войти"; };
$("tabRegister").onclick = () => { state.authMode = "register"; $("tabRegister").classList.add("active"); $("tabLogin").classList.remove("active"); $("registerFields").classList.remove("hidden"); $("authSubmit").textContent = "Создать аккаунт"; };

$("authForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const body = state.authMode === "register"
      ? { email: $("email").value, password: $("password").value, full_name: $("fullName").value, role: document.querySelector('input[name="role"]:checked').value }
      : { email: $("email").value, password: $("password").value };
    const res = await api(state.authMode === "register" ? "/auth/register" : "/auth/login", { method: "POST", body: JSON.stringify(body) });
    state.token = res.access_token; state.user = res.user;
    localStorage.setItem("jb_token", state.token); localStorage.setItem("jb_user", JSON.stringify(state.user));
    toast("Успешный вход!"); render();
  } catch (err) { toast(err.message, true); }
};

async function loadData() {
  const q = new URLSearchParams();
  if ($("filterQuery").value) q.set("q", $("filterQuery").value);
  if ($("filterCity").value) q.set("city", $("filterCity").value);
  if ($("filterCategory").value) q.set("category", $("filterCategory").value);
  const [v, r, a] = await Promise.all([api(`/vacancies?${q}`), api(`/resumes?${q}`), api("/applications/my")]);
  state.vacancies = v; state.resumes = r; state.apps = a;
  $("statVacancies").textContent = v.length; $("statResumes").textContent = r.length; $("statApps").textContent = a.length;
  renderList();
}

function renderList() {
  const box = $("contentList"); box.innerHTML = "";
  if (state.view === "vacancies") {
    if (!state.vacancies.length) { box.innerHTML = `<div class="item-card">Вакансий пока нет</div>`; return; }
    state.vacancies.forEach((v) => { box.innerHTML += `<div class="item-card"><div class="item-header"><h3>${v.title}</h3><span class="salary">${v.salary_from ? "от " + v.salary_from + " ₽" : ""}</span></div><div class="meta">${v.city} · ${v.category} · ${v.employer_name}</div><p>${v.description}</p>${state.user.role === "seeker" ? `<button class="btn btn-primary" onclick="applyVac(${v.id})">Откликнуться</button>` : ""}</div>`; });
  } else if (state.view === "resumes") {
    if (!state.resumes.length) { box.innerHTML = `<div class="item-card">Резюме пока нет</div>`; return; }
    state.resumes.forEach((r) => { box.innerHTML += `<div class="item-card"><h3>${r.title}</h3><div class="meta">${r.seeker_name} · ${r.city}</div><p>Навыки: ${r.skills}</p><p>Опыт: ${r.experience}</p></div>`; });
  } else {
    if (!state.apps.length) { box.innerHTML = `<div class="item-card">Откликов пока нет</div>`; return; }
    state.apps.forEach((a) => { box.innerHTML += `<div class="item-card"><h3>${a.vacancy_title}</h3><div class="meta">Резюме: ${a.resume_title} · Статус: ${a.status}</div>${state.user.role === "seeker" ? `<button class="btn btn-danger" style="margin-top:8px" onclick="cancelApp(${a.id})">Отменить отклик</button>` : ""}</div>`; });
  }
}

window.applyVac = async (vacancy_id) => {
  const my = state.resumes.find((r) => r.seeker_id === state.user.id);
  if (!my) return toast("Сначала создайте резюме", true);
  try { await api("/applications", { method: "POST", body: JSON.stringify({ vacancy_id, resume_id: my.id, cover_letter: "Готов к собеседованию" }) }); toast("Отклик отправлен"); loadData(); }
  catch (err) { toast(err.message, true); }
};

$("closeModalBtn").onclick = () => $("modalBackdrop").classList.add("hidden");
function openModal(title, fieldsHtml, endpoint, getPayload) {
  $("modalTitle").textContent = title; $("modalForm").innerHTML = fieldsHtml + `<button type="submit" class="btn btn-primary full-width">Сохранить</button>`; $("modalBackdrop").classList.remove("hidden");
  $("modalForm").onsubmit = async (e) => { e.preventDefault(); try { await api(endpoint, { method: "POST", body: JSON.stringify(getPayload()) }); $("modalBackdrop").classList.add("hidden"); toast("Сохранено"); loadData(); } catch (err) { toast(err.message, true); } };
}

document.querySelectorAll(".pill").forEach((p) => p.onclick = () => { document.querySelectorAll(".pill").forEach((x) => x.classList.remove("active")); p.classList.add("active"); state.view = p.dataset.view; renderList(); });
$("filterForm").onsubmit = (e) => { e.preventDefault(); loadData(); };
$("resetFiltersBtn").onclick = () => { $("filterQuery").value = ""; $("filterCity").value = ""; $("filterCategory").value = ""; loadData(); };

function render() {
  if (!state.token) { $("authSection").classList.remove("hidden"); $("appSection").classList.add("hidden"); $("userPanel").innerHTML = ""; return; }
  $("authSection").classList.add("hidden"); $("appSection").classList.remove("hidden"); $("welcomeTitle").textContent = `Здравствуйте, ${state.user.full_name}`;
  $("userPanel").innerHTML = `<button class="btn btn-secondary" id="outBtn">Выйти</button>`;
  $("outBtn").onclick = () => { localStorage.clear(); state.token = null; state.user = null; render(); };
  if (state.user.role === "employer") { $("primaryActions").innerHTML = `<button class="btn btn-primary" id="addBtn">+ Вакансия</button>`; $("addBtn").onclick = () => openModal("Новая вакансия", `<label>Должность</label><input id="f1" required /><label>Категория</label><input id="f2" required /><label>Город</label><input id="f3" required /><label>Зарплата от</label><input id="f4" type="number" /><label>Описание</label><textarea id="f5" required></textarea>`, "/vacancies", () => ({ title: $("f1").value, category: $("f2").value, city: $("f3").value, salary_from: Number($("f4").value) || null, description: $("f5").value })); }
  else { $("primaryActions").innerHTML = `<button class="btn btn-primary" id="addBtn">+ Резюме</button>`; $("addBtn").onclick = () => openModal("Новое резюме", `<label>Должность</label><input id="f1" required /><label>Город</label><input id="f2" required /><label>Навыки</label><input id="f3" required /><label>Опыт</label><textarea id="f4" required></textarea>`, "/resumes", () => ({ title: $("f1").value, city: $("f2").value, skills: $("f3").value, experience: $("f4").value })); }
  loadData();
}
render();

window.cancelApp = async (id) => { try { await api(/applications/, { method: 'DELETE' }); toast('Отклик отменён'); loadData(); } catch (err) { toast(err.message, true); } };
