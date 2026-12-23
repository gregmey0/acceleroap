/* Gestion de l'étude : accueil, mise à jour des données, fiche des participants, préparation des
 * téléphones, réglages, exclusions. Présent seulement dans le logiciel (pas dans les fichiers transmis). */
(function () {
  "use strict";
  var A = App, h = A.h, add = A.add, btn = A.btn, ST = null, JOB = null, jeton = "", dirty = false, wasRunning = false, dismissed = false, home = false, toldOld = "";
  var esc = document.createElement("div");

  // ------------------------------------------------------------------ dialogue avec le serveur local
  function api(route, body, get) {
    return fetch("/api/" + route, get ? { headers: { "X-Jeton": jeton } } : { method: "POST", headers: { "X-Jeton": jeton, "Content-Type": "application/json" }, body: JSON.stringify(body || {}) })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j && j.erreur || "Erreur " + r.status); return j; }); }, function () { throw new Error("Le logiciel ne répond plus. Fermez cette fenêtre et relancez-le."); });
  }
  function fail(e) { dialogue("Action impossible", h("p", null, e.message || String(e)), [["Fermer", null, "sec"]]); }
  function dialogue(titre, contenu, boutons) {
    var d = h("dialog", { "aria-label": titre }, h("h2", null, titre), contenu), r = h("div", { class: "rang" });
    boutons.forEach(function (b) { add(r, btn(b[0], function () { if (b[1] && b[1]() === false) return; d.close(); }, b[2] || "")); });
    add(d, r); d.addEventListener("close", function () { d.remove(); }); document.body.appendChild(d); d.showModal(); return d;
  }
  function champ(label, input, aide) { return h("label", { class: "ch" }, h("span", null, label), input, aide && h("small", null, aide)); }
  function pick(input, kind) { return h("div", { class: "avec" }, input, ST.dialogues && btn("Parcourir", function () { api("parcourir", { type: kind, depart: input.value }).then(function (r) { if (r.chemin) { input.value = r.chemin; input.dispatchEvent(new Event("input")); } }, fail); }, "sec")); }

  // outils communs avec etudes.js, qui y ajoute l'écran des études, la remise à zéro et l'équipe
  var L = A.local = { api: api, fail: fail, dialogue: dialogue, champ: champ, pick: pick, state: function () { return ST; }, dirty: function () { return dirty; },
    load: function () { return load(); }, update: function (f, m) { update(f, m); }, openStudy: function (p) { return openStudy(p); }, chooseStudy: function () { chooseStudy(); }, demo: function () { demo(); }, jobBox: function () { jobBox(); } };

  // ------------------------------------------------------------------ étude ouverte
  function load() {
    return api("etat", null, true).then(function (s) {
      ST = s; if (!ST.etude) { A.setData(null); Q = null; return L.welcome(); }
      return api("donnees", null, true).catch(function (e) { fail(e); return null; }).then(function (d) { document.body.classList.remove("seul"); A.setData(d); var id = location.hash.slice(2), known = A.page() || id; if (!d || !d.jours.length) { if (["gens", "qr", "reglages"].indexOf(known) < 0) known = "demarrer"; } else if (!known || known === "demarrer" || home) known = "accueil"; home = false; A.setPage(known); A.render(); if (d && d.jours.length && ST.etude.a_recalculer && ST.etude.chemin !== toldOld) oldBase(); });
    }).catch(fail);
  }
  // base de la version 1 : lisible tout de suite, mais ses valeurs datent de l'ancien calcul
  function oldBase() {
    toldOld = ST.etude.chemin;
    dialogue("Étude de l'ancienne version", h("div", null,
      h("p", null, "Elle a été mise à niveau. Une copie de l'ancienne base est gardée à côté, sous le nom acceleroap_etude.sqlite.sauvegarde-v1.".replace("acceleroap_etude.sqlite", ST.etude.chemin.split(/[\\/]/).pop())),
      h("p", null, "Les valeurs affichées viennent encore de l'ancien calcul. Recalculez-les à partir des archives, surtout si un téléphone et un capteur portaient le même code : ils étaient mélangés.")),
      [["Plus tard", null, "sec"], ["Recalculer maintenant", function () { update(true); }]]);
  }
  function openStudy(p) { return api("etude/ouvrir", { chemin: p }).then(function () { A.setPage(""); history.replaceState(null, "", "#/"); Q = null; return load().then(L.opened); }, fail); }
  function chooseStudy() {
    if (ST.dialogues) return api("parcourir", { type: "etude" }).then(function (r) { if (r.chemin) openStudy(r.chemin); }, fail);
    var i = h("input", { type: "text", placeholder: "Dossier de l'étude" }); dialogue("Ouvrir une étude", champ("Chemin du dossier ou du fichier .sqlite", i), [["Annuler", null, "sec"], ["Ouvrir", function () { openStudy(i.value); }]]);
  }
  function demo() { dismissed = false; home = true; api("demonstration").then(function (j) { JOB = j; wasRunning = true; jobBox(); }, fail); }
  // ------------------------------------------------------------------ mise à jour des données
  function update(full, mdp) {
    var run = function (mdp) { dismissed = false; api("actualiser", { mdp: mdp, complet: !!full }).then(function (j) { JOB = j; wasRunning = true; jobBox(); }, function (e) { if (e.message === "MOT_DE_PASSE") ask(); else fail(e); }); };
    var ask = function () { var i = h("input", { type: "password", autocomplete: "off" }); dialogue("Mot de passe Nextcloud", h("div", { class: "form" }, h("p", { style: "margin:0" }, "Mot de passe d'application de " + ST.etude.utilisateur + ". Il est gardé en mémoire jusqu'à la fermeture du logiciel, jamais enregistré."), champ("Mot de passe d'application", i, "À créer dans Nextcloud : Paramètres personnels, Sécurité.")), [["Annuler", null, "sec"], ["Récupérer les archives", function () { run(i.value); }]]); i.focus(); };
    run(mdp);
  }
  function jobBox() {
    var old = document.querySelector(".travail"); if (!JOB || dismissed) { if (old) old.remove(); return; }
    var open = old && old.querySelector("details") && old.querySelector("details").open, b = h("div", { class: "travail", role: "status" }), run = JOB.en_cours, r = JOB.resultat || {};
    var pct = JOB.total ? Math.round(100 * JOB.fait / JOB.total) : null, title = run ? JOB.nom : JOB.erreur ? (JOB.nom.indexOf("Appariement") === 0 ? "Appariement impossible" : "Mise à jour interrompue") : JOB.annule ? "Arrêté" : r.demo ? "Démonstration prête" : r.apparie ? r.apparie.participant + " entre dans l'étude de validation" : (r.participants_mis_a_jour || []).length ? A.pl(r.participants_mis_a_jour.length, "participant mis à jour", "participants mis à jour") : "Aucune nouvelle journée";
    add(b, h("h2", null, title)); if (run) add(b, [h("p", { class: "petit" }, JOB.annule ? "Arrêt après le participant en cours…" : JOB.texte), h("div", { class: "barre" + (pct === null ? " ind" : "") }, h("i", { style: pct === null ? null : "width:" + pct + "%" }))]);
    if (r.apparie) add(b, h("p", null, r.apparie.minutes ? A.pl(r.apparie.journees, "journée commune", "journées communes") + ", " + G.hm(r.apparie.minutes) + " portées ensemble." : r.apparie.enregistrees >= 2 ? "Les deux appareils ont enregistré ensemble pendant " + G.hm(r.apparie.enregistrees) + ", mais " + (r.apparie.capteur_non_porte > r.apparie.enregistrees / 2 ? "le capteur semble n'avoir pas été porté" : "l'un des deux semble posé ou non porté") + " pendant ce temps. Choisissez « Enregistrés en même temps » pour les comparer quand même." : "Aucune minute enregistrée par les deux appareils à la fois : vérifiez l'horloge du capteur."));
    if (JOB.erreur) add(b, h("p", null, JOB.erreur)); if ((r.en_erreur || []).length) add(b, h("p", null, "Analyse impossible pour " + r.en_erreur.join(", ") + " : voir le journal."));
    var d = h("details", { style: "margin-top:10px" }, h("summary", { class: "petit" }, "Journal"), h("div", { class: "journal" }, JOB.journal.join("\n") || "Vide")); if (open || JOB.erreur) d.open = true; add(b, d);
    add(b, h("div", { class: "rang", style: "justify-content:flex-end" }, run ? btn("Arrêter", function () { api("annuler"); }, "sec mini") : btn("Fermer", function () { dismissed = true; jobBox(); }, "sec mini")));
    if (old) old.replaceWith(b); else document.body.appendChild(b); var j = b.querySelector(".journal"); j.scrollTop = j.scrollHeight;
  }
  function listen() {
    var es = new EventSource("/presence?jeton=" + encodeURIComponent(jeton));
    es.onmessage = function (e) { var j = JSON.parse(e.data); if (!j) return; if (!JOB && !j.en_cours) { JOB = j; dismissed = true; return; } JOB = j; if (j.en_cours) { wasRunning = true; dismissed = false; } jobBox(); if (!j.en_cours && wasRunning) { wasRunning = false; A.say(j.erreur ? j.nom + " : interrompu" : (j.resultat || {}).apparie ? "Capteur analysé" : "Mise à jour terminée"); if (!dirty) load(); } };
    es.addEventListener("equipe", function (e) { L.teamEvent(JSON.parse(e.data)); });
    es.onerror = function () { es.close(); setTimeout(function () { fetch("/api/etat", { headers: { "X-Jeton": jeton } }).then(function () { listen(); }, function () { add(document.body, h("div", { class: "travail" }, h("h2", null, "Logiciel arrêté"), h("p", null, "Fermez cette fenêtre et relancez AccéléroAP. Les données déjà analysées sont enregistrées."))); }); }, 800); };
  }

  // ------------------------------------------------------------------ première étape d'une étude vide
  function pageStart(v) {
    var e = ST.etude, src = e.source === "nextcloud" ? !!(e.webdav && e.utilisateur) : !!e.dossier;
    if (e.debut) add(v, A.msg("info", "Cette étude compte les mesures faites à partir du " + L.say(e.debut) + ". Celles d'avant, même présentes sur le dépôt, sont ignorées.", btn("Modifier", function () { A.go("reglages"); }, "sec mini")));
    add(v, h("div", { class: "bloc" }, h("h2", null, "Trois étapes avant les premiers résultats"), h("ul", { class: "liste" },
      h("li", { class: src ? "ok" : "neu" }, A.ico(src ? "ok" : "neu"), h("div", null, h("b", null, "Indiquer où arrivent les archives"), h("div", { class: "sous petit" }, src ? (e.source === "nextcloud" ? "Dépôt Nextcloud de " + e.utilisateur : e.dossier) : "Un dossier de cet ordinateur ou le dépôt Nextcloud.")), btn(src ? "Modifier" : "Choisir", function () { A.go("reglages"); }, src ? "sec mini" : "mini")),
      h("li", { class: "neu" }, A.ico("neu"), h("div", null, h("b", null, "Inscrire les participants et préparer les téléphones"), h("div", { class: "sous petit" }, "Un code QR par participant règle l'appli sans rien saisir.")), btn("Participants", function () { A.go("gens"); }, "sec mini"), btn("Codes QR", function () { A.go("qr"); }, "sec mini")),
      h("li", { class: "neu" }, A.ico("neu"), h("div", null, h("b", null, "Récupérer les journées"), h("div", { class: "sous petit" }, "Dès qu'un téléphone a envoyé une journée. À refaire aussi souvent que vous voulez.")), h("button", { class: "btn mini", type: "button", disabled: !src, onclick: function () { update(false); } }, "Actualiser les données")))));
  }

  // ------------------------------------------------------------------ fiche des participants
  var REG = null;
  function pagePeople(v) {
    var box = h("div", { class: "bloc" }, h("p", { class: "sous" }, "Chargement…")); add(v, box);
    if (dirty && REG) return drawPeople(box);
    api("participants", null, true).then(function (r) { REG = r; dirty = false; if (box.isConnected) drawPeople(box); }, fail);
  }
  function calc(row) { var t = parseFloat(String(row.taille_cm || "").replace(",", ".")), p = parseFloat(String(row.poids_kg || "").replace(",", ".")); row.imc = t && p ? (p / Math.pow(t / 100, 2)).toFixed(1).replace(".", ",") : ""; }
  function drawPeople(box) {
    box.textContent = ""; var data = new Set(REG.codes_donnees), have = new Set(REG.lignes.map(function (r) { return r.participant; })), miss = REG.codes_donnees.filter(function (c) { return !have.has(c); }), errs = h("div");
    var mark = function () { if (!dirty) { dirty = true; save.disabled = false; } };
    var save = btn("Enregistrer la fiche", function () { api("participants/enregistrer", { lignes: REG.lignes, libres: REG.colonnes.filter(function (c) { return c.libre; }).map(function (c) { return c.k; }) }).then(function (r) { errs.textContent = ""; if (r.erreurs) { add(errs, A.msg("ale", h("div", null, h("p", null, h("b", null, "À corriger avant d'enregistrer")), h("ul", { style: "margin:4px 0 0;padding-left:18px" }, r.erreurs.map(function (e) { return h("li", null, (e.participant || "Sans code") + " : " + e.message); }))))); errs.scrollIntoView({ block: "nearest" }); return; } dirty = false; A.say("Fiche enregistrée"); load(); }, fail); }); save.disabled = !dirty;
    if (miss.length) add(box, A.msg("att", A.pl(miss.length, "code reçu n'est pas dans la fiche", "codes reçus ne sont pas dans la fiche") + " : " + miss.join(", ") + ".", btn("Les ajouter", function () { miss.forEach(function (c) { REG.lignes.push(blank(c)); }); mark(); drawPeople(box); }, "sec mini")));
    add(box, [errs, h("div", { class: "rang", style: "margin-bottom:12px" }, save, btn("Ajouter des participants", function () { var n = h("input", { type: "number", min: 1, max: 200, value: 1 }); dialogue("Ajouter des participants", h("div", { class: "form" }, champ("Combien ?", n, "Chacun reçoit un code d'anonymat tiré au hasard, que vous pouvez modifier.")), [["Annuler", null, "sec"], ["Ajouter", function () { api("participants/codes", { nombre: n.value }).then(function (r) { r.codes.forEach(function (c) { REG.lignes.push(blank(c)); }); mark(); drawPeople(box); }, fail); }]]); n.select(); }, "sec"),
      btn("Ajouter une colonne", function () { var i = h("input", { type: "text", placeholder: "service, poste, établissement…" }); dialogue("Ajouter une colonne", champ("Nom de la colonne", i, "Elle servira de filtre et de critère de comparaison dans les résultats."), [["Annuler", null, "sec"], ["Ajouter", function () { var k = i.value.trim(); if (!k || REG.colonnes.some(function (c) { return c.k === k; })) return; REG.colonnes.push({ k: k, label: k, type: "text", libre: true }); REG.lignes.forEach(function (r) { r[k] = ""; }); mark(); drawPeople(box); }]]); i.focus(); }, "sec"), h("span", { class: "pousse" }), btn("Ouvrir dans Excel", function () { api("ouvrir", { quoi: "fiche" }).catch(fail); }, "nu"))]);
    if (!REG.lignes.length) return add(box, A.empty("La fiche est vide", "Ajoutez vos participants : le code relie la personne à ses journées, sans son nom."));
    var gl = Array.from(new Set(REG.lignes.map(function (r) { return r.groupe; }).filter(Boolean))), tb = h("tbody");
    REG.lignes.forEach(function (r, i) {
      var tr = h("tr", null, h("td", { class: "g" }, A.etat(data.has(r.participant) ? "ok" : "neu", data.has(r.participant) ? "Données reçues" : "En attente")));
      REG.colonnes.forEach(function (c) {
        if (c.type === "calc") return add(tr, h("td", { class: "calc", "data-calc": c.k }, r[c.k] || "–"));
        var e = c.type === "sexe" ? h("select", { "aria-label": c.label }, ["", "F", "H", "Autre"].map(function (x) { return h("option", { value: x, selected: x === (r[c.k] || "") }, x || "–"); })) : h("input", { type: "text", value: r[c.k] || "", "aria-label": c.label + " " + r.participant, placeholder: c.type === "date" ? "JJ/MM/AAAA" : null, list: c.k === "groupe" ? "groupes" : null, inputmode: c.type === "number" ? "decimal" : null, style: "min-width:" + (c.k === "remarques" ? 180 : c.k === "participant" ? 92 : c.type === "number" ? 74 : 112) + "px" });
        e.addEventListener(c.type === "sexe" ? "change" : "input", function () { r[c.k] = c.k === "participant" ? e.value.toUpperCase().trim() : e.value; mark(); if (c.k === "taille_cm" || c.k === "poids_kg") { calc(r); tr.querySelector("[data-calc=imc]").textContent = r.imc || "–"; } if (c.k === "participant") e.setAttribute("aria-invalid", String(!/^[A-Z]{3}[0-9]{3}$/.test(r.participant) && !data.has(r.participant))); });
        add(tr, h("td", { class: "g" }, e));
      });
      add(tr, h("td", null, btn("Retirer", function () { var go = function () { REG.lignes.splice(i, 1); mark(); drawPeople(box); }; if (data.has(r.participant)) dialogue("Retirer " + r.participant + " de la fiche ?", h("p", null, "Ses journées restent dans la base. Pour ne plus les compter, excluez-les depuis la page Journée."), [["Annuler", null, "sec"], ["Retirer de la fiche", go]]); else go(); }, "nu mini"))); add(tb, tr);
    });
    add(box, [h("datalist", { id: "groupes" }, gl.map(function (g) { return h("option", { value: g }); })), h("div", { class: "cadre" }, h("table", { class: "fiche" }, h("thead", null, h("tr", null, h("th", { class: "g" }, "État"), REG.colonnes.map(function (c) { return h("th", { class: "g" }, c.label); }), h("th"))), tb)), h("p", { class: "aide" }, "L'âge est calculé à la date d'inclusion, à l'enregistrement. La semaine 1 de l'étude commence à cette date. Date de naissance et remarques ne sont jamais copiées dans les fichiers de résultats."), h("p", { class: "aide" }, "Fichier : " + REG.chemin)]);
  }
  function blank(code) { var r = {}; REG.colonnes.forEach(function (c) { r[c.k] = ""; }); r.participant = code; return r; }

  // ------------------------------------------------------------------ préparation des téléphones
  // réglages des téléphones : gardés avec l'étude, sauf les deux mots de passe
  var Q = null;
  function pageQr(v) {
    if (!Q) { Q = { e: 1, h: 11, w: 0, o: 7500, r: "08:15", ron: true, j: 1, l: "poche_avant", k: "", u: "", p: "" }; try { Object.assign(Q, JSON.parse(ST.etude.telephones || "{}")); } catch (x) { /* réglages illisibles : valeurs habituelles */ } }
    var out = h("div"), I = function (k, type, at) { return h("input", Object.assign({ type: type, value: Q[k], oninput: function (e) { Q[k] = type === "number" ? Number(e.target.value) : e.target.value.trim(); } }, at || {})); }, C = function (k, t) { return h("label", { class: "case" }, h("input", { type: "checkbox", checked: !!Q[k], onchange: function (e) { Q[k] = e.target.checked ? 1 : 0; } }), h("span", null, t)); };
    add(v, h("div", { class: "bloc nonimp" }, h("p", null, "Chaque participant scanne son code à la première ouverture de l'appli : son code d'anonymat, l'envoi des données et les réglages de l'étude sont remplis sans rien saisir."),
      h("div", { class: "form" }, h("fieldset", null, h("legend", null, "Envoi des journées"), h("div", { class: "deux" }, champ("Lien de dépôt Nextcloud", I("u", "text", { placeholder: "https://cloud.exemple.fr/s/…", spellcheck: "false" }), "Partage en mode « Dépôt de fichiers » : on peut y déposer, pas y lire."), champ("Mot de passe du lien", I("p", "text", { autocomplete: "off" }), "S'il y en a un. Il n'est pas enregistré ici.")), C("w", "Envoyer seulement en Wi-Fi")),
        h("fieldset", null, h("legend", null, "Mesure"), h("div", { class: "deux" }, champ("Arrêt automatique après (heures)", I("h", "number", { min: 1, max: 24 })), champ("Emplacement du téléphone", h("select", { onchange: function (e) { Q.l = e.target.value; } }, [["poche_avant", "Poche avant du pantalon"], ["poche_arriere", "Poche arrière"], ["ceinture", "Ceinture ou brassard"], ["veste", "Poche de veste ou de blouse"], ["sac", "Sac"], ["main", "Variable"]].map(function (x) { return h("option", { value: x[0], selected: x[0] === Q.l }, x[1]); }))), champ("Rappel du matin", I("r", "time"))), C("ron", "Activer le rappel"), C("j", "Rappel du lundi au vendredi seulement"), C("e", "Mode étude : le participant ne voit pas ses résultats pendant la mesure")),
        h("fieldset", null, h("legend", null, "Protection des réglages"), champ("Code de l'espace investigateur (4 à 8 chiffres, facultatif)", I("k", "text", { inputmode: "numeric", maxlength: 8, style: "max-width:160px" }), "Demandé pour modifier les réglages de l'étude sur le téléphone. Il évite les changements par erreur, ce n'est pas une sécurité forte."))),
      h("div", { class: "rang", style: "margin-top:18px" }, btn("Créer les codes des participants", function () { api("participants", null, true).then(function (r) { var c = r.lignes.map(function (x) { return x.participant; }).filter(Boolean); if (!c.length) return fail(new Error("La fiche des participants est vide. Ajoutez-les d'abord.")); make(c); }, fail); }, "", "qr"), btn("Créer un code sans participant", function () { make([""]); }, "sec"))), out);
    function make(codes) {
      var b = Object.assign({}, Q, { codes: codes }); if (!Q.ron) b.r = ""; delete b.ron;
      api("qr", b).then(function (r) {
        var g = {}; Object.keys(Q).forEach(function (k) { if (k !== "p" && k !== "k") g[k] = Q[k]; }); ST.etude.telephones = JSON.stringify(g); api("etude/telephones", { reglages: g }).catch(fail);
        out.textContent = ""; if (r.erreurs) return add(out, A.msg("ale", r.erreurs.join(" ")));
        if (!Q.u) add(out, h("div", { class: "nonimp" }, A.msg("att", "Sans lien de dépôt, les journées resteront sur les téléphones : il faudra les partager à la main.")));
        add(out, h("div", { class: "bloc" }, h("div", { class: "rang nonimp", style: "margin-bottom:14px" }, h("h2", { style: "flex:1" }, A.pl(r.codes.length, "code prêt", "codes prêts")), btn("Imprimer", function () { print(); }, "", "imp")), Q.p && h("p", { class: "aide nonimp", style: "margin-bottom:12px" }, "Ces codes contiennent le mot de passe du lien de dépôt : remettez à chacun le sien et ne les publiez pas."),
          h("div", { class: "qrs" }, r.codes.map(function (c) { return h("div", { class: "qr" }, h("b", null, c.code || "AccéléroAP"), h("div", { html: c.svg }), h("p", null, "Ouvrez AccéléroAP, touchez « Scanner mon code », puis visez ce carré.")); }))));
        out.scrollIntoView({ behavior: "smooth", block: "start" });
      }, fail);
    }
  }

  // ------------------------------------------------------------------ réglages de l'étude
  function pageSettings(v) {
    var e = Object.assign({}, ST.etude), p = Object.assign({}, ST.etude.parametres), I = function (o, k, type, at) { return h("input", Object.assign({ type: type || "text", value: o[k], oninput: function (x) { o[k] = type === "number" ? Number(x.target.value) : x.target.value; } }, at || {})); };
    var S = function (o, k, items, num) { return h("select", { onchange: function (x) { o[k] = num ? Number(x.target.value) : x.target.value; } }, items.map(function (x) { return h("option", { value: x[0], selected: String(x[0]) === String(o[k]) }, x[1]); })); };
    var src = h("div"), drawSrc = function () { src.textContent = ""; add(src, h("div", { style: "margin:0 0 10px" }, A.choix([["dossier", "Un dossier de cet ordinateur"], ["nextcloud", "Le dépôt Nextcloud"]], e.source, function (x) { e.source = x; drawSrc(); }, "Origine")));
      if (e.source === "nextcloud") add(src, h("div", { class: "form" }, champ("Adresse WebDAV du dossier de dépôt", I(e, "webdav", "text", { placeholder: "https://cloud.exemple.fr/remote.php/dav/files/identifiant/AcceleroAP_depot", spellcheck: "false" }), "Dans Nextcloud : Fichiers, Paramètres des fichiers, WebDAV. Ajoutez le nom du dossier à la fin."), champ("Votre identifiant Nextcloud", I(e, "utilisateur", "text", { style: "max-width:280px" }), "Le mot de passe d'application est demandé à la première actualisation.")));
      else { var i = I(e, "dossier"); add(src, champ("Dossier des archives des téléphones (.zip)", pick(i, "dossier"), "Les fichiers de capteurs qui s'y trouvent sont laissés de côté : ils s'ajoutent par participant dans « Analyse comparative ».")); } };
    drawSrc(); var hor = h("div", { class: "deux" }), drawHor = function () { hor.textContent = ""; if (p.periode_mode === "horaires") add(hor, [champ("De", I(p, "periode_debut", "time")), champ("À", I(p, "periode_fin", "time"))]); }; drawHor();
    var per = S(p, "periode_mode", [["enregistrement", "Toute la durée enregistrée"], ["horaires", "Seulement entre deux heures"]]); per.addEventListener("change", drawHor); var pf = I(e, "participants", "text", { placeholder: "participants.csv, à côté de la base" });
    var save = function (then) { api("etude/reglages", { etude: { titre: e.titre, source: e.source, dossier: e.dossier, webdav: e.webdav, utilisateur: e.utilisateur, axivity_emplacement: e.axivity_emplacement, participants: e.participants, debut: e.debut, fin: e.fin, seulement_fiche: e.seulement_fiche }, parametres: p }).then(function (s) { var sig = function (x) { return JSON.stringify([x.parametres, x.axivity_emplacement, x.debut, x.fin, x.seulement_fiche]); }, old = sig(ST.etude); ST = s; A.say("Réglages enregistrés"); var chg = old !== sig(s.etude); if (then || (chg && A.data())) { home = true; update(false); } else { A.rail(); A.go(A.data() ? "accueil" : "demarrer"); } }, fail); };
    // un autre dépôt dans une étude qui a déjà des journées : nouvelle étude, ou suite de celle-ci ?
    var check = function (then) { var o = ST.etude, was = o.source === "nextcloud" ? o.webdav : o.dossier, is = e.source === "nextcloud" ? e.webdav : e.dossier, same = function (x) { return String(x || "").trim().replace(/[\\/]+$/, ""); }; if (A.data() && same(was) && same(is) && same(was) !== same(is)) L.depotChanged(e, function () { save(then); }); else save(then); };
    add(v, h("div", { class: "bloc" }, h("div", { class: "form" }, champ("Nom de l'étude", I(e, "titre"), "Affiché dans le logiciel et sur les bilans individuels."), h("fieldset", null, h("legend", null, "Où arrivent les archives"), src), L.scope(e), h("fieldset", null, h("legend", null, "Capteurs de l'analyse comparative"), champ("Portés d'habitude à", S(e, "axivity_emplacement", [["hanche", "la hanche"], ["poignet", "le poignet"]]), "Détermine leurs seuils d'intensité. Modifiable pour chaque participant, sans effet sur les téléphones.")))));
    add(v, h("div", { class: "bloc" }, h("h2", null, "Règles d'analyse"), h("p", { class: "sous petit" }, "Fixez-les avant de regarder les résultats. Tout changement recalcule la base."), h("div", { class: "form" },
      h("div", { class: "deux" }, champ("Durée de port minimale d'une journée valide (heures)", I(p, "port_min_h", "number", { min: 0.5, max: 24, step: 0.5 })), champ("Période analysée", per)), hor,
      h("div", { class: "deux" }, champ("Seuils d'intensité (ENMO) des téléphones", S(p, "jeu_enmo", [["hanche_hildebrand", "Hanche, ActiGraph (Hildebrand)"], ["hanche_geneactiv_hildebrand", "Hanche, GENEActiv (Hildebrand)"], ["poignet_hildebrand", "Poignet (Hildebrand)"]]), "Aucun de ces seuils n'a été établi pour un téléphone en poche."), champ("Classer l'intensité par tranches de", S(p, "classification_s", [[60, "60 secondes"], [5, "5 secondes"]], true)), champ("Durée minimale d'une période de MVPA (min)", I(p, "bout_mvpa_min", "number", { min: 1, max: 60 })), champ("Période sédentaire « longue » à partir de (min)", I(p, "sed_long_min", "number", { min: 5, max: 180 }))),
      h("label", { class: "case" }, h("input", { type: "checkbox", checked: p.regle_pose, onchange: function (x) { p.regle_pose = x.target.checked; } }), h("span", null, "Ne pas compter le téléphone posé sur un meuble (recommandé)")), champ("Fiche des participants", pick(pf, "fiche"), "Laissez vide pour utiliser participants.csv dans le dossier de l'étude."))));
    add(v, h("div", { class: "rang" }, btn("Enregistrer", function () { check(false); }), btn("Enregistrer et actualiser les données", function () { check(true); }, "sec")));
    add(v, h("div", { class: "bloc", style: "margin-top:24px" }, h("h2", null, "Fichiers de l'étude"), h("p", { class: "sous petit" }, ST.etude.dossier_etude), h("div", { class: "rang" }, btn("Ouvrir le dossier", function () { api("ouvrir", { quoi: "dossier" }).catch(fail); }, "sec"), A.data() && btn("Tout recalculer", function () { update(true); }, "sec"), btn("Nouvelle étude à partir de celle-ci", function () { L.newStudy({ modele: true, utilisateur: ST.etude.utilisateur }); }, "sec"))));
    var zero = h("div", { class: "bloc" }, h("h2", null, "Remettre l'étude à zéro"), h("p", null, "Pour écarter les essais avant le vrai recueil : l'étude repart vide et ignore toutes les mesures faites avant la date choisie. La version actuelle est rangée à part."), btn("Remettre à zéro", function () { L.reset(); }, "sec")); add(v, zero); L.oldVersions(zero);
  }

  // ------------------------------------------------------------------ capteurs : étude « Validation du logiciel »
  function pairing(p, edit) {
    var D = A.data(), phones = A.uniq(D.jours.filter(function (d) { return d.source === "telephone"; }).map(function (d) { return d.participant; })).sort(), done = new Set(D.validation.capteurs.map(function (c) { return c.participant; }));
    api("capteur/fichiers", null, true).then(function (r) {
      var mine = r.capteurs.filter(function (c) { return edit && c.participant === p; }), F = mine.map(function (c) { return c.chemin; }), who = p || phones.filter(function (x) { return !done.has(x); })[0] || phones[0], days = h("small"), list = h("ul", { class: "liste", style: "margin:0" }), typed = h("input", { type: "text", placeholder: "Chemin du fichier .cwa ou .gt3x", spellcheck: "false" });
      var sel = h("select", { disabled: edit, onchange: function () { who = sel.value; info(); } }, phones.map(function (x) { return h("option", { value: x, selected: x === who }, x + (done.has(x) && !edit ? " (déjà apparié)" : "")); }));
      var info = function () { days.textContent = "Mesuré par son téléphone : " + D.jours.filter(function (d) { return d.participant === who && d.source === "telephone"; }).map(function (d) { return A.dm(d.date); }).join(", "); };
      var draw = function () { list.textContent = ""; F.forEach(function (f, i) { add(list, h("li", { style: "padding:5px 0" }, h("div", { style: "overflow-wrap:anywhere" }, h("b", null, f.split(/[\\/]/).pop()), h("div", { class: "sous petit" }, f)), btn("Enlever", function () { F.splice(i, 1); draw(); }, "nu mini"))); }); };
      var push = function (x) { x.forEach(function (f) { f = f.trim().replace(/^"|"$/g, ""); if (f && F.indexOf(f) < 0) F.push(f); }); draw(); };
      var place = h("select", null, [["hanche", "la hanche"], ["poignet", "le poignet"]].map(function (x) { return h("option", { value: x[0], selected: x[0] === (mine[0] && mine[0].emplacement || ST.etude.axivity_emplacement) }, x[1]); })), corr = h("input", { type: "text", inputmode: "decimal", value: mine[0] ? String(mine[0].correction_s || 0).replace(".", ",") : "0", style: "max-width:120px" });
      info(); draw();
      dialogue(edit ? "Capteur de " + p : "Apparier un participant", h("div", { class: "form" }, champ("Participant", sel), days,
        h("fieldset", null, h("legend", null, "Fichiers du capteur"), list, ST.dialogues ? btn("Choisir les fichiers", function () { api("parcourir", { type: "capteur", depart: F.length ? F[0].replace(/[\\/][^\\/]*$/, "") : "" }).then(function (r) { push(r.chemins || []); }, fail); }, "sec") : h("div", { class: "avec" }, typed, btn("Ajouter", function () { push([typed.value]); typed.value = ""; }, "sec")),
          h("p", { class: "aide" }, "Axivity (.cwa) ou ActiGraph (.gt3x). Les fichiers restent où ils sont et ne sont pas modifiés. Seules les journées mesurées aussi par le téléphone sont lues.")),
        h("div", { class: "deux" }, champ("Porté à", place), champ("Correction de l'horloge (secondes)", corr, "0 en général. À remplir si le capteur n'était pas à l'heure : elle est ajoutée à son horloge."))),
        [["Annuler", null, "sec"], [edit ? "Relire le capteur" : "Apparier", function () { if (typed.value) push([typed.value]); if (!F.length) { A.say("Choisissez au moins un fichier"); return false; } launch(who, F, place.value, corr.value, edit); }]]);
    }, fail);
  }
  function launch(p, files, place, corr, replace) { dismissed = false; A.params.vv = "jour"; A.params.vj = p; api("capteur/ajouter", { participant: p, fichiers: files, emplacement: place, correction_s: corr, remplacer: !!replace }).then(function (j) { JOB = j; wasRunning = true; jobBox(); }, fail); }
  A.hooks.capteur = {
    add: function (p) { pairing(p, !!p); },
    shift: function (p, cs, lag) {
      api("capteur/fichiers", null, true).then(function (r) {
        var mine = r.capteurs.filter(function (c) { return c.participant === p; }), corr = (mine[0].correction_s || 0) - 60 * lag;
        dialogue("Recaler le capteur de " + p + " ?", h("p", null, "Le capteur semble " + (lag > 0 ? "en avance" : "en retard") + " de " + A.pl(Math.abs(lag), "minute") + " sur le téléphone. Son fichier sera relu avec une correction de " + G.fmt(corr, 0) + " secondes. L'estimation est à la minute près : vérifiez ensuite que les deux courbes se superposent."), [["Annuler", null, "sec"], ["Recaler", function () { launch(p, mine.map(function (c) { return c.chemin; }), mine[0].emplacement, String(corr), true); }]]);
      }, fail);
    },
    remove: function (p) { dialogue("Retirer " + p + " de l'étude de validation ?", h("p", null, "Les mesures de son capteur seront retirées de la base. Son fichier et ses journées de téléphone ne sont pas touchés : vous pourrez l'apparier de nouveau."), [["Annuler", null, "sec"], ["Retirer", function () { api("capteur/retirer", { participant: p }).then(load, fail); }]]); },
    cut: function (p, d, a, z, on) { api("validation/plage", { participant: p, date: d, debut: a, fin: z, retirer: on }).then(function () { var R = A.data().validation.retraits; if (on) R.push([p, d, a, z]); else A.data().validation.retraits = R.filter(function (r) { return !(r[0] === p && r[1] === d && r[2] === a && r[3] === z); }); A.say(on ? "Plage retirée des deux appareils" : "Plage rétablie"); A.body(); }, fail); }
  };

  A.hooks.classes = {
    grid: function (days) { api("classes/grille", { journees: days }).then(function (r) { dialogue("Grille créée", h("p", { style: "overflow-wrap:anywhere" }, "Remplissez la colonne « observation », enregistrez au format CSV, puis revenez ici. Fichier : " + r.chemin), [["Fermer", null, "sec"], ["Ouvrir le dossier", function () { api("ouvrir", { quoi: "classes" }).catch(fail); }]]); }, fail); },
    learn: function (done) {
      var run = function (f) { if (!f) return; A.say("Apprentissage en cours"); api("classes/apprendre", { chemin: f }).then(done, fail); };
      if (ST.dialogues) return api("parcourir", { type: "csv", depart: ST.etude.dossier_etude }).then(function (r) { run(r.chemin); }, fail);
      var i = h("input", { type: "text", placeholder: "Chemin de la grille remplie (.csv)" }); dialogue("Grille remplie", champ("Fichier CSV", i), [["Annuler", null, "sec"], ["Apprendre", function () { run(i.value.trim()); }]]);
    },
    open: function () { api("ouvrir", { quoi: "classes" }).catch(fail); }
  };

  // ------------------------------------------------------------------ branchement dans la page
  A.register({ id: "demarrer", t: "Démarrer", ico: "accueil", grp: "Étude", f: pageStart, data: false, vide: true, avant: "accueil", sous: "" });
  A.register({ id: "gens", t: "Participants", ico: "gens", grp: "Étude", f: pagePeople, data: false, avant: "suivi", sous: "Codes d'anonymat, groupes et caractéristiques." });
  A.register({ id: "qr", t: "Préparer les téléphones", ico: "qr", grp: "Outils", f: pageQr, data: false, sous: "Un code QR par participant." });
  A.register({ id: "reglages", t: "Réglages", ico: "regl", grp: "Outils", f: pageSettings, data: false, sous: "" });
  A.hooks.titre = function () { return ST && ST.etude ? ST.etude.titre || ST.etude.dossier_etude : ""; };
  A.hooks.version = function () { return ST ? ST.version : ""; };
  A.hooks.actions = function (p) {
    if (!ST || !ST.etude || p.id === "reglages" || p.id === "demarrer") return null; var out = [];
    if (ST.etude.excel && (p.id === "table" || p.id === "accueil")) out.push(btn("Ouvrir l'Excel", function () { api("ouvrir", { quoi: "excel" }).catch(fail); }, "sec"));
    if (p.id === "bilan") out.push(btn("Ouvrir les bilans à transmettre", function () { api("ouvrir", { quoi: "bilans" }).catch(fail); }, "sec"));
    if (p.id === "accueil") out.push(btn("Page à transmettre", function () { api("ouvrir", { quoi: "page" }).catch(fail); }, "sec"));
    if (p.id === "accueil" || p.id === "suivi") out.push(btn("Actualiser les données", function () { update(false); }, "", "maj")); return out;
  };
  A.hooks.quitter = function () { if (!dirty || A.page() !== "gens") return true; if (!confirm("La fiche des participants n'est pas enregistrée. Quitter cette page sans enregistrer ?")) return false; dirty = false; return true; };
  A.hooks.exclure = function (d) {
    if (d.exclu) return btn("Réintégrer cette journée", function () { api("exclusion", { participant: d.participant, source: d.source, date: d.date, motif: null }).then(load, fail); }, "sec");
    return btn("Exclure cette journée", function () { var i = h("input", { type: "text", placeholder: "Téléphone oublié au bureau" }); dialogue("Exclure la journée du " + A.dm(d.date) + " de " + d.participant + " ?", h("div", { class: "form" }, h("p", { style: "margin:0" }, "Elle ne comptera plus dans les résultats. Rien n'est effacé, et vous pourrez la réintégrer."), champ("Motif", i, "Conservé dans la base et dans l'Excel.")), [["Annuler", null, "sec"], ["Exclure", function () { if (!i.value.trim()) { i.setAttribute("aria-invalid", "true"); i.focus(); return false; } api("exclusion", { participant: d.participant, source: d.source, date: d.date, motif: i.value }).then(load, fail); }]]); i.focus(); }, "sec");
  };
  addEventListener("beforeunload", function (e) { if (dirty) e.preventDefault(); });

  var m = /jeton=([\w-]+)/.exec(location.hash); try { jeton = m ? m[1] : sessionStorage.getItem("jeton") || ""; sessionStorage.setItem("jeton", jeton); } catch (e) { jeton = m ? m[1] : ""; }
  if (m) history.replaceState(null, "", "#/"); load().then(listen);
})();
