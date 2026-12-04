/* Cartes vivantes de Sira : les quatre actions du produit en particules, dessinées en direct.
 *
 * Remplace la vidéo des cartes. Même facture que la référence mesurée par sira-visuels
 * (docs_of_interest/interface/visuels/outils) : carrés de 4,3 px, en chaînes au pas de 5 px,
 * léger flou, couleurs du site par paliers d'éclat.
 *
 * Comportement, repris de la référence :
 * - une carte ne bouge que sous le pointeur, par à-coups : elle se redessine toutes les 2 à 4
 *   images (33 à 66 ms), puis reste figée jusqu'à l'à-coup suivant ;
 * - à la première visite, chaque à-coup fait avancer son action ; une action finie ne rejoue pas,
 *   chaque à-coup fait seulement frémir ses points autour de la pose finale ;
 * - autour du pointeur, les points s'écartent et s'éclairent, puis reviennent quand il s'éloigne.
 * Sans pointeur (écran tactile), les actions se jouent seules l'une après l'autre. Avec la
 * préférence « réduire les animations », les cartes montrent leur pose finale, immobiles.
 *
 * Utilisation : <div class="cartes-vivantes" data-cartes-vivantes> avec quatre
 * <div class="carte-vivante"> contenant chacune un <canvas>. Aucun style en ligne.
 */
(function () {
  "use strict";

  var L = 710, H = 900;            // repère d'une carte, celui de la référence
  var PAS = 5, COTE = 4.3;
  var RAYON = 150, POUSSEE = 14;   // réaction au pointeur, en unités du repère
  var FREMISSEMENT = 1.2;
  var A_COUPS_ACTION = 44;         // à-coups pour mener une action au bout (2 s environ)

  // Couleurs du site (static/css/espace.css) : paliers d'éclat, rehaut, accent.
  var PALIERS = [[0.3, [0x72, 0x6A, 0x5A]], [0.7, [0xD7, 0xD1, 0xC6]], [1.0, [0xEF, 0xEB, 0xE5]]];
  var REHAUT = [255, 255, 255];
  var ACCENT = [0xFF, 0x8D, 0x5B], ACCENT_CLAIR = [0xFF, 0x96, 0x68];

  // ------------------------------------------------------------------ hasard reproductible

  function hasard(graine) {
    var a = graine >>> 0;
    var f = function () {
      a = (a + 0x6D2B79F5) >>> 0;
      var t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    f.uniforme = function (lo, hi) { return lo + (hi - lo) * f(); };
    f.normale = function (s) {
      var u = f() || 1e-9, v = f();
      return s * Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
    };
    return f;
  }

  // ------------------------------------------------------------------ géométrie

  function lisser(t) { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); }

  // Un point : x, y, éclat b, part de blanc w, accent a.
  function pt(x, y, b, w, a) { return { x: x, y: y, b: b, w: w || 0, a: !!a }; }

  function remplir(dedans, boite, r, angle, ecart, densite) {
    var x0 = boite[0], y0 = boite[1], x1 = boite[2], y1 = boite[3];
    var cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    var R = Math.hypot(x1 - x0, y1 - y0) / 2 + PAS;
    var a = angle * Math.PI / 180, ca = Math.cos(a), sa = Math.sin(a);
    var out = [];
    for (var v = -R; v < R; v += ecart) {
      var phase = r() * PAS;
      for (var u = -R + phase; u < R; u += PAS) {
        var x = cx + u * ca - v * sa + r.normale(0.35);
        var y = cy + u * sa + v * ca + r.normale(0.35);
        if (dedans(x, y) && r() < densite) out.push([x, y]);
      }
    }
    return out;
  }

  function chaine(sommets, r, ferme) {
    var s = sommets.slice();
    if (ferme) s.push(s[0]);
    var d = [0];
    for (var i = 1; i < s.length; i++) d.push(d[i - 1] + Math.hypot(s[i][0] - s[i - 1][0], s[i][1] - s[i - 1][1]));
    var out = [], k = 1;
    for (var t = r() * PAS; t < d[d.length - 1]; t += PAS) {
      while (k < d.length - 1 && d[k] < t) k++;
      var f = (t - d[k - 1]) / ((d[k] - d[k - 1]) || 1);
      out.push([s[k - 1][0] + f * (s[k][0] - s[k - 1][0]) + r.normale(0.3),
                s[k - 1][1] + f * (s[k][1] - s[k - 1][1]) + r.normale(0.3)]);
    }
    return out;
  }

  function rectArrondi(x0, y0, x1, y1, ra) {
    var s = [], coins = [[x1 - ra, y0 + ra, -90], [x1 - ra, y1 - ra, 0], [x0 + ra, y1 - ra, 90], [x0 + ra, y0 + ra, 180]];
    coins.forEach(function (c) {
      for (var i = 0; i < 10; i++) {
        var a = (c[2] + 90 * i / 9) * Math.PI / 180;
        s.push([c[0] + ra * Math.cos(a), c[1] + ra * Math.sin(a)]);
      }
    });
    return s;
  }

  function dansRectArrondi(x0, y0, x1, y1, ra) {
    return function (x, y) {
      var cx = Math.max(x0 + ra, Math.min(x1 - ra, x)), cy = Math.max(y0 + ra, Math.min(y1 - ra, y));
      return x >= x0 && x <= x1 && y >= y0 && y <= y1 && (x - cx) * (x - cx) + (y - cy) * (y - cy) <= ra * ra;
    };
  }

  function barre(x0, x1, y, r, rangs, densite) {
    return remplir(function (x, yy) { return x >= x0 && x <= x1 && yy >= y && yy <= y + 5 * (rangs - 1) + 1; },
      [x0, y - 3, x1, y + 5 * rangs + 3], r, 0, 5, densite === undefined ? 0.9 : densite);
  }

  function ajouter(liste, pts, r, lo, hi, w, a) {
    pts.forEach(function (p) { liste.push(pt(p[0], p[1], r.uniforme(lo, hi), w, a)); });
  }

  // ------------------------------------------------------------------ 001 Vos contacts

  function feuille(r) {
    var cx = 355, cy = 500, w = 390, h = 480, a = -7 * Math.PI / 180, pli = 80;
    function local(x, y) {
      var dx = x - cx, dy = y - cy;
      return [dx * Math.cos(a) + dy * Math.sin(a), -dx * Math.sin(a) + dy * Math.cos(a)];
    }
    function corps(x, y) { var l = local(x, y); return Math.abs(l[0]) <= w / 2 && Math.abs(l[1]) <= h / 2 && !(l[0] - l[1] > w / 2 + h / 2 - pli); }
    function coin(x, y) { var l = local(x, y); return l[0] <= w / 2 && l[1] >= -h / 2 && l[0] - w / 2 + pli >= l[1] + h / 2; }
    function g(u, v) { return [cx + u * Math.cos(a) - v * Math.sin(a), cy + u * Math.sin(a) + v * Math.cos(a)]; }
    var boite = [cx - 320, cy - 320, cx + 320, cy + 320], out = [];
    ajouter(out, remplir(corps, boite, r, -7 + 28, 6, 0.7), r, 0.35, 0.8);
    ajouter(out, remplir(coin, boite, r, -7 - 40, 6, 0.9), r, 0.7, 1.0);
    ajouter(out, chaine([g(-w / 2, -h / 2), g(w / 2 - pli, -h / 2), g(w / 2, -h / 2 + pli), g(w / 2, h / 2), g(-w / 2, h / 2)], r, true), r, 0.8, 1.0);
    return out;
  }

  function listeDestinataires(r) {
    var out = [];
    for (var i = 0; i < 7; i++) {
      var y = 272 + i * 78;
      (function (yc) {
        ajouter(out, remplir(function (x, yy) { return (x - 100) * (x - 100) + (yy - yc) * (yy - yc) <= 26 * 26; },
          [70, yc - 30, 130, yc + 30], r, 35, 5, 0.9), r, 0.75, 1.0);
      })(y);
      ajouter(out, barre(152, 640 - 50 * (i % 3), y - 16, r, 4), r, 0.6, 1.0);
      ajouter(out, barre(152, 430 - 30 * (i % 2), y + 10, r, 2, 0.8), r, 0.3, 0.6);
    }
    return out;
  }

  function trierParTranches(p) {
    p.sort(function (u, v) { return u.y - v.y; });
    for (var k = 0; k < p.length; k += 160) {
      var tranche = p.slice(k, k + 160).sort(function (u, v) { return u.x - v.x; });
      for (var j = 0; j < tranche.length; j++) p[k + j] = tranche[j];
    }
    return p;
  }

  function melanger(p, r) {
    for (var i = p.length - 1; i > 0; i--) { var j = Math.floor(r() * (i + 1)); var t = p[i]; p[i] = p[j]; p[j] = t; }
    return p;
  }

  function contacts() {
    var r = hasard(1);
    var a = melanger(feuille(r), r), z = melanger(listeDestinataires(r), r);
    var n = Math.min(a.length, z.length);
    a = trierParTranches(a.slice(0, n));
    z = trierParTranches(z.slice(0, n));
    var ecart = a.map(function () { return [r.normale(22), r.normale(22)]; });
    return function (t) {
      var out = [];
      for (var i = 0; i < n; i++) {
        var s = lisser((t - (i / n) * 0.5) / 0.5), e = Math.sin(Math.PI * s);
        out.push(pt(a[i].x + (z[i].x - a[i].x) * s + ecart[i][0] * e, a[i].y + (z[i].y - a[i].y) * s + ecart[i][1] * e,
          a[i].b + (z[i].b - a[i].b) * s));
      }
      return out;
    };
  }

  // ------------------------------------------------------------------ 002 Votre message

  var MOTS = [[80, 120, 150, 90], [140, 60, 170, 100], [90, 150, 70, 110], [130, 110]];

  function message() {
    var r = hasard(2);
    var x0 = 45, y0 = 250, x1 = 665, y1 = 650, ra = 44;
    var contour = rectArrondi(x0, y0, x1, y1, ra), meilleur = 0, d0 = Infinity;
    contour.forEach(function (p, i) { var d = Math.abs(p[0] - 175) + Math.abs(p[1] - y1); if (d < d0) { d0 = d; meilleur = i; } });
    contour = contour.slice(0, meilleur + 1).concat([[170, y1], [70, y1 + 74], [95, y1]], contour.slice(meilleur + 1));
    var fixe = [];
    ajouter(fixe, chaine(contour, r, true), r, 0.75, 1.0);
    ajouter(fixe, chaine(rectArrondi(x0 + 7, y0 + 7, x1 - 7, y1 - 7, ra - 7), r, true), r, 0.35, 0.6);
    ajouter(fixe, remplir(dansRectArrondi(x0 + 12, y0 + 12, x1 - 12, y1 - 12, ra - 12), [x0, y0, x1, y1], r, 0, 9, 0.07), r, 0.15, 0.3);
    // mots tapés l'un après l'autre ; le deuxième mot de la première ligne est le nom du destinataire
    var mots = [], total = 0;
    MOTS.forEach(function (ligne, l) {
      var x = 95, y = 320 + l * 76, somme = ligne.reduce(function (s, v) { return s + v; }, 0);
      var k = Math.min(1.12, (x1 - 40 - x - 22 * (ligne.length - 1)) / somme);
      ligne.forEach(function (lg, j) {
        var nom = l === 0 && j === 1, pts = [];
        ajouter(pts, barre(x, x + lg * k, y, r, 4), r, nom ? 0.9 : 0.4, nom ? 1.0 : 0.75, 0, nom);
        pts.forEach(function (p) { p.rang = total + (p.x - x) / k; });
        mots = mots.concat(pts);
        total += lg;
        x += lg * k + 22;
      });
    });
    fixe = degager(fixe, mots.filter(function (p) { return p.a; }));
    return function (t) {
      var fait = t * total;
      return fixe.concat(mots.filter(function (p) { return p.rang <= fait; }));
    };
  }

  // Retire les points ordinaires posés à moins de 5 unités d'un point en accent.
  function degager(ordinaires, accents) {
    var grille = {};
    accents.forEach(function (p) { var c = Math.floor(p.x / 5) + ":" + Math.floor(p.y / 5); (grille[c] = grille[c] || []).push(p); });
    return ordinaires.filter(function (p) {
      var gx = Math.floor(p.x / 5), gy = Math.floor(p.y / 5);
      for (var i = -1; i <= 1; i++) for (var j = -1; j <= 1; j++) {
        var l = grille[(gx + i) + ":" + (gy + j)];
        if (l) for (var k = 0; k < l.length; k++) if (Math.hypot(l[k].x - p.x, l[k].y - p.y) < 5) return false;
      }
      return true;
    });
  }

  // ------------------------------------------------------------------ 003 Votre nom, votre heure

  function heure() {
    var r = hasard(3), cx = 355, cy = 580, R = 195, fixe = [];
    [[R, 0.8, 1.0], [R - 7, 0.4, 0.7]].forEach(function (c) {
      var s = [];
      for (var i = 0; i < 120; i++) { var a = 2 * Math.PI * i / 119; s.push([cx + c[0] * Math.cos(a), cy + c[0] * Math.sin(a)]); }
      ajouter(fixe, chaine(s, r), r, c[1], c[2]);
    });
    ajouter(fixe, remplir(function (x, y) { return (x - cx) * (x - cx) + (y - cy) * (y - cy) <= (R - 16) * (R - 16); },
      [cx - R, cy - R, cx + R, cy + R], r, 30, 9, 0.07), r, 0.15, 0.3);
    for (var k = 0; k < 12; k++) {
      var a = k * Math.PI / 6, r0 = R - (k % 3 === 0 ? 40 : 28);
      [-2.5, 2.5].forEach(function (d) {
        var ox = -Math.sin(a) * d, oy = Math.cos(a) * d;
        ajouter(fixe, chaine([[cx + r0 * Math.cos(a) + ox, cy + r0 * Math.sin(a) + oy],
          [cx + (R - 16) * Math.cos(a) + ox, cy + (R - 16) * Math.sin(a) + oy]], r), r, 0.6, 0.95);
      });
    }
    ajouter(fixe, remplir(function (x, y) { return (x - cx) * (x - cx) + (y - cy) * (y - cy) <= 121; }, [cx - 14, cy - 14, cx + 14, cy + 14], r, 0, 5, 1), r, 0.9, 1.0, 0.4);
    // bandeau du nom d'expéditeur ; le nom lui-même est en accent
    var bx0 = 155, by0 = 250, bx1 = 555, by1 = 340, bandeau = [], nom = [];
    ajouter(bandeau, chaine(rectArrondi(bx0, by0, bx1, by1, 12), r, true), r, 0.75, 1.0);
    ajouter(bandeau, remplir(dansRectArrondi(bx0 + 6, by0 + 6, bx1 - 6, by1 - 6, 8), [bx0, by0, bx1, by1], r, 0, 8, 0.1), r, 0.15, 0.3);
    ajouter(nom, barre(205, 505, 282, r, 6), r, 0.4, 1.0, 0, true);
    bandeau = degager(bandeau, nom).concat(nom);
    bandeau.forEach(function (p) { p.seuil = r(); });
    var graineAiguilles = r() * 1e9;
    return function (t) {
      var out = fixe.slice(), ra = hasard(graineAiguilles);
      [[160, 2, -90 + 270 * t, 0.8, 1.0, 0.35], [108, 3, -90 + 300 + 270 * t / 12, 0.7, 1.0, 0.2]].forEach(function (g) {
        var a = g[2] * Math.PI / 180;
        for (var i = 0; i <= g[1]; i++) {
          var d = -g[1] * 2.5 + i * 5, ox = -Math.sin(a) * d, oy = Math.cos(a) * d;
          ajouter(out, chaine([[cx - 18 * Math.cos(a) + ox, cy - 18 * Math.sin(a) + oy],
            [cx + g[0] * Math.cos(a) + ox, cy + g[0] * Math.sin(a) + oy]], ra), ra, g[3], g[4], g[5]);
        }
      });
      var v = lisser((t - 0.55) / 0.45);
      return out.concat(bandeau.filter(function (p) { return p.seuil < v; }));
    };
  }

  // ------------------------------------------------------------------ 004 Chaque livraison suivie

  function livraisons() {
    var r = hasard(4), cols = 12, rangs = 10, pg = 50, centres = [];
    for (var j = 0; j < rangs; j++) for (var i = 0; i < cols; i++)
      centres.push([355 - (cols - 1) * pg / 2 + i * pg, 515 - (rangs - 1) * pg / 2 + j * pg]);
    var foyers = [0, 1, 2].map(function () { return [r.uniforme(80, 630), r.uniforme(290, 740)]; });
    var cles = centres.map(function (c, i) {
      var d = Math.min.apply(null, foyers.map(function (f) { return Math.hypot(c[0] - f[0], c[1] - f[1]); }));
      return [d + r.normale(60), i];
    }).sort(function (u, v) { return u[0] - v[0]; });
    var rang = []; cles.forEach(function (c, k) { rang[c[1]] = k; });
    var groupes = centres.map(function (c) {
      var q = [];
      for (var v = 0; v < 4; v++) for (var u = 0; u < 4; u++)
        if (r() < 0.9) q.push({ x: c[0] + (u - 1.5) * PAS + r.normale(0.3), y: c[1] + (v - 1.5) * PAS + r.normale(0.3),
          bOn: r.uniforme(0.85, 1.0), wOn: r.uniforme(0.1, 0.6), bOff: r.uniforme(0.05, 0.15) });
      return q;
    });
    return function (t) {
      var out = [], n = centres.length;
      groupes.forEach(function (q, i) {
        var on = rang[i] < t * n;
        q.forEach(function (p) { out.push(pt(p.x, p.y, on ? p.bOn : p.bOff, on ? p.wOn : 0)); });
      });
      return out;
    };
  }

  var ACTIONS = [contacts, message, heure, livraisons];

  // ------------------------------------------------------------------ couleurs et rendu

  function couleur(p) {
    var b = Math.max(0, Math.min(1, p.b)), c;
    if (p.a) {
      c = [0, 1, 2].map(function (i) { return ACCENT[i] + (ACCENT_CLAIR[i] - ACCENT[i]) * b; });
    } else if (b <= PALIERS[0][0]) {
      c = PALIERS[0][1].slice();
    } else {
      for (var k = 1; k < PALIERS.length; k++) {
        if (b <= PALIERS[k][0]) {
          var f = (b - PALIERS[k - 1][0]) / (PALIERS[k][0] - PALIERS[k - 1][0]);
          c = [0, 1, 2].map(function (i) { return PALIERS[k - 1][1][i] + (PALIERS[k][1][i] - PALIERS[k - 1][1][i]) * f; });
          break;
        }
      }
      if (p.w) c = c.map(function (v, i) { return v + (REHAUT[i] - v) * p.w; });
    }
    return "rgb(" + Math.round(c[0]) + "," + Math.round(c[1]) + "," + Math.round(c[2]) + ")";
  }

  function Carte(element, rang, autonome) {
    this.el = element;
    this.canvas = element.querySelector("canvas");
    this.ctx = this.canvas.getContext("2d");
    this.pose = ACTIONS[rang]();
    this.rang = rang;
    this.t = 0;
    this.coups = 0;
    this.pointeur = null;      // position du pointeur dans le repère de la carte
    this.influence = 0;        // force de la réaction au pointeur, ramenée à zéro quand il s'éloigne
    this.dernierMouvement = 0;
    this.prochainCoup = 0;
    this.autonome = autonome;
    this.points = this.pose(0);
    this.dimensionner();
  }

  Carte.prototype.dimensionner = function () {
    var r = this.el.getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = Math.max(1, Math.round(r.width * dpr));
    this.canvas.height = Math.max(1, Math.round(r.height * dpr));
    this.echelle = this.canvas.width / L;
    this.dessiner();
  };

  Carte.prototype.aCoup = function () {
    this.coups += 1;
    if (this.t < 1) {
      this.t = Math.min(1, this.t + 1 / A_COUPS_ACTION);
      this.points = this.pose(this.t);
    } else {
      var r = hasard(this.coups * 10 + this.rang), fin = this.pose(1);
      this.points = fin.map(function (p) { return pt(p.x + r.normale(FREMISSEMENT), p.y + r.normale(FREMISSEMENT), p.b, p.w, p.a); });
    }
    this.dessiner();
  };

  Carte.prototype.dessiner = function () {
    var ctx = this.ctx, e = this.echelle, cote = COTE * e, demi = cote / 2;
    var px = this.pointeur ? this.pointeur[0] : 0, py = this.pointeur ? this.pointeur[1] : 0, force = this.influence;
    ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    ctx.globalCompositeOperation = "lighten";
    for (var i = 0; i < this.points.length; i++) {
      var p = this.points[i], x = p.x, y = p.y, b = p.b;
      if (force > 0) {
        var dx = x - px, dy = y - py, d = Math.hypot(dx, dy);
        if (d < RAYON && d > 0.01) {
          var k = force * (1 - d / RAYON) * (1 - d / RAYON);
          x += dx / d * POUSSEE * k;
          y += dy / d * POUSSEE * k;
          b = Math.min(1, b + 0.35 * k);
        }
      }
      ctx.fillStyle = couleur(b === p.b ? p : pt(x, y, b, p.w, p.a));
      ctx.fillRect(x * e - demi, y * e - demi, cote, cote);
    }
    ctx.globalCompositeOperation = "source-over";
  };

  // Un à-coup toutes les 2 à 4 images (mesure de la référence), tant que la carte est active.
  Carte.prototype.battre = function (maintenant) {
    var active = this.autonome ? this.autonome.actif === this :
      (this.pointeur && maintenant - this.dernierMouvement < 160);
    if (!active) {
      if (this.influence > 0 && maintenant >= this.prochainCoup) {
        this.influence = Math.max(0, this.influence - 0.25);
        this.prochainCoup = maintenant + 50;
        this.dessiner();
      }
      return;
    }
    if (maintenant < this.prochainCoup) return;
    this.prochainCoup = maintenant + (2 + Math.floor(Math.random() * 3)) * 1000 / 60;
    if (!this.autonome) this.influence = Math.min(1, this.influence + 0.35);
    this.aCoup();
  };

  function brancher(conteneur) {
    var elements = conteneur.querySelectorAll(".carte-vivante");
    if (elements.length !== 4) return;
    var calme = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var survol = window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    var autonome = survol ? null : { actif: null, rang: 0, jusqua: 0 };
    var cartes = Array.prototype.map.call(elements, function (el, i) { return new Carte(el, i, autonome); });

    if (calme) {
      cartes.forEach(function (c) { c.t = 1; c.points = c.pose(1); c.dessiner(); });
      window.addEventListener("resize", function () { cartes.forEach(function (c) { c.dimensionner(); }); });
      return;
    }

    if (survol) {
      cartes.forEach(function (c) {
        c.el.addEventListener("pointermove", function (ev) {
          var r = c.el.getBoundingClientRect();
          c.pointeur = [(ev.clientX - r.left) / r.width * L, (ev.clientY - r.top) / r.height * H];
          c.dernierMouvement = performance.now();
        });
        c.el.addEventListener("pointerleave", function () { c.dernierMouvement = 0; });
      });
    }

    var visible = true;
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entrees) { visible = entrees[0].isIntersecting; }).observe(conteneur);
    }

    function boucle(maintenant) {
      if (visible && !document.hidden) {
        if (autonome) {
          // Sans pointeur : chaque action se joue à son tour, puis toutes frémissent de temps en temps.
          var c = cartes[autonome.rang % 4];
          if (autonome.rang < 4) {
            autonome.actif = c;
            if (c.t >= 1) { autonome.rang += 1; autonome.actif = null; }
          } else if (maintenant > autonome.jusqua) {
            // une carte au hasard frémit 0,4 s, puis tout repose 1,6 s
            if (autonome.actif) { autonome.actif = null; autonome.jusqua = maintenant + 1600; }
            else { autonome.actif = cartes[Math.floor(Math.random() * 4)]; autonome.jusqua = maintenant + 400; }
          }
        }
        cartes.forEach(function (carte) { carte.battre(maintenant); });
      }
      window.requestAnimationFrame(boucle);
    }
    window.requestAnimationFrame(boucle);

    var attente = null;
    window.addEventListener("resize", function () {
      clearTimeout(attente);
      attente = setTimeout(function () { cartes.forEach(function (c) { c.dimensionner(); }); }, 120);
    });
  }

  function demarrer() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-cartes-vivantes]"), brancher);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", demarrer);
  else demarrer();
})();
