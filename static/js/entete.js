/* En-tête figé, repris de l'accueil du site de Sira : dès que la page défile, la barre reste en haut,
 * ne laisse voir que son bas, se resserre, arrondit ses coins du bas et prend un filet et une ombre
 * (styles dans espace.css, classe « condense »).
 *
 * La hauteur de la barre est mesurée puis fixée, pour que le contenu ne saute pas quand elle se
 * resserre. --entete-visible (sur la racine) donne la partie visible de la barre figée, pour les
 * éléments collants placés dessous.
 */
(function () {
  "use strict";

  var entete = document.querySelector(".entete");
  if (!entete) return;
  var racine = document.documentElement, attente = false;

  function mesurer() {
    var condense = entete.classList.contains("condense");
    entete.classList.add("sans-transition");
    entete.classList.remove("condense");
    entete.style.height = "";
    var hauteur = entete.offsetHeight;
    entete.style.height = hauteur + "px";
    var escamote = parseFloat(getComputedStyle(entete).getPropertyValue("--entete-escamote")) || 0;
    racine.style.setProperty("--entete-visible", (hauteur - escamote) + "px");
    if (condense) entete.classList.add("condense");
    void entete.offsetHeight;
    entete.classList.remove("sans-transition");
  }

  function suivre() {
    attente = false;
    entete.classList.toggle("condense", window.scrollY > 8);
  }

  mesurer();
  suivre();
  window.addEventListener("scroll", function () {
    if (!attente) { attente = true; window.requestAnimationFrame(suivre); }
  }, { passive: true });
  var delai = null;
  window.addEventListener("resize", function () { clearTimeout(delai); delai = setTimeout(mesurer, 120); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(mesurer);
})();
