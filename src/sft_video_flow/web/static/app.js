const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const STAGE_LABELS = {
  new: "Новые",
  anti: "Анти-дубль",
  done: "Готово",
  rejected: "Отклонено",
};

const state = {
  tab: "new",
  view: "pipeline",
  query: "",
  selectedId: null,
  candidates: [],
  stats: { counts: { new: 0, anti: 0, done: 0, rejected: 0 }, total: 0, channels: {} },
  settings: {},
  tasks: [],
  pendingTheme: null,
  loading: false,
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
}

function icon(name, size = 15) {
  const paths = {
    external: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5"/>',
    next: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    copy: '<rect x="8" y="8" width="11" height="11" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    check: '<path d="m5 12 4.2 4.2L19 6.5"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.2 2"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    spark: '<path d="m12 3 1.2 4.1L17 9l-3.8 1.9L12 15l-1.2-4.1L7 9l3.8-1.9L12 3Z"/><path d="m19 15 .7 2.3L22 18l-2.3.7L19 21l-.7-2.3L16 18l2.3-.7L19 15Z"/>',
  };
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${paths[name] || ""}</svg>`;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (response.status === 204) return null;
  let payload = null;
  try { payload = await response.json(); } catch {}
  if (!response.ok) {
    const detail = payload?.detail || `Ошибка ${response.status}`;
    throw new Error(detail);
  }
  return payload;
}

function plural(n, one, few, many) {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && !(mod100 >= 12 && mod100 <= 14)) return few;
  return many;
}

function toast(message, tone = "default") {
  const el = $("#toast");
  el.textContent = message;
  el.dataset.tone = tone;
  el.classList.add("show");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
}

function applyTheme(preference, persist = false) {
  const resolved = preference === "system"
    ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")
    : preference;
  document.documentElement.dataset.theme = resolved;
  document.documentElement.dataset.themePreference = preference;
  if (persist) localStorage.setItem("sft-theme", preference);
  state.pendingTheme = preference;
  $$(".theme-choice").forEach((button) => {
    button.classList.toggle("active", button.dataset.themeChoice === preference);
  });
}

function currentFilteredItems() {
  const query = state.query.trim().toLowerCase();
  return state.candidates
    .filter((item) => item.stage === state.tab)
    .filter((item) => !query || `${item.title} ${item.channel_name || ""} ${item.category}`.toLowerCase().includes(query));
}

async function loadAll({ keepSelection = true } = {}) {
  state.loading = true;
  render();
  try {
    const [settings, stats, candidates, tasks] = await Promise.all([
      api("/api/settings"),
      api("/api/stats"),
      api("/api/candidates"),
      api("/api/tasks"),
    ]);
    state.settings = settings;
    state.stats = stats;
    state.candidates = candidates.items;
    state.tasks = tasks.items;
    const preference = settings.theme || localStorage.getItem("sft-theme") || "system";
    applyTheme(preference, false);
    if (!keepSelection || !state.selectedId || !state.candidates.some((x) => x.id === state.selectedId)) {
      state.selectedId = currentFilteredItems()[0]?.id || null;
    }
  } catch (error) {
    toast(error.message, "error");
  } finally {
    state.loading = false;
    render();
  }
}

function filteredList() {
  return currentFilteredItems();
}

function rowActions(item) {
  const open = `<a class="btn icon" href="${esc(item.canonical_url)}" target="_blank" rel="noopener" title="Открыть на YouTube">${icon("external")}</a>`;
  const reject = `<button class="btn danger icon" data-action="move" data-stage="rejected" data-id="${item.id}" title="Отклонить">×</button>`;
  if (state.tab === "new") {
    return `${open}${reject}<button class="btn primary" data-action="move" data-stage="anti" data-id="${item.id}">Дальше</button>`;
  }
  if (state.tab === "anti") {
    const copy = `<button class="btn icon" data-action="copy" data-id="${item.id}" title="Копировать ссылку">${icon("copy")}</button>`;
    if (item.duplicate_status === "duplicate") {
      return `${copy}${reject}<span class="tag red">Дубль</span>`;
    }
    return `${copy}${reject}<button class="btn danger" data-action="duplicate" data-id="${item.id}">Дубль</button><button class="btn primary" data-action="move" data-stage="done" data-id="${item.id}">Далее</button>`;
  }
  if (state.tab === "done") {
    return `<button class="btn icon" data-action="copy" data-id="${item.id}" title="Копировать ссылку">${icon("copy")}</button>${open}`;
  }
  return `${open}<button class="btn" data-action="move" data-stage="new" data-id="${item.id}">Вернуть</button>`;
}

function formatAddedTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" }).format(date);
}

function channelHref(item) {
  if (item.channel_url) return item.channel_url;
  const id = item.channel_id || "";
  if (!id) return "";
  if (id.startsWith("UC")) return `https://www.youtube.com/channel/${id}`;
  return `https://www.youtube.com/@${id.replace(/^@/, "")}`;
}

function rowHTML(item) {
  const flags = (item.flags || []).slice(0, 2);
  const antiCopy = state.tab === "anti";
  const title = antiCopy
    ? `<button class="linklike" data-action="copy" data-id="${item.id}" title="Копировать ссылку">${esc(item.title)}</button>`
    : `<a href="${esc(item.canonical_url)}" target="_blank" rel="noopener">${esc(item.title)}</a>`;
  const thumb = antiCopy
    ? `<button class="thumb copyable" style="background-image:url('${esc(item.thumbnail_url || "")}')" data-action="copy" data-id="${item.id}" aria-label="Копировать ссылку"></button>`
    : `<div class="thumb" style="background-image:url('${esc(item.thumbnail_url || "")}')"></div>`;
  const channelUrl = channelHref(item);
  const channel = channelUrl
    ? `<a href="${esc(channelUrl)}" target="_blank" rel="noopener">${esc(item.channel_name || "Канал")}</a>`
    : esc(item.channel_name || "Не указан");
  const added = formatAddedTime(item.created_at);
  return `<article class="row ${state.selectedId === item.id ? "selected" : ""}" data-id="${item.id}">
    <div class="row-main">
      ${thumb}
      <div class="row-title">
        ${title}
        <div class="row-meta">
          <span>${esc(item.category)}</span><span class="sep"></span><span>${esc(item.duration)}</span>
          ${added ? `<span class="sep"></span><span>${added}</span>` : ""}
          ${flags.map((flag) => `<span class="tag ${tagClass(flag)}">${esc(flag)}</span>`).join("")}
        </div>
      </div>
    </div>
    <div class="channel">${channel}<span>${esc(item.channel_id ? "@" + item.channel_id : "канал не задан")}</span></div>
    <div class="res">${esc(item.resolution_label || "неизвестно")}<small>${item.stage === "done" ? "проверено" : "источник"}</small></div>
    <div class="row-actions">${rowActions(item)}</div>
  </article>`;
}

function tagClass(flag) {
  if (/Отклон|Дубль|^ВМ$|^НР$|Ошибка/i.test(flag)) return "red";
  if (/Приоритет|Проверено|Новое/i.test(flag)) return "green";
  if (/1080|Звук|Вода|Титры|Без текста|Без титров/i.test(flag)) return "neutral";
  return "blue";
}

function dateGroups(items) {
  const groups = new Map();
  for (const item of items) {
    const key = item.date_done || "Без даты";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return [...groups.entries()].sort((a, b) => b[0].localeCompare(a[0], "ru"));
}

function localDateKey(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Без даты";
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function addedDateLabel(key) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(key)) return key;
  const today = localDateKey(new Date().toISOString());
  const yesterdayDate = new Date();
  yesterdayDate.setDate(yesterdayDate.getDate() - 1);
  const yesterday = localDateKey(yesterdayDate.toISOString());
  if (key === today) return "Сегодня";
  if (key === yesterday) return "Вчера";
  const [year, month, day] = key.split("-");
  return `${day}.${month}.${year}`;
}

function addedGroups(items) {
  const groups = new Map();
  for (const item of items) {
    const key = localDateKey(item.created_at);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return [...groups.entries()].sort((a, b) => b[0].localeCompare(a[0]));
}

function listHTML() {
  const items = filteredList();
  if (state.loading && !state.candidates.length) {
    return `<div class="empty"><b>Загрузка очереди</b>Подключаюсь к локальной базе.</div>`;
  }
  if (!items.length) {
    const text = state.query
      ? "По этому запросу ничего не найдено. Измени поиск."
      : "Добавь ссылку или создай задачу поиска.";
    return `<div class="empty"><b>Здесь пока пусто</b>${text}</div>`;
  }
  if (state.tab === "done") {
    return dateGroups(items).map(([date, group]) => `
      <section class="date-group">
        <h3 class="date-head">${esc(date)} <span>${group.length} ${plural(group.length, "видео", "видео", "видео")}</span></h3>
        <div class="list">${group.map(rowHTML).join("")}</div>
      </section>`).join("");
  }
  if (state.tab === "new") {
    return addedGroups(items).map(([key, group]) => `
      <section class="date-group">
        <h3 class="date-head">${esc(addedDateLabel(key))} <span>${group.length} ${plural(group.length, "видео", "видео", "видео")}</span></h3>
        <div class="list">${group.map(rowHTML).join("")}</div>
      </section>`).join("");
  }
  return items.map(rowHTML).join("");
}

function checksHTML(item) {
  const checks = item.checks || [];
  if (!checks.length) return `<div class="checkline"><span class="mark wait">?</span><span>Первичные проверки ещё не заполнены.</span></div>`;
  return checks.map((check) => `<div class="checkline"><span class="mark ok">${icon("check", 10)}</span><span>${esc(check)}</span></div>`).join("");
}

function inspectorHTML() {
  const item = state.candidates.find((x) => x.id === state.selectedId);
  if (!item) {
    return `<div class="inspect-top"><h2>Карточка видео</h2></div>
      <div class="empty" style="padding:38px 15px"><b>Ничего не выбрано</b>Выбери ссылку слева.</div>`;
  }
  const antiAction = item.stage === "anti"
    ? `<button class="btn" data-action="copy" data-id="${item.id}">${icon("copy")} Копировать</button><button class="btn danger" data-action="duplicate" data-id="${item.id}">Дубль</button><button class="btn primary" data-action="move" data-stage="done" data-id="${item.id}">Далее</button>`
    : `<a class="btn" href="${esc(item.canonical_url)}" target="_blank" rel="noopener">${icon("external")} YouTube</a>`;
  const rejectAction = ["new", "anti"].includes(item.stage)
    ? `<button class="btn danger" data-action="move" data-stage="rejected" data-id="${item.id}">Отклонить</button>`
    : "";
  const channelUrl = channelHref(item);
  const channelLine = channelUrl
    ? `<a href="${esc(channelUrl)}" target="_blank" rel="noopener">${esc(item.channel_name || "Канал")}</a>`
    : esc(item.channel_name || "Канал не указан");
  const addedLabel = item.created_at ? new Date(item.created_at).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" }) : "неизвестно";
  const duplicateNote = item.stage === "anti"
    ? `<div class="dupe-state ${esc(item.duplicate_status)}">Анти-дубль: ${item.duplicate_status === "new" ? "новое" : item.duplicate_status === "duplicate" ? "дубль" : "не проверено"}</div>`
    : "";
  return `<div class="inspect-top"><h2>Карточка видео</h2><button class="kebab" aria-label="Меню">···</button></div>
    <div class="inspect-thumb" style="background-image:url('${esc(item.thumbnail_url || "")}')"></div>
    <h3 class="inspect-title">${esc(item.title)}</h3>
    <div class="inspect-sub">${channelLine} · ${esc(item.category)}<br>${esc(item.duration)} · ${esc(item.resolution_label || "разрешение неизвестно")}<br>Добавлено ${esc(addedLabel)}</div>
    <div class="meta-strip">
      <span class="tag blue">${esc(STAGE_LABELS[item.stage] || item.stage)}</span>
      <span class="tag ${item.duplicate_status === "new" ? "green" : item.duplicate_status === "duplicate" ? "red" : "neutral"}">${item.duplicate_status === "new" ? "Новое" : item.duplicate_status === "duplicate" ? "Дубль" : "Анти-дубль не проверен"}</span>
    </div>
    <div class="inspect-actions">${antiAction}${rejectAction}</div>
    ${duplicateNote}
    <div class="section-rule"></div>
    <div class="section-label">Первичные проверки</div>
    ${checksHTML(item)}
    ${item.report?.findings?.length ? `<div class="section-rule"></div><div class="section-label">Отчёт проверки <span class="tag amber">${item.report.findings.length} сигнала</span></div>${item.report.findings.map((finding) => `<div class="report"><div class="report-head"><b>${esc(finding.title || "Возможный артефакт")}</b><span class="timecode">${esc(finding.time || "?")}</span></div><p>${esc(finding.text || "")}</p></div>`).join("")}` : ""}
    <div class="section-rule"></div>
    <div class="tiny-label">Заметка</div><div class="note">${esc(item.note || "Без заметки.")}</div>`;
}

function renderTabs() {
  $$(".tab").forEach((tab) => tab.classList.toggle("active", tab.dataset.tab === state.tab));
  for (const [stage, value] of Object.entries(state.stats.counts || {})) {
    const el = $(`#count-${stage}`);
    if (el) el.textContent = value;
  }
  const n = filteredList().length;
  $("#listNote").textContent = `${n} ${plural(n, "кандидат", "кандидата", "кандидатов")}`;
}

function renderTasks() {
  const grid = $("#taskGrid");
  if (!state.tasks.length) {
    grid.innerHTML = `<div class="empty" style="grid-column:1/-1"><b>Задач пока нет</b>Создай первую партию поиска.</div>`;
    return;
  }
  grid.innerHTML = state.tasks.map((task) => {
    const progress = task.progress_total ? Math.max(3, Math.round(task.progress_current / task.progress_total * 100)) : 0;
    const statusTone = task.status === "completed" ? "green" : task.status === "failed" ? "red" : task.status === "running" ? "amber" : "blue";
    return `<article class="task-card">
      <div class="task-head"><h4>${esc(task.name)}</h4><span class="tag ${statusTone}">${esc(task.status)}</span></div>
      <div class="task-meta">
        <span>${esc(task.category)}</span><span>${task.target_count} ссылок</span><span>${esc(task.scheduled_at || "без расписания")}</span>
      </div>
      <div class="progress"><i style="width:${progress}%"></i></div>
      <div class="task-foot"><span>${task.progress_total ? `${task.progress_current} из ${task.progress_total} обработано` : "Автозапуск появится на следующем этапе"}</span></div>
    </article>`;
  }).join("");
}

function render() {
  const isTasks = state.view === "tasks";
  $("#pipelineView").hidden = isTasks;
  $("#tasksView").hidden = !isTasks;
  $("#eyebrow").textContent = isTasks ? "Планировщик / очередь" : "КАДР / поток ссылок";
  $("#pageTitle").textContent = isTasks ? "Задачи" : "Видео-конвейер";
  $("#pageSubtitle").textContent = isTasks
    ? "Запланированные партии поиска и текущий прогресс."
    : "Поиск, первичный отсев и передача кандидатов на ручную проверку.";
  renderTabs();
  if (isTasks) {
    renderTasks();
  } else {
    $("#list").innerHTML = listHTML();
  }
  $("#inspector").innerHTML = inspectorHTML();
  const name = state.settings.display_name || "Андрей";
  $("#avatar").textContent = name.trim().charAt(0).toUpperCase() || "A";
  $("#avatar").title = name;
  $("#dbChipText").textContent = state.stats.total ? `Локальная база · ${state.stats.total}` : "Локальная база";
  $("#todayChip").textContent = new Intl.DateTimeFormat("ru-RU").format(new Date());
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch {}
    area.remove();
    return ok;
  }
}

async function copyCandidate(id) {
  const item = state.candidates.find((x) => x.id === id);
  if (!item) return;
  const ok = await copyText(item.canonical_url);
  toast(ok ? "Ссылка скопирована" : "Не удалось скопировать", ok ? "default" : "error");
}

async function moveCandidate(id, stage) {
  try {
    const updated = await api(`/api/candidates/${id}/move`, { method: "POST", body: JSON.stringify({ stage }) });
    const index = state.candidates.findIndex((x) => x.id === id);
    if (index >= 0) state.candidates[index] = updated;
    await refreshStats();
    state.selectedId = currentFilteredItems()[0]?.id || null;
    render();
    toast(`Перемещено: ${STAGE_LABELS[stage] || stage}`);
  } catch (error) {
    toast(error.message, "error");
  }
}

async function setDuplicate(id, status) {
  try {
    const updated = await api(`/api/candidates/${id}/duplicate`, { method: "POST", body: JSON.stringify({ status }) });
    const index = state.candidates.findIndex((x) => x.id === id);
    if (index >= 0) state.candidates[index] = updated;
    if (status === "duplicate") toast("Отмечено как дубль", "error");
    else toast("Анти-дубль: новое");
    await refreshStats();
    state.selectedId = currentFilteredItems()[0]?.id || null;
    render();
  } catch (error) {
    toast(error.message, "error");
  }
}

async function refreshStats() {
  state.stats = await api("/api/stats");
}

function selectTab(tab) {
  state.tab = tab;
  state.view = "pipeline";
  $("#searchInput").value = "";
  state.query = "";
  state.selectedId = filteredList()[0]?.id || null;
  render();
}

function openModal(id) {
  const modal = $(`#${id}`);
  modal.classList.add("open");
  const first = modal.querySelector("input, select, button");
  setTimeout(() => first?.focus(), 30);
}

function closeModal(id) {
  $(`#${id}`).classList.remove("open");
}

function fillSettingsForm() {
  const s = state.settings;
  $("#settingName").value = s.display_name || "";
  $("#settingLang").value = s.language || "ru";
  $("#settingProject").value = s.project_id || "86_87";
  $("#settingLimit").value = s.per_channel_limit || "10";
  $("#settingProjectName").value = s.project_name || "";
  $("#settingTimezone").value = s.timezone || "Europe/Moscow";
  $("#settingMode").value = s.automation_mode || "assisted";
  applyTheme(s.theme || "system");
  $("#settingsError").textContent = "";
}

async function saveSettings(event) {
  event.preventDefault();
  const payload = {
    display_name: $("#settingName").value.trim(),
    language: $("#settingLang").value.trim(),
    project_id: $("#settingProject").value.trim(),
    project_name: $("#settingProjectName").value.trim(),
    per_channel_limit: Number($("#settingLimit").value) || 10,
    theme: state.pendingTheme || "system",
    timezone: $("#settingTimezone").value.trim(),
    automation_mode: $("#settingMode").value,
  };
  try {
    state.settings = await api("/api/settings", { method: "PUT", body: JSON.stringify(payload) });
    applyTheme(state.settings.theme || "system", true);
    closeModal("settingsModal");
    render();
    toast("Настройки сохранены");
  } catch (error) {
    $("#settingsError").textContent = error.message;
  }
}

async function importCandidate(event) {
  event.preventDefault();
  try {
    const raw = $("#importUrls").value.trim();
    if (!raw) {
      $("#importError").textContent = "Вставь хотя бы одну ссылку.";
      return;
    }
    const result = await api("/api/candidates/bulk", {
      method: "POST",
      body: JSON.stringify({ urls: raw }),
    });
    if (result.created.length) {
      state.candidates.unshift(...result.created);
      state.selectedId = result.created[0].id;
    }
    state.tab = "new";
    $("#importForm").reset();
    $("#importError").textContent = "";
    closeModal("importModal");
    await refreshStats();
    render();
    const parts = [];
    if (result.created.length) parts.push(`добавлено: ${result.created.length}`);
    if (result.duplicates.length) parts.push(`уже в базе: ${result.duplicates.length}`);
    if (result.invalid.length) parts.push(`ошибок: ${result.invalid.length}`);
    toast(parts.join(", ") || "Ссылки не добавлены", result.invalid.length ? "error" : "default");
  } catch (error) {
    $("#importError").textContent = error.message;
  }
}

async function openImportModal() {
  $("#importError").textContent = "";
  $("#importUrls").value = "";
  openModal("importModal");
  try {
    const text = await navigator.clipboard.readText();
    const links = text.match(/https?:\/\/[^\s,;]+/g) || [];
    if (links.length) {
      $("#importUrls").value = links.join("\n");
      toast("Ссылки вставлены из буфера");
    }
  } catch {
    // Clipboard read requires a secure context; paste manually if unavailable.
  }
  $("#importUrls").focus();
}

async function createTask(event) {
  event.preventDefault();
  const queries = $("#taskQueries").value.split(",").map((x) => x.trim()).filter(Boolean);
  const languages = $("#taskLang").value.split(",").map((x) => x.trim()).filter(Boolean);
  const date = new Date().toISOString().slice(0, 10);
  const payload = {
    name: $("#taskName").value.trim(),
    category: $("#taskCategory").value,
    queries,
    languages,
    target_count: Number($("#taskCount").value) || 10,
    per_channel_limit: Number(state.settings.per_channel_limit) || 10,
    scheduled_at: `${date}T${$("#taskTime").value}:00`,
    timezone: state.settings.timezone || "Europe/Moscow",
  };
  try {
    const created = await api("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
    state.tasks.unshift(created);
    closeModal("taskModal");
    render();
    toast("Задача создана");
  } catch (error) {
    $("#taskError").textContent = error.message;
  }
}

// Events
$("#list").addEventListener("click", async (event) => {
  const action = event.target.closest("[data-action]");
  const row = event.target.closest("[data-id]");
  if (action) {
    event.preventDefault();
    event.stopPropagation();
    const id = action.dataset.id;
    if (action.dataset.action === "copy") return copyCandidate(id);
    if (action.dataset.action === "move") return moveCandidate(id, action.dataset.stage);
    if (action.dataset.action === "duplicate") return setDuplicate(id, "duplicate");
    if (action.dataset.action === "dupe-new") return setDuplicate(id, "new");
  }
  if (row) {
    state.selectedId = row.dataset.id;
    render();
  }
});
$("#list").addEventListener("keydown", (event) => {
  if ((event.key === "Enter" || event.key === " ") && event.target.matches('[data-action="copy"]')) {
    event.preventDefault();
    copyCandidate(event.target.dataset.id);
  }
});
$("#inspector").addEventListener("click", (event) => {
  const action = event.target.closest('[data-action="copy"]');
  if (action) copyCandidate(action.dataset.id);
});
$$(".tab").forEach((tab) => tab.addEventListener("click", () => selectTab(tab.dataset.tab)));
$$(".rail-btn[data-view]").forEach((button) => button.addEventListener("click", () => {
  if (button.dataset.view === "database") {
    toast("Раздел базы появится в следующей версии");
    return;
  }
  $$(".rail-btn").forEach((item) => item.classList.remove("active"));
  button.classList.add("active");
  state.view = button.dataset.view;
  render();
}));
$("#searchInput").addEventListener("input", (event) => {
  state.query = event.target.value;
  state.selectedId = filteredList()[0]?.id || null;
  render();
});
$("#addCandidateBtn").addEventListener("click", openImportModal);
$("#importForm").addEventListener("submit", importCandidate);
$("#openSettings").addEventListener("click", () => {
  fillSettingsForm();
  openModal("settingsModal");
});
$("#settingsForm").addEventListener("submit", saveSettings);
$$(".theme-choice").forEach((button) => button.addEventListener("click", () => applyTheme(button.dataset.themeChoice, true)));
$("#themeToggle").addEventListener("click", async () => {
  const current = document.documentElement.dataset.theme;
  const next = current === "dark" ? "light" : "dark";
  applyTheme(next, true);
  try {
    state.settings = await api("/api/settings", { method: "PUT", body: JSON.stringify({ theme: next }) });
  } catch (error) {
    toast(error.message, "error");
  }
});
$("#newTaskBtn").addEventListener("click", () => openModal("taskModal"));
$("#taskForm").addEventListener("submit", createTask);
$$("[data-close]").forEach((element) => element.addEventListener("click", () => closeModal(element.dataset.close)));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") $$(".modal.open").forEach((modal) => modal.classList.remove("open"));
  if (event.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) {
    event.preventDefault();
    state.view = "pipeline";
    $("#searchInput").focus();
  }
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if ((state.settings.theme || "system") === "system") applyTheme("system");
});

loadAll({ keepSelection: false });