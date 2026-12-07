// Page actions: Copy for LLM, View as Markdown, Ask about this page.
// The Markdown version of each page is produced at build time by sphinx_llm.txt.
(function () {
  "use strict";

  function init() {
    var bar = document.querySelector(".page-actions");
    if (!bar) return;

    var link = document.querySelector('link[rel="alternate"][type="text/markdown"]');
    if (!link) { bar.remove(); return; }  // search, index and other pages without Markdown
    var mdUrl = new URL(link.getAttribute("href"), window.location.href).href;

    // View as Markdown
    document.getElementById("pa-view").href = mdUrl;

    // Copy for LLM
    var copyBtn = document.getElementById("pa-copy");
    var label = copyBtn.querySelector("span");
    copyBtn.addEventListener("click", function () {
      fetch(mdUrl)
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
        .then(function (md) {
          return navigator.clipboard.writeText("Source: " + window.location.href.split("#")[0] + "\n\n" + md);
        })
        .then(function () { flash("Copied!"); })
        .catch(function () { flash("Copy failed"); });
    });
    function flash(text) {
      var old = label.textContent;
      label.textContent = text;
      setTimeout(function () { label.textContent = old; }, 1800);
    }

    // Ask about this page (or the section in the URL hash).
    // The assistant fetches the public Markdown URL, so this works once the docs are published.
    function prompt() {
      var section = "";
      if (window.location.hash.length > 1) {
        var el = document.getElementById(decodeURIComponent(window.location.hash.slice(1)));
        var h = el && (el.matches("h1,h2,h3,h4") ? el : el.querySelector("h1,h2,h3,h4"));
        if (h) section = ' Focus on the section "' + h.textContent.replace(/[#¶]/g, "").trim() + '".';
      }
      return "Read this documentation page: " + mdUrl + "." + section +
             " Then answer my questions about it, citing the page.";
    }
    function open(base) {
      return function (ev) { ev.currentTarget.href = base + encodeURIComponent(prompt()); };
    }
    var claude = document.getElementById("pa-claude");
    var chatgpt = document.getElementById("pa-chatgpt");
    var gepeto = document.getElementById("pa-gepeto");
    claude.href = "https://claude.ai/new?q=";
    chatgpt.href = "https://chatgpt.com/?q=";
    claude.addEventListener("click", open("https://claude.ai/new?q="));
    chatgpt.addEventListener("click", open("https://chatgpt.com/?q="));
    gepeto.addEventListener("click", open("https://gepeto.bsc.es/?q="));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
