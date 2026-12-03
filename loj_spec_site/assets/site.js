(() => {
  const index = JSON.parse(document.getElementById("search-index").textContent);
  const q = document.getElementById("q");
  const results = document.getElementById("results");
  const toc = document.getElementById("toc");
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // ---- search
  let sel = -1;
  let openedBySearch = false;  // the drawer was opened to show results, not by the menu button
  function search(term) {
    const t = term.trim();
    if (!t) {
      results.hidden = true; toc.hidden = false;
      if (openedBySearch && isOpen()) setNav(false);
      openedBySearch = false;
      return;
    }
    const tl = t.toLowerCase();
    const hits = [];
    for (const e of index) {
      let score = 0;
      if (e.id && e.id.toLowerCase() === tl) score = 100;
      else if (e.id && e.id.toLowerCase().startsWith(tl)) score = 60;
      else if (e.t.toLowerCase().includes(tl)) score = 40;
      else if (e.x.toLowerCase().includes(tl)) score = 10;
      if (score) hits.push([score, e]);
    }
    hits.sort((a, b) => b[0] - a[0]);
    const re = new RegExp(t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi");
    const mark = (s) => esc(s).replace(re, (m) => `<mark>${m}</mark>`);
    results.innerHTML = hits.length
      ? `<div class="none">${hits.length}件</div>` + hits.slice(0, 60).map(([, e]) => {
          let snip = "";
          const i = e.x.toLowerCase().indexOf(tl);
          if (i >= 0) snip = (i > 30 ? "…" : "") + e.x.slice(Math.max(0, i - 30), i + 60) + "…";
          return `<a class="hit" href="#${e.a}"><small>${esc(e.c)}</small>${e.id ? `<b>${e.id}</b>` : ""}${mark(e.t)}` +
            (snip ? `<span class="snip">${mark(snip)}</span>` : "") + `</a>`;
        }).join("")
      : `<div class="none">見つからない</div>`;
    results.hidden = false; toc.hidden = true; sel = -1;
    results.parentElement.scrollTop = 0;  // the best hits first, wherever the list had been scrolled
    // on narrow screens the results are in the drawer: show it, but keep typing in the search box
    if (narrow.matches && !isOpen()) { setNav(true, { focus: false }); openedBySearch = true; }
  }
  q.addEventListener("input", () => search(q.value));
  q.addEventListener("keydown", (ev) => {
    const hits = [...results.querySelectorAll(".hit")];
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      sel = Math.max(0, Math.min(hits.length - 1, sel + (ev.key === "ArrowDown" ? 1 : -1)));
      hits.forEach((h, i) => h.classList.toggle("sel", i === sel));
      hits[sel]?.scrollIntoView({ block: "nearest" });
    } else if (ev.key === "Enter" && hits.length) {
      (hits[sel] || hits[0]).click();
    } else if (ev.key === "Escape") {
      // the first Esc clears the search (and closes a drawer it opened); on an empty box, Esc closes the drawer
      if (q.value) { q.value = ""; search(""); } else if (isOpen()) setNav(false);
    }
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "/" && document.activeElement !== q) { ev.preventDefault(); q.focus(); q.select(); }
  });

  // ---- the table of contents as a drawer on narrow screens (DADS drawer)
  const menu = document.querySelector(".menu");
  const sidebar = document.getElementById("sidebar");
  const narrow = window.matchMedia("(max-width: 900px)");
  const isOpen = () => document.body.classList.contains("nav-open");
  function setNav(open, { restoreFocus = false, focus = true } = {}) {
    if (!open) openedBySearch = false;
    document.body.classList.toggle("nav-open", open);
    menu.setAttribute("aria-expanded", String(open));
    // while the drawer covers it, the page behind takes no focus or clicks (a modal drawer)
    document.getElementById("main").inert = open;
    if (open && focus) (sidebar.querySelector("a.current") || sidebar.querySelector("a, summary"))?.focus({ preventScroll: true });
    else if (!open && restoreFocus) menu.focus();
  }
  menu.addEventListener("click", () => setNav(!isOpen()));
  document.querySelector(".scrim").addEventListener("click", () => setNav(false, { restoreFocus: true }));
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && isOpen() && document.activeElement !== q) setNav(false, { restoreFocus: true });
  });
  // following a link in the drawer closes it
  sidebar.addEventListener("click", (ev) => { if (ev.target.closest("a") && isOpen()) setNav(false); });
  narrow.addEventListener("change", () => { if (!narrow.matches && isOpen()) setNav(false); });

  // ---- glossary tooltip
  const tip = document.getElementById("tip");
  document.addEventListener("mouseover", (ev) => {
    const a = ev.target.closest("a.term");
    if (!a) return;
    tip.innerHTML = `<b>${esc(a.textContent)}</b>${esc(a.dataset.def)}`;
    tip.hidden = false;
    const r = a.getBoundingClientRect();
    const left = Math.min(window.scrollX + r.left, window.scrollX + document.documentElement.clientWidth - tip.offsetWidth - 12);
    tip.style.left = `${Math.max(8, left)}px`;
    tip.style.top = `${window.scrollY + r.bottom + 6}px`;
  });
  document.addEventListener("mouseout", (ev) => { if (ev.target.closest("a.term")) tip.hidden = true; });

  // ---- highlight current section in the nav
  const links = new Map();
  toc.querySelectorAll("a[href^='#']").forEach((a) => links.set(a.getAttribute("href").slice(1), a));
  let current = null;
  const obs = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      const a = links.get(e.target.id);
      if (!a || a === current) continue;
      current?.classList.remove("current");
      a.classList.add("current");
      current = a;
      const d = a.closest("details");
      if (d && !d.open) d.open = true;
      if (!results.hidden) return;
      a.scrollIntoView({ block: "nearest" });
    }
  }, { rootMargin: "-60px 0px -70% 0px" });
  document.querySelectorAll("main [id]").forEach((el) => { if (links.has(el.id)) obs.observe(el); });

  // open the nav entry for a deep link (#DISP-01)
  function openFor(hash) {
    const a = links.get(hash.slice(1));
    const d = a?.closest("details");
    if (d) d.open = true;
  }
  window.addEventListener("hashchange", () => openFor(location.hash));
  if (location.hash) openFor(location.hash);
})();
