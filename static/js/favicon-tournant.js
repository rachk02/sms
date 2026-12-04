/* Icône d'onglet tournante : toutes les 6 secondes, le symbole de Sira fait un tiers de tour. Ses
 * trois branches sont identiques, il retombe donc sur sa forme de départ. Symbole gris sur une tuile
 * blanche ; son rayon autour du centre de rotation (100,7 unités, mesuré) laisse une marge au bord
 * de la tuile à toutes les positions.
 *
 * Le navigateur ne signale pas le survol d'un onglet à la page : la rotation est périodique.
 * L'icône est redessinée dans un canvas et posée en data: sur les balises rel="icon" (Chrome,
 * Firefox, Edge ; les autres gardent l'icône fixe). Rien ne bouge avec la préférence
 * « réduire les animations ».
 */
(function () {
  "use strict";

  var PERIODE = 6000, DUREE = 600, IMAGES = 12, TAILLE = 64;
  // Tracé du symbole (templates/espace/_symbole.html), repère 256 x 256, centre de rotation mesuré.
  var TRACES = [
    "M73.24 216L121.64 216A85.7 85.7 0 0 0 199.93 165.16A15.12 15.12 0 0 0 172.3 152.85A55.45 55.45 0 0 1 121.64 185.75L73.24 185.75A15.12 15.12 0 0 0 73.24 216Z",
    "M71.62 45.54L47.42 87.45A85.7 85.7 0 0 0 52.31 180.67A15.12 15.12 0 0 0 76.78 162.89A55.45 55.45 0 0 1 73.61 102.57L97.81 60.66A15.12 15.12 0 0 0 71.62 45.54Z",
    "M220.06 129.36L195.86 87.45A85.7 85.7 0 0 0 112.68 45.07A15.12 15.12 0 0 0 115.84 75.15A55.45 55.45 0 0 1 169.66 102.57L193.86 144.48A15.12 15.12 0 0 0 220.06 129.36Z"
  ];
  var CENTRE = [121.64, 130.3], ECHELLE = 1.1, GRIS = "#86868B";

  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (typeof Path2D === "undefined") return;

  var liens = document.querySelectorAll('link[rel="icon"]');
  if (!liens.length) return;
  var canvas = document.createElement("canvas");
  canvas.width = canvas.height = TAILLE;
  var ctx = canvas.getContext("2d");
  var traces = TRACES.map(function (d) { return new Path2D(d); });

  function dessiner(angle) {
    var k = TAILLE / 256;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, TAILLE, TAILLE);
    ctx.fillStyle = "#FDFDFD";
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(0, 0, TAILLE, TAILLE, 36 * k); else ctx.rect(0, 0, TAILLE, TAILLE);
    ctx.fill();
    ctx.setTransform(k * ECHELLE, 0, 0, k * ECHELLE, TAILLE / 2, TAILLE / 2);
    ctx.rotate(angle);
    ctx.translate(-CENTRE[0], -CENTRE[1]);
    ctx.fillStyle = GRIS;
    traces.forEach(function (t) { ctx.fill(t); });
    var url = canvas.toDataURL("image/png");
    Array.prototype.forEach.call(liens, function (l) { l.type = "image/png"; l.removeAttribute("sizes"); l.href = url; });
  }

  function lisser(t) { return t * t * (3 - 2 * t); }

  function tourner() {
    var i = 0;
    var minuterie = setInterval(function () {
      i += 1;
      dessiner(2 * Math.PI / 3 * lisser(i / IMAGES));
      if (i >= IMAGES) clearInterval(minuterie);
    }, DUREE / IMAGES);
  }

  dessiner(0);
  setInterval(tourner, PERIODE);
})();
