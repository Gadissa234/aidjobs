"use strict";
const $ = id => document.getElementById(id);
let DATA = {jobs: [], meta: {}};
const wide = window.matchMedia("(min-width: 640px)");
const syncFilters = () => { if (wide.matches) $("fbox").open = true; };
const SOURCE_LINKS = {"UN Careers": "https://careers.un.org", "ReliefWeb": "https://reliefweb.int", "UNvacancies": "https://unvacancies.org"};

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

function render(resetLimit) {
  if (resetLimit === true) page = 1;
  const q = $("q").value.trim().toLowerCase();
  const typ = $("typ").value, org = $("org").value, grp = $("grp").value, src = $("src").value;
  const loc = $("loc").value.trim().toLowerCase();
  const showExpired = $("expired").checked;
  const today = todayISO();
  const active = [typ, org, grp, src, loc, showExpired].filter(Boolean).length;
  $("fsum").textContent = active ? `Filters (${active} on)` : "Filters";

  let jobs = DATA.jobs.filter(j => {
    if (!showExpired && j.deadline && j.deadline < today) return false;
    if (typ && j.org_type !== typ) return false;
    if (org && j.organization !== org) return false;
    if (grp && j.level_group !== grp) return false;
    if (src && j.source !== src) return false;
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
      j.level && el("span", {class: "badge", text: j.level}), via);
    const deadlineEl = el("span", {class: cls, text: dl}, at && el("small", {text: at}));
    const row = el("div", {class: "row"}, badges, deadlineEl,
      el("a", {class: "apply", href: safeUrl(j.url), target: "_blank", rel: "noopener noreferrer", text: "View & apply →"}));
    list.append(el("article", {class: "job" + (ngo ? " ngo" : "")}, title, meta, row));
  });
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
  fillSelect($("grp"), DATA.jobs.map(j => j.level_group));
  fillSelect($("src"), DATA.jobs.map(j => j.source));
  ["q", "typ", "org", "grp", "src", "loc", "sort", "expired"].forEach(id => $(id).addEventListener("input", () => render(true)));
  syncFilters();
  wide.addEventListener("change", syncFilters);
  render();
}
init();
