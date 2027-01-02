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
  version: "1.0.0",
  downloadTimer: null,
  downloadBusy: new Set(),
  media: { id: null, quality: "original", items: [] },
  review: {
    open: false,
    job: null,
    timer: null,
    index: 0,
    segment: null,
    enhanced: false,
    quality: "original",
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
  const mediaAction = ["local_upload", "download"].includes(item.source_type) && item.download_status === "downloaded"
    ? `<button class="btn" data-action="media" data-id="${item.id}">Смотреть</button>` : "";
  const downloadAction = item.stage === "new" && item.source_type !== "local_upload" && item.download_status !== "downloaded"
    ? `<button class="btn" data-action="download" data-id="${item.id}" ${["queued", "downloading"].includes(item.download_status) ? "disabled" : ""}>${item.download_status === "failed" ? "Повторить" : "Скачать"}</button>` : "";
  if (state.tab === "new") {
    return `${copy}${blocks}${downloadAction}${mediaAction}<button class="btn primary" data-action="move" data-stage="done" data-id="${item.id}">Дальше</button>${reject}`;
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
  const originalUrl = item.original_url || item.canonical_url || "";
  const title = item.source_type === "local_upload" || !originalUrl
    ? `<span class="row-plain-title">${esc(item.title || item.filename || "Загруженное видео")}</span>`
    : `<a href="${esc(originalUrl)}" target="_blank" rel="noopener">${esc(item.title || originalUrl)}</a>`;
  const thumb = `<div class="thumb" style="background-image:url('${esc(item.thumbnail_url || "")}')"></div>`;
  const channelUrl = channelHref(item);
  const channel = channelUrl
    ? `<a href="${esc(channelUrl)}" target="_blank" rel="noopener">${esc(item.channel_name || "Канал")}</a>`
    : esc(item.channel_name || "Не указан");
  const added = formatAddedTime(item.created_at);
  const downloadState = item.download_status === "downloaded" ? `<span class="tag green">Скачано</span>`
    : ["queued", "downloading"].includes(item.download_status) ? `<span class="tag blue">${item.download_status === "queued" ? "В очереди" : `Скачивание ${Math.round(item.download_progress || 0)}%`}</span>`
      : item.download_status === "failed" ? `<span class="tag red" title="${esc(item.download_error || "")}">Ошибка скачивания</span>` : "";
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
          ${downloadState}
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
  const originalUrl = item.original_url || item.canonical_url || "";
  const copyAction = item.stage === "new" && originalUrl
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
  const importAction = ["local_upload", "download"].includes(item.source_type) && item.download_status === "downloaded"
    ? `<button class="btn" data-action="media" data-id="${item.id}">Смотреть</button>` : "";
  const downloadAction = item.stage === "new" && item.source_type !== "local_upload" && item.download_status !== "downloaded"
    ? `<button class="btn" data-action="download" data-id="${item.id}" ${["queued", "downloading"].includes(item.download_status) ? "disabled" : ""}>${item.download_status === "failed" ? "Повторить скачивание" : item.download_status === "queued" ? "В очереди" : item.download_status === "downloading" ? `Скачивание ${Math.round(item.download_progress || 0)}%` : "Скачать"}</button>` : "";
  const downloadInfo = item.download_status === "failed" ? `<p class="download-error">${esc(item.download_error || "Не удалось скачать видео")}</p>` : "";
  return `<div class="inspect-top"><h2>Карточка видео</h2><button class="kebab" aria-label="Меню">···</button></div>
    <div class="inspect-thumb" style="background-image:url('${esc(item.thumbnail_url || "")}')"></div>
    ${originalUrl ? `<a class="inspect-title" href="${esc(originalUrl)}" target="_blank" rel="noopener">${esc(item.title || originalUrl)}</a>` : `<div class="inspect-title">${esc(item.title || item.filename || "Загруженное видео")}</div>`}
    <div class="inspect-sub">${channelLine} · ${esc(item.category || "Без категории")}<br>${esc(item.duration || "Длительность неизвестна")} · ${esc(item.resolution_label || "разрешение неизвестно")}<br>Добавлено ${esc(addedLabel)}${item.filename ? `<br>Файл: ${esc(item.filename)}` : ""}</div>
    <div class="meta-strip">
      <span class="tag blue">${esc(STAGE_LABELS[item.stage] || item.stage)}</span>
      ${blocksBadge(item)}
      ${(item.flags || []).map((flag) => `<span class="tag ${tagClass(flag)}">${esc(flag)}</span>`).join("")}
    </div>
    <div class="inspect-actions">${copyAction}${downloadAction}${importAction}${blocksAction}${nextAction}${backAction}${rejectAction}</div>${downloadInfo}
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
  $("#settingMaxReview").value = s.max_review_minutes || "5";
  $("#settingSensitivity").value = s.artifact_sensitivity || "standard";
  $("#settingCacheRetention").value = s.cache_retention_days || "30";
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
    max_review_minutes: Math.max(1, Number($("#settingMaxReview").value) || 5),
    artifact_sensitivity: $("#settingSensitivity").value,
    cache_retention_days: Math.max(0, Number($("#settingCacheRetention").value) || 30),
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

function clipboardUrls(text) {
  const matches = String(text || "").match(/https?:\/\/[^\s,;]+/g) || [];
  return [...new Set(matches.map((url) => url.replace(/[)\]}>,.!?]+$/g, "")))];
}

function isHttpUrl(value) {
  try { return ["http:", "https:"].includes(new URL(value).protocol); } catch { return false; }
}

function resetImportForm(url = "") {
  $("#importUrl").value = url;
  $("#downloadAfterAdd").checked = false;
  $("#importError").textContent = "";
  $("#importSubmit").disabled = false;
  $("#importChooseFile").disabled = false;
}

function openImportModal(url = "", reason = "") {
  resetImportForm(url);
  if (reason) $("#importHelp").textContent = reason;
  openModal("importModal");
}

async function refreshQueueAfterImport(id = null) {
  state.tab = "new";
  state.page = 1;
  state.period = "all";
  state.selectedId = id;
  await refreshStats();
  await loadCandidates({ keepSelection: false });
  if (id && state.candidates.some((item) => item.id === id)) {
    state.selectedId = id;
    render();
  }
}

async function classifyUrl(url) {
  return api("/api/import/classify", { method: "POST", body: JSON.stringify({ url }) });
}

function showImportError(error) {
  $("#importError").textContent = error.message || "Не удалось добавить видео";
}

async function importUrl(url, downloadAfterAdd = false) {
  const classification = await classifyUrl(url);
  let candidate = null;
  if (classification.kind === "platform") {
    const result = await api("/api/candidates/bulk", { method: "POST", body: JSON.stringify({ urls: [url] }) });
    candidate = result.created?.[0] || null;
    await refreshQueueAfterImport(candidate?.id || null);
    const parts = [];
    if (result.created?.length) parts.push(`добавлено: ${result.created.length}`);
    if (result.duplicates?.length) parts.push(`уже в базе: ${result.duplicates.length}`);
    if (result.invalid?.length) parts.push(`ошибок: ${result.invalid.length}`);
    if (downloadAfterAdd && candidate) await downloadCandidate(candidate.id);
    toast(parts.join(", ") || "Ссылка не добавлена", result.invalid?.length ? "error" : "default");
    return;
  }
  candidate = await api("/api/candidates", { method: "POST", body: JSON.stringify({ url }) });
  await refreshQueueAfterImport(candidate.id);
  if (downloadAfterAdd) await downloadCandidate(candidate.id);
  else toast("Добавлено в Новые");
}

function uploadVideo(file) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/import/upload?filename=${encodeURIComponent(file.name)}`);
    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) toast(`Загрузка файла: ${Math.round(event.loaded / event.total * 100)}%`);
    });
    xhr.addEventListener("load", () => {
      let payload = null;
      try { payload = JSON.parse(xhr.responseText); } catch {}
      if (xhr.status >= 200 && xhr.status < 300) resolve(payload);
      else reject(new Error(payload?.detail || `Ошибка загрузки (${xhr.status})`));
    });
    xhr.addEventListener("error", () => reject(new Error("Не удалось загрузить файл")));
    xhr.send(file);
  });
}

async function importFile(file) {
  if (!file) return;
  const button = $("#addCandidateBtn");
  button.disabled = true;
  try {
    const candidate = await uploadVideo(file);
    await refreshQueueAfterImport(candidate.id);
    toast("Файл добавлен в Новые");
  } catch (error) {
    toast(error.message || "Не удалось загрузить файл", "error");
  } finally {
    button.disabled = false;
    $("#videoFileInput").value = "";
  }
}

async function addCandidateFromClipboard() {
  const button = $("#addCandidateBtn");
  if (button.disabled) return;
  button.disabled = true;
  try {
    let clipboardText = "";
    let clipboardAvailable = Boolean(window.isSecureContext && navigator.clipboard?.readText);
    if (clipboardAvailable) {
      try { clipboardText = await navigator.clipboard.readText(); }
      catch { clipboardAvailable = false; }
    }
    const url = clipboardUrls(clipboardText)[0];
    if (url && isHttpUrl(url)) {
      openImportModal(url, "Проверь ссылку. При необходимости поставь галочку «Скачать».");
      return;
    }
    if (!clipboardAvailable) {
      openImportModal("", "Нет доступа к буферу обмена. Вставь ссылку вручную или выбери файл.");
      return;
    }
    $("#videoFileInput").click();
  } catch (error) {
    toast(error.message || "Не удалось проверить буфер обмена", "error");
  } finally {
    button.disabled = false;
  }
}

async function submitImport(event) {
  event.preventDefault();
  const url = $("#importUrl").value.trim();
  if (!isHttpUrl(url)) { showImportError(new Error("Укажи ссылку http(s)://")); return; }
  const submit = $("#importSubmit");
  if (submit.disabled) return;
  submit.disabled = true;
  $("#importError").textContent = "";
  try {
    await importUrl(url, $("#downloadAfterAdd").checked);
    closeModal("importModal");
  } catch (error) { showImportError(error); }
  finally { submit.disabled = false; }
}

async function downloadCandidate(id) {
  if (state.downloadBusy.has(id)) return;
  state.downloadBusy.add(id);
  try {
    await api(`/api/candidates/${id}/download`, { method: "POST" });
    toast("Скачивание запланировано");
    await loadCandidates();
    startDownloadPolling();
  } catch (error) { toast(error.message, "error"); }
  finally { state.downloadBusy.delete(id); }
}

function activeDownloads() {
  return state.candidates.some((item) => ["queued", "downloading"].includes(item.download_status));
}

function startDownloadPolling() {
  if (state.downloadTimer || !activeDownloads()) return;
  state.downloadTimer = setInterval(async () => {
    try { await loadCandidates(); } catch (error) { toast(error.message, "error"); }
    if (!activeDownloads()) { clearInterval(state.downloadTimer); state.downloadTimer = null; }
  }, 1500);
}

function updateCandidateMediaSource(autoplay = false) {
  const player = $("#candidatePlayer");
  if (!state.media.id) return;
  const url = `/api/candidates/${encodeURIComponent(state.media.id)}/media?quality=${encodeURIComponent(state.media.quality)}`;
  const current = new URL(player.src || window.location.href, window.location.href);
  if (current.pathname + current.search !== url) player.src = url;
  $("#downloadMediaLink").href = url;
  if (autoplay) player.play().catch(() => {});
}

async function openCandidateMedia(id) {
  const item = state.candidates.find((candidate) => candidate.id === id);
  if (!item) return;
  state.media.id = id;
  state.media.quality = "original";
  const player = $("#candidatePlayer");
  player.pause();
  $("#mediaTitle").textContent = item.title || item.filename || "Видео";
  const original = item.original_url || item.canonical_url || "";
  $("#originalSourceLink").hidden = !original;
  $("#originalSourceLink").href = original || "#";
  const quality = $("#candidateQuality");
  quality.innerHTML = '<option value="original">Максимум</option>';
  try {
    const payload = await api(`/api/candidates/${encodeURIComponent(id)}/media/qualities`);
    state.media.items = payload.items || [];
    quality.innerHTML = state.media.items.map((itemQuality) =>
      `<option value="${esc(itemQuality.value)}">${esc(itemQuality.label)}</option>`).join("");
  } catch (error) {
    state.media.items = [{ value: "original", label: "Максимум" }];
    toast(error.message, "error");
  }
  quality.value = "original";
  updateCandidateMediaSource();
  openModal("mediaModal");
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

function segmentSeverity(segment, findings) {
  const relevant = findings.filter((finding) => finding.start <= segment.end && finding.end >= segment.start);
  if (!relevant.length) return "clean";
  return relevant.some((finding) => Number(finding.z_score || 0) >= 3) ? "critical" : "warning";
}

function reviewSegmentsHTML() {
  const segments = state.review.job?.segments || [];
  const findings = state.review.job?.findings || [];
  if (!segments.length) {
    return `<div class="review-clean">Фрагменты ещё готовятся.</div>`;
  }
  return segments.map((segment) => {
    const severity = segmentSeverity(segment, findings);
    return `
    <button class="review-segment ${severity} ${segment.index === state.review.index ? "active" : ""}" data-review-seg="${segment.index}" type="button">
      <b>Фрагмент ${segment.index}</b>
      <small><span>${reviewClock(segment.start)}–${reviewClock(segment.end)}</span><span class="review-score">${severity === "critical" ? "критический сигнал" : severity === "warning" ? "проверить" : "чисто"}</span></small>
    </button>`;
  }).join("");
}

function reviewTimelineHTML() {
  const segments = state.review.job?.segments || [];
  const findings = state.review.job?.findings || [];
  return segments.map((segment) => {
    const severity = segmentSeverity(segment, findings);
    return `<button data-review-seg="${segment.index}" title="Фрагмент ${segment.index}: ${reviewClock(segment.start)}–${reviewClock(segment.end)} · ${severity === "clean" ? "сигналов нет" : severity === "critical" ? "критический сигнал" : "проверить"}" class="${severity} ${segment.index === state.review.index ? "active" : ""}"></button>`;
  }).join("");
}

function localizedBoxesHTML() {
  const segments = state.review.job?.segments || [];
  const boxes = segments.flatMap((segment) => (segment.boxes || []).map((box) => ({ ...box, segment: segment.index })));
  if (!boxes.length) return "";
  return `<div class="localized-boxes">${boxes.slice(0, 20).map((box, index) => `
    <button class="localized-box" data-review-seg="${box.segment}" type="button">
      <b>Зона ${index + 1}</b>
      <small><span>площадь ${(Number(box.area_ratio || 0) * 100).toFixed(2)}%</span><span>устойчивость ${Math.round(Number(box.persistence || 0) * 100)}%</span></small>
      <small><span>масштабы ${(box.periods || []).join("/") || "—"}</span><span>контраст ${Number(box.texture_contrast || 0).toFixed(2)}</span></small>
    </button>`).join("")}</div>`;
}

function reviewFindingsHTML() {
  const findings = state.review.job?.findings || [];
  const boxes = localizedBoxesHTML();
  if (!findings.length && !boxes) {
    return `<div class="review-clean">Сигналов для проверки нет. Это не подтверждает отсутствие артефактов.</div>`;
  }
  return `${findings.map((finding, index) => `
    <button class="review-finding ${esc(finding.status || "candidate")}" data-review-find="${index}" type="button">
      <b>Сигнал: ${esc(finding.type || "артефакт")}</b>
      <small><span>${reviewTimeWithMs(finding.start)}–${reviewTimeWithMs(finding.end)}</span><span class="review-score">z=${Number(finding.z_score || 0).toFixed(1)}</span></small>
    </button>`).join("")}${boxes}`;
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
  const quality = $("#reviewQuality");
  const currentQuality = quality.value || "original";
  quality.innerHTML = '<option value="original">Максимум</option>';
  for (const item of job.quality_options || []) {
    if (item.value === "original") continue;
    const option = document.createElement("option");
    option.value = item.value;
    option.textContent = item.label;
    quality.append(option);
  }
  quality.value = [...quality.options].some((item) => item.value === currentQuality) ? currentQuality : "original";
  state.review.quality = quality.value;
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
  video.volume = 0.3;
  $("#reviewSpeed").value = "0.25";
  $("#reviewSeek").value = "0";
  $("#reviewVolume").value = "30";
  $("#reviewVolumeValue").textContent = "30%";
  video.playbackRate = 0.25;
  state.review.quality = "original";
  $("#reviewQuality").innerHTML = '<option value="original">Максимум</option>';
  $("#reviewQuality").value = "original";
  video.classList.remove("is-enhanced");
  $("#reviewEnhance").classList.remove("active");
  $("#reviewEnhance").setAttribute("aria-pressed", "false");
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
  const url = new URL(segment.url, window.location.origin);
  url.searchParams.set("quality", state.review.quality || "original");
  video.src = url.pathname + url.search;
  video.playbackRate = Number($("#reviewSpeed").value) || 0.25;
  video.volume = Number($("#reviewVolume").value || 30) / 100;
  video.load();
  video.onloadedmetadata = () => {
    // Chromium may restore the element default (1x) after a new src/load.
    video.playbackRate = Number($("#reviewSpeed").value) || 0.25;
    video.volume = Number($("#reviewVolume").value || 30) / 100;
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
  const sourceTime = Number(state.review.segment?.start || 0) + Number(video.currentTime || 0);
  const boxes = (state.review.segment?.boxes || []).filter((box) => {
    if (box.start == null || box.end == null) return false;
    return sourceTime >= Number(box.start) && sourceTime <= Number(box.end);
  });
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
    ctx.fillStyle = "rgba(255, 190, 64, .12)";
    ctx.fillRect(x, y, w, h);
    ctx.strokeStyle = "rgba(255, 190, 64, .92)";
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
  const seek = $("#reviewSeek");
  if (seek && video.duration) seek.value = String(Math.round((video.currentTime / video.duration) * 1000));
}

function jumpToFinding(index) {
  const findings = state.review.job?.findings || [];
  const finding = findings[Number(index)];
  if (!finding) return;
  const target = Number(finding.peak ?? finding.start ?? 0);
  const segment = state.review.job.segments.find((item) => target >= item.start && target <= item.end)
    || state.review.job.segments.find((item) => item.index === finding.segment);
  if (!segment) return;
  selectReviewSegment(segment.index, Math.max(0, target - Number(segment.start)));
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

async function openReport() {
  const job = state.review.job;
  if (!job?.id) return;
  openModal("reportModal");
  const $body = $("#reportBody");
  $body.innerHTML = '<div class="review-clean">Загружаю отчёт…</div>';
  try {
    const report = await api(`/api/reviews/${job.id}/report`);
    const summary = report.summary || {};
    const shots = report.shots || [];
    const findings = report.findings || [];
    const totalAreaPct = Number(summary.covered_area_percent || 0).toFixed(2);
    const pct = Number(summary.temporal_percent || 0).toFixed(2);
    const status = summary.exceeds_20_percent
      ? '<span class="badge danger">НЕ ПРОХОДИТ: > 20% блоков</span>'
      : '<span class="badge ok">Проходит (≤ 20%)</span>';
    const shotCards = shots.map((shot) => `
      <figure class="report-shot" data-shot="${esc(shot.url)}">
        <img src="${shot.url}" alt="Сегмент ${shot.file} ${shot.kind}" loading="lazy" />
        <figcaption>${esc(shot.file)} · ${shot.kind}${shot.zoomed ? " · zoom 2×" : ""}</figcaption>
      </figure>`).join("");
    const findingList = findings.length
      ? findings.map((f) => `
        <div class="report-finding">
          <b>${esc(f.type)} ${reviewTimeWithMs(f.start)}–${reviewTimeWithMs(f.end)}</b>
          <small>z=${Number(f.z_score || 0).toFixed(1)} · score=${Number(f.score || 0).toFixed(4)} · ${f.points} точек</small>
        </div>`).join("")
      : '<div class="review-clean">Сигналов нет (это не подтверждает отсутствие артефактов).</div>';
    $body.innerHTML = `
      <div class="report-head">
        <div>
          <h3>${esc(report.title || "Видео")}</h3>
          <small>${reviewClock(report.duration || 0)} · чувствительность ${esc(report.sensitivity || "стандартная")}</small>
        </div>
        <div class="report-status">${status}</div>
      </div>
      <div class="report-metrics">
        <div><b>${totalAreaPct}%</b><span>площадь артефактов</span></div>
        <div><b>${pct}%</b><span>длительность с сигналом</span></div>
        <div><b>${findings.length}</b><span>сигналов</span></div>
        <div><b>${shots.length}</b><span>скриншотов</span></div>
      </div>
      <div class="report-block"><h4>Подозрительные места</h4>${findingList}</div>
      ${shotCards ? `<div class="report-block"><h4>Скриншоты (оригинал / рамка / zoom)</h4><div class="report-shots">${shotCards}</div></div>` : ""}
    `;
  } catch (error) {
    $body.innerHTML = `<div class="review-clean">${esc(error.message || "Не удалось загрузить отчёт.")}</div>`;
  }
}

function openShotLightbox(url, caption) {
  $("#reportLightboxImg").src = url;
  $("#reportLightboxImg").alt = caption || "Скриншот";
  $("#reportLightboxOpen").href = url;
  $("#reportLightbox").classList.add("open");
}

function closeShotLightbox() {
  $("#reportLightbox").classList.remove("open");
  $("#reportLightboxImg").src = "";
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
    if (action.dataset.action === "download") return downloadCandidate(id);

    if (action.dataset.action === "media") return openCandidateMedia(id);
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
  if (action.dataset.action === "download") downloadCandidate(action.dataset.id);
  if (action.dataset.action === "media") openCandidateMedia(action.dataset.id);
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
$("#addCandidateBtn").addEventListener("click", addCandidateFromClipboard);
$("#importForm").addEventListener("submit", submitImport);
$("#importChooseFile").addEventListener("click", () => $("#videoFileInput").click());
$("#videoFileInput").addEventListener("change", (event) => importFile(event.target.files[0]));
$("#openSettings").addEventListener("click", () => {
  $$(".rail-btn").forEach((item) => item.classList.remove("active"));
  $("#openSettings").classList.add("active");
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
$("#candidateQuality").addEventListener("change", (event) => {
  state.media.quality = event.target.value || "original";
  updateCandidateMediaSource(true);
});
$("#mediaModal").addEventListener("click", (event) => {
  if (event.target.closest("[data-close='mediaModal']")) {
    const player = $("#candidatePlayer");
    player.pause();
    player.removeAttribute("src");
    player.load();
  }
});
$("#candidatePlayer").addEventListener("error", () => toast("Не удалось воспроизвести локальный файл", "error"));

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
  const findingButton = event.target.closest("[data-review-find]");
  if (findingButton) return jumpToFinding(findingButton.dataset.reviewFind);
  const boxButton = event.target.closest(".localized-box[data-review-seg]");
  if (boxButton) selectReviewSegment(boxButton.dataset.reviewSeg);
});
$("#reviewReport").addEventListener("click", openReport);
$("#reportBody").addEventListener("click", (event) => {
  const shot = event.target.closest("[data-shot]");
  if (shot) openShotLightbox(shot.dataset.shot, shot.querySelector("figcaption")?.textContent || "");
});
$("#reportLightboxClose").addEventListener("click", closeShotLightbox);
$("#reportLightbox").addEventListener("click", (event) => {
  if (event.target.id === "reportLightbox" || event.target.tagName === "IMG") closeShotLightbox();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && $("#reportLightbox").classList.contains("open")) closeShotLightbox();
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
  $("#reviewVideo").playbackRate = Number(event.target.value) || 0.25;
});
$("#reviewQuality").addEventListener("change", (event) => {
  state.review.quality = event.target.value || "original";
  if (state.review.segment) selectReviewSegment(state.review.index, $("#reviewVideo").currentTime);
});
$("#reviewFullscreen").addEventListener("click", async () => {
  const player = $("#reviewPlayer");
  try {
    if (document.fullscreenElement === player) await document.exitFullscreen();
    else await player.requestFullscreen();
  } catch (error) {
    toast(`Полный экран недоступен: ${error.message}`, "error");
  }
});
$("#reviewSeek").addEventListener("input", (event) => {
  const video = $("#reviewVideo");
  if (!video.duration) return;
  video.currentTime = (Number(event.target.value) / 1000) * video.duration;
  updateReviewTime();
  renderBoxes();
});
$("#reviewVolume").addEventListener("input", (event) => {
  const value = Number(event.target.value) || 0;
  $("#reviewVideo").volume = value / 100;
  $("#reviewVolumeValue").textContent = `${value}%`;
});
$("#reviewStepBack").addEventListener("click", () => stepReviewFrame(-1));
$("#reviewStepForward").addEventListener("click", () => stepReviewFrame(1));
$("#reviewEnhance").addEventListener("click", () => {
  state.review.enhanced = !state.review.enhanced;
  const video = $("#reviewVideo");
  video.classList.toggle("is-enhanced", state.review.enhanced);
  $("#reviewEnhance").classList.toggle("active", state.review.enhanced);
  $("#reviewEnhance").setAttribute("aria-pressed", String(state.review.enhanced));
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