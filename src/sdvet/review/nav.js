// The review tool's tab bar (issue #112), the same on every page: <nav id="nav" data-tab="text|images|consistency">
// then this script. Each tab shows its open work from GET /api/nav; a page that knows a fresher count sets it with
// Nav.set(tab, n). Uses the page's colour variables (--accent, --line, --panel, --ink, --muted).
// URLs are relative, so the pages also work under a path prefix.
"use strict";
(function () {
  const TABS = [
    {id: "text", href: "./", label: "Text", title: n => `${n} lines not proofread yet`},
    {id: "images", href: "images", label: "Images", title: n => `${n} image areas wait for you (WIP / needs owner)`},
    {id: "consistency", href: "consistency", label: "Consistency",
     title: n => `${n} groups of the same English read differently: pick one Estonian`},
  ];
  const css = document.createElement("style");
  css.textContent = `
    nav#nav { display:flex; gap:4px; flex-wrap:wrap; margin:6px 0 8px; }
    nav#nav a { display:inline-flex; gap:6px; align-items:center; padding:3px 10px; border:1px solid var(--line);
      border-radius:6px; background:var(--panel); color:var(--ink); text-decoration:none; font-size:13px; white-space:nowrap; }
    nav#nav a:hover { border-color:var(--accent); }
    nav#nav a.on { background:var(--accent); border-color:var(--accent); color:#fff; }
    nav#nav .n { font-size:11px; font-variant-numeric:tabular-nums; border-radius:8px; padding:0 6px;
      background:var(--line); color:var(--ink); }
    nav#nav .n:empty { display:none; }
    nav#nav .n.zero { background:transparent; color:var(--muted); }
    nav#nav a.on .n { background:rgba(255,255,255,.25); color:#fff; }`;
  document.head.appendChild(css);
  const nav = document.getElementById("nav");
  const here = nav.dataset.tab;
  nav.setAttribute("aria-label", "Review tool tabs");
  nav.innerHTML = TABS.map(t => `<a href="${t.href}" data-tab="${t.id}"${t.id === here ? ' class="on" aria-current="page"' : ""}>` +
    `${t.label}<span class="n"></span></a>`).join("");

  // Behind the shared review site (/p/stardew/) its /hub.js fills this with a project switcher; on the tool's own port
  // the script is missing and the element stays empty.
  if (/^\/p\/[^/]+\//.test(location.pathname)) {
    nav.insertAdjacentHTML("beforebegin", "<div data-hub></div>");
    const hub = document.createElement("script");
    hub.src = "/hub.js";
    document.head.appendChild(hub);
  }

  const Nav = {
    counts: {},
    set(tab, n, title) {  // n: a number, or null for "not known"
      const t = TABS.find(x => x.id === tab), a = nav.querySelector(`a[data-tab="${tab}"]`);
      if (!t || !a) return;
      Nav.counts[tab] = n;
      const span = a.querySelector(".n");
      span.textContent = n == null ? "" : String(n);
      span.classList.toggle("zero", n === 0);
      a.title = title || (n == null ? t.label : t.title(n));
    },
    async refresh() {
      try {
        const d = await (await fetch("api/nav")).json();
        Nav.data = d;
        Nav.set("text", d.text.todo);
        if (d.images) Nav.set("images", d.images.wip, `${d.images.wip} image areas wait for you (WIP / needs owner)` +
                                                       (d.images.deferred ? `, ${d.images.deferred} deferred` : ""));
        else Nav.set("images", null, "no image folder on this server");
        Nav.set("consistency", d.consistency.open);
        return d;
      } catch (e) { return null; }
    },
  };
  window.Nav = Nav;
  Nav.ready = Nav.refresh();
})();
