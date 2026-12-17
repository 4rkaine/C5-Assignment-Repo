// Progressive enhancement only: every page works without this file.
(function () {
  // Filter selects submit their form on change.
  document.querySelectorAll("form[data-autosubmit] select").forEach(function (el) {
    el.addEventListener("change", function () { el.form.requestSubmit(); });
  });

  // Orders list: keep loading the next page as the user nears the bottom.
  var more = document.querySelector(".more[data-next]");
  var tbody = document.querySelector("table tbody");
  if (more && tbody && "IntersectionObserver" in window) {
    var busy = false;
    var io = new IntersectionObserver(function (entries) {
      if (!entries[0].isIntersecting || busy) return;
      busy = true;
      fetch(more.dataset.next + "&rows=1", { credentials: "same-origin" }).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        var next = r.headers.get("X-Next-Qs");
        return r.text().then(function (html) {
          tbody.insertAdjacentHTML("beforeend", html);
          if (next) { more.dataset.next = "?" + next; busy = false; io.unobserve(more); io.observe(more); }
          else { io.disconnect(); more.remove(); }
        });
      }).catch(function () {
        more.textContent = "Couldn't load more orders. Scroll up and down to retry.";
        busy = false; io.unobserve(more); setTimeout(function () { io.observe(more); }, 3000);
      });
    }, { rootMargin: "600px" });
    io.observe(more);
  }

  // Confirmation dialog for irreversible actions (e.g. signing a report).
  document.querySelectorAll("[data-confirm-dialog]").forEach(function (btn) {
    var dlg = document.getElementById(btn.getAttribute("data-confirm-dialog"));
    if (!dlg || !dlg.showModal) return;
    btn.addEventListener("click", function (e) { e.preventDefault(); dlg.showModal(); });
  });
  document.querySelectorAll("dialog [data-close]").forEach(function (b) {
    b.addEventListener("click", function () { b.closest("dialog").close(); });
  });

  // Copy-to-clipboard for the one-time share link.
  document.querySelectorAll("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var t = document.querySelector(b.getAttribute("data-copy"));
      if (!t || !navigator.clipboard) return;
      navigator.clipboard.writeText(t.textContent.trim()).then(function () {
        var old = b.textContent; b.textContent = "Copied"; setTimeout(function () { b.textContent = old; }, 1600);
      });
    });
  });

  // Warn before leaving the report editor with unsaved edits.
  var ed = document.querySelector("form[data-dirty-guard]");
  if (ed) {
    var dirty = false;
    ed.addEventListener("input", function () { dirty = true; });
    ed.addEventListener("submit", function () { dirty = false; });
    window.addEventListener("beforeunload", function (e) { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
  }
})();
