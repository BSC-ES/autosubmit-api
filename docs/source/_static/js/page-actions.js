// "Ask about this section": open an assistant with a prompt that points it at the
// current page and, when the URL has a section anchor, at that section.
(function () {
  "use strict";

  var ASSISTANTS = [
    ["Claude", "https://claude.ai/new?q="],
    ["ChatGPT", "https://chatgpt.com/?q="],
    ["Gepeto", "https://gepeto.bsc.es/?q="],
  ];

  function sectionTitle() {
    var id = decodeURIComponent(window.location.hash.slice(1));
    if (!id) return "";
    var target = document.getElementById(id);
    if (!target) return "";
    var heading = target.matches("h1,h2,h3,h4")
      ? target
      : target.querySelector("h1,h2,h3,h4");
    return heading ? heading.textContent.replace(/[#¶]/g, "").trim() : "";
  }

  function prompt() {
    var title = sectionTitle();
    return (
      "Read this documentation page: " +
      window.location.href.split("#")[0] +
      (title ? '. Focus on the section "' + title + '"' : "") +
      ". Then answer my questions about it."
    );
  }

  function init() {
    var article = document.querySelector("article.bd-article");
    var firstSection = article && article.querySelector("section");
    // Only pages with content sections: skips the landing page (``autosubmit-api``),
    // the search page and the generated index.
    if (!firstSection || firstSection.id === "autosubmit-api") return;

    var bar = document.createElement("div");
    bar.className = "page-actions";

    var details = document.createElement("details");
    details.className = "pa-ask";

    var summary = document.createElement("summary");
    summary.className = "pa-btn";
    summary.title = "Ask an AI assistant about this section";

    var icon = document.createElement("i");
    icon.className = "fa-solid fa-wand-magic-sparkles";
    icon.setAttribute("aria-hidden", "true");
    summary.appendChild(icon);
    summary.appendChild(document.createTextNode("Ask about this section"));

    var menu = document.createElement("div");
    menu.className = "pa-menu";
    ASSISTANTS.forEach(function (pair) {
      var link = document.createElement("a");
      link.textContent = pair[0];
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.referrerPolicy = "no-referrer";
      link.setAttribute("data-base", pair[1]);
      menu.appendChild(link);
    });

    details.appendChild(summary);
    details.appendChild(menu);
    bar.appendChild(details);
    article.insertBefore(bar, article.firstChild);

    function refresh() {
      var q = encodeURIComponent(prompt());
      menu.querySelectorAll("a").forEach(function (link) {
        link.href = link.getAttribute("data-base") + q;
      });
    }

    refresh();
    window.addEventListener("hashchange", refresh);
    details.addEventListener("toggle", refresh);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
