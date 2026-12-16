// As Stated: progressive enhancements. Every page works without this file.
(function () {
  "use strict";
  document.documentElement.setAttribute("data-js", "1");

  // Claim index filters: rows are claims, groups are papers.
  var form = document.getElementById("filters");
  var index = document.getElementById("case-index");
  if (form && index) {
    form.hidden = false;
    var get = function (id) { return document.getElementById(id); };
    var q = get("f-text"), fam = get("f-fam"), status = get("f-status"), kind = get("f-kind"), track = get("f-track");
    var count = get("f-count"), empty = get("filter-empty"), more = get("filter-more"), topic = get("f-topic");
    var filters = [q, fam, status, kind, track];
    // A cached earlier Cases page may have controls without names.
    var names = ["q", "finding", "status", "type", "field"];
    if (topic) { filters.push(topic); names.push("topic"); }
    var compact = window.matchMedia("(max-width: 760px)");
    var syncFilterDisclosure = function () {
      more.open = !compact.matches || filters.slice(1).some(function (el) { return el.value !== ""; });
    };
    if (compact.addEventListener) { compact.addEventListener("change", syncFilterDisclosure); }
    else if (compact.addListener) { compact.addListener(syncFilterDisclosure); }

    var fold = function (text) { return text.toLowerCase().normalize("NFKD").replace(/\p{M}+/gu, ""); };
    var groups = Array.from(index.querySelectorAll("tbody.ix-group"), function (group) {
      return {
        node: group,
        track: group.dataset.track,
        doi: (group.dataset.doi || "").toLowerCase(),
        arxiv: group.dataset.arxiv,
        rows: Array.from(group.querySelectorAll("tr.ix-row"), function (row) {
          return {node: row, text: fold(row.dataset.text)};
        })
      };
    });
    var total = index.querySelectorAll("tr.ix-row").length;
    var searchTerms = function () {
      var text = q.value.trim().toLowerCase().replace(/(\b(?:doi|arxiv):)\s+/g, "$1");
      return text ? text.split(/\s+/).map(function (term) {
        var doi = term.replace(/^doi:/, "");
        var doiUrl = /^https?:\/\/(?:dx\.)?doi\.org\//;
        if (doiUrl.test(doi)) { doi = doi.replace(doiUrl, "").split(/[?#]/, 1)[0]; }
        if (doi !== term) {
          try { doi = decodeURIComponent(doi).toLowerCase(); } catch (e) { /* keep the literal query */ }
        }
        var arxiv = doi.startsWith("10.48550/arxiv.") ? doi.slice("10.48550/arxiv.".length)
          : term.replace(/^(?:arxiv:|https?:\/\/(?:(?:www|export)\.)?arxiv\.org\/(?:abs|html|pdf)\/)/, "");
        if (arxiv !== term) { arxiv = arxiv.split(/[?#]/, 1)[0].replace(/\/$/, "").replace(/\.pdf$/, ""); }
        var id = /^(\d{4}\.\d{4,5}|[a-z][a-z0-9.-]*\/\d{7})(?:v\d+)?$/.exec(arxiv);
        if (id && arxiv !== term) { return {arxiv: id[1]}; }
        if (/^10\.\d{4,9}\/\S+$/.test(doi)) { return {doi: doi}; }
        if (id) { return {arxiv: id[1]}; }
        return {text: fold(term)};
      }) : [];
    };
    var apply = function () {
      var terms = searchTerms();
      var claims = 0, papers = 0;
      groups.forEach(function (g) {
        var trackOk = !track.value || g.track === track.value;
        var identifiersOk = terms.every(function (term) {
          return term.doi ? g.doi === term.doi : !term.arxiv || g.arxiv === term.arxiv;
        });
        var shown = 0;
        g.rows.forEach(function (r) {
          var data = r.node.dataset;
          var ok = trackOk && identifiersOk && (!fam.value || data.fam === fam.value) &&
            (!status.value || data.status === status.value) && (!kind.value || data.kind === kind.value) &&
            (!topic || !topic.value || (data.topics || "").split(" ").includes(topic.value)) &&
            terms.every(function (term) { return !term.text || r.text.includes(term.text); });
          r.node.hidden = !ok;
          if (ok) { shown += 1; }
        });
        g.node.hidden = shown === 0;
        claims += shown;
        if (shown) { papers += 1; }
      });
      count.textContent = claims === total ? total + " claims in " + groups.length + " papers"
        : claims + " of " + total + " claims, in " + papers + " paper" + (papers === 1 ? "" : "s");
      if (empty) { empty.hidden = claims !== 0; }
    };
    var readUrl = function () {
      var params = new URLSearchParams(window.location.search);
      filters.forEach(function (el, i) {
        var value = params.get(el.name || names[i]) || "";
        el.value = el.options && !Array.from(el.options).some(function (opt) { return opt.value === value; }) ? "" : value;
      });
      syncFilterDisclosure();
      apply();
    };
    var applyAndShare = function () {
      apply();
      var url = new URL(window.location.href);
      filters.forEach(function (el, i) {
        var value = el.value.trim(), name = el.name || names[i];
        if (value) { url.searchParams.set(name, value); }
        else { url.searchParams.delete(name); }
      });
      if (url.href !== window.location.href) {
        try { window.history.replaceState(window.history.state, "", url); }
        catch (e) {
          // Some browsers disallow changing the query of a local file URL.
          if (url.protocol !== "file:") { throw e; }
        }
      }
    };
    q.addEventListener("input", applyAndShare);
    filters.slice(1).forEach(function (el) { el.addEventListener("change", applyAndShare); });
    form.addEventListener("submit", function (e) { e.preventDefault(); applyAndShare(); });
    form.addEventListener("reset", function (e) {
      e.preventDefault();
      filters.forEach(function (el) { el.value = ""; });
      applyAndShare();
      q.focus();
    });
    window.addEventListener("popstate", readUrl);
    readUrl();
  }

  // Copy buttons (citation, BibTeX)
  Array.prototype.forEach.call(document.querySelectorAll("[data-copy]"), function (btn) {
    btn.addEventListener("click", function () {
      var el = document.getElementById(btn.getAttribute("data-copy"));
      if (!el) { return; }
      var label = btn.textContent;
      var done = function () { btn.textContent = "Copied"; setTimeout(function () { btn.textContent = label; }, 1500); };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(el.textContent).then(done);
      } else {
        var range = document.createRange(); range.selectNodeContents(el);
        var sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
        try { document.execCommand("copy"); done(); } catch (e) { /* text stays selected for manual copy */ }
      }
    });
  });
})();
