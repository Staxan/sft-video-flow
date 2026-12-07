const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const STAGE_LABELS = {
  new: "Новые",
  done: "Готово",
  rejected: "Отклонено",
};

const state = {
  tab: "new",
  view: "pipeline",
  query: "",
  selectedId: null,
  candidates: [],
  stats: { counts: { new: 0, done: 0, rejected: 0 }, total: 0, channels: {} },
  period: localStorage.getItem("kadr-period") || "all",
  page: 1,
  pages: 1,
  total: 0,
  pageSize: 50,
  settings: {},
  tasks: [],
  pendingTheme: null,
  loading: false,
  version: "0.3.0",
  review: {
    open: false,
    job: null,
    timer: null,
    index: 0,
    segment: null,
    enhanced: false,
  },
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
    scan: '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/><path d="M4 12h16"/>',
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
  return state.candidates.filter((item) =>
    !query || `${item.title} ${item.channel_name || ""} ${item.category}`.toLowerCase().includes(query)
  );
}

function candidatesUrl() {
  const params = new URLSearchParams({
    stage: state.tab,
    period: state.period,
    page: String(state.page),
    page_size: String(state.pageSize),
  });
  if (state.query.trim()) params.set("q", state.query.trim());
  return `/api/candidates?${params.toString()}`;
}

async function loadCandidates({ keepSelection = true } = {}) {
  const data = await api(candidatesUrl());
  state.candidates = data.items;
  state.total = data.total;
  state.page = data.page;
  state.pages = data.pages;
  if (data.counts) state.stats.counts = data.counts;
  if (!keepSelection || !state.selectedId || !state.candidates.some((x) => x.id === state.selectedId)) {
    state.selectedId = currentFilteredItems()[0]?.id || null;
  }
  render();
}

async function loadAll({ keepSelection = true } = {}) {
  state.loading = true;
  render();
  try {
    const [health, settings, stats, tasks] = await Promise.all([
      api("/api/health"),
      api("/api/settings"),
      api("/api/stats"),
      api("/api/tasks"),
    ]);
    state.version = health.version || state.version;
    state.settings = settings;
    state.stats = stats;
    state.tasks = tasks.items;
    $("#version").textContent = `v${state.version}`;
    $("#reviewVersion").textContent = `v${state.version}`;
    const preference = settings.theme || localStorage.getItem("sft-theme") || "system";
    applyTheme(preference, false);
    await loadCandidates({ keepSelection });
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

function blocksBadge(item) {
  const zones = item.report?.findings?.length || 0;
  return zones
    ? `<span class="tag amber">Блоки: ${zones} ${plural(zones, "зона", "зоны", "зон")}</span>`
    : `<span class="tag neutral">Блоки не проверены</span>`;
}

function rowActions(item) {
  const copy = `<button class="btn icon" data-action="copy" data-id="${item.id}" title="Копировать ссылку">${icon("copy")}</button>`;
  const blocks = `<button class="btn icon" data-action="review" data-id="${item.id}" title="Проверить блоки">${icon("scan")}</button>`;
  const reject = `<button class="btn danger icon" data-action="move" data-stage="rejected" data-id="${item.id}" title="Удалить">×</button>`;
  const back = `<button class="btn" data-action="move" data-stage="new" data-id="${item.id}">Вернуть</button>`;
  if (state.tab === "new") {
    return `${copy}${blocks}<button class="btn primary" data-action="move" data-stage="done" data-id="${item.id}">Дальше</button>${reject}`;
  }
  if (state.tab === "done") {
    return `${back}${reject}`;
  }
  return back;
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
  const title = `<a href="${esc(item.canonical_url)}" target="_blank" rel="noopener">${esc(item.title)}</a>`;
  const thumb = `<div class="thumb" style="background-image:url('${esc(item.thumbnail_url || "")}')"></div>`;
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
          ${item.resolution_label ? `<span class="sep"></span><span>${esc(item.resolution_label)}</span>` : ""}
          ${added ? `<span class="sep"></span><span>в ${added}</span>` : ""}
          ${blocksBadge(item)}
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
    const key = localDateKey(item.stage_changed_at || item.updated_at || item.created_at);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return [...groups.entries()].sort((a, b) => b[0].localeCompare(a[0]));
}

function movedGroups(items) {
  return dateGroups(items);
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
      : state.period === "all"
        ? "Добавь ссылку или создай задачу поиска."
        : "За выбранный период записей нет. Переключи фильтр.";
    return `<div class="empty"><b>Здесь пока пусто</b>${text}</div>`;
  }
  const groups = state.tab === "new" ? addedGroups(items) : movedGroups(items);
  return groups.map(([key, group]) => `
    <section class="date-group">
      <h3 class="date-head">${esc(addedDateLabel(key))} <span>${group.length} ${plural(group.length, "видео", "видео", "видео")}</span></h3>
      <div class="list">${group.map(rowHTML).join("")}</div>
    </section>`).join("");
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
  const copyAction = item.stage === "new"
    ? `<button class="btn" data-action="copy" data-id="${item.id}">${icon("copy")} Копировать</button>`
    : "";
  const blocksAction = item.stage === "new"
    ? `<button class="btn" data-action="review" data-id="${item.id}">${icon("scan")} Проверить блоки</button>`
    : "";
  const nextAction = item.stage === "new"
    ? `<button class="btn primary" data-action="move" data-stage="done" data-id="${item.id}">Дальше</button>`
    : "";
  const backAction = ["done", "rejected"].includes(item.stage)
    ? `<button class="btn" data-action="move" data-stage="new" data-id="${item.id}">Вернуть</button>`
    : "";
  const rejectAction = ["new", "done"].includes(item.stage)
    ? `<button class="btn danger" data-action="move" data-stage="rejected" data-id="${item.id}">Удалить</button>`
    : "";
  const channelUrl = channelHref(item);
  const channelLine = channelUrl
    ? `<a href="${esc(channelUrl)}" target="_blank" rel="noopener">${esc(item.channel_name || "Канал")}</a>`
    : esc(item.channel_name || "Канал не указан");
  const addedLabel = item.created_at ? new Date(item.created_at).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" }) : "неизвестно";
  const zones = item.report?.findings?.length || 0;
  return `<div class="inspect-top"><h2>Карточка видео</h2><button class="kebab" aria-label="Меню">···</button></div>
    <div class="inspect-thumb" style="background-image:url('${esc(item.thumbnail_url || "")}')"></div>
    <a class="inspect-title" href="${esc(item.canonical_url)}" target="_blank" rel="noopener">${esc(item.title)}</a>
    <div class="inspect-sub">${channelLine} · ${esc(item.category)}<br>${esc(item.duration)} · ${esc(item.resolution_label || "разрешение неизвестно")}<br>Добавлено ${esc(addedLabel)}</div>
    <div class="meta-strip">
      <span class="tag blue">${esc(STAGE_LABELS[item.stage] || item.stage)}</span>
      ${blocksBadge(item)}
      ${(item.flags || []).map((flag) => `<span class="tag ${tagClass(flag)}">${esc(flag)}</span>`).join("")}
    </div>
    <div class="inspect-actions">${copyAction}${blocksAction}${nextAction}${backAction}${rejectAction}</div>
    <div class="section-rule"></div>
    <div class="section-label">Первичные проверки</div>
    ${checksHTML(item)}
    ${zones ? `<div class="section-rule"></div><div class="section-label">Отчёт проверки <span class="tag amber">${zones} сигнала</span></div>${item.report.findings.map((finding) => `<div class="report"><div class="report-head"><b>${esc(finding.title || "Возможный артефакт")}</b><span class="timecode">${esc(finding.time || "?")}</span></div><p>${esc(finding.text || "")}</p></div>`).join("")}` : ""}
    <div class="section-rule"></div>
    <div class="tiny-label">Заметка</div><div class="note">${esc(item.note || "Без заметки.")}</div>`;
}

function renderPagination() {
  const nav = $("#pagination");
  if (state.pages <= 1) {
    nav.hidden = true;
    nav.innerHTML = "";
    return;
  }
  const buttons = [];
  const add = (page, label = String(page), active = false, disabled = false) => {
    buttons.push(`<button data-page="${page}" ${active ? 'class="active"' : ""} ${disabled ? "disabled" : ""}>${label}</button>`);
  };
  add(state.page - 1, "‹", false, state.page <= 1);
  const pages = [];
  if (state.pages <= 7) {
    for (let i = 1; i <= state.pages; i += 1) pages.push(i);
  } else {
    pages.push(1);
    for (let i = Math.max(2, state.page - 1); i <= Math.min(state.pages - 1, state.page + 1); i += 1) pages.push(i);
    pages.push(state.pages);
  }
  let previous = 0;
  for (const page of pages) {
    if (previous && page - previous > 1) buttons.push(`<span class="ellipsis">…</span>`);
    add(page, String(page), page === state.page);
    previous = page;
  }
  add(state.page + 1, "›", false, state.page >= state.pages);
  nav.innerHTML = buttons.join("");
  nav.hidden = false;
}

function renderTabs() {
  $$(".tab").forEach((tab) => tab.classList.toggle("active", tab.dataset.tab === state.tab));
  $$(".period-chip").forEach((chip) => chip.classList.toggle("active", chip.dataset.period === state.period));
  for (const [stage, value] of Object.entries(state.stats.counts || {})) {
    const el = $(`#count-${stage}`);
    if (el) el.textContent = value;
  }
  $("#listNote").textContent = `${state.total} ${plural(state.total, "кандидат", "кандидата", "кандидатов")}`;
  const start = state.total ? (state.page - 1) * state.pageSize + 1 : 0;
  const end = Math.min(state.total, state.page * state.pageSize);
  $("#pageNote").textContent = state.total ? `${start}-${end} из ${state.total}` : "нет записей";
  renderPagination();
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
  $("#version").textContent = `v${state.version}`;
  $("#reviewVersion").textContent = `v${state.version}`;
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
    await api(`/api/candidates/${id}/move`, { method: "POST", body: JSON.stringify({ stage }) });
    await refreshStats();
    await loadCandidates({ keepSelection: false });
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

async function selectTab(tab) {
  state.tab = tab;
  state.view = "pipeline";
  state.page = 1;
  $("#searchInput").value = "";
  state.query = "";
  state.selectedId = null;
  render();
  try {
    await loadCandidates({ keepSelection: false });
  } catch (error) {
    toast(error.message, "error");
  }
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
    const firstId = result.created[0]?.id || null;
    state.tab = "new";
    state.page = 1;
    $("#importForm").reset();
    $("#importError").textContent = "";
    closeModal("importModal");
    await refreshStats();
    await loadCandidates({ keepSelection: false });
    if (firstId && state.candidates.some((item) => item.id === firstId)) {
      state.selectedId = firstId;
      render();
    }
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

function reviewClock(value) {
  const total = Math.max(0, Number(value) || 0);
  const minutes = Math.floor(total / 60);
  const seconds = Math.floor(total % 60);
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

function reviewTimeWithMs(value) {
  const total = Math.max(0, Number(value) || 0);
  const minutes = Math.floor(total / 60);
  const seconds = Math.floor(total % 60);
  const tenths = Math.floor((total % 1) * 10);
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}.${tenths}`;
}

function reviewScoreClass(score) {
  return Number(score) >= 1.035 ? "high" : "";
}

function reviewScoreColor(score) {
  const value = Math.max(1, Number(score) || 1);
  const hue = Math.max(0, 58 - (value - 1) * 520);
  return `hsl(${hue} 75% 46%)`;
}

function reviewSegmentsHTML() {
  const segments = state.review.job?.segments || [];
  if (!segments.length) {
    return `<div class="review-clean">Фрагменты ещё готовятся.</div>`;
  }
  return segments.map((segment) => `
    <button class="review-segment ${segment.index === state.review.index ? "active" : ""}" data-review-seg="${segment.index}" type="button">
      <b>Фрагмент ${segment.index}</b>
      <small><span>${reviewClock(segment.start)}–${reviewClock(segment.end)}</span><span class="review-score ${reviewScoreClass(segment.max_score)}">${Number(segment.max_score).toFixed(3)}</span></small>
    </button>`).join("");
}

function reviewTimelineHTML() {
  const segments = state.review.job?.segments || [];
  return segments.map((segment) => `
    <button data-review-seg="${segment.index}" title="Фрагмент ${segment.index}: ${reviewClock(segment.start)}–${reviewClock(segment.end)} · score ${Number(segment.max_score).toFixed(3)}"
      class="${segment.index === state.review.index ? "active" : ""}"
      style="background:${reviewScoreColor(segment.max_score)}"></button>`).join("");
}

function reviewFindingsHTML() {
  const findings = state.review.job?.findings || [];
  if (!findings.length) {
    return `<div class="review-clean">Явных пиков blockdetect нет. Это не значит, что блоков нет: смотри фрагменты вручную.</div>`;
  }
  return findings.map((finding, index) => `
    <button class="review-finding ${esc(finding.level)}" data-review-find="${index}" type="button">
      <b>${finding.level === "high" ? "Сильный сигнал" : "Проверить зону"}</b>
      <small><span>источник ${reviewTimeWithMs(finding.time)}</span><span class="review-score ${reviewScoreClass(finding.score)}">${Number(finding.score).toFixed(3)}</span></small>
    </button>`).join("");
}

function renderReview() {
  const job = state.review.job;
  if (!job) return;
  const ready = job.status === "ready";
  const failed = job.status === "failed";
  $("#reviewTitle").textContent = job.title || "Видео";
  $("#reviewSubtitle").textContent = job.duration
    ? `${job.segments.length} фрагментов · ${reviewClock(job.duration)} · ${job.phase}`
    : job.phase;
  $("#reviewStatus").textContent = failed ? "Ошибка" : ready ? "Готово" : job.phase;
  $("#reviewProgressBar").style.width = `${job.progress || 0}%`;
  $("#reviewSegmentCount").textContent = String(job.segments.length || 0);
  $("#reviewFindingCount").textContent = String(job.findings.length || 0);
  $("#reviewSegments").innerHTML = reviewSegmentsHTML();
  $("#reviewTimeline").innerHTML = reviewTimelineHTML();
  $("#reviewFindings").innerHTML = reviewFindingsHTML();
  const empty = $("#reviewEmpty");
  if (failed) {
    empty.hidden = false;
    empty.querySelector("b").textContent = "Не удалось подготовить фрагменты";
    $("#reviewEmptyText").textContent = job.error || "Неизвестная ошибка.";
  } else if (ready && job.segments.length) {
    empty.hidden = true;
  } else {
    empty.hidden = false;
    empty.querySelector("b").textContent = "Подготавливаю фрагменты";
    $("#reviewEmptyText").textContent = job.phase || "Скачиваю отрезки и считаю blockdetect.";
  }
}

async function pollReview(jobId) {
  try {
    const job = await api(`/api/reviews/${jobId}`);
    state.review.job = job;
    renderReview();
    if (job.status === "ready") {
      clearInterval(state.review.timer);
      state.review.timer = null;
      if (job.segments.length) selectReviewSegment(1);
      if (job.candidate_id) {
        try {
          const updated = await api(`/api/candidates/${job.candidate_id}`);
          const index = state.candidates.findIndex((x) => x.id === updated.id);
          if (index >= 0) state.candidates[index] = updated;
          render();
        } catch {
          // The review stays usable even if the queue row cannot be refreshed.
        }
      }
      return;
    }
    if (job.status === "failed") {
      clearInterval(state.review.timer);
      state.review.timer = null;
    }
  } catch (error) {
    clearInterval(state.review.timer);
    state.review.timer = null;
    toast(error.message, "error");
  }
}

async function openReview(candidateId) {
  const candidate = state.candidates.find((item) => item.id === candidateId);
  if (!candidate) return;
  clearInterval(state.review.timer);
  const video = $("#reviewVideo");
  video.pause();
  video.removeAttribute("src");
  video.load();
  state.review.open = true;
  state.review.job = null;
  state.review.index = 0;
  state.review.segment = null;
  state.review.enhanced = false;
  $("#reviewScreen").hidden = false;
  $("#reviewTitle").textContent = candidate.title;
  $("#reviewSubtitle").textContent = "Подготавливаю фрагменты";
  $("#reviewStatus").textContent = "Загрузка";
  $("#reviewProgressBar").style.width = "0%";
  video.poster = candidate.thumbnail_url || "";
  $("#reviewSegments").innerHTML = "";
  $("#reviewTimeline").innerHTML = "";
  $("#reviewFindings").innerHTML = "";
  $("#reviewEmpty").hidden = false;
  $("#reviewEmpty b").textContent = "Подготавливаю фрагменты";
  $("#reviewEmptyText").textContent = "Скачиваю 8-секундные отрезки и считаю blockdetect.";
  $("#reviewOpenSource").onclick = () => window.open(candidate.canonical_url, "_blank", "noopener");
  document.body.style.overflow = "hidden";
  try {
    const job = await api(`/api/candidates/${candidateId}/review`, { method: "POST" });
    state.review.job = job;
    renderReview();
    if (job.status !== "ready" && job.status !== "failed") {
      state.review.timer = setInterval(() => pollReview(job.id), 1000);
    }
    await pollReview(job.id);
  } catch (error) {
    state.review.job = { ...state.review.job, status: "failed", phase: "Ошибка", error: error.message, progress: 100, segments: [], findings: [] };
    renderReview();
  }
}

function closeReview() {
  clearInterval(state.review.timer);
  state.review.timer = null;
  const video = $("#reviewVideo");
  video.pause();
  video.removeAttribute("src");
  video.load();
  $("#reviewScreen").hidden = true;
  document.body.style.overflow = "";
  state.review.open = false;
}

function selectReviewSegment(index, seek = 0) {
  const job = state.review.job;
  if (!job?.segments?.length) return;
  const segment = job.segments.find((item) => item.index === Number(index));
  if (!segment) return;
  state.review.index = segment.index;
  state.review.segment = segment;
  const video = $("#reviewVideo");
  const wasPlaying = !video.paused;
  video.src = segment.url;
  video.playbackRate = Number($("#reviewSpeed").value) || 1;
  video.load();
  video.onloadedmetadata = () => {
    video.currentTime = Math.max(0, Math.min(video.duration || 0, seek > 0 ? seek : 0.05));
    renderBoxes();
    if (wasPlaying) video.play().catch(() => {});
  };
  renderReview();
  updateReviewTime();
}

function renderBoxes() {
  const video = $("#reviewVideo");
  const canvas = $("#reviewOverlay");
  if (!video || !canvas) return;
  const rect = video.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.round(rect.width * dpr));
  canvas.height = Math.max(1, Math.round(rect.height * dpr));
  canvas.style.width = `${rect.width}px`;
  canvas.style.height = `${rect.height}px`;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, rect.width, rect.height);
  const vw = video.videoWidth;
  const vh = video.videoHeight;
  const boxes = state.review.segment?.boxes || [];
  if (!vw || !vh || !boxes.length) return;
  const scale = Math.min(rect.width / vw, rect.height / vh);
  const dw = vw * scale;
  const dh = vh * scale;
  const ox = (rect.width - dw) / 2;
  const oy = (rect.height - dh) / 2;
  for (const box of boxes) {
    const x = ox + box.x * dw;
    const y = oy + box.y * dh;
    const w = box.w * dw;
    const h = box.h * dh;
    ctx.fillStyle = "rgba(255, 82, 92, .12)";
    ctx.fillRect(x, y, w, h);
    ctx.strokeStyle = "rgba(255, 82, 92, .95)";
    ctx.lineWidth = 2;
    ctx.strokeRect(x + 1, y + 1, w - 2, h - 2);
  }
}

function updateReviewTime() {
  const segment = state.review.segment;
  const video = $("#reviewVideo");
  if (!segment) return;
  const local = Math.min(video.currentTime || 0, Number(segment.end) - Number(segment.start));
  $("#reviewTime").textContent = `${reviewClock(local)} / ${reviewClock(Number(segment.end) - Number(segment.start))}`;
  $("#reviewSourceTime").textContent = `источник: ${reviewTimeWithMs(Number(segment.start) + local)}`;
}

function jumpToFinding(index) {
  const findings = state.review.job?.findings || [];
  const finding = findings[Number(index)];
  if (!finding) return;
  const segment = state.review.job.segments.find((item) => item.index === finding.segment);
  if (!segment) return;
  selectReviewSegment(finding.segment, Math.max(0, finding.time - Number(segment.start)));
  const video = $("#reviewVideo");
  setTimeout(() => { video.pause(); updateReviewTime(); }, 80);
}

function stepReviewFrame(direction) {
  const video = $("#reviewVideo");
  if (!state.review.segment) return;
  video.pause();
  const frame = 1 / 25;
  video.currentTime = Math.max(0, Math.min(video.duration || 0, video.currentTime + direction * frame));
  updateReviewTime();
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
    if (action.dataset.action === "review") return openReview(id);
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
  const action = event.target.closest("[data-action]");
  if (!action) return;
  if (action.dataset.action === "copy") copyCandidate(action.dataset.id);
  if (action.dataset.action === "review") openReview(action.dataset.id);
});
$$(".tab").forEach((tab) => tab.addEventListener("click", () => selectTab(tab.dataset.tab)));
$$(".period-chip").forEach((chip) => chip.addEventListener("click", async () => {
  state.period = chip.dataset.period;
  state.page = 1;
  localStorage.setItem("kadr-period", state.period);
  renderTabs();
  try { await loadCandidates({ keepSelection: false }); } catch (error) { toast(error.message, "error"); }
}));
$("#pagination").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-page]");
  if (!button || button.disabled) return;
  state.page = Number(button.dataset.page);
  try { await loadCandidates({ keepSelection: false }); } catch (error) { toast(error.message, "error"); }
});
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
let searchTimer = null;
$("#searchInput").addEventListener("input", (event) => {
  state.query = event.target.value;
  state.page = 1;
  render();
  clearTimeout(searchTimer);
  searchTimer = setTimeout(async () => {
    try { await loadCandidates({ keepSelection: false }); } catch (error) { toast(error.message, "error"); }
  }, 250);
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

$("#reviewClose").addEventListener("click", closeReview);
$("#reviewCopy").addEventListener("click", async () => {
  const url = state.review.job?.url;
  if (!url) return;
  const ok = await copyText(url);
  toast(ok ? "Ссылка скопирована" : "Не удалось скопировать", ok ? "default" : "error");
});
$("#reviewSegments").addEventListener("click", (event) => {
  const button = event.target.closest("[data-review-seg]");
  if (button) selectReviewSegment(button.dataset.reviewSeg);
});
$("#reviewTimeline").addEventListener("click", (event) => {
  const button = event.target.closest("[data-review-seg]");
  if (button) selectReviewSegment(button.dataset.reviewSeg);
});
$("#reviewFindings").addEventListener("click", (event) => {
  const button = event.target.closest("[data-review-find]");
  if (button) jumpToFinding(button.dataset.reviewFind);
});
$("#reviewPrev").addEventListener("click", () => selectReviewSegment(Math.max(1, state.review.index - 1)));
$("#reviewNext").addEventListener("click", () => {
  const total = state.review.job?.segments?.length || 1;
  selectReviewSegment(Math.min(total, state.review.index + 1));
});
$("#reviewPlay").addEventListener("click", async () => {
  const video = $("#reviewVideo");
  if (!state.review.segment) return;
  if (video.paused) await video.play().catch(() => {});
  else video.pause();
});
$("#reviewSpeed").addEventListener("change", (event) => {
  $("#reviewVideo").playbackRate = Number(event.target.value) || 1;
});
$("#reviewStepBack").addEventListener("click", () => stepReviewFrame(-1));
$("#reviewStepForward").addEventListener("click", () => stepReviewFrame(1));
$("#reviewEnhance").addEventListener("click", () => {
  state.review.enhanced = !state.review.enhanced;
  const video = $("#reviewVideo");
  video.style.filter = state.review.enhanced
    ? "contrast(1.45) brightness(1.08) saturate(1.08)"
    : "none";
  $("#reviewEnhance").classList.toggle("active", state.review.enhanced);
});
$("#reviewVideo").addEventListener("timeupdate", () => { updateReviewTime(); renderBoxes(); });
$("#reviewVideo").addEventListener("loadedmetadata", renderBoxes);
window.addEventListener("resize", renderBoxes);
$("#reviewVideo").addEventListener("play", () => { $("#reviewPlay").textContent = "Ⅱ"; });
$("#reviewVideo").addEventListener("pause", () => { $("#reviewPlay").textContent = "▶"; });
$("#reviewVideo").addEventListener("ended", () => {
  const total = state.review.job?.segments?.length || 0;
  if (state.review.index < total) selectReviewSegment(state.review.index + 1);
});
document.addEventListener("keydown", (event) => {
  if (state.review.open) {
    if (event.key === "Escape") return closeReview();
    if (event.code === "Space" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) {
      event.preventDefault();
      $("#reviewPlay").click();
      return;
    }
  }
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