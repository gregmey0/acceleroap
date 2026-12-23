/* Choix de l'étude à l'ouverture, nouvelle étude, remise à zéro et travail à plusieurs.
 * Chargé après etude.js, dont il reprend les outils (App.local). */
(function () {
  "use strict";
  var A = App, L = A.local, h = A.h, add = A.add, btn = A.btn, api = L.api, fail = L.fail, dialogue = L.dialogue, champ = L.champ, pick = L.pick;
  var ST = L.state, sep = function () { return ST().dossier_conseille.indexOf("\\") >= 0 ? "\\" : "/"; };

  // ------------------------------------------------------------------ dates : le début est gardé avec son décalage horaire
  function pad(n) { return String(n).padStart(2, "0"); }
  function parse(iso) { return iso ? new Date(iso.length === 10 ? iso + "T00:00" : iso) : null; }
  function toField(iso) { var d = parse(iso); return d && !isNaN(d) ? d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + "T" + pad(d.getHours()) + ":" + pad(d.getMinutes()) : ""; }
  function fromField(v) { if (!v) return ""; var d = new Date(v), o = -d.getTimezoneOffset(), a = Math.abs(o); return v.slice(0, 16) + ":00" + (o < 0 ? "-" : "+") + pad(Math.floor(a / 60)) + ":" + pad(a % 60); }
  function say(iso) { var d = parse(iso); if (!d || isNaN(d)) return ""; return d.toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" }) + (d.getHours() || d.getMinutes() ? " à " + pad(d.getHours()) + ":" + pad(d.getMinutes()) : ""); }
  function ago(iso) { var d = parse(iso); if (!d || isNaN(d)) return ""; return d.toLocaleDateString("fr-FR", { day: "numeric", month: "short" }) + " à " + pad(d.getHours()) + ":" + pad(d.getMinutes()); }
  function folderFor(name) { return ST().dossier_conseille + sep() + (name.trim().replace(/[\\/:*?"<>|]/g, " ").replace(/\s+/g, " ").trim() || ""); }
  /** Dossier proposé d'après le nom de l'étude, tant qu'on ne l'a pas choisi soi-même. */
  function follow(name, folder) { var auto = true; name.addEventListener("input", function () { if (auto) folder.value = folderFor(name.value); }); folder.addEventListener("input", function () { auto = false; }); }

  // ------------------------------------------------------------------ « Mes études »
  function facts(e) {
    var p = e.parametres || {}, n = function (x) { return String(x).replace(".", ","); };
    return [["Dépôt", e.depot || "à indiquer"],
      ["Mesures comptées", (e.debut ? "depuis le " + say(e.debut) : "toutes") + (e.fin ? (e.debut ? ", " : ", ") + "jusqu'au " + say(e.fin) : "")],
      ["Participants", e.seulement_fiche ? "ceux de la fiche" : "tous ceux du dépôt"],
      ["Journée valide", p.port_min_h === undefined ? "–" : "dès " + n(p.port_min_h) + " h de port"],
      ["Période analysée", p.periode_mode === "horaires" ? p.periode_debut + " à " + p.periode_fin : "toute la durée enregistrée"],
      ["Seuils d'intensité", e.seuils || "–"]];
  }
  function card(e) {
    if (!e.existe) return h("li", { class: "etu" }, h("div", { class: "haut" }, h("h2", null, e.titre), h("span", { class: "sous petit" }, "Introuvable : dossier déplacé, renommé ou disque débranché.")), h("p", { class: "sous petit chemin" }, e.dossier), h("div", { class: "rang" }, btn("Retirer de la liste", function () { drop(e); }, "sec mini")));
    var what = e.erreur ? "Lecture impossible : " + e.erreur : e.jours ? A.pl(e.participants, "participant") + ", " + A.pl(e.jours, "journée") + ", la dernière le " + A.dm(e.dernier) : "Aucune journée pour l'instant";
    return h("li", { class: "etu" }, h("div", { class: "haut" }, h("h2", null, e.titre), e.equipe && A.etat("ok", "Partagée avec l'équipe")), h("p", null, what),
      h("dl", null, facts(e).map(function (f) { return h("div", null, h("dt", null, f[0]), h("dd", null, f[1])); })),
      h("div", { class: "rang" }, btn("Ouvrir cette étude", function () { L.openStudy(e.chemin); }), btn("Voir le dossier", function () { api("ouvrir", { quoi: "etude", chemin: e.chemin }).catch(fail); }, "sec"), h("span", { class: "pousse" }), btn("Retirer de la liste", function () { drop(e); }, "nu mini")));
  }
  function drop(e) {
    var go = function () { api("etude/oublier", { chemin: e.chemin }).then(L.load, fail); }; if (!e.existe) return go();
    dialogue("Retirer « " + e.titre + " » de la liste ?", h("p", null, "Ses fichiers restent dans leur dossier. Vous pourrez la rouvrir avec « Ouvrir un dossier »."), [["Annuler", null, "sec"], ["Retirer", go]]);
  }
  L.welcome = function () {
    var E = ST().etudes || [], v = A.$("vue"); document.body.classList.add("seul"); A.$("tete").textContent = ""; A.$("filtres").hidden = true; v.textContent = "";
    var way = [["Créer une étude", "Un nouveau recueil, avec son dossier et ses réglages", function () { newStudy(); }], ["Rejoindre une étude partagée", "Un collègue y travaille déjà sur son ordinateur", join], ["Ouvrir un dossier", "Une étude déjà créée, version 1 comprise", L.chooseStudy], ["Voir la démonstration", "10 participants simulés, environ 1 minute", L.demo]];
    add(v, h("div", { class: "accueil" + (E.length ? " large" : "") }, h("h1", null, E.length ? "Mes études" : "AccéléroAP"),
      h("p", { style: "font-size:17px" }, E.length ? "Choisissez l'étude à analyser. Chacune a son dossier, son dépôt et ses réglages." : "Réunit les journées envoyées par les téléphones, vérifie leur qualité et analyse l'activité et la sédentarité. Tout reste sur cet ordinateur."),
      E.length > 0 && h("ul", { class: "etudes" }, E.map(card)),
      E.length > 0 && h("h2", { style: "margin-top:28px" }, "Ajouter une étude"),
      h("div", { class: "entree" }, way.map(function (x) { return h("button", { type: "button", onclick: x[2] }, h("b", null, x[0]), x[1]); }))));
    L.jobBox();
  };
  A.hooks.changer = function () { if (A.hooks.quitter && !A.hooks.quitter()) return; api("etude/fermer").then(function () { A.setPage(""); history.replaceState(null, "", "#/"); return L.load(); }).catch(fail); };

  // ------------------------------------------------------------------ nouvelle étude
  function newStudy(pre) {
    pre = pre || {}; var E = (ST().etudes || []).filter(function (e) { return e.existe; }), cur = ST().etude, src = cur ? [{ chemin: cur.chemin, titre: cur.titre }] : E;
    var t = h("input", { type: "text", placeholder: "Sédentarité au travail 2027" }), f = h("input", { type: "text", value: ST().dossier_conseille }), from = h("select", null, h("option", { value: "" }, "Réglages habituels"), src.map(function (e, i) { return h("option", { value: e.chemin, selected: !!pre.modele && i === 0 }, "Ceux de « " + e.titre + " »"); }));
    var w = h("input", { type: "text", value: pre.webdav || "", placeholder: "https://cloud.exemple.fr/remote.php/dav/files/identifiant/AcceleroAP_depot", spellcheck: "false" }), u = h("input", { type: "text", value: pre.utilisateur || "", style: "max-width:280px" }), now = h("input", { type: "checkbox", checked: false }); follow(t, f);
    dialogue("Nouvelle étude", h("div", { class: "form" }, champ("Nom de l'étude", t), champ("Dossier où ranger l'étude", pick(f, "dossier"), "Il contiendra la base, la fiche des participants et les résultats. Un dossier par étude, auquel vous seul avez accès."),
      src.length > 0 && champ("Règles d'analyse et réglages des téléphones", from),
      h("fieldset", null, h("legend", null, "Dépôt Nextcloud de cette étude"), champ("Adresse WebDAV du dossier de dépôt", w, "Facultatif ici : modifiable dans Réglages, où vous pouvez aussi choisir un dossier de l'ordinateur."), champ("Votre identifiant Nextcloud", u),
        h("label", { class: "case" }, now, h("span", null, "Ignorer les mesures déjà faites : ne compter que celles faites à partir de maintenant")))),
      [["Annuler", null, "sec"], ["Créer l'étude", function () {
        if (!t.value.trim()) { t.setAttribute("aria-invalid", "true"); t.focus(); return false; }
        var r = {}; if (w.value.trim()) { r.webdav = w.value.trim(); r.source = "nextcloud"; } if (u.value.trim()) r.utilisateur = u.value.trim(); if (pre.dossier) { r.source = "dossier"; r.dossier = pre.dossier; } if (now.checked) r.debut = fromField(toField(new Date().toISOString()));
        api("etude/nouvelle", { titre: t.value, dossier: f.value, modele: from.value, reglages: r }).then(function () { A.setPage("demarrer"); L.load(); }, fail);
      }]]); t.focus();
  }
  L.newStudy = newStudy;

  /** Le dépôt change alors que l'étude contient déjà des journées. */
  L.depotChanged = function (e, keep) {
    dialogue("Ce dépôt est différent de celui de l'étude", h("div", null, h("p", null, "« " + ST().etude.titre + " » contient déjà des journées. Un nouveau dépôt ne crée pas une nouvelle étude à lui seul : ses journées s'ajouteraient aux anciennes."), h("p", null, "Que voulez-vous faire ?")),
      [["Annuler", null, "sec"], ["Ajouter à cette étude", keep, "sec"], ["Créer une étude séparée", function () { newStudy({ modele: true, webdav: e.source === "nextcloud" ? e.webdav : "", utilisateur: e.utilisateur, dossier: e.source === "nextcloud" ? "" : e.dossier }); }]]);
  };

  // ------------------------------------------------------------------ remise à zéro
  L.reset = function () {
    var D = A.data(), n = D ? D.jours.filter(function (d) { return d.source === "telephone"; }) : [], at = h("input", { type: "datetime-local", value: toField(new Date().toISOString()) }), keep = h("input", { type: "checkbox", checked: true });
    dialogue("Remettre l'étude à zéro ?", h("div", { class: "form" },
      h("p", { style: "margin:0" }, (n.length ? "Ses " + A.pl(n.length, "journée") + " de " + A.pl(A.uniq(n.map(function (d) { return d.participant; })).length, "participant") + " sortent des résultats. " : "") + "L'étude repart vide et ignore tout ce qui a été mesuré avant la date choisie, même si c'est encore sur le dépôt ou sur un téléphone."),
      champ("Compter les mesures faites à partir du", at, "Maintenant, ou le jour où le vrai recueil commence."),
      h("label", { class: "case" }, keep, h("span", null, "Garder la fiche des participants")),
      h("p", { class: "aide" }, "Rien n'est effacé : la version actuelle est rangée à part et vous pourrez la rouvrir depuis Réglages. Les archives restent sur le dépôt. Vos réglages sont conservés." + (ST().etude.equipe ? " Le changement s'applique à toute l'équipe." : ""))),
      [["Annuler", null, "sec"], ["Remettre à zéro", function () { if (!at.value) { at.focus(); return false; } api("etude/remise_a_zero", { debut: fromField(at.value), garder_fiche: keep.checked }).then(function () { A.setPage("demarrer"); A.say("Étude remise à zéro"); return L.load(); }).catch(fail); }]]);
  };
  L.oldVersions = function (box) {
    api("etude/anciennes", null, true).then(function (r) {
      if (!r.versions.length || !box.isConnected) return;
      add(box, [h("h3", { style: "margin-top:18px" }, "Versions rangées à part"), h("ul", { class: "liste" }, r.versions.map(function (e) { return h("li", null, h("div", null, h("b", null, e.titre), h("div", { class: "sous petit" }, e.jours ? A.pl(e.participants, "participant") + ", " + A.pl(e.jours, "journée") : "Vide")), btn("Ouvrir", function () { L.openStudy(e.chemin); }, "sec mini")); }))]);
    }, function () { });
  };
  /** Période et participants retenus, dans la page Réglages. `e` : réglages en cours de saisie. */
  L.scope = function (e) {
    var a = h("input", { type: "datetime-local", value: toField(e.debut), oninput: function () { e.debut = fromField(a.value); } }), z = h("input", { type: "date", value: e.fin || "", oninput: function () { e.fin = z.value; } }), only = h("input", { type: "checkbox", checked: !!e.seulement_fiche, onchange: function () { e.seulement_fiche = only.checked ? "1" : ""; } });
    return h("fieldset", null, h("legend", null, "Ce que l'étude retient du dépôt"), h("div", { class: "deux" }, champ("Mesures faites à partir du", a, "Vide : toutes."), champ("Jusqu'au", z, "Vide : sans fin.")),
      h("label", { class: "case" }, only, h("span", null, "Seulement les participants inscrits dans la fiche")), h("p", { class: "aide" }, "Utile quand deux études partagent le même dépôt. Les autres journées restent sur le dépôt, sans être comptées."));
  };

  // ------------------------------------------------------------------ équipe
  function join() {
    var t = h("input", { type: "text", placeholder: "Sédentarité au travail 2027" }), f = h("input", { type: "text", value: ST().dossier_conseille }), w = h("input", { type: "text", placeholder: "https://cloud.exemple.fr/remote.php/dav/files/identifiant/AcceleroAP_equipe", spellcheck: "false" }), u = h("input", { type: "text" }), p = h("input", { type: "password", autocomplete: "off" }), n = h("input", { type: "text", placeholder: "Prénom Nom" }); follow(t, f);
    dialogue("Rejoindre une étude partagée", h("div", { class: "form" }, h("p", { style: "margin:0" }, "Votre collègue doit d'abord partager le dossier d'équipe avec votre compte Nextcloud, avec le droit de modification, et le dossier de dépôt en lecture."),
      champ("Adresse WebDAV du dossier d'équipe", w, "Telle qu'elle apparaît dans VOS fichiers Nextcloud : elle contient votre identifiant. Un dossier du réseau convient aussi."), h("div", { class: "deux" }, champ("Votre identifiant Nextcloud", u), champ("Mot de passe d'application", p, "Jamais enregistré.")), champ("Votre nom, visible par l'équipe", n), champ("Nom de l'étude, pour le dossier", t), champ("Dossier sur cet ordinateur", pick(f, "dossier"))),
      [["Annuler", null, "sec"], ["Rejoindre", function () { api("equipe/rejoindre", { adresse: w.value, utilisateur: u.value, mdp: p.value, nom: n.value, dossier: f.value }).then(function () { A.setPage(""); return L.load().then(function () { L.update(false); }); }).catch(fail); }]]); w.focus();
  }
  function askPassword(why, then) {
    var i = h("input", { type: "password", autocomplete: "off" });
    dialogue("Mot de passe Nextcloud", h("div", { class: "form" }, h("p", { style: "margin:0" }, why), champ("Mot de passe d'application de " + ST().etude.utilisateur, i, "Gardé en mémoire jusqu'à la fermeture du logiciel, jamais enregistré.")), [["Plus tard", null, "sec"], ["Continuer", function () { then(i.value); }]]); i.focus();
  }
  function withPassword(why, call) { var run = function (mdp) { call(mdp).catch(function (e) { if (e.message === "MOT_DE_PASSE") askPassword(why, run); else fail(e); }); }; run(); }
  var notSent = function () { var e = ST().etude; return e && e.equipe && /^https?:/i.test(e.equipe) && !e.mdp_connu; };

  function pageTeam(v) {
    var box = h("div"); add(v, box); draw();
    function draw() { api("equipe", null, true).then(function (t) { if (!box.isConnected) return; box.textContent = ""; if (t.adresse) shared(t); else alone(t); }, fail); }
    function alone(t) {
      var a = h("input", { type: "text", value: t.propose, placeholder: "https://… ou un dossier du réseau", spellcheck: "false" }), n = h("input", { type: "text", value: t.nom, style: "max-width:320px" });
      add(box, h("div", { class: "bloc" }, h("h2", null, "Travailler à plusieurs, ou sur deux ordinateurs"), h("p", null, "Chacun garde le logiciel et sa base sur son ordinateur. Les décisions sont partagées par un dossier commun : réglages, fiche des participants, journées exclues, plages retirées. Avec les mêmes archives et les mêmes règles, tout le monde obtient les mêmes résultats."),
        h("div", { class: "form" }, champ("Dossier d'équipe", pick(a, "dossier"), "Un dossier Nextcloud à part du dépôt : il est créé s'il n'existe pas. Il contiendra la fiche des participants, donc des données personnelles : ne l'ouvrez qu'aux investigateurs déclarés."), champ("Votre nom, visible par l'équipe", n)),
        h("div", { class: "rang", style: "margin-top:16px" }, btn("Partager cette étude", function () { withPassword("Pour créer le dossier d'équipe et y déposer les réglages de l'étude.", function (mdp) { return api("equipe/partager", { adresse: a.value, nom: n.value, mdp: mdp }).then(function () { A.say("Étude partagée"); return L.load(); }); }); }))));
      add(box, how(false));
    }
    function shared(t) {
      var T = ST().equipe || {}, me = ST().version, others = t.membres.filter(function (m) { return m.version.split(".").slice(0, 2).join() !== me.split(".").slice(0, 2).join(); });
      if (T.erreur) add(box, A.msg("ale", T.erreur)); else if (notSent()) add(box, A.msg("att", "Vos modifications seront envoyées à la prochaine actualisation, ou dès maintenant avec « Synchroniser »."));
      if (others.length) add(box, A.msg("att", "Versions différentes du logiciel (" + A.uniq(t.membres.map(function (m) { return m.version; })).join(", ") + ") : les résultats peuvent différer. Installez tous la même."));
      add(box, h("div", { class: "bloc" }, h("div", { class: "rang", style: "margin-bottom:12px" }, h("h2", { style: "flex:1" }, "Équipe"), btn("Synchroniser", function () { withPassword("Pour échanger avec le dossier d'équipe.", function (mdp) { return api("equipe/synchroniser", { mdp: mdp }).then(function () { A.say("Synchronisé"); return L.load(); }); }); }, "", "maj")),
        h("div", { class: "cadre" }, h("table", null, h("thead", null, h("tr", null, ["Investigateur", "Ordinateur", "Version", "Dernier échange"].map(function (x) { return h("th", { class: "g" }, x); }))), h("tbody", null, t.membres.map(function (m) { return h("tr", null, h("td", { class: "g" }, m.nom), h("td", { class: "g" }, m.poste), h("td", { class: "g" }, m.version), h("td", { class: "g" }, ago(m.vu_le))); })))),
        h("p", { class: "aide" }, "Dossier d'équipe : " + t.adresse)));
      add(box, h("div", { class: "bloc" }, h("h2", null, "Dernières modifications"), t.journal.length ? h("ul", { class: "liste" }, t.journal.slice(0, 40).map(function (j) { return h("li", null, h("div", null, j.quoi, h("div", { class: "sous petit" }, j.qui + ", " + ago(j.le)))); })) : h("p", { class: "sous" }, "Aucune pour l'instant.")));
      add(box, how(true)); add(box, h("div", { class: "rang" }, btn("Arrêter le partage sur cet ordinateur", function () { dialogue("Arrêter le partage sur cet ordinateur ?", h("p", null, "L'étude reste ici avec ses données. Vos collègues continuent sans vous, et le dossier d'équipe n'est pas effacé."), [["Annuler", null, "sec"], ["Arrêter le partage", function () { api("equipe/quitter").then(L.load, fail); }]]); }, "nu")));
    }
    function how(on) {
      return h("div", { class: "bloc" }, h("h2", null, "Ajouter un investigateur"), h("ol", { style: "margin:0 0 10px;padding-left:20px;max-width:78ch" },
        [on ? "Dans Nextcloud, partagez le dossier d'équipe avec son compte, avec le droit de modification." : "Partagez l'étude ci-dessus, puis, dans Nextcloud, partagez le dossier d'équipe avec son compte, avec le droit de modification.", "Partagez aussi le dossier de dépôt avec son compte. La lecture suffit.", "Sur son ordinateur : ouvrir le logiciel, « Rejoindre une étude partagée », puis coller l'adresse WebDAV du dossier d'équipe telle qu'elle apparaît dans ses fichiers."].map(function (x) { return h("li", { style: "padding:3px 0" }, x); })),
        h("p", { class: "aide" }, "Pour votre second ordinateur, la dernière étape suffit, avec votre propre compte. Les fichiers des capteurs (Axivity, ActiGraph) ne sont pas partagés : ajoutez-les sur chaque ordinateur qui en a besoin."));
    }
  }
  /** Après un échange : dire ce qui est arrivé, et proposer de recalculer si les règles ont changé. */
  L.received = function (r) {
    if ((r.desaccords || []).length) dialogue("Modifications en désaccord", h("div", null, h("p", null, "Un collègue et vous avez changé la même chose. Sa valeur, déjà partagée, est gardée. Vérifiez :"), h("ul", null, r.desaccords.map(function (x) { return h("li", null, x); }))), [["Fermer", null, "sec"]]);
    if (r.recalcul) dialogue("L'équipe a changé les règles de l'étude", h("div", null, h("ul", null, (r.recu || []).slice(0, 12).map(function (x) { return h("li", null, x); })), h("p", null, "Les résultats affichés datent des anciennes règles.")), [["Plus tard", null, "sec"], ["Actualiser les données", function () { L.update(false); }]]);
  };
  L.teamEvent = function (t) {
    if (!ST() || !ST().etude) return; ST().equipe = t; A.rail(); if (t.en_cours || t.erreur) return;
    if ((t.recu || []).length || (t.desaccords || []).length) { A.say("Modifications reçues de l'équipe"); L.received(t); if (!L.dirty()) L.load(); } else if (A.page() === "equipe") A.render();
  };
  /** À l'ouverture d'une étude partagée : récupère le travail des autres. */
  L.opened = function () {
    var e = ST().etude; if (!e || !e.equipe) return;
    if (notSent()) return askPassword("Étude partagée : pour récupérer le travail de l'équipe et les nouvelles journées.", function (mdp) { L.update(false, mdp); });
    api("equipe/synchroniser").catch(function (x) { A.say("Échange avec l'équipe impossible"); ST().equipe = { erreur: x.message }; A.rail(); });
  };
  A.hooks.etat = function () {
    var e = ST() && ST().etude, t = ST() && ST().equipe || {}; if (!e || !e.equipe) return null;
    return h("button", { type: "button", class: "equ", onclick: function () { A.go("equipe"); } }, t.erreur ? "Équipe : échange impossible" : notSent() ? "Équipe : modifications non envoyées" : t.en_cours ? "Équipe : échange en cours" : t.le ? "Équipe : à jour, " + t.le : "Étude partagée");
  };
  A.register({ id: "equipe", t: "Équipe", ico: "gens", grp: "Outils", f: pageTeam, data: false, avant: "reglages", sous: "Une étude, plusieurs investigateurs ou plusieurs ordinateurs." });
  L.say = say;
})();
