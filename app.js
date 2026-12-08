"use strict";
const $ = id => document.getElementById(id);
let DATA = {jobs: [], meta: {}};
const wide = window.matchMedia("(min-width: 640px)");
const syncFilters = () => { if (wide.matches) $("fbox").open = true; };
const SOURCE_LINKS = {"UN Careers": "https://careers.un.org", "ReliefWeb": "https://reliefweb.int", "UNvacancies": "https://unvacancies.org"};

// Saved jobs live only in this browser (localStorage); nothing is sent anywhere.
const SAVE_KEY = "aidjobhub.saved";
const SNAP_FIELDS = ["id", "title", "organization", "location", "url", "deadline", "deadline_time", "source", "org_type", "level", "level_group", "category", "contract_type"];
function loadSaved() {
  try {
    const v = JSON.parse(localStorage.getItem(SAVE_KEY) || "[]");
    return Array.isArray(v) ? v.filter(x => x && typeof x.id === "string" && typeof x.title === "string").slice(0, 200) : [];
  } catch { return []; }
}
let saved = loadSaved();
const isSaved = id => saved.some(s => s.id === id);
function toggleSaved(j) {
  if (isSaved(j.id)) saved = saved.filter(s => s.id !== j.id);
  else {
    const snap = {};
    SNAP_FIELDS.forEach(k => { if (typeof j[k] === "string") snap[k] = j[k]; });
    saved = [snap, ...saved].slice(0, 200);
  }
  try { localStorage.setItem(SAVE_KEY, JSON.stringify(saved)); } catch {}
  $("savedn").textContent = String(saved.length);
}

const safeUrl = u => { try { const x = new URL(u); return (x.protocol === "https:" || x.protocol === "http:") ? x.href : "#"; } catch { return "#"; } };
const todayISO = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset()*60000).toISOString().slice(0,10); };
const daysBetween = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 86400000);

function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "text") e.textContent = v; else e.setAttribute(k, v);
  }
  kids.forEach(k => k && e.append(k));
  return e;
}

function fillSelect(sel, values) {
  [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b))
    .forEach(v => sel.append(el("option", {value: v, text: v})));
}

let page = 1;
const PAGE = 20;

const STAFF_GROUPS = ["Professional & Director", "General Service", "National Officer", "Field Service", "Staff / Other"];
const isStaff = j => (j.contract_type || (STAFF_GROUPS.includes(j.level_group) ? "Staff" : "")) === "Staff";
const FIELDS = {q: "q", typ: "type", org: "org", grp: "level", fld: "field", loc: "place", sort: "sort"};
// Filters live in the part after # so they make a shareable link and are never sent to the server.
function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  for (const [id, key] of Object.entries(FIELDS)) {
    const v = p.get(key);
    if (v == null) continue;
    const e = $(id);
    if (e.tagName === "SELECT") { if ([...e.options].some(o => o.value === v)) e.value = v; }
    else e.value = v.slice(0, 100);
  }
  // links made while there was a separate contract-type filter: #contract=Staff|Consultant|Internship|Volunteer
  const old = p.get("contract");
  if (old && !p.get("level")) {
    const v = old === "Staff" ? "__staff" : old;
    if ([...$("grp").options].some(o => o.value === v)) $("grp").value = v;
  }
  $("expired").checked = p.get("expired") === "1";
  $("savedonly").checked = p.get("saved") === "1";
  const n = parseInt(p.get("page"), 10);
  page = n > 0 ? n : 1;
}
function writeHash() {
  const p = new URLSearchParams();
  for (const [id, key] of Object.entries(FIELDS)) {
    const v = $(id).value.trim();
    if (v && !(id === "sort" && v === "all")) p.set(key, v);
  }
  if ($("expired").checked) p.set("expired", "1");
  if ($("savedonly").checked) p.set("saved", "1");
  if (page > 1) p.set("page", String(page));
  const h = p.toString();
  history.replaceState(null, "", h ? "#" + h : location.pathname + location.search);
}

function render(resetLimit) {
  if (resetLimit === true) page = 1;
  const q = $("q").value.trim().toLowerCase();
  const typ = $("typ").value, org = $("org").value, grp = $("grp").value, fld = $("fld").value;
  const loc = $("loc").value.trim().toLowerCase();
  const showExpired = $("expired").checked;
  const savedOnly = $("savedonly").checked;
  const today = todayISO();
  const active = [typ, org, grp, fld, loc, showExpired, savedOnly].filter(Boolean).length;
  $("fsum").textContent = active ? `Filters (${active} on)` : "Filters";

  const byId = new Map(DATA.jobs.map(j => [j.id, j]));
  const pool = savedOnly ? saved.map(s => byId.get(s.id) || {...s, gone: true}) : DATA.jobs;
  let jobs = pool.filter(j => {
    if (!showExpired && !savedOnly && j.deadline && j.deadline < today) return false;
    if (typ && j.org_type !== typ) return false;
    if (org && j.organization !== org) return false;
    if (grp === "__staff") { if (!isStaff(j)) return false; }
    else if (grp && j.level_group !== grp) return false;
    if (fld && j.field !== fld) return false;
    if (loc && !(j.location || "").toLowerCase().includes(loc)) return false;
    if (q) {
      const hay = [j.title, j.organization, j.location, j.category, j.level].join(" ").toLowerCase();
      if (!q.split(/\s+/).every(w => hay.includes(w))) return false;
    }
    return true;
  });

  const sort = $("sort").value;
  jobs.sort((a, b) => {
    if (sort === "posted") return (b.posted || "").localeCompare(a.posted || "");
    return (a.deadline || "9999").localeCompare(b.deadline || "9999");
  });

  $("count").textContent = `${jobs.length} vacanc${jobs.length === 1 ? "y" : "ies"}`;
  const list = $("list");
  list.replaceChildren();
  const pages = Math.max(1, Math.ceil(jobs.length / PAGE));
  if (page > pages) page = pages;
  jobs.slice((page - 1) * PAGE, page * PAGE).forEach(j => {
    let dl = "No deadline listed", cls = "deadline", at = "";
    if (j.deadline) {
      const n = daysBetween(today, j.deadline);
      if (n < 0) { dl = `Closed ${j.deadline}`; cls += " past"; }
      else if (n === 0) { dl = "Closes today"; cls += " soon"; }
      else { dl = `Closes ${j.deadline} (${n} day${n === 1 ? "" : "s"} left)`; if (n <= 3) cls += " soon"; }
      if (j.deadline_time && n >= 0) at = "at " + j.deadline_time;
    }
    const ngo = j.org_type === "NGO / other";
    const meta = el("div", {class: "meta"},
      j.organization && el("span", {class: "org", text: j.organization}),
      j.location && el("span", {text: "📍 " + j.location}),
      j.category && el("span", {text: j.category}));
    const title = el("h2", {}, el("a", {href: safeUrl(j.url), target: "_blank", rel: "noopener noreferrer", text: j.title}));
    const srcUrl = SOURCE_LINKS[j.source];
    const via = srcUrl
      ? el("a", {class: "via", href: srcUrl, target: "_blank", rel: "noopener noreferrer", text: "via " + j.source})
      : el("span", {class: "via", text: "via " + j.source});
    const badges = el("span", {class: "tags"},
      el("span", {class: "badge" + (ngo ? " ngo" : ""), text: ngo ? "NGO / other" : "UN system"}),
      j.contract_type && j.contract_type !== "Staff" && j.contract_type !== "Not stated" && el("span", {class: "badge", text: j.contract_type}),
      j.level && el("span", {class: "badge", text: j.level}), via);
    const deadlineEl = el("span", {class: cls, text: dl}, at && el("small", {text: at}));
    const sbtn = el("button", {type: "button", class: "save", "aria-label": "Save job: " + j.title});
    const paintSave = () => {
      const on = isSaved(j.id);
      sbtn.classList.toggle("on", on);
      sbtn.setAttribute("aria-pressed", String(on));
      sbtn.textContent = on ? "★ Saved" : "☆ Save";
    };
    paintSave();
    sbtn.addEventListener("click", () => { toggleSaved(j); if ($("savedonly").checked) render(); else paintSave(); });
    const row = el("div", {class: "row"}, badges, deadlineEl,
      el("span", {class: "actions"}, sbtn,
        el("a", {class: "apply", href: safeUrl(j.url), target: "_blank", rel: "noopener noreferrer", text: "View & apply →"})));
    list.append(el("article", {class: "job" + (ngo ? " ngo" : "")}, title, meta,
      j.gone && el("div", {class: "gone", text: "No longer in the list. It may be closed, so check the original posting."}), row));
  });
  if (savedOnly && !jobs.length) {
    list.append(el("p", {class: "banner", text: saved.length
      ? "None of your saved jobs match these filters."
      : "You have not saved any jobs yet. Use \"☆ Save\" on a job card. Saved jobs stay in this browser only."}));
  }
  if (pages > 1) {
    const go = n => () => { page = n; render(); $("count").scrollIntoView({block: "start"}); };
    const prev = el("button", {type: "button", class: "more", text: "← Previous"});
    const next = el("button", {type: "button", class: "more", text: "Next →"});
    prev.disabled = page === 1; next.disabled = page === pages;
    prev.addEventListener("click", go(page - 1)); next.addEventListener("click", go(page + 1));
    const from = (page - 1) * PAGE + 1, to = Math.min(page * PAGE, jobs.length);
    list.append(el("div", {class: "morebar"}, prev,
      el("span", {class: "count", text: `Page ${page} of ${pages} (${from}–${to} of ${jobs.length})`}), next));
  }
  writeHash();
}

async function init() {
  try {
    const res = await fetch("jobs.json", {cache: "no-store"});
    if (!res.ok) throw new Error(res.status);
    DATA = await res.json();
  } catch (e) {
    $("banners").append(el("div", {class: "banner warn", text: "jobs.json not found. Run `python fetch_jobs.py`, then serve this folder over http (for example `python -m http.server`), because browsers block file:// loading."}));
    return;
  }
  const m = DATA.meta || {};
  if (m.generated_at) {
    const when = new Date(m.generated_at);
    if (Date.now() - when.getTime() > 3 * 86400000)
      $("banners").append(el("div", {class: "banner warn", text: "This data is more than 3 days old. The automatic update may have stopped."}));
  }
  Object.entries(m.sources || {}).forEach(([name, s]) => {
    if (s.ok === false) $("banners").append(el("div", {class: "banner warn", text: `${name} could not be refreshed on the last run; showing its previous listings.`}));
  });
  fillSelect($("typ"), DATA.jobs.map(j => j.org_type));
  fillSelect($("org"), DATA.jobs.map(j => j.organization));
  fillSelect($("grp"), DATA.jobs.map(j => j.level_group).filter(g => g !== "Staff / Other"));
  // fields in a fixed order, "Other" last; only those that have jobs
  const FIELD_ORDER = ["Programme & project management", "Health & nutrition", "Humanitarian & human rights", "Logistics & supply chain", "Finance & audit", "Administration & HR", "Legal, political & security", "Environment & climate", "Economics & development", "IT & data", "Communications & languages", "Engineering & facilities", "Education", "Other"];
  const have = new Set(DATA.jobs.map(j => j.field));
  FIELD_ORDER.filter(f => have.has(f)).forEach(f => $("fld").append(el("option", {value: f, text: f})));
  const srcEl = $("srcs");
  if (srcEl) {
    const parts = [];
    Object.entries(m.sources || {}).forEach(([name, s]) => {
      if (s.ok === null && !s.updated) return;
      const link = SOURCE_LINKS[name]
        ? el("a", {href: SOURCE_LINKS[name], target: "_blank", rel: "noopener noreferrer", text: name})
        : el("span", {text: name});
      const bits = [link];
      if (s.updated) bits.push(" (updated " + new Date(s.updated).toLocaleString(undefined, {dateStyle: "medium", timeStyle: "short"}) + (s.ok === false ? "; last refresh failed" : "") + ")");
      parts.push(el("span", {}, ...bits));
    });
    if (parts.length) {
      srcEl.replaceChildren();
      parts.forEach((p, i) => { if (i) srcEl.append(", "); srcEl.append(p); });
    }
  }
  ["q", "typ", "org", "grp", "fld", "loc", "sort", "expired", "savedonly"].forEach(id => $(id).addEventListener("input", () => render(true)));
  $("savedn").textContent = String(saved.length);
  readHash();
  window.addEventListener("hashchange", () => { readHash(); render(); });
  syncFilters();
  wide.addEventListener("change", syncFilters);
  render();
}
init();
