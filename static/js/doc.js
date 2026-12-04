/* Script des pages de documentation de l'API Sira (maquettes, hors dépôt). Aucune bibliothèque.
   Comportements repris de la documentation de MoMoServer (dossier du 2026-12-03, section 4 ; code réutilisable de
   la section 7.1) : tiroir, sections repliables, recherche Ctrl K ou /, copie d'ancre, copie en Markdown,
   sommaire qui suit la lecture, onglets de langage accessibles (modèle de src/site/sdk.js) avec un choix commun à
   toute la page. Sans script, la page reste entière : onglets dépliés, navigation visible. */
(function () {
  "use strict";
  document.documentElement.classList.add("js");
  var doc = document.querySelector("[data-doc]");
  if (!doc) return;

  function copier(texte, fini) {
    if (navigator.clipboard) navigator.clipboard.writeText(texte).then(function () { fini(true); }, function () { fini(false); });
    else fini(false);
  }

  /* Onglets de langage : rôle tab, aria-selected, tabindex mobile, flèches, Début et Fin. Le langage choisi vaut
     pour tous les groupes de la page et se garde dans le navigateur. */
  var CLE = "sira-doc-langage";
  var groupes = [].slice.call(document.querySelectorAll("[data-onglets]"));
  function choisir(langage, focus) {
    var connu = false;
    groupes.forEach(function (g) {
      var onglets = [].slice.call(g.querySelectorAll("[role=tab]"));
      if (!onglets.some(function (o) { return o.getAttribute("data-langage") === langage; })) return;
      connu = true;
      onglets.forEach(function (o) {
        var oui = o.getAttribute("data-langage") === langage;
        o.setAttribute("aria-selected", String(oui));
        o.tabIndex = oui ? 0 : -1;
        if (oui && focus === o) o.focus();
        if (oui) {
          // L'onglet choisi reste visible dans une liste qui défile sur petit écran.
          var liste = o.parentNode, l = liste.getBoundingClientRect(), r = o.getBoundingClientRect();
          if (r.left < l.left || r.right > l.right) liste.scrollLeft += r.left - l.left - 16;
        }
        document.getElementById(o.getAttribute("aria-controls")).hidden = !oui;
      });
    });
    if (connu) { try { localStorage.setItem(CLE, langage); } catch (e) {} }
    return connu;
  }
  groupes.forEach(function (g) {
    g.setAttribute("data-actif", "");
    g.querySelector("[role=tablist]").hidden = false;
    var onglets = [].slice.call(g.querySelectorAll("[role=tab]"));
    onglets.forEach(function (o, i) {
      o.addEventListener("click", function () { choisir(o.getAttribute("data-langage")); });
      o.addEventListener("keydown", function (e) {
        var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? onglets.length - 1 : null;
        if (j === null) return;
        e.preventDefault();
        j = (j + onglets.length) % onglets.length;
        choisir(onglets[j].getAttribute("data-langage"), onglets[j]);
      });
    });
  });
  /* Une adresse qui vise un panneau, ou un élément dans un panneau, ouvre son onglet. */
  function depuisAdresse() {
    var id = decodeURIComponent(location.hash.slice(1));
    var cible = id && document.getElementById(id);
    var panneau = cible && cible.closest("[role=tabpanel]");
    if (!panneau) return false;
    var onglet = document.querySelector('[aria-controls="' + panneau.id + '"]');
    if (!onglet || !choisir(onglet.getAttribute("data-langage"))) return false;
    cible.scrollIntoView({ block: "start" });
    return true;
  }
  if (groupes.length) {
    var garde = null;
    try { garde = localStorage.getItem(CLE); } catch (e) {}
    if (!depuisAdresse() && (!garde || !choisir(garde))) choisir(groupes[0].querySelector("[role=tab]").getAttribute("data-langage"));
    addEventListener("hashchange", depuisAdresse);
  }

  /* Boutons Copier des blocs de code. */
  document.querySelectorAll("[data-copier]").forEach(function (b) {
    b.hidden = false;
    var l = b.querySelector("span");
    b.addEventListener("click", function () {
      copier(b.closest(".code").querySelector("pre").textContent, function (ok) {
        l.textContent = ok ? "Copié" : "Copie impossible";
        setTimeout(function () { l.textContent = "Copier"; }, 2000);
      });
    });
  });

  /* Sections de la page dans la barre : repliables. */
  document.querySelectorAll(".deplier").forEach(function (b) {
    b.addEventListener("click", function () {
      var ouvert = b.getAttribute("aria-expanded") !== "true";
      b.setAttribute("aria-expanded", String(ouvert));
      document.getElementById(b.getAttribute("aria-controls")).hidden = !ouvert;
    });
  });

  /* Tiroir sur petit écran : fermé par Échap, un clic hors du tiroir ou le choix d'un lien. */
  var menu = doc.querySelector("[data-menu]");
  function tiroir(ouvert) {
    if (ouvert) doc.setAttribute("data-ouvert", ""); else doc.removeAttribute("data-ouvert");
    menu.setAttribute("aria-expanded", String(ouvert));
  }
  menu.addEventListener("click", function () { tiroir(!doc.hasAttribute("data-ouvert")); });
  doc.querySelectorAll(".barre a").forEach(function (a) { a.addEventListener("click", function () { tiroir(false); }); });
  document.addEventListener("click", function (e) {
    if (doc.hasAttribute("data-ouvert") && !e.target.closest(".barre") && !e.target.closest("[data-menu]")) tiroir(false);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && doc.hasAttribute("data-ouvert")) { tiroir(false); menu.focus(); }
  });

  /* Copie du lien de chaque partie. */
  var prose = doc.querySelector(".prose");
  var ICONE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></svg>';
  prose.querySelectorAll("h2[id], h3[id]").forEach(function (h) {
    var b = document.createElement("button");
    b.type = "button"; b.className = "ancre"; b.innerHTML = ICONE;
    b.setAttribute("aria-label", "Copier le lien de cette partie");
    b.addEventListener("click", function () {
      history.replaceState(null, "", "#" + h.id);
      copier(location.origin + location.pathname + "#" + h.id, function (ok) {
        if (!ok) return;
        b.setAttribute("data-copie", "");
        setTimeout(function () { b.removeAttribute("data-copie"); }, 1600);
      });
    });
    h.appendChild(b);
  });

  /* Copie de la page en Markdown, pour la coller dans un assistant. Les onglets donnent tous leurs langages. */
  function md(n) {
    var r = "";
    n.childNodes.forEach(function (c) {
      if (c.nodeType === 3) { r += c.textContent.replace(/\s+/g, " "); return; }
      if (c.nodeType !== 1 || c.classList.contains("ancre") || c.hasAttribute("data-hors-texte") || c.getAttribute("role") === "tablist") return;
      var t = c.tagName;
      if (t === "H2") r += "\n\n## " + md(c).trim() + "\n\n";
      else if (t === "H3") r += "\n\n### " + md(c).trim() + "\n\n";
      else if (t === "P") r += "\n\n" + md(c).trim() + "\n\n";
      else if (c.classList.contains("code")) r += "\n\n" + c.querySelector(".code-tete span").textContent + " :\n\n```\n" + c.querySelector("pre").textContent.replace(/\n$/, "") + "\n```\n\n";
      else if (t === "CODE") r += "`" + c.textContent + "`";
      else if (t === "STRONG" || t === "B") r += "**" + md(c) + "**";
      else if (t === "A") r += "[" + md(c).trim() + "](" + new URL(c.getAttribute("href"), location.href).href + ")";
      else if (t === "UL" || t === "OL") {
        r += "\n\n";
        [].forEach.call(c.children, function (li, i) { r += (t === "OL" ? (i + 1) + ". " : "- ") + md(li).trim() + "\n"; });
        r += "\n";
      } else if (t === "TABLE") {
        var lignes = [].map.call(c.querySelectorAll("tr"), function (tr) {
          return "| " + [].map.call(tr.children, function (td) { return md(td).trim().replace(/\|/g, "\\|"); }).join(" | ") + " |";
        });
        if (lignes.length) lignes.splice(1, 0, lignes[0].replace(/[^|]+/g, " --- "));
        r += "\n\n" + lignes.join("\n") + "\n\n";
      } else if (t === "DT") r += "\n\n**" + md(c).trim() + "**\n";
      else if (t === "DD") r += md(c).trim() + "\n";
      else r += md(c);
    });
    return r;
  }
  var bouton = doc.querySelector("[data-markdown]");
  bouton.hidden = false;
  bouton.addEventListener("click", function () {
    var texte = "# " + doc.querySelector("h1").textContent + "\n\n" + doc.querySelector(".chapeau p").textContent + "\n\n"
      + md(prose).replace(/\n{3,}/g, "\n\n").trim() + "\n";
    var l = bouton.querySelector("span");
    copier(texte, function (ok) {
      l.textContent = ok ? "Copié" : "Copie impossible";
      setTimeout(function () { l.textContent = "Copier en Markdown"; }, 2000);
    });
  });

  /* Sommaire qui suit la lecture. */
  var titres = [].slice.call(prose.querySelectorAll("h2[id]"));
  var liens = doc.querySelectorAll(".toc a, .barre .sections a");
  var attente = 0;
  function lire() {
    attente = 0;
    var actif = titres.length ? titres[0].id : null;
    titres.forEach(function (h) { if (h.getBoundingClientRect().top <= 140) actif = h.id; });
    if (innerHeight + scrollY >= document.documentElement.scrollHeight - 4 && titres.length) actif = titres[titres.length - 1].id;
    liens.forEach(function (a) {
      if (a.getAttribute("href") === "#" + actif) a.setAttribute("data-actif", ""); else a.removeAttribute("data-actif");
    });
  }
  addEventListener("scroll", function () { if (!attente) { attente = 1; requestAnimationFrame(lire); } }, { passive: true });
  lire();

  /* Recherche : Ctrl K ou /, index intégré à la page, sans accents, tous les mots exigés, 20 résultats. */
  var dlg = document.querySelector("[data-dialogue]");
  var saisie = dlg.querySelector("[data-saisie]");
  var liste = dlg.querySelector("#resultats");
  var index = [];
  try { index = JSON.parse(document.getElementById("index-recherche").textContent); } catch (e) {}
  function plat(s) { return s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }
  index.forEach(function (e) { e.k = plat(e.t + " " + e.p); });
  var choix = 0, trouves = [];
  function afficher() {
    var mots = plat(saisie.value.trim()).split(/\s+/).filter(Boolean);
    trouves = (mots.length
      ? index.filter(function (e) { return mots.every(function (m) { return e.k.indexOf(m) >= 0; }); })
      : index.filter(function (e) { return e.n === 1; })).slice(0, 20);
    choix = 0;
    liste.textContent = "";
    // Combobox : la liste est annoncée ouverte quand elle porte des résultats, et l'option active disparaît avec eux.
    saisie.setAttribute("aria-expanded", String(trouves.length > 0));
    if (!trouves.length) {
      saisie.removeAttribute("aria-activedescendant");
      var v = document.createElement("li"); v.className = "vide"; v.setAttribute("role", "presentation");
      v.textContent = "Aucun résultat."; liste.appendChild(v); return;
    }
    trouves.forEach(function (e, i) {
      var li = document.createElement("li"), a = document.createElement("a"), s = document.createElement("span");
      a.href = e.u; a.id = "r" + i; a.setAttribute("role", "option"); a.textContent = e.t;
      s.textContent = e.n === 1 ? "Page" : e.p; a.appendChild(s); li.appendChild(a); liste.appendChild(li);
    });
    marquer();
  }
  function marquer() {
    liste.querySelectorAll("a").forEach(function (a, i) {
      a.setAttribute("aria-selected", String(i === choix));
      if (i === choix) { a.scrollIntoView({ block: "nearest" }); saisie.setAttribute("aria-activedescendant", a.id); }
    });
  }
  function ouvrir() { if (dlg.open) return; saisie.value = ""; afficher(); dlg.showModal(); saisie.focus(); }
  document.querySelectorAll("[data-recherche]").forEach(function (b) { b.addEventListener("click", ouvrir); });
  document.addEventListener("keydown", function (e) {
    var champ = e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
    if ((e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey)) { e.preventDefault(); ouvrir(); }
    else if (e.key === "/" && !champ && !dlg.open) { e.preventDefault(); ouvrir(); }
  });
  saisie.addEventListener("input", afficher);
  saisie.addEventListener("keydown", function (e) {
    if (e.key === "ArrowDown") { e.preventDefault(); choix = Math.min(choix + 1, trouves.length - 1); marquer(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); choix = Math.max(choix - 1, 0); marquer(); }
    else if (e.key === "Enter" && trouves[choix]) { e.preventDefault(); dlg.close(); location.href = trouves[choix].u; }
    // Échap ferme la fenêtre d'un coup : sans cela, un champ de recherche se vide d'abord au premier Échap.
    else if (e.key === "Escape") { e.preventDefault(); dlg.close(); }
  });
  dlg.addEventListener("click", function (e) {
    if (e.target === dlg) dlg.close();
    if (e.target.closest && e.target.closest("a")) dlg.close();
  });
})();
