/* Portfolio app: loads data/*.json, renders the tracker, filters, modal and skills charts. */
(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const state = { projects: [], search: "", language: "", status: "", source: "" };

  const ICONS = {
    github: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 .5a11.5 11.5 0 0 0-3.64 22.41c.58.1.79-.25.79-.56v-2c-3.2.7-3.88-1.37-3.88-1.37-.52-1.33-1.28-1.69-1.28-1.69-1.05-.71.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.7 1.26 3.36.96.1-.75.4-1.26.73-1.55-2.55-.29-5.24-1.28-5.24-5.68 0-1.26.45-2.28 1.19-3.09-.12-.29-.52-1.46.11-3.04 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.77 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.58.23 2.75.11 3.04.74.81 1.19 1.83 1.19 3.09 0 4.41-2.69 5.39-5.25 5.67.41.36.78 1.06.78 2.14v3.17c0 .31.21.67.8.56A11.5 11.5 0 0 0 12 .5Z"/></svg>',
    linkedin: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.45 20.45h-3.56v-5.57c0-1.33-.02-3.04-1.85-3.04-1.85 0-2.14 1.45-2.14 2.94v5.67H9.34V9h3.42v1.56h.05a3.75 3.75 0 0 1 3.37-1.85c3.6 0 4.27 2.37 4.27 5.46v6.28ZM5.34 7.43a2.06 2.06 0 1 1 0-4.13 2.06 2.06 0 0 1 0 4.13ZM7.12 20.45H3.56V9h3.56v11.45ZM22.22 0H1.77C.79 0 0 .77 0 1.73v20.54C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 1.78-1.73V1.73C24 .77 23.2 0 22.22 0Z"/></svg>',
    email: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5.5A2.5 2.5 0 0 1 4.5 3h15A2.5 2.5 0 0 1 22 5.5v13a2.5 2.5 0 0 1-2.5 2.5h-15A2.5 2.5 0 0 1 2 18.5v-13Zm2.3-.5 7.7 6.2L19.7 5H4.3ZM20 6.6l-7.4 6a1 1 0 0 1-1.2 0L4 6.6v11.9c0 .28.22.5.5.5h15a.5.5 0 0 0 .5-.5V6.6Z"/></svg>',
    external: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 3h7v7h-2V6.41l-9.29 9.3-1.42-1.42L17.59 5H14V3ZM5 5h6v2H7v10h10v-4h2v6H5V5Z"/></svg>',
  };

  /* ---------- helpers ---------- */
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const slug = (s) => s.toLowerCase().replace(/\s+/g, "-");
  const fmtDate = (iso) => {
    if (!iso) return "";
    const d = new Date(iso);
    return isNaN(d) ? iso : d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
  };
  const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "");

  /** Tiny, safe Markdown renderer for synced notes (escape first, then format). */
  function renderMarkdown(md) {
    const inline = (t) =>
      esc(t)
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>")
        .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    const out = [];
    let list = null;
    for (const raw of md.split(/\r?\n/)) {
      const line = raw.trim();
      const item = line.match(/^[-*+]\s+(.*)$/) || line.match(/^\d+\.\s+(.*)$/);
      if (item) { (list ||= []).push(`<li>${inline(item[1])}</li>`); continue; }
      if (list) { out.push(`<ul>${list.join("")}</ul>`); list = null; }
      if (!line) continue;
      const h = line.match(/^#{3,6}\s+(.*)$/);
      out.push(h ? `<p><strong>${inline(h[1])}</strong></p>` : `<p>${inline(line)}</p>`);
    }
    if (list) out.push(`<ul>${list.join("")}</ul>`);
    return out.join("");
  }

  function projectLanguages(p) {
    const names = Object.keys(p.languages || {});
    if (names.length) return names.sort((a, b) => p.languages[b] - p.languages[a]);
    return p.primary_language ? [p.primary_language] : [];
  }

  /* ---------- tooltip (chart hover layer) ---------- */
  const tip = $("#tooltip");
  function bindTooltip(el, text) {
    el.addEventListener("mousemove", (e) => {
      tip.textContent = text;
      tip.hidden = false;
      const x = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
      tip.style.left = `${x}px`;
      tip.style.top = `${e.clientY + 14}px`;
    });
    el.addEventListener("mouseleave", () => (tip.hidden = true));
    el.setAttribute("aria-label", text);
  }

  /* ---------- profile ---------- */
  function renderProfile(profile) {
    $("#name").textContent = profile.name || "Papa Ndiaye";
    $("#role").textContent = profile.role || "";
    $("#school").textContent = profile.school || "";
    $("#bio").textContent = profile.bio || "";
    document.title = `${profile.name || "Portfolio"} | Portfolio`;

    const links = profile.links || {};
    const btns = [];
    if (safeUrl(links.github)) btns.push(`<a class="btn primary" href="${esc(links.github)}" target="_blank" rel="noopener">${ICONS.github}GitHub</a>`);
    if (safeUrl(links.linkedin)) btns.push(`<a class="btn" href="${esc(links.linkedin)}" target="_blank" rel="noopener">${ICONS.linkedin}LinkedIn</a>`);
    if (links.email) btns.push(`<a class="btn" href="mailto:${esc(links.email)}">${ICONS.email}Email</a>`);
    $("#links").innerHTML = btns.join("");
    $("#contact-links").innerHTML = btns.join("");
  }

  function renderHeroStats(projects) {
    const langs = new Set(projects.flatMap(projectLanguages));
    const active = projects.filter((p) => p.status === "In Progress").length;
    const stats = [
      [projects.length, "projects"],
      [langs.size, "languages"],
      [active, "in progress"],
      [projects.filter((p) => p.sources.includes("Obsidian")).length, "with dev notes"],
    ];
    $("#hero-stats").innerHTML = stats.map(([n, l]) => `<div class="stat"><b>${n}</b><span>${l}</span></div>`).join("");
  }

  /* ---------- filters ---------- */
  function populateLanguageFilter(projects) {
    const counts = {};
    projects.forEach((p) => projectLanguages(p).forEach((l) => (counts[l] = (counts[l] || 0) + 1)));
    const sel = $("#filter-language");
    Object.keys(counts)
      .sort((a, b) => counts[b] - counts[a] || a.localeCompare(b))
      .forEach((l) => sel.insertAdjacentHTML("beforeend", `<option value="${esc(l)}">${esc(l)} (${counts[l]})</option>`));
  }

  function matches(p) {
    if (state.language && !projectLanguages(p).includes(state.language) && !(p.stack || []).includes(state.language)) return false;
    if (state.status && p.status !== state.status) return false;
    if (state.source && !p.sources.includes(state.source)) return false;
    if (state.search) {
      const hay = [p.title, p.repo, p.summary, p.notes, ...(p.stack || []), ...(p.topics || []), ...projectLanguages(p)].join(" ").toLowerCase();
      return state.search.split(/\s+/).every((w) => hay.includes(w));
    }
    return true;
  }

  /* ---------- project grid ---------- */
  function cardHTML(p, i) {
    const lang = p.primary_language || projectLanguages(p)[0];
    const srcs = p.sources.map((s) => `<span class="src ${s === "Obsidian" ? "ob" : ""}">${esc(s)}</span>`).join("");
    return `
      <button class="card ${p.notes ? "notes" : ""}" data-index="${i}" type="button">
        <div class="card-top">
          <span class="badge s-${slug(p.status)}">${esc(p.status)}</span>
          <span class="source-tags">${srcs}</span>
        </div>
        <h3>${esc(p.title)}</h3>
        <p>${esc(p.summary)}</p>
        <div class="card-meta">
          ${lang ? `<span class="lang-dot">${esc(lang)}</span>` : ""}
          ${p.updated ? `<span>Updated ${esc(fmtDate(p.updated))}</span>` : ""}
          ${p.stars ? `<span>&#9733; ${p.stars}</span>` : ""}
        </div>
      </button>`;
  }

  function renderGrid() {
    const visible = state.projects.map((p, i) => [p, i]).filter(([p]) => matches(p));
    $("#project-grid").innerHTML = visible.map(([p, i]) => cardHTML(p, i)).join("");
    $("#empty").hidden = visible.length > 0;
    $("#result-count").textContent = `Showing ${visible.length} of ${state.projects.length} projects`;
  }

  /* ---------- modal ---------- */
  const modal = $("#modal");
  function openModal(p) {
    const langs = projectLanguages(p);
    const total = Object.values(p.languages || {}).reduce((a, b) => a + b, 0);
    const langChips = langs
      .map((l) => {
        const pct = total && p.languages[l] ? ` ${Math.max(1, Math.round((p.languages[l] / total) * 100))}%` : "";
        return `<span class="chip lang">${esc(l)}${pct}</span>`;
      })
      .join("");
    const stackChips = (p.stack || []).filter((s) => !langs.includes(s)).map((s) => `<span class="chip">${esc(s)}</span>`).join("");

    const meta = [
      ["Status", p.status],
      ["Source", p.sources.join(" + ")],
      p.updated && ["Last updated", fmtDate(p.updated)],
      p.repo && ["Stars / forks", `${p.stars} / ${p.forks}`],
    ].filter(Boolean);

    const actions = [];
    if (safeUrl(p.repo_url)) actions.push(`<a class="btn primary" href="${esc(p.repo_url)}" target="_blank" rel="noopener">${ICONS.github}View repo</a>`);
    if (safeUrl(p.demo_url)) actions.push(`<a class="btn" href="${esc(p.demo_url)}" target="_blank" rel="noopener">${ICONS.external}Live demo</a>`);

    $("#modal-body").innerHTML = `
      <div class="modal-head">
        <span class="badge s-${slug(p.status)}">${esc(p.status)}</span>
        ${p.sources.map((s) => `<span class="src ${s === "Obsidian" ? "ob" : ""}">${esc(s)}</span>`).join("")}
      </div>
      <h2 id="modal-title">${esc(p.title)}</h2>
      ${p.repo && p.repo !== p.title ? `<p class="muted small">${esc(p.repo)}</p>` : ""}
      <p class="modal-summary">${esc(p.summary)}</p>
      ${langChips || stackChips ? `<div class="modal-section"><h4>Tech stack</h4><div class="chips">${langChips}${stackChips}</div></div>` : ""}
      ${p.notes ? `<div class="modal-section"><h4>Dev notes</h4><div class="notes-body">${renderMarkdown(p.notes)}</div></div>` : ""}
      <div class="modal-section"><h4>Details</h4><div class="meta-grid">${meta.map(([k, v]) => `<div><b>${esc(v)}</b><span>${esc(k)}</span></div>`).join("")}</div></div>
      ${actions.length ? `<div class="modal-actions">${actions.join("")}</div>` : ""}`;
    modal.showModal();
    $("#modal-body").scrollTop = 0;
  }

  /* ---------- skills & activity ---------- */
  function renderSkills(projects) {
    // Language share by bytes of code (falls back to 1 per project when no byte counts exist).
    const bytes = {};
    projects.forEach((p) => {
      const entries = Object.entries(p.languages || {});
      if (entries.length) entries.forEach(([l, b]) => (bytes[l] = (bytes[l] || 0) + b));
      else if (p.primary_language) bytes[p.primary_language] = (bytes[p.primary_language] || 0) + 1;
    });
    const total = Object.values(bytes).reduce((a, b) => a + b, 0) || 1;
    const sorted = Object.entries(bytes).sort((a, b) => b[1] - a[1]);
    const top = sorted.slice(0, 7);
    const rest = sorted.slice(7).reduce((a, [, b]) => a + b, 0);
    if (rest) top.push(["Other", rest]);
    const max = top.length ? top[0][1] : 1;
    const repoCount = (l) => projects.filter((p) => projectLanguages(p).includes(l)).length;

    const chart = $("#lang-chart");
    chart.innerHTML = top
      .map(([l, b]) => {
        const pct = (b / total) * 100;
        return `<div class="hbar" data-lang="${esc(l)}" data-pct="${pct.toFixed(1)}">
          <span class="label">${esc(l)}</span>
          <div class="track"><div class="fill" style="width:0"></div></div>
          <span class="val">${pct < 1 ? "<1" : Math.round(pct)}%</span>
        </div>`;
      })
      .join("");
    chart.querySelectorAll(".hbar").forEach((row, i) => {
      const [l, b] = top[i];
      const n = l === "Other" ? sorted.length - 7 : repoCount(l);
      bindTooltip(row, `${l}: ${row.dataset.pct}% of code, ${(b / 1024).toFixed(1)} KB, ${n} ${l === "Other" ? "languages" : n === 1 ? "project" : "projects"}`);
      requestAnimationFrame(() => (row.querySelector(".fill").style.width = `${(b / max) * 100}%`));
    });

    // Status tiles
    const statuses = ["In Progress", "Completed", "Archived"];
    $("#status-tiles").innerHTML = statuses
      .map((s) => `<button type="button" class="tile" data-status="${s}" style="cursor:pointer;color:inherit;font:inherit;text-align:left"><b>${projects.filter((p) => p.status === s).length}</b><span>${s}</span></button>`)
      .join("");
    $("#status-tiles").querySelectorAll(".tile").forEach((t) =>
      t.addEventListener("click", () => {
        $("#filter-status").value = state.status = t.dataset.status;
        renderGrid();
        $("#projects").scrollIntoView();
      })
    );

    // Frameworks & tools: stack entries that aren't languages, plus GitHub topics.
    const langSet = new Set(Object.keys(bytes));
    const tools = {};
    projects.forEach((p) => (p.stack || []).filter((s) => !langSet.has(s)).forEach((s) => (tools[s] = (tools[s] || 0) + 1)));
    const toolList = Object.keys(tools).sort((a, b) => tools[b] - tools[a] || a.localeCompare(b));
    $("#stack-chips").innerHTML = toolList.length
      ? toolList.map((t) => `<span class="chip">${esc(t)}</span>`).join("")
      : '<span class="muted small">Add a <code>stack:</code> list to an Obsidian project note to show frameworks here.</span>';

    // Activity: projects by year last updated
    const years = {};
    projects.forEach((p) => {
      const y = (p.updated || "").slice(0, 4);
      if (/^\d{4}$/.test(y)) years[y] = (years[y] || 0) + 1;
    });
    const ys = Object.keys(years).sort();
    if (ys.length) {
      const all = [];
      for (let y = +ys[0]; y <= +ys[ys.length - 1]; y++) all.push(String(y));
      const ymax = Math.max(...Object.values(years));
      const yc = $("#year-chart");
      yc.innerHTML = all
        .map((y) => `<div class="vbar"><span class="val">${years[y] || 0}</span><div class="fill" style="height:0"></div></div>`)
        .join("");
      yc.insertAdjacentHTML("afterend", `<div class="vbar-labels">${all.map((y) => `<span>${y}</span>`).join("")}</div>`);
      yc.querySelectorAll(".vbar").forEach((bar, i) => {
        const n = years[all[i]] || 0;
        const names = projects.filter((p) => (p.updated || "").startsWith(all[i])).map((p) => p.title);
        bindTooltip(bar, `${all[i]}: ${n} ${n === 1 ? "project" : "projects"}${names.length ? " (" + names.slice(0, 4).join(", ") + (names.length > 4 ? ", ..." : "") + ")" : ""}`);
        requestAnimationFrame(() => (bar.querySelector(".fill").style.height = `${(n / ymax) * 80}%`));
      });
    }
  }

  /* ---------- starfield ---------- */
  function starfield() {
    const canvas = $("#starfield");
    const ctx = canvas.getContext("2d");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let stars = [];
    let w, h, dpr;
    function resize() {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas.width = innerWidth * dpr;
      h = canvas.height = innerHeight * dpr;
      const count = Math.round((innerWidth * innerHeight) / 2600);
      stars = Array.from({ length: count }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        r: (Math.random() ** 3 * 1.6 + 0.3) * dpr,
        a: Math.random() * Math.PI * 2,
        s: 0.004 + Math.random() * 0.018,
        v: (0.02 + Math.random() * 0.08) * dpr,
        hue: Math.random() < 0.15 ? (Math.random() < 0.5 ? 190 : 265) : 0,
      }));
    }
    function draw() {
      ctx.clearRect(0, 0, w, h);
      for (const s of stars) {
        s.a += s.s;
        if (!reduce) { s.y -= s.v; if (s.y < -2) { s.y = h + 2; s.x = Math.random() * w; } }
        const alpha = 0.35 + 0.65 * Math.abs(Math.sin(s.a));
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
        ctx.fillStyle = s.hue ? `hsla(${s.hue},100%,80%,${alpha})` : `rgba(255,255,255,${alpha})`;
        ctx.fill();
      }
      if (!reduce) requestAnimationFrame(draw);
    }
    resize();
    draw();
    addEventListener("resize", () => { resize(); if (reduce) draw(); });
  }

  /* ---------- wiring ---------- */
  function bindEvents() {
    let t;
    $("#search").addEventListener("input", (e) => {
      clearTimeout(t);
      t = setTimeout(() => { state.search = e.target.value.trim().toLowerCase(); renderGrid(); }, 120);
    });
    $("#filter-language").addEventListener("change", (e) => { state.language = e.target.value; renderGrid(); });
    $("#filter-status").addEventListener("change", (e) => { state.status = e.target.value; renderGrid(); });
    $("#filter-source").addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      state.source = b.dataset.source;
      $("#filter-source").querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
      renderGrid();
    });
    $("#project-grid").addEventListener("click", (e) => {
      const card = e.target.closest(".card");
      if (card) openModal(state.projects[+card.dataset.index]);
    });
    $("#modal-close").addEventListener("click", () => modal.close());
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.close(); });
  }

  async function load() {
    $("#year").textContent = new Date().getFullYear();
    starfield();
    bindEvents();
    try {
      const [data, profile] = await Promise.all([
        fetch("data/projects.json", { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }),
        fetch("data/profile.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : {})).catch(() => ({})),
      ]);
      state.projects = data.projects || [];
      renderProfile(profile);
      renderHeroStats(state.projects);
      populateLanguageFilter(state.projects);
      renderGrid();
      renderSkills(state.projects);
      if (data.generated_at) $("#sync-info").textContent = `Last synced ${fmtDate(data.generated_at)}`;
    } catch (err) {
      console.error(err);
      $("#project-grid").innerHTML = "";
      $("#empty").hidden = false;
      $("#empty").innerHTML = location.protocol === "file:"
        ? "Can't load data from a file:// page. Run <code>python -m http.server</code> in this folder and open http://localhost:8000."
        : "Couldn't load data/projects.json. Run <code>python sync_data.py</code> and refresh.";
    }
  }

  load();
})();
