"use strict";
const $ = (q) => document.querySelector(q);
const esc = (s) =>
  String(s ?? "").replace(
    /[<>"'&]/g,
    (c) => ({ "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "&": "&amp;" })[c],
  );
const paths = {
  people:"M2 19c0-7 12-7 12 0M11 8a3 3 0 1 1-6 0 3 3 0 1 1 6 0M16 5c4 0 4 6 0 6M16 14q6 0 6 5",
  a0:"M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10",
  a1:"M8 6l-6 6 6 6M16 6l6 6-6 6M14 4l-4 16",
  a2:"M3 4h18v16H3zM3 9h18M10 9v11",
  a3:"M9 3h6M10 3v6L4 19q-1 2 2 2h12q3 0 2-2L14 9V3M7 14h10",
  item: "M19 11v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h10M8 11l4 4L21 5",
  memory: "m2 8 10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5",
  down: "m6 9 6 6 6-6",
  right: "m9 6 6 6-6 6",
  left: "m15 6-6 6 6 6",
  create: "M12 5v14M5 12h14",
  edit: "m15 5 4 4M4 20l4.8-1 12-12a2.8 2.8 0 0 0-4-4l-12 12L4 20z",
  trash: "M3 6h18M9 6V3h6v3M5.5 6l1 13a2 2 0 0 0 2 2h7a2 2 0 0 0 2-2l1-13M10 10v7m4-7v7",
  import: "M12 15V3m-5 7 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4",
  export: "M12 15V3M7 8l5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4",
  guide: "M12 20Q8 17 2 18V4q6-1 10 2 4-3 10-2v14q-6-1-10 2zm0 0V6",
  update: "M20 5v5h-5m5 0a8.3 8.3 0 1 0-1.6 7.3",
  archive: "M4 8h16v13H4zM3 3h18v5H3zM10 12h4",
  search: "M16 16l5 5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0",
  close: "M6 6l12 12M18 6 6 18",
  check: "m5 12 4 4 10-10",
  filter: "M3 7h3m4 0h11M3 17h11m4 0h3M10 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M18 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  copy: "M9 8h10a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2M3 15V5a2 2 0 0 1 2-2h10",
  progress: "M9 6h12M9 12h12M9 18h12M3 6h1m-1 6h1m-1 6h1",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
  book: "M5 18V5q0-2 2-2h12v18H7a2 2 0 0 1 0-4h12M9 8h6",
  person: "M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21q0-7 8-7t8 7",
};
const icon = (key, size = 16) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${key === "more" ? 3.4 : 1.75}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
const status = {
  working: "进行中",
  blocked: "受阻",
  todo: "待办",
  done: "已完成",
  cancelled: "已取消",
  active: "有效",
  expired: "已失效",
  replaced: "已替代",
  archived: "已归档",
};
function symbol(k) {
  const content = {
    blocked: '<circle cx="8" cy="8" r="5.8"/><path d="M4 4l8 8"/>',
    working:
      '<circle cx="8" cy="8" r="5.4" stroke-width="2.35" stroke-dasharray="24 10" transform="rotate(-38 8 8)"/>',
    todo: '<circle cx="8" cy="8" r="5.4" stroke-dasharray="3.1 2.56"/>',
    waiting: '<circle cx="8" cy="8" r="5.6"/><path d="M8 4.5V8l2.5 1.5"/>',
    done: '<circle cx="8" cy="8" r="5.6"/><path d="m5.4 8 1.8 1.8 3.5-3.5"/>',
    cancelled: '<circle cx="8" cy="8" r="5.5"/><path d="m4 12 8-8"/>',
  };
  return `<span class="symbol ${esc(k)}">${content[k] ? `<svg width="15" height="15" viewBox="0 0 16 16" stroke="currentColor" fill="none" stroke-width="1.7">${content[k]}</svg>` : icon(k === "archived" ? "archive" : "book", 15)}</span>`;
}
function avatar(second) {
  return `<svg class="avatar" width="40" height="40" viewBox="0 0 40 40" aria-hidden="true">${second ? '<rect width="40" height="40" fill="#f3c59c"/><path fill="#8b5244" d="M10 9h20v24H10z"/><path fill="#ffefdb" d="M13 7h17v24H13z"/><path d="M17 14h10m-10 5h8" stroke="#ad6b52" stroke-width="2"/>' : '<rect width="40" height="40" fill="#9dd2ec"/><circle cx="29" cy="11" r="5" fill="#fff5c8"/><path fill="#477891" d="M-5 36 14 9l8 13 6-5 18 24H-5Z"/><path d="m7 19 7-10 7 11-6-4-3 3-2-2Z" fill="#effaff"/><path fill="#184e52" d="M0 25q9 0 19 6l21-10v20H0z"/><path d="M0 34q12-8 40-2v8H0Z" fill="#639d7e"/><path d="m16 40 9-6-7-3 5-2-2 2 9 3-5 6" fill="#f5e5bb"/>'}</svg>`;
}
function agent(name) {
  let mark = icon("person", 15);
  if (name === "Codex")
    mark = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55">${[0, 60, 120, 180, 240, 300].map((d) => `<path transform="rotate(${d} 12 12)" d="M11 3a5.7 5.7 0 0 1 8.3 4.9v5.5L12 17.6"/>`).join("")}</svg>`;
  if (name.startsWith("Claude"))
    mark = `<svg width="17" height="17" viewBox="0 0 18 18">${Array.from({ length: 12 }, (_, i) => `<path d="M9 9V1.6" stroke="#e48764" stroke-width="1.9" transform="rotate(${i * 30} 9 9)"/>`).join("")}</svg>`;
  if (name.startsWith("Gemini"))
    mark =
      '<svg width="15" height="15" viewBox="0 0 16 16"><path fill="#91abff" d="M8 0Q9 7 16 8Q9 9 0 8Q7 7 8 0Z"/></svg>';
  return `<span class="row owner" data-agent="${esc(name)}">${mark}${esc(name)}</span>`;
}
const tool = (a, key, label) =>
  `<button class="icon" data-a="${a}" title="${label}" aria-label="${label}">${icon(key, 17)}</button>`;
const demo = document.documentElement.dataset.mode === "demo";
const state = {
  projects: [],
  last: {},
  pid: "",
  rows: [],
  kind: "item",
  id: "",
  filter: "all",
  fold: new Set(),
  search: "",
};
const modal = $("dialog"),
  menu = $("#menu");
const current = () => state.rows.find((r) => r.id === state.id);
const project = () => state.projects.find((p) => p.id === state.pid);
const memory = () => state.kind === "memory";
const inactive = (r) => r.archived || ["expired", "replaced", "done", "cancelled"].includes(r.status);
const itemState = s => ["needs","waiting"].includes(s) ? "blocked" : s;
const stateOf = r => r.archived ? "archived" : itemState(r.status);
const num = (r) => r.id.replace(/^I-/, "#");
const nameOf = (r) => (r.title === "手写记忆" ? r.summary : r.title);
const atTime = (t) => (t ? new Date(t).toLocaleString("zh-CN", { hour12: false }) : "");
function since(t) {
  if (!t) return "";
  const m = Math.max(0, Math.floor((Date.now() - Date.parse(t)) / 60000));
  return m < 1
    ? "刚刚"
    : m < 60
      ? m + " 分钟前"
      : m < 1440
        ? Math.floor(m / 60) + " 小时前"
        : Math.floor(m / 1440) + " 天前";
}
let timer,
  request = 0;
function notice(message) {
  const box = $("output");
  box.textContent = message;
  box.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (box.hidden = true), 3600);
}
async function api(op, body = {}) {
  const res = await fetch("/api", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-EB-Key": $("meta[name=eb-key]").content },
    body: JSON.stringify({ op, pid: state.pid, ...body }),
  });
  const data = await res.json();
  if (!res.ok) throw Object.assign(new Error(data.error), { current: data.current });
  return data;
}

function header() {
  const count = (k) => state.rows.filter((x) => stateOf(x) === k).length,
    n = count("blocked"),
    p = project();
  $("nav").innerHTML = ["item", "memory"]
    .map(
      (k) =>
        `<button data-a="tab" aria-pressed="${state.kind === k}" data-v="${k}" class="${state.kind === k ? "current" : ""}">${icon(k)}${k === "item" ? "事项" : "记忆"}${k === "item" && n ? `<span class="badge" title="受阻事项">${n}</span>` : ""}</button>`,
    )
    .join("");

  const sub = memory()
    ? state.rows.filter((r) => r.kind === "memory" && !inactive(r)).length + " 条记忆"
    : count("working") + " 项进行中 · " + n + " 项受阻";
  $("#project").innerHTML = p
    ? `<button class="projectBtn" data-a="projects" aria-label="切换项目">${avatar(state.projects.indexOf(p) % 2)}<span class="grow"><b><span class="cut">${esc(p.name)}</span>${icon("down", 14)}</b><small>${sub}</small></span></button><span class="grow"></span>${demo ? '<span class="demo">演示</span>' : ""}${tool("create","create",memory() ? "新增记忆" : "新增事项")}${tool("search","search","搜索 (/)")}<button class="icon ${state.filter !== "all" ? "filtered" : ""}" data-a="filter" title="筛选" aria-label="筛选" aria-pressed="${state.filter !== "all"}">${icon("filter", 17)}</button>`
    : "";
}
function groups() {
  const result = new Map(),
    order = Object.keys(status);
  const items = state.rows.filter(
    (r) =>
      r.kind === state.kind &&
      (state.filter === "archived"
        ? r.archived || r.status === "cancelled"
        : !r.archived && r.status !== "cancelled" &&
          (state.filter === "all"
            ? !memory() || !inactive(r)
            : state.filter === "open"
              ? !inactive(r)
              : inactive(r))),
  );
  items.sort((a, b) =>
    memory()
      ? (a.index_line || 1e8) - (b.index_line || 1e8)
      : order.indexOf(stateOf(a)) - order.indexOf(stateOf(b)) || b.updated.localeCompare(a.updated),
  );
  const q = state.search.trim().toLowerCase();
  for (const r of items) {
    if (q && ![r.id, r.title, r.progress, r.question, r.decision, r.summary, r.body, r.event?.text, r.members?.map(m=>m.name).join(" ")].join(" ").toLowerCase().includes(q)) continue;
    const title = (r.archived || r.status === "cancelled") ? "已归档" : memory() && !inactive(r) ? r.topic : status[stateOf(r)];
    if (!result.has(title)) result.set(title, []);
    result.get(title).push(r);
  }
  return result;
}
const empty = (title, text) =>
  `<div class="empty">${icon(state.kind, 30)}<b>${title}</b><div>${text}</div></div>`;
let config;
function guide() {
  const prompt = [
    "请在当前客户端的用户级 MCP 配置中接入 External Brain，保留其他服务。已接入就直接复用。",
    "服务名 external-brain，传输方式 stdio，启动命令 " + config.command + "，无需参数。若客户端找不到命令，请在本机查找已安装的同名程序并使用其完整路径。",
    "连接后调用 initialize_project 初始化当前项目，再用 get_context 核对项目名称。若项目不明确，请先问我。若需重启或手动配置，请告诉我下一步。",
  ].join("\n\n");
  return `<div class="guide">
    <h1>接入教程</h1>
    <p>在 Agent 中打开目标项目，发送这段提示词。</p>
    <div class="promptText" tabindex="0">${esc(prompt)}</div>
    <div class="promptActions">${tool("copyPrompt","copy","复制提示词")}</div>
  </div>`;
}
function placeActions() {
  const showList = project() && (innerWidth > 850 || !document.body.classList.contains("reading"));
  const parent = $(showList ? "#workspace .top" : "main .top");
  if ($("#actions").parentElement !== parent) parent.append($("#actions"));
}
new MutationObserver(placeActions).observe(document.body, {attributeFilter:["class"]});
addEventListener("resize", placeActions);
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => e.preventDefault());

function list() {
  const data = groups(),
    ids = [...data.values()].flat().map((x) => x.id);
  if (!ids.includes(state.id)) state.id = ids[0] || "";
  let html = "";
  for (const [name, rows] of data) {
    const closed = !state.search && state.fold.has(name);
    html += `<button class="group" data-a="fold" data-v="${esc(name)}" aria-expanded="${!closed}">${icon(closed ? "right" : "down", 13)}${esc(name)}<span class="count">${rows.length}</span></button>`;
    if (!closed)
      html += rows
        .map(
          (r) =>
            `<button data-a="select" aria-current="${state.id === r.id}" data-v="${esc(r.id)}" class="entry ${state.id === r.id ? "selected" : ""}" title="${esc(nameOf(r))}">${symbol(memory() ? "memory" : stateOf(r))}${!memory() ? `<span class="ref">${esc(num(r))}</span>` : ""}<span class="cut grow">${esc(nameOf(r))}</span>${isTeam(r) ? `<span class="crew" title="${r.members.length} 个 Agent">${icon("people",14)}${r.members.length}</span>` : ""}<time title="${atTime(r.updated)}">${esc(memory() ? r.date.slice(5).replace("-", "/") : since(r.updated))}</time></button>`,
        )
        .join("");
  }
  $("#list").innerHTML =
    html ||
    (project()
      ? empty(
          state.search ? "没有匹配的记录" : "暂无记录",
          state.search ? "换个关键词试试" : "",
        )
      : "");
}
const memoryText = (r) => [r.summary, r.body].filter(Boolean).join("\n\n");
const memberStates = { working: "进行中", waiting: "等待", done: "完成" };
const isTeam = r => r.members?.length > 1;
let memberFilter = "", filterKey = "";
function face(index) {
  return `<span class="face a${index % 4}">${icon("a" + index % 4,16)}</span>`;
}
function memberList(r) {
  return `<div class="members">${r.members.map((m,i) =>
    `<button class="member" data-a="member" data-v="${esc(m.name)}" aria-pressed="${memberFilter===m.name}" title="${esc([m.client,m.role,atTime(m.updated)].filter(Boolean).join(" · "))}">
       ${face(i)}<span class="cut">${esc(m.name)}</span><small class="${m.state}">${memberStates[m.state]}</small>
     </button>`).join("")}</div>`;
}
function messageText(event) {
  return esc(event.text).replace(/(^|[^a-zA-Z0-9_@])@([\p{L}\p{N}_-]+)/gu, (all,space,name) =>
    event.mentions.includes(name)
      ? space + `<button class="mention" data-a="member" data-v="${esc(name)}">@${esc(name)}</button>` : all);
}
function collaborativeEntry(r, roster) {
  const {author,action} = r.event;
  const i = roster.findIndex(m => m.name === author);
  const member = r.members.find(m => m.name === author);
  const label = {complete:"完成事项",status:memberStates[member.state],
    message:member.state === "waiting" ? "等待" : member.state === "done" ? "完成分工" : r.event.mentions.length ? "交接" : "进展"}[action];
  const time = new Date(r.updated).toLocaleTimeString("zh-CN",{hour:"2-digit", minute:"2-digit"});
  return `<li class="event teamEvent" data-version="${r.version}">
    <div class="byline row">${face(Math.max(0,i))}<b>${esc(author)}</b><span class="client cut">${esc(member.client)}</span>
      <span class="change">${label}</span><time title="${atTime(r.updated)}">${time}</time></div>
    <p>${messageText(r.event)}</p></li>`;
}
function scrollArea(){
  const stream = $("#activity");
  return stream && getComputedStyle(stream).overflowY === "auto" ? stream : $("#reader");
}
function activityEntry(r, prev) {
  const answered = r.actor?.startsWith("用户答复");
  const person = answered || r.actor === "工作台";
  const changed = (key) => r[key] && r[key] !== prev?.[key];
  const parts = [];
  let label = !prev ? "创建事项" : "";
  if (prev && stateOf(r) !== stateOf(prev)) label = status[stateOf(prev)] + " → " + status[stateOf(r)];
  if (changed("progress")) parts.push(r.progress);
  if (changed("question") && !r.progress?.includes(r.question)) parts.push(r.question);
  if (answered && changed("decision")) parts.push(r.decision);
  if (!parts.length) {
    if (changed("evidence")) parts.push(r.evidence);
    else if (changed("waiting")) parts.push(r.waiting);
    else if (changed("next")) parts.push(r.next);
    else if (!label) label = changed("title") ? "修改了标题" : "更新了事项";
  }
  const time = new Date(r.updated);
  const local = time.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
  const day =
    time.toDateString() === new Date().toDateString()
      ? ""
      : time.toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" }) + " ";
  const who = person ? "你" : r.owner;
  const badge = agent(who);
  return `<li class="event" data-version="${r.version}">
    <div class="byline row">${badge}${label ? `<span class="change">${esc(label)}</span>` : ""}<time title="${atTime(r.updated)}">${day + local}</time></div>
    ${parts.map((t) => `<p>${esc(t)}</p>`).join("")}
    </li>`;
}

async function fillActivity(r, position) {
  const stream = $("#activity");
  try {
    const versions = r.version > 1 ? await api("history", { id: r.id }) : [r];
    if (!stream.isConnected) return;
    const rows = versions.filter((v) => v.version <= r.version).reverse();
    stream.innerHTML = rows.map((entry,i) => {
        const e = entry.event;
        if (memberFilter && e?.author !== memberFilter && !e?.mentions.includes(memberFilter)) return "";
        if (!e) return activityEntry(entry, rows[i-1]);
        if (e.action === "join") return "";
        return collaborativeEntry(entry, r.members);
      }).join("") || '<li class="muted">暂无协作消息</li>';
    const reader = scrollArea();
    if (position && !position.follow) {
      reader.scrollTop = position.top;
      if (position.changed) notice("有新进展，向下滚动查看");
    } else if (position?.follow || rows.length > 3) {
      const target = stream.lastElementChild;
      reader.scrollTop += Math.max(
        0,
        target.getBoundingClientRect().bottom - reader.getBoundingClientRect().bottom + 24,
      );
    }
  } catch (e) {
    if (stream.isConnected) stream.textContent = "进展读取失败，" + e.message;
  }
}

function itemContent(r) {
  const team = isTeam(r);
  const key = state.pid + "/" + r.id;
  if (key !== filterKey || !team) memberFilter = "";
  filterKey = key;
  return `<div class="meta"><span class="row status">${symbol(stateOf(r))}${status[stateOf(r)]}</span>
  ${team ? `<span class="dot"></span>${r.members.length} 个 Agent 协作` : ""}
  <span class="dot"></span><time title="${atTime(r.updated)}">${since(r.updated)}更新</time></div>
  ${team && r.acceptance ? `<p class="goal">${esc(r.acceptance)}</p>` : ""}
  ${team ? memberList(r) : ""}
  <section class="activity"><h3 class="row">${team ? "协作记录" : "进展记录"}
  ${memberFilter ? `<button class="resetMember" data-a="member" data-v="" title="清除成员筛选" aria-label="清除成员筛选">${esc(memberFilter)}相关 ${icon("close",14)}</button>` : ""}
  <span class="grow"></span><span id="watchState" class="row ${interrupted ? "paused" : ""}" title="前台每 1.2 秒检查一次事项进展">${interrupted ? "更新暂停" : "自动更新"}</span></h3><ol id="activity" aria-live="polite"></ol></section>`;
}
function detail(position = null) {
  const r = current(), mem = memory();
  const noun = mem ? "记忆" : "事项";
  $("#recordTools").innerHTML = r ? tool("edit","edit","编辑"+noun) + tool("delete","trash","删除"+noun) : "";
  $(".trail").textContent = r && !mem ? num(r) : "";
  document.body.classList.toggle("noProject", !project());
  placeActions();
  if (!r) {
    $("#reader").innerHTML = project()
      ? empty(state.search ? "没有匹配的记录" : memory() ? "暂无记忆" : "暂无事项",
          state.search ? "换个关键词试试" : memory() ? "Agent 保存的记忆会显示在这里" : "Agent 上报的进展会显示在这里")
      : empty("暂无项目", "从右上角查看接入教程，让 Agent 初始化第一个项目。");
    return;
  }
  const contents = mem ? `<p class="note">${esc(memoryText(r))}</p>` : itemContent(r);
  $("#reader").innerHTML =
    `<article class="${isTeam(r) ? "teamView" : ""}"><h1>${esc(r.title)}</h1>${contents}</article>`;
  $("#reader").scrollTop = 0;
  if (!mem) fillActivity(r, position);
}
function draw() {
  header();
  list();
  detail();
}
function reset() {
  state.fold.clear();
  state.filter = "all";
  state.id = "";
  state.search = "";
  $("#search").hidden = true;
  $("#list").scrollTop = 0;
}
async function load(pid = state.pid) {
  const nonce = ++request;
  config ??= await api("guide");
  const projects = await api("projects");
  if (nonce !== request) return;
  if (!projects.some((p) => p.id === pid)) pid = projects[0]?.id || "";
  const snapshot = pid ? await api("snapshot", { pid }) : { rows: [], revision: 0 };
  if (nonce !== request) return;
  if (state.pid !== pid) {
    reset();
    state.last = {};
  }
  Object.assign(state, { pid, projects, ...snapshot });
  draw();
}

let polling = false,
  interrupted = false;
function canWatch() {
  return !modal.open && !document.hidden && menu.hidden;
}
async function watch() {
  if (polling || !canWatch()) return;
  const id = request,
    pid = state.pid;
  const valid = () => id === request && pid === state.pid && canWatch();
  polling = true;
  try {
    const projects = await api("projects");
    if (!valid()) return;
    if (JSON.stringify(projects) !== JSON.stringify(state.projects)) {
      if (!pid || !projects.some((p) => p.id === pid)) {
        await load();
        return;
      }
      state.projects = projects;
      header();
    }
    if (!pid) return;
    const revision = await api("watch");
    if (!valid()) return;
    if (interrupted) {
      notice("已恢复自动更新");
      interrupted = false;
      if ($("#watchState")) {
        $("#watchState").textContent = "自动更新";
        $("#watchState").classList.remove("paused");
      }
    }
    if (revision === state.revision) return;
    const next = await api("snapshot");
    if (!valid()) return;
    const prev = current(),
      reader = scrollArea();
    const position = {
      top: reader.scrollTop,
      follow: reader.scrollHeight - reader.scrollTop - reader.clientHeight < 48,
    };
    Object.assign(state, next);
    header();
    list();
    const same = prev?.id === current()?.id;
    position.changed = prev?.version !== current()?.version;
    if (!same || position.changed) detail(same ? position : null);
  } catch (e) {
    if (valid() && !interrupted) {
      interrupted = true;
      if ($("#watchState")) {
        $("#watchState").textContent = "更新暂停";
        $("#watchState").classList.add("paused");
      }
      notice("自动更新暂停 · " + e.message);
    }
  } finally {
    polling = false;
  }
}
setInterval(watch, 1200);
document.addEventListener("visibilitychange", watch);
modal.addEventListener("close", watch);
function popup(btn, content) {
  menu.innerHTML = content;
  menu.hidden = false;
  const rect = btn.getBoundingClientRect();
  const left = Math.max(8, Math.min(innerWidth - menu.offsetWidth - 9, rect.left));
  const top = Math.max(8, Math.min(innerHeight - menu.offsetHeight - 9, rect.bottom + 6));
  menu.style.left = left + "px";
  menu.style.top = top + "px";
}
const option = (action, label, val = "", sym = "", yes = false) =>
  `<button data-a="${action}" data-v="${esc(val)}" >${sym ? icon(sym) : ""}<span class="cut grow">${esc(label)}</span>${yes ? icon("check") : ""}</button>`;
function search(open) {
  const el = $("#search");
  el.hidden = !open;
  if (open) {
    el.innerHTML = `<div class="row">${icon("search")}<input type="search" aria-label="搜索" placeholder="搜索${memory() ? "记忆" : "事项"}…" value="${esc(state.search)}">${tool("clear", "close", "关闭搜索")}</div>`;
    const field = el.querySelector("input");
    field.focus();
    field.oninput = () => {
      state.search = field.value;
      list();
      detail();
    };
  } else {
    state.search = "";
    list();
    detail();
  }
}
function select(id) {
  state.id = id;
  list();
  detail();
  document.body.classList.add("reading");
  $("#list .selected")?.scrollIntoView({ block: "nearest" });
}
function setupSplit() {
  const handle = $("#split");
  function resize(w) {
    const value = Math.round(Math.max(320, Math.min(w, innerWidth * 0.48, 640)));
    handle.setAttribute("aria-valuenow", value);
    document.body.style.setProperty("--rail", value + "px");
  }
  handle.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    handle.setPointerCapture(e.pointerId);
    document.body.classList.add("sizing");
    e.preventDefault();
  });
  handle.addEventListener("pointermove", (e) => {
    if (handle.hasPointerCapture(e.pointerId)) resize(innerWidth - e.clientX);
  });
  handle.addEventListener("lostpointercapture", () => document.body.classList.remove("sizing"));
  handle.addEventListener("dblclick", () => document.body.style.removeProperty("--rail"));
  handle.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      resize($("#workspace").offsetWidth + (e.key === "ArrowLeft" ? 16 : -16));
    }
  });
  new ResizeObserver(() => {
    handle.setAttribute("aria-valuemax", Math.floor(Math.min(innerWidth * 0.48, 640)));
    handle.setAttribute("aria-valuenow", $("#workspace").offsetWidth);
  }).observe($("#workspace"));
}

const updateButton = $("#update");
let available, checking = false, installing = false, timerId;
function paintUpdate() {
  const label = installing ? "正在校验…" : available ? "立即更新" : checking ? "检查中…" : "检查更新";
  updateButton.disabled = installing || checking;
  updateButton.classList.toggle("available", !!available);
  updateButton.title = available ? "立即更新 · 请先暂停 MCP 服务" : label;
  updateButton.setAttribute("aria-label", label);
  updateButton.innerHTML = icon(available ? "import" : "update",17);
}
async function checkUpdates(manual = false) {
  if (checking || installing || demo || !window.pywebview?.api) return;
  checking = true;
  if (manual) paintUpdate();
  try {
    const result = await window.pywebview.api.check();
    if (!result.error) available = result.version;
    if (manual) notice(result.error || (available ? "已发现新版本" : "已是最新版本"));
  } catch {
    if (manual) notice("无法检查更新，请稍后重试");
  } finally { checking = false; paintUpdate(); }
}
function updater() {
  if (demo || timerId || !config || !window.pywebview?.api) return;
  updateButton.hidden = false;
  checkUpdates();
  timerId = setInterval(checkUpdates, 6 * 3600000);
}
window.addEventListener("pywebviewready", updater);

function recordDialog(op) {
  const remove = op === "remove_project", deleting = remove || op === "delete";
  const record = remove || op === "create" ? null : current();
  const target = project(), kind = state.kind, mem = memory();
  const noun = remove ? "项目" : mem ? "记忆" : "事项";
  const title = (deleting ? "删除" : record ? "编辑" : "新增") + noun;
  const name = remove ? target.name : record ? nameOf(record) : "";
  const controls = deleting
    ? `<p class="confirmName">${esc(name)}</p>${remove ? `<p class="projectPath">${esc(target.root)}</p>` : ""}<p class="explain">${remove
        ? "从列表移除项目并停止关联。代码和记录会保留，通过 MCP 重新初始化可恢复。"
        : "这条" + noun + "及其历史记录将永久删除，无法撤销。"}</p>`
    : `<label>标题<input name="title" required autocomplete="off" value="${esc(record?.title)}" placeholder="${noun}标题"></label>
       ${mem ? "" : `<label>状态<select name="status">${["todo","working","blocked","done",...(record?.status === "cancelled"?["cancelled"]:[])].map(key =>
         `<option value="${key}" ${key === itemState(record?.status || "todo") ? "selected" : ""}>${status[key]}</option>`).join("")}</select></label>`}
       <label>${mem ? "内容" : "进展"}<textarea rows="6" required name="${mem ? "content" : "progress"}" placeholder="${mem ? "写下需要记住的内容" : "记录当前进展"}">${esc(mem ? record && memoryText(record) : record?.progress)}</textarea></label>`;
  const submit = deleting ? "确认" + title : "保存" + noun;
  modal.innerHTML = `<form class="editor" aria-labelledby="modalHeading">
    <div class="row"><h2 class="grow" id="modalHeading">${title}</h2><button type="button" class="icon" data-a="close" title="取消" aria-label="取消">${icon("close",18)}</button></div>
    ${controls}
    <footer class="row"><span class="grow" role="alert"></span>
    <button class="icon submit ${deleting ? "danger" : ""}" type="submit" title="${submit}" aria-label="${submit}">${icon(deleting ? "trash" : "check",19)}</button></footer>
  </form>`;
  const form = modal.querySelector("form"), save = form.querySelector(".submit");
  modal.showModal();
  form.querySelector(deleting ? "[data-a=close]" : "input").focus();
  let pending = false;
  modal.oncancel = (e) => { if (pending) e.preventDefault(); };
  form.onkeydown = (e) => {
    if (!deleting && !e.isComposing && e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      form.requestSubmit();
    }
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (pending) return;
    pending = true;
    save.disabled = true;
    form.querySelector("[data-a=close]").disabled = true;
    const payload = {pid: target.id, kind};
    if (remove) payload.version = target.version;
    if (record) {
      Object.assign(payload, {id: record.id, version: record.version});
      if (mem) payload.original = [record.title, record.summary, record.body];
    }
    if (!deleting) payload.fields = Object.fromEntries(new FormData(form));
    let result;
    try {
      result = await api(op, payload);
    } catch (error) {
      form.querySelector("[role=alert]").textContent = error.message;
      pending = false;
      save.disabled = false;
      form.querySelector("[data-a=close]").disabled = false;
      return;
    }
    pending = false;
    modal.close();
    if (deleting) document.body.classList.remove("reading");
    else {
      reset();
      if (record?.archived || (record?.status === "cancelled" && payload.fields?.status === "cancelled")) state.filter = "archived";
      else if (mem && record && inactive(record)) state.filter = "past";
      state.id = result.id;
    }
    try {
      await load(target.id);
      if (!deleting) select(result.id);
      notice(remove ? "已移除项目，数据已保留" : deleting ? "已删除" + noun : "已保存" + noun);
    } catch (error) { notice(error.message); }
  };
}

async function transferProject(action) {
  const pid = state.pid;
  if (!window.pywebview?.api?.transfer) return notice("请从桌面应用导入或导出");
  const result = await window.pywebview.api.transfer(pid, action);
  if (result.error) return notice(result.error);
  if (result.message) {
    if (action === "import" && pid === state.pid) {
      reset();
      await load(pid);
    }
    notice(result.message);
  }
}

async function action(btn) {
  const { a, v } = btn.dataset;
  menu.hidden = true;
  switch (a) {
    case "update":
      if (!available) await checkUpdates(true);
      else if (!installing) {
        installing = true;
        paintUpdate();
        try {
          const err = await window.pywebview.api.install(available);
          if (err) notice(err);
        } catch { notice("更新未启动，请稍后重试"); }
        finally { installing = false; paintUpdate(); }
      }
      break;
    case "back":
      document.body.classList.remove("reading");
      break;
    case "create":
    case "edit":
    case "delete":
    case "remove_project":
      recordDialog(a);
      break;
    case "import":
    case "export":
      await transferProject(a);
      break;
    case "projects":
      popup(
        btn,
        `<div class="row projectActions"><small class="grow">切换项目</small>${tool("import","import","导入项目数据")}${tool("export","export","导出项目数据")}${tool("remove_project","trash","删除当前项目")}</div>` +
          state.projects
            .map(
              (p) =>
                `<button data-a="project" data-v="${esc(p.id)}" title="${esc(p.root)}"><span class="cut grow">${esc(p.name)}${state.projects.some((other) => other.id !== p.id && other.name === p.name) ? `<small class="cut">${esc(p.root)}</small>` : ""}</span>${p.id === state.pid ? icon("check") : ""}</button>`,
            )
            .join(""),
      );
      break;
    case "guide":
      modal.innerHTML = tool("close","close","关闭") + guide();
      modal.showModal();
      modal.scrollTop = 0;
      break;
    case "copyPrompt": {
      const node = modal.querySelector(".promptText");
      try {
        await navigator.clipboard.writeText(node.textContent);
        btn.innerHTML = icon("check");
        btn.title = "已复制";
        setTimeout(() => btn.innerHTML = icon("copy") + "复制提示词", 1800);
      } catch {
        const range = document.createRange();
        range.selectNodeContents(node);
        getSelection().removeAllRanges();
        getSelection().addRange(range);
        btn.title = "已选中，请手动复制"; btn.innerHTML = icon("check");
      }
      break;
    }
    case "project":
      await load(v);
      break;
    case "tab":
      if (state.kind !== v) {
        state.last[state.kind] = state.id;
        reset();
        state.kind = v;
        state.id = state.last[v] || "";
        draw();
        $("#list .selected")?.scrollIntoView({ block: "nearest" });
      }
      break;
    case "member":
      memberFilter = memberFilter === v ? "" : v;
      detail();
      break;
    case "select":
      select(v);
      break;
    case "fold":
      state.fold.has(v) ? state.fold.delete(v) : state.fold.add(v);
      list();
      break;
    case "close":
      modal.close();
      break;
    case "search":
      search($("#search").hidden);
      break;
    case "clear":
      search(false);
      break;
    case "filter":
      popup(
        btn,
        Object.entries({
          all: memory() ? "有效记忆" : "全部事项",
          ...(!memory() ? { open: "未结束" } : {}),
          past: memory() ? "已失效或被替代" : "已结束",
          archived: "已归档",
        })
          .map(([k, n]) => option("setFilter", n, k, "", state.filter === k))
          .join(""),
      );
      break;
    case "setFilter":
      reset();
      state.filter = v;
      draw();
      break;
  }
}
document.addEventListener("click", (e) => {
  const button = e.target.closest("[data-a]");
  if (button) action(button).catch((err) => notice(err.message));
  else if (!menu.contains(e.target)) menu.hidden = true;
  if (e.target === modal && !modal.querySelector(".submit:disabled")) modal.close();
});
document.addEventListener("keydown", (e) => {
  if (e.isComposing || modal.open || !project()) return;
  if (e.key === "Escape") {
    if (!menu.hidden) menu.hidden = true;
    else if (!$("#search").hidden) search(false);
    else document.body.classList.remove("reading");
    return;
  }
  if (e.target.matches("textarea,input,select")) return;
  if (e.key === "/" || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f")) {
    e.preventDefault();
    document.body.classList.remove("reading");
    search(true);
  }
  if (["ArrowDown", "ArrowUp"].includes(e.key)) {
    e.preventDefault();
    const rows = [...document.querySelectorAll(".entry")],
      i = rows.findIndex((x) => x.dataset.v === state.id);
    const target = rows[i + (e.key === "ArrowDown" ? 1 : -1)];
    if (target) select(target.dataset.v);
  }
});
addEventListener("resize", () => (menu.hidden = true));
setupSplit();
$('[data-a="guide"]').innerHTML = icon("guide",17);
paintUpdate();
$("#back").innerHTML = icon("left", 19);
$("#reader").innerHTML = empty("正在读取项目", "");
load().then(updater).catch((e) => {
  header();
  $("#reader").innerHTML = empty("读取失败", esc(e.message));
  notice(e.message);
});
