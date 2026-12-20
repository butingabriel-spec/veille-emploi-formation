(function () {
  "use strict";
  var NIV = { faible: 0, modere: 1, important: 2, critique: 3 };
  var NIV_LIB = { faible: "Faible", modere: "Modéré", important: "Important", critique: "Critique" };
  var TYPES = {
    presse: "Presse", institutionnel: "Institutionnel", controle_et_strategie: "Contrôle et stratégie",
    think_tanks: "Think tanks", medias_specialises: "Médias spécialisés", international: "International",
    academique: "Académique", jo: "Journal officiel", rss: "Flux RSS"
  };
  var etat = { texte: "", jours: 7, themes: new Set(), niveau: 0, dispositif: "", type: "" };
  var articles = [], meta = {};

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s || "").replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function sansAccents(s) { return (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
  function dateFr(iso, long) {
    var d = new Date(iso);
    return d.toLocaleDateString("fr-FR", long ? { weekday: "long", day: "numeric", month: "long", year: "numeric" } : { day: "numeric", month: "short" });
  }

  function charger() {
    Promise.all([
      fetch("data/articles.json", { cache: "no-store" }).then(function (r) { return r.json(); }),
      fetch("data/meta.json", { cache: "no-store" }).then(function (r) { return r.json(); })
    ]).then(function (res) {
      articles = res[0].filter(function (a) { return a.pertinent !== false; });
      meta = res[1];
      initialiser();
    }).catch(function () {
      $("maj").textContent = "Impossible de charger les données.";
    });
  }

  function initialiser() {
    if (meta.titre) { $("titre-site").textContent = meta.titre; document.title = meta.titre; }
    $("maj").textContent = "Mise à jour " + dateFr(meta.mise_a_jour, true) + " à " +
      new Date(meta.mise_a_jour).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) +
      " · " + articles.length + " articles archivés";

    var compteThemes = {}, dispositifs = {}, types = {};
    articles.forEach(function (a) {
      (a.themes || []).forEach(function (t) { compteThemes[t] = (compteThemes[t] || 0) + 1; });
      (a.dispositifs || []).forEach(function (d) { dispositifs[d] = (dispositifs[d] || 0) + 1; });
      types[a.type_source] = 1;
    });
    $("f-themes").innerHTML = (meta.themes || []).map(function (t) {
      return '<label><input type="checkbox" value="' + esc(t.id) + '"> <span>' + esc(t.label) + '</span><span class="n">' + (compteThemes[t.id] || 0) + "</span></label>";
    }).join("");
    Object.keys(dispositifs).sort().forEach(function (d) {
      $("f-dispositif").insertAdjacentHTML("beforeend", '<option value="' + esc(d) + '">' + esc(d) + " (" + dispositifs[d] + ")</option>");
    });
    Object.keys(types).sort().forEach(function (t) {
      $("f-type").insertAdjacentHTML("beforeend", '<option value="' + esc(t) + '">' + esc(TYPES[t] || t) + "</option>");
    });

    $("f-texte").addEventListener("input", function (e) { etat.texte = sansAccents(e.target.value.trim()); rendre(); });
    $("f-periode").addEventListener("click", function (e) {
      if (!e.target.dataset.j) return;
      etat.jours = +e.target.dataset.j;
      Array.prototype.forEach.call(this.children, function (b) { b.classList.toggle("actif", b === e.target); });
      rendre();
    });
    $("f-themes").addEventListener("change", function (e) {
      e.target.checked ? etat.themes.add(e.target.value) : etat.themes.delete(e.target.value); rendre();
    });
    $("f-niveau").addEventListener("change", function (e) { etat.niveau = +e.target.value; rendre(); });
    $("f-dispositif").addEventListener("change", function (e) { etat.dispositif = e.target.value; rendre(); });
    $("f-type").addEventListener("change", function (e) { etat.type = e.target.value; rendre(); });
    $("f-reset").addEventListener("click", function () { location.reload(); });

    bandeau();
    sante();
    rendre();
  }

  function bandeau() {
    var s = meta.derniere_semaine;
    if (!s) return;
    var html = "<h2>Synthèse de la semaine " + esc(s.libelle) + "</h2>";
    if (s.niveau) html += '<p><span class="niveau ' + esc(s.niveau) + '">Niveau d\'attention : ' + esc(NIV_LIB[s.niveau] || s.niveau) + "</span></p>";
    if (s.a_retenir && s.a_retenir.length) html += "<ul>" + s.a_retenir.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    html += '<p class="actions"><a href="' + esc(s.url) + '">Lire la note complète →</a>';
    if ((meta.semaines || []).length > 1) html += ' · <a href="semaines/">Notes précédentes</a>';
    html += "</p>";
    $("bandeau-semaine").innerHTML = html;
    $("bandeau-semaine").hidden = false;
  }

  function sante() {
    var lignes = meta.sante || [];
    var ko = lignes.filter(function (l) { return l.erreur; }).length;
    var vides = lignes.filter(function (l) { return !l.erreur && !l.articles; }).length;
    document.querySelector("#sante summary").textContent = "État des sources : " + lignes.length + " interrogées" +
      (ko ? ", " + ko + " en erreur" : "") + (vides ? ", " + vides + " sans résultat" : "");
    $("sante-contenu").innerHTML = "<table><tr><th>Source</th><th>Articles bruts</th><th>Statut</th></tr>" +
      lignes.map(function (l) {
        return "<tr><td>" + esc(l.source) + "</td><td>" + l.articles + "</td><td" + (l.erreur ? ' class="ko">' + esc(l.erreur) : ">OK") + "</td></tr>";
      }).join("") + "</table>";
  }

  function filtrer() {
    var limite = Date.now() - etat.jours * 864e5;
    return articles.filter(function (a) {
      if (new Date(a.date).getTime() < limite) return false;
      if (etat.themes.size && !(a.themes || []).some(function (t) { return etat.themes.has(t); })) return false;
      if (etat.niveau && (NIV[a.niveau] || 0) < etat.niveau) return false;
      if (etat.dispositif && (a.dispositifs || []).indexOf(etat.dispositif) < 0) return false;
      if (etat.type && a.type_source !== etat.type) return false;
      if (etat.texte) {
        var blob = sansAccents([a.titre, a.titre_fr, a.resume, a.extrait, a.source, (a.dispositifs || []).join(" ")].join(" "));
        if (blob.indexOf(etat.texte) < 0) return false;
      }
      return true;
    });
  }

  function carte(a) {
    var labels = {}; (meta.themes || []).forEach(function (t) { labels[t.id] = t.label; });
    var texte = a.resume || a.extrait || "";
    if (!a.resume && texte.length > 320) texte = texte.slice(0, 320) + "…";
    var html = '<article class="article"><h3><a href="' + esc(a.url) + '" target="_blank" rel="noopener">' + esc(a.titre_fr || a.titre) + "</a></h3>";
    html += '<div class="ligne-source">';
    if (a.niveau) html += '<span class="niveau ' + esc(a.niveau) + '">' + esc(NIV_LIB[a.niveau]) + "</span>";
    html += "<span>" + esc(a.source) + "</span><span>" + dateFr(a.date) + "</span>";
    if (a.autres_sources && a.autres_sources.length) html += "<span>+ " + a.autres_sources.length + " autre(s) source(s)</span>";
    html += "</div>";
    if (texte) html += "<p>" + esc(texte) + "</p>";
    if (a.pourquoi) html += '<p class="pourquoi"><b>Pourquoi c\'est important :</b> ' + esc(a.pourquoi) + "</p>";
    html += '<div class="etiquettes">';
    (a.themes || []).forEach(function (t) { html += '<span class="tag theme">' + esc(labels[t] || t) + "</span>"; });
    (a.dispositifs || []).forEach(function (d) { html += '<span class="tag">' + esc(d) + "</span>"; });
    html += "</div></article>";
    return html;
  }

  function rendre() {
    var liste = filtrer().sort(function (a, b) {
      var j = b.date.slice(0, 10).localeCompare(a.date.slice(0, 10));
      return j || ((NIV[b.niveau] || 0) - (NIV[a.niveau] || 0)) || (b.score - a.score);
    });
    $("compteur").textContent = liste.length + " article" + (liste.length > 1 ? "s" : "");
    if (!liste.length) { $("liste").innerHTML = '<p class="vide">Aucun article ne correspond à ces filtres.</p>'; return; }
    var html = "", jourCourant = "";
    liste.slice(0, 400).forEach(function (a) {
      var j = a.date.slice(0, 10);
      if (j !== jourCourant) { jourCourant = j; html += '<h2 class="jour">' + dateFr(a.date, true) + "</h2>"; }
      html += carte(a);
    });
    $("liste").innerHTML = html;
  }

  charger();
})();
