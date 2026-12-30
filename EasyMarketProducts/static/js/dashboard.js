// Tableau de bord du gestionnaire : navigation, pages, graphiques, formulaires (produits et remises).
// Les listes et formulaires viennent du serveur (fragments HTML) ; les chiffres de pilotage viennent d'un JSON.
(function () {
    "use strict";

    const body = document.body;
    const U = body.dataset;
    const $ = (s, c) => (c || document).querySelector(s);
    const $$ = (s, c) => Array.from((c || document).querySelectorAll(s));
    const DEVISE = "FCFA";
    const ACTUALISATION_MS = 30000;

    const fmt = (n) => Math.round(Number(n) || 0).toLocaleString("fr-FR").replace(/\u202f/g, "\u00a0");
    const esc = (t) => String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    const icone = (id, cls) => '<svg class="ic ' + (cls || "") + '"><use href="#i-' + id + '"/></svg>';
    const zone = $("#main-content-area");
    const contexte = $("#mg-contexte") ? $("#mg-contexte").dataset : {};

    // ------------------------------------------------------------------
    // Outils : notifications, requêtes
    // ------------------------------------------------------------------
    function toast(message, type) {
        const boite = $("#mg-toasts");
        const t = document.createElement("div");
        t.className = "mg-toast " + (type || "succes");
        t.innerHTML = icone(type === "erreur" ? "alert" : "check") + "<span>" + esc(message) + "</span>";
        boite.appendChild(t);
        setTimeout(() => { t.classList.add("sortie"); setTimeout(() => t.remove(), 220); }, 3600);
    }

    async function requete(url, options) {
        const reponse = await fetch(url, Object.assign({ credentials: "same-origin", headers: { "X-Requested-With": "XMLHttpRequest" } }, options || {}));
        if (reponse.redirected && /login/i.test(reponse.url)) { window.location.href = reponse.url; throw new Error("session"); }
        if (!reponse.ok) throw new Error("HTTP " + reponse.status);
        return reponse;
    }
    const lireTexte = async (url) => (await requete(url)).text();
    const lireJson = async (url) => (await requete(url)).json();
    const avecParams = (url, params) => url + "?" + new URLSearchParams(params).toString();

    function erreurPage(message) {
        return '<div class="mg-carte"><div class="mg-vide">' + icone("alert") + "<h3>Impossible de charger cette page</h3><p>" + esc(message || "Vérifiez votre connexion puis réessayez.") +
            '</p><button type="button" class="mg-btn mg-btn-primary mg-btn-sm" data-recharger style="margin-top:10px">Réessayer</button></div></div>';
    }

    // ------------------------------------------------------------------
    // Thème clair / sombre, menu mobile
    // ------------------------------------------------------------------
    function appliquerTheme(theme) {
        document.documentElement.setAttribute("data-bs-theme", theme);
        try { localStorage.setItem("mg-theme", theme); } catch (e) { /* rien */ }
        $("#mg-theme-icone").innerHTML = '<use href="#i-' + (theme === "dark" ? "sun" : "moon") + '"/>';
        $$("[data-theme-choix]").forEach((b) => b.classList.toggle("actif", b.dataset.themeChoix === theme));
    }
    const themeActuel = () => document.documentElement.getAttribute("data-bs-theme") || "light";
    $("#mg-theme").addEventListener("click", () => appliquerTheme(themeActuel() === "dark" ? "light" : "dark"));

    const coque = $(".mg-shell");
    const fermerMenu = () => coque.classList.remove("nav-ouvert");
    $("#mg-burger").addEventListener("click", () => coque.classList.toggle("nav-ouvert"));
    $("#mg-backdrop").addEventListener("click", fermerMenu);

    // ------------------------------------------------------------------
    // Graphiques (SVG intégré : aucune bibliothèque externe)
    // ------------------------------------------------------------------
    const abreger = (n) => {
        if (n >= 1e6) return (n / 1e6).toFixed(n % 1e6 ? 1 : 0).replace(".", ",") + " M";
        if (n >= 1e3) return (n / 1e3).toFixed(n % 1e3 ? 1 : 0).replace(".", ",") + " k";
        return String(Math.round(n));
    };
    function plafondRond(max) {
        const pas = Math.pow(10, Math.floor(Math.log10(max))) / 2;
        return Math.ceil(max / pas) * pas;
    }

    function graphique(serie, libelleValeur) {
        const valeurs = serie.map((p) => p.ca);
        const max = Math.max.apply(null, valeurs.concat([0]));
        if (!max) {
            return '<div class="mg-chart-vide"><div>' + icone("chart") + "<p>Pas encore de ventes sur cette période.<br>Elles apparaîtront ici dès le premier ticket encaissé.</p></div></div>";
        }
        const W = 680, H = 280, g = 54, d = 12, h = 16, b = 34;
        const larg = W - g - d, haut = H - h - b, sommet = plafondRond(max), n = serie.length;
        const y = (v) => h + haut - (haut * v) / sommet;
        let svg = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Chiffre d\'affaires par jour">' +
            '<defs><linearGradient id="mgDegrade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7aa5ff"/><stop offset="1" stop-color="#2563eb"/></linearGradient>' +
            '<linearGradient id="mgZone" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2563eb" stop-opacity=".28"/><stop offset="1" stop-color="#2563eb" stop-opacity="0"/></linearGradient></defs>';
        for (let i = 0; i <= 4; i++) {
            const gy = y((sommet * i) / 4);
            svg += '<line class="grille" x1="' + g + '" x2="' + (W - d) + '" y1="' + gy + '" y2="' + gy + '"/><text class="axe" x="' + (g - 10) + '" y="' + (gy + 4) + '" text-anchor="end">' + abreger((sommet * i) / 4) + "</text>";
        }
        const pas = larg / n;
        if (n <= 14) {
            const bw = Math.min(48, pas * 0.62);
            serie.forEach((p, i) => {
                const x = g + pas * i + (pas - bw) / 2, hauteurBarre = Math.max(p.ca ? 3 : 0, (haut * p.ca) / sommet);
                svg += '<rect class="barre' + (i === n - 1 ? " aujourdhui" : "") + '" x="' + x + '" y="' + (h + haut - hauteurBarre) + '" width="' + bw + '" height="' + hauteurBarre + '" rx="8"/>' +
                    '<text class="axe" x="' + (g + pas * i + pas / 2) + '" y="' + (H - 10) + '" text-anchor="middle">' + esc(p.label) + "</text>";
            });
        } else {
            const px = (i) => g + (larg * i) / (n - 1);
            const ligne = serie.map((p, i) => (i ? "L" : "M") + px(i).toFixed(1) + " " + y(p.ca).toFixed(1)).join(" ");
            svg += '<path class="zone" d="' + ligne + " L" + px(n - 1) + " " + (h + haut) + " L" + px(0) + " " + (h + haut) + ' Z"/><path class="courbe" d="' + ligne + '"/>';
            const saut = Math.ceil(n / 8);
            serie.forEach((p, i) => { if (i % saut === 0 || i === n - 1) svg += '<text class="axe" x="' + px(i) + '" y="' + (H - 10) + '" text-anchor="middle">' + esc(p.label) + "</text>"; });
            svg += '<circle class="point" cx="' + px(n - 1) + '" cy="' + y(serie[n - 1].ca) + '" r="5"/>';
        }
        serie.forEach((p, i) => {
            const x0 = n <= 14 ? g + pas * i : g + (larg * i) / (n - 1) - larg / (2 * (n - 1));
            const largeur = n <= 14 ? pas : larg / (n - 1);
            svg += '<rect class="survol" data-i="' + i + '" tabindex="0" x="' + x0 + '" y="' + h + '" width="' + largeur + '" height="' + haut + '"/>';
        });
        return '<div class="mg-chart" data-serie=\'' + esc(JSON.stringify(serie)) + "'>" + svg + '</svg><div class="mg-infobulle" hidden></div></div>';
    }

    function brancherInfobulle(racine) {
        $$(".mg-chart", racine).forEach((chart) => {
            const serie = JSON.parse(chart.dataset.serie);
            const bulle = $(".mg-infobulle", chart);
            const montrer = (cible) => {
                const p = serie[Number(cible.dataset.i)];
                bulle.innerHTML = "<strong>" + fmt(p.ca) + " " + DEVISE + "</strong><span>" + esc(p.label) + " · " + p.tickets + " ticket" + (p.tickets > 1 ? "s" : "") + "</span>";
                bulle.hidden = false;
                const r = cible.getBoundingClientRect(), c = chart.getBoundingClientRect();
                bulle.style.left = Math.min(Math.max(r.left - c.left + r.width / 2, 80), c.width - 80) + "px";
                bulle.style.top = Math.max(r.top - c.top + 30, 40) + "px";
                $$(".barre", chart).forEach((barre, i) => barre.classList.toggle("actif", i === Number(cible.dataset.i)));
            };
            chart.addEventListener("mouseover", (e) => { const s = e.target.closest(".survol"); if (s) montrer(s); });
            chart.addEventListener("focusin", (e) => { const s = e.target.closest(".survol"); if (s) montrer(s); });
            chart.addEventListener("mouseleave", () => { bulle.hidden = true; $$(".barre.actif", chart).forEach((b) => b.classList.remove("actif")); });
        });
    }

    function sparkline(valeurs, couleur) {
        const w = 92, h = 34, max = Math.max.apply(null, valeurs.concat([1])), pas = w / (valeurs.length - 1 || 1);
        const d = valeurs.map((v, i) => (i ? "L" : "M") + (i * pas).toFixed(1) + " " + (h - 4 - (v / max) * (h - 8)).toFixed(1)).join(" ");
        return '<svg class="mg-spark" viewBox="0 0 ' + w + " " + h + '" aria-hidden="true"><path d="' + d + " L" + w + " " + h + ' L0 ' + h + ' Z" style="fill:' + couleur + ';opacity:.12"/><path d="' + d +
            '" style="fill:none;stroke:' + couleur + ';stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round"/></svg>';
    }

    function delta(variation) {
        if (variation == null) return '<span class="mg-delta stable">Nouveau</span>';
        if (variation === 0) return '<span class="mg-delta stable">Stable</span>';
        return '<span class="mg-delta ' + (variation > 0 ? "haut" : "bas") + '">' + icone(variation > 0 ? "up" : "down") + (variation > 0 ? "+" : "") + variation + " %</span>";
    }

    // ------------------------------------------------------------------
    // Pages
    // ------------------------------------------------------------------
    const PAGES = {
        dashboard: { hash: "vue", titre: "Vue d'ensemble", sous: () => contexte.date || "L'activité de votre magasin", rendu: pageDashboard },
        stats: { hash: "stats", titre: "Statistiques", sous: () => "Comprendre ce qui marche, période après période", rendu: pageStats },
        ventes: { hash: "ventes", titre: "Ventes", sous: () => "Les tickets encaissés par vos caissiers", rendu: pageVentes },
        cashiers: { hash: "caisses", titre: "Caisses et caissiers", sous: () => "Qui est en service, avec quel fond de caisse", rendu: pageCaisses },
        bons: { hash: "bons", titre: "Bons d'achat", sous: () => "Remis à la place de la monnaie, avec leur validation", rendu: pageBons },
        products: { hash: "produits", titre: "Produits", sous: () => "Votre catalogue et l'état des stocks", rendu: pageProduits },
        remises: { hash: "remises", titre: "Remises", sous: () => "Vos promotions sur produits, quantités et tickets", rendu: pageRemises },
        settings: { hash: "regles", titre: "Règles et apparence", sous: () => "Les garde-fous de la caisse et l'affichage", rendu: pageRegles },
    };
    const parHash = {};
    Object.keys(PAGES).forEach((k) => { parHash[PAGES[k].hash] = k; });
    let pageActive = null;
    let donnees = null;

    function aller(nom, majHash) {
        if (!PAGES[nom]) nom = "dashboard";
        pageActive = nom;
        const page = PAGES[nom];
        $$(".mg-nav-lien").forEach((l) => l.classList.toggle("active", l.dataset.page === nom));
        $("#mg-titre").textContent = page.titre;
        $("#mg-sous-titre").textContent = page.sous();
        document.title = page.titre + " · SHOPFORT";
        if (majHash !== false && location.hash !== "#" + page.hash) history.replaceState(null, "", "#" + page.hash);
        fermerMenu();
        zone.innerHTML = '<div class="mg-chargement-initial"><div class="mg-sk mg-sk-ligne"></div><div class="mg-sk-grille"><div class="mg-sk mg-sk-carte"></div><div class="mg-sk mg-sk-carte"></div><div class="mg-sk mg-sk-carte"></div><div class="mg-sk mg-sk-carte"></div></div><div class="mg-sk mg-sk-grand"></div></div>';
        window.scrollTo(0, 0);
        page.rendu();
    }
    $("#sidebar-nav").addEventListener("click", (e) => {
        const lien = e.target.closest(".mg-nav-lien");
        if (!lien) return;
        e.preventDefault();
        aller(lien.dataset.page);
    });
    window.addEventListener("hashchange", () => { const nom = parHash[location.hash.slice(1)]; if (nom && nom !== pageActive) aller(nom, false); });
    zone.addEventListener("click", (e) => {
        if (e.target.closest("[data-recharger]")) aller(pageActive);
        const lien = e.target.closest("[data-aller]");
        if (lien) aller(lien.dataset.aller);
    });

    // ---------------- Données de pilotage (vue d'ensemble, caisses, alertes) ----------------
    const ALERTE_PAGE = { produits: "products", bons: "bons", caisses: "cashiers", remises: "remises" };

    function htmlAlertes(alertes) {
        if (!alertes.length) {
            return '<div class="mg-calme">' + icone("check") + "<strong>Tout est en ordre</strong><span>Aucun point d'attention pour le moment.</span></div>";
        }
        return '<div class="mg-alertes">' + alertes.map((a) =>
            '<button type="button" class="mg-alerte ' + esc(a.niveau) + '" data-aller="' + (ALERTE_PAGE[a.page] || "dashboard") + '"><span class="mg-alerte-icone">' + icone(a.icone) +
            "</span><div><strong>" + esc(a.titre) + "</strong><span>" + esc(a.detail) + "</span></div>" + icone("up").replace("#i-up", "#i-eye") + "</button>").join("") + "</div>";
    }

    function majAlertesBarre() {
        const alertes = donnees ? donnees.alertes : [];
        const badge = $("#mg-notif-badge");
        badge.hidden = !alertes.length;
        badge.textContent = alertes.length;
        $("#mg-notif-panel").innerHTML = "<h3>Points d'attention</h3>" + htmlAlertes(alertes);
        $("#mg-maj").hidden = !donnees;
        if (donnees) $("#mg-maj").textContent = "Mis à jour à " + donnees.heure;
    }

    async function chargerDonnees() {
        donnees = await lireJson(U.urlDonnees);
        majAlertesBarre();
        return donnees;
    }

    function htmlCaisses(caisses, grand) {
        if (!caisses.length) {
            return '<div class="mg-calme">' + icone("register").replace("i-register", "i-register") + "<strong>Aucune caisse utilisée</strong><span>Elles apparaîtront dès qu'un caissier prendra son service.</span></div>";
        }
        if (grand) {
            return '<div class="mg-caisses mg-caisses-grande">' + caisses.map((c) =>
                '<div class="mg-caisse mg-caisse-grande ' + c.etat + '"><div class="rangee"><div class="mg-cellule-id"><span class="mg-caisse-num">' + esc(c.numero) + '</span><div><div class="mg-caisse-nom">Caisse N°' + esc(c.numero) +
                '</div><div class="mg-caisse-detail">' + (c.etat === "ouverte" ? esc(c.caissier) + " · depuis " + esc(c.depuis) : "Fermée") + "</div></div></div>" +
                '<span class="mg-pill ' + (c.etat === "ouverte" ? "mg-pill-ok" : "mg-pill-neutre") + '"><span class="mg-point"></span>' + (c.etat === "ouverte" ? "En service" : "Fermée") + "</span></div>" +
                '<div class="mini"><div><span>Fond de caisse</span><strong class="mg-num">' + fmt(c.fond) + '</strong></div><div><span>' + (c.etat === "ouverte" ? "CA du service" : "Dernier fond") + '</span><strong class="mg-num">' +
                (c.etat === "ouverte" ? fmt(c.ca) : fmt(c.fond)) + "</strong></div>" +
                (c.etat === "ouverte" ? '<div><span>Tickets</span><strong>' + c.tickets + '</strong></div><div><span>Bons d\'achat</span><strong>' + c.bons + "</strong></div>" : "") + "</div></div>").join("") + "</div>";
        }
        return '<div class="mg-caisses">' + caisses.map((c) =>
            '<div class="mg-caisse ' + c.etat + '"><span class="mg-caisse-num">' + esc(c.numero) + '</span><div><div class="mg-caisse-nom">Caisse N°' + esc(c.numero) +
            (c.etat === "ouverte" ? ' <span class="mg-pill mg-pill-ok"><span class="mg-point"></span>En service</span>' : ' <span class="mg-pill mg-pill-neutre"><span class="mg-point"></span>Fermée</span>') + "</div>" +
            '<div class="mg-caisse-detail">' + (c.etat === "ouverte" ? esc(c.caissier) + " · depuis " + esc(c.depuis) + " · " + c.tickets + " ticket" + (c.tickets > 1 ? "s" : "") : "Aucun caissier connecté") + "</div></div>" +
            '<div class="mg-caisse-chiffres"><strong class="mg-num">' + fmt(c.fond) + " " + DEVISE + "</strong><span>fond de caisse</span></div></div>").join("") + "</div>";
    }

    // ---------------- Vue d'ensemble ----------------
    function carteKpi(o) {
        return '<article class="mg-carte mg-kpi"><div class="mg-kpi-tete"><span class="mg-kpi-icone ' + (o.couleur || "") + '">' + icone(o.icone) + "</span>" + esc(o.titre) + "</div>" +
            '<div class="mg-kpi-valeur mg-num">' + o.valeur + (o.unite ? "<small>" + o.unite + "</small>" : "") + '</div><div class="mg-kpi-pied">' + o.pied + "</div>" + (o.spark || "") + "</article>";
    }

    function afficherDashboard() {
        const d = donnees, k = d.kpis;
        const prenom = (contexte.nom || "").split(" ")[0];
        const attention = d.alertes.filter((a) => a.niveau === "attention").length;
        zone.innerHTML =
            '<section class="mg-hero mg-entree"><div><h2>' + esc(contexte.salutation || "Bonjour") + (prenom ? ", " + esc(prenom) : "") + "</h2><p>Voici l'activité de votre magasin aujourd'hui.</p></div>" +
            '<div class="mg-hero-puces"><span class="mg-puce"><span class="mg-point"></span>' + d.caisses_ouvertes + " caisse" + (d.caisses_ouvertes > 1 ? "s" : "") + " en service</span>" +
            '<span class="mg-puce ' + (attention ? "attention" : "") + '"><span class="mg-point"></span>' + (d.alertes.length ? d.alertes.length + " point" + (d.alertes.length > 1 ? "s" : "") + " d'attention" : "Tout est en ordre") + "</span></div></section>" +
            '<section class="mg-grille-kpi mg-entree">' +
            carteKpi({ icone: "card", titre: "Chiffre d'affaires du jour", valeur: fmt(k.ca.valeur), unite: DEVISE, pied: delta(k.ca.variation) + "<span>vs hier (" + fmt(k.ca.hier) + ")</span>", spark: sparkline(d.serie.map((p) => p.ca), "var(--mg-brand)") }) +
            carteKpi({ icone: "receipt", couleur: "vert", titre: "Tickets encaissés", valeur: fmt(k.tickets.valeur), pied: delta(k.tickets.variation) + "<span>panier moyen " + fmt(k.tickets.panier) + "</span>", spark: sparkline(d.serie.map((p) => p.tickets), "var(--mg-ok)") }) +
            carteKpi({ icone: "percent", couleur: "orange", titre: "Remises accordées", valeur: fmt(k.remises.valeur), unite: DEVISE, pied: "<span>" + k.remises.part_ca + " % du montant avant remises</span>" }) +
            carteKpi({ icone: "ticket", couleur: "violet", titre: "Bons d'achat en circulation", valeur: fmt(k.bons.valeur), unite: DEVISE, pied: "<span>" + k.bons.nombre + " bon" + (k.bons.nombre > 1 ? "s" : "") + " actif" + (k.bons.nombre > 1 ? "s" : "") + "</span>" }) +
            "</section>" +
            '<section class="mg-grille-2 mg-entree"><article class="mg-carte"><div class="mg-carte-tete"><div><h2>Ventes des 7 derniers jours</h2><p>Chiffre d\'affaires par jour</p></div><button type="button" class="mg-lien" data-aller="stats">Voir les statistiques</button></div>' + graphique(d.serie) + "</article>" +
            '<article class="mg-carte"><div class="mg-carte-tete"><div><h2>Activité des caisses</h2><p>En direct, avec le fond de caisse</p></div><button type="button" class="mg-lien" data-aller="cashiers">Détails</button></div>' + htmlCaisses(d.caisses, false) + "</article></section>" +
            '<section class="mg-grille-2 egal mg-entree"><article class="mg-carte"><div class="mg-carte-tete"><div><h2>Produits les plus vendus</h2><p>Sur les 7 derniers jours</p></div><button type="button" class="mg-lien" data-aller="products">Catalogue</button></div>' + htmlTop(d.top_produits) + "</article>" +
            '<article class="mg-carte"><div class="mg-carte-tete"><div><h2>Points d\'attention</h2><p>Ce qui mérite un coup d\'œil</p></div></div>' + htmlAlertes(d.alertes) + "</article></section>";
        brancherInfobulle(zone);
    }

    function htmlTop(liste) {
        if (!liste.length) return '<div class="mg-calme">' + icone("box").replace("var(--mg-ok)", "") + "<strong>Pas encore de ventes</strong><span>Les produits les plus vendus s'afficheront ici.</span></div>";
        const max = Math.max.apply(null, liste.map((p) => p.quantite).concat([1]));
        return '<div class="mg-top">' + liste.map((p, i) =>
            '<div class="mg-top-ligne"><span class="mg-top-rang">' + (i + 1) + '</span><div style="min-width:0"><div class="mg-top-nom">' + esc(p.nom) + '</div><div class="mg-barre"><i style="width:' + Math.max(4, Math.round((p.quantite / max) * 100)) + '%"></i></div></div>' +
            '<div class="mg-top-val"><strong class="mg-num">× ' + fmt(p.quantite) + '</strong><span class="mg-sous">' + fmt(p.ca) + " " + DEVISE + "</span></div></div>").join("") + "</div>";
    }

    async function pageDashboard() {
        try { await chargerDonnees(); afficherDashboard(); } catch (e) { if (e.message !== "session") zone.innerHTML = erreurPage(); }
    }

    // ---------------- Statistiques ----------------
    let periodeStats = 7;
    async function pageStats() {
        try {
            const s = await lireJson(avecParams(U.urlStats, { jours: periodeStats }));
            const maxCa = Math.max.apply(null, s.caissiers.map((c) => c.ca).concat([1]));
            zone.innerHTML =
                '<div class="mg-barre-outils mg-entree"><div class="mg-segment" role="group" aria-label="Période">' + [7, 30, 90].map((j) => '<button type="button" class="mg-segment-bouton' + (j === s.jours ? " actif" : "") + '" data-jours="' + j + '">' + j + " jours</button>").join("") + "</div></div>" +
                '<div class="mg-mini-stats mg-entree"><div class="mg-mini-stat mg-mini-stat-accent"><span>Chiffre d\'affaires</span><strong class="mg-num">' + fmt(s.synthese.ca) + " <small>" + DEVISE + "</small></strong><em>" + (s.synthese.variation_ca == null ? "pas de période précédente" : (s.synthese.variation_ca >= 0 ? "+" : "") + s.synthese.variation_ca + " % vs période précédente") + "</em></div>" +
                '<div class="mg-mini-stat"><span>Tickets</span><strong class="mg-num">' + fmt(s.synthese.tickets) + "</strong></div>" +
                '<div class="mg-mini-stat"><span>Panier moyen</span><strong class="mg-num">' + fmt(s.synthese.panier) + " <small>" + DEVISE + "</small></strong></div>" +
                '<div class="mg-mini-stat"><span>Remises accordées</span><strong class="mg-num">' + fmt(s.synthese.remises) + " <small>" + DEVISE + "</small></strong></div></div>" +
                '<article class="mg-carte mg-entree" style="margin-bottom:18px"><div class="mg-carte-tete"><div><h2>Chiffre d\'affaires par jour</h2><p>Sur les ' + s.jours + " derniers jours</p></div></div>" + graphique(s.serie) + "</article>" +
                '<section class="mg-grille-2 egal mg-entree"><article class="mg-carte"><div class="mg-carte-tete"><div><h2>Performance des caissiers</h2><p>Classés par chiffre d\'affaires</p></div></div>' +
                (s.caissiers.length ? '<div class="mg-top">' + s.caissiers.map((c, i) =>
                    '<div class="mg-top-ligne"><span class="mg-top-rang">' + (i + 1) + '</span><div style="min-width:0"><div class="mg-top-nom">' + esc(c.nom) + '</div><div class="mg-barre"><i style="width:' + Math.max(4, Math.round((c.ca / maxCa) * 100)) + '%"></i></div>' +
                    '<div class="mg-sous">' + c.tickets + " ticket" + (c.tickets > 1 ? "s" : "") + " · panier " + fmt(c.panier) + " · remises " + fmt(c.remises) + (c.bons ? " · " + c.bons + " bon" + (c.bons > 1 ? "s" : "") + " (" + fmt(c.montant_bons) + ")" : "") + '</div></div><div class="mg-top-val"><strong class="mg-num">' + fmt(c.ca) + '</strong><span class="mg-sous">' + DEVISE + "</span></div></div>").join("") + "</div>"
                    : '<div class="mg-calme"><strong>Aucune vente sur la période</strong></div>') + "</article>" +
                '<article class="mg-carte"><div class="mg-carte-tete"><div><h2>Produits les plus vendus</h2><p>En quantité</p></div></div>' + htmlTop(s.top_produits) + "</article></section>";
            brancherInfobulle(zone);
        } catch (e) { if (e.message !== "session") zone.innerHTML = erreurPage(); }
    }
    zone.addEventListener("click", (e) => {
        const b = e.target.closest("[data-jours]");
        if (b && pageActive === "stats") { periodeStats = Number(b.dataset.jours); aller("stats"); }
    });

    // ---------------- Listes chargées depuis le serveur (ventes, bons, services, produits) ----------------
    const filtres = { ventes: { periode: "jour", caissier: "", page: 1 }, bons: { etat: "tous", page: 1 }, services: { page: 1 }, produits: { q: "", etat: "tous", page: 1 } };

    async function chargerListe(cle, conteneur, url) {
        try {
            const html = await lireTexte(avecParams(url, filtres[cle]));
            conteneur.innerHTML = html;
            conteneur.classList.add("mg-entree");
        } catch (e) { if (e.message !== "session") conteneur.innerHTML = erreurPage(); }
    }

    function pageAvecListe(cle, url, enTete) {
        zone.innerHTML = (enTete || "") + '<div id="liste-' + cle + '"></div>';
        return chargerListe(cle, $("#liste-" + cle), url);
    }

    function ouvrirRecu(id, numero) {
        ouvrirModal("Ticket " + numero, '<iframe class="mg-cadre-recu" src="' + U.urlRecu.replace("/0/", "/" + id + "/") + '" title="Ticket ' + esc(numero) + '"></iframe>', false);
    }

    zone.addEventListener("click", (e) => {
        // Ventes
        const lv = e.target.closest("#liste-ventes");
        if (lv) {
            const p = e.target.closest("[data-periode]");
            if (p) { filtres.ventes.periode = p.dataset.periode; filtres.ventes.page = 1; return chargerListe("ventes", lv, U.urlVentes); }
            const pg = e.target.closest("[data-page]");
            if (pg) { filtres.ventes.page = pg.dataset.page; return chargerListe("ventes", lv, U.urlVentes); }
            const ligne = e.target.closest("[data-recu]");
            if (ligne) return ouvrirRecu(ligne.dataset.recu, $(".mg-mono", ligne).textContent);
        }
        // Bons
        const lb = e.target.closest("#liste-bons");
        if (lb) {
            const s = e.target.closest("[data-etat]");
            if (s) { filtres.bons.etat = s.dataset.etat; filtres.bons.page = 1; return chargerListe("bons", lb, U.urlBons); }
            const pg = e.target.closest("[data-page]");
            if (pg) { filtres.bons.page = pg.dataset.page; return chargerListe("bons", lb, U.urlBons); }
        }
        // Services
        const ls = e.target.closest("#liste-services");
        if (ls) {
            const pg = e.target.closest("[data-page]");
            if (pg) { filtres.services.page = pg.dataset.page; return chargerListe("services", ls, U.urlServices); }
        }
        // Produits
        const lp = e.target.closest("#liste-produits");
        if (lp) {
            const pg = e.target.closest("[data-page]");
            if (pg) { filtres.produits.page = pg.dataset.page; return chargerListe("produits", lp, U.urlProduits).then(majCompteurs); }
        }
    });
    zone.addEventListener("change", (e) => {
        const sel = e.target.closest('select[data-filtre="caissier"]');
        if (sel) { filtres.ventes.caissier = sel.value; filtres.ventes.page = 1; chargerListe("ventes", $("#liste-ventes"), U.urlVentes); }
    });
    zone.addEventListener("keydown", (e) => {
        const ligne = e.target.closest && e.target.closest("[data-recu]");
        if (ligne && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); ouvrirRecu(ligne.dataset.recu, $(".mg-mono", ligne).textContent); }
    });

    function pageVentes() { filtres.ventes.page = 1; pageAvecListe("ventes", U.urlVentes); }
    function pageBons() { filtres.bons.page = 1; pageAvecListe("bons", U.urlBons); }

    // ---------------- Caisses et caissiers ----------------
    let ongletCaisses = "direct";
    async function pageCaisses() {
        try {
            await chargerDonnees();
            zone.innerHTML = '<div id="caisses-cartes" class="mg-entree" style="margin-bottom:22px">' + htmlCaisses(donnees.caisses, true) + "</div>" +
                '<div class="mg-barre-outils"><div class="mg-segment" role="group" aria-label="Affichage"><button type="button" class="mg-segment-bouton" data-onglet="direct">Caissiers</button><button type="button" class="mg-segment-bouton" data-onglet="historique">Historique des services</button></div></div><div id="caisses-contenu"></div>';
            afficherOngletCaisses();
        } catch (e) { if (e.message !== "session") zone.innerHTML = erreurPage(); }
    }
    async function afficherOngletCaisses() {
        $$("[data-onglet]").forEach((b) => b.classList.toggle("actif", b.dataset.onglet === ongletCaisses));
        const c = $("#caisses-contenu");
        if (ongletCaisses === "historique") { filtres.services.page = 1; c.innerHTML = '<div id="liste-services"></div>'; return chargerListe("services", $("#liste-services"), U.urlServices); }
        c.innerHTML = '<div class="mg-table-wrap mg-entree"><table class="mg-table"><thead><tr><th>Caissier</th><th>État</th><th>Caisse</th><th>Prise de service</th><th>Fin de service</th><th class="mg-r">Fond trouvé</th><th class="mg-r">Fond laissé</th><th class="mg-r">Chiffre d\'affaires</th><th class="mg-r">Bons</th></tr></thead><tbody id="caissiers-corps"></tbody></table></div><p class="mg-sous" style="margin-top:10px">Le fond laissé s\'affiche dès que le caissier a terminé son service.</p>';
        await rafraichirCaissiers();
    }
    async function rafraichirCaissiers() {
        const corps = $("#caissiers-corps");
        if (!corps) return;
        try { corps.innerHTML = await lireTexte(U.urlCaissiers); } catch (e) { if (e.message !== "session") corps.innerHTML = '<tr><td colspan="9">' + erreurPage() + "</td></tr>"; }
    }
    zone.addEventListener("click", (e) => {
        const o = e.target.closest("[data-onglet]");
        if (o) { ongletCaisses = o.dataset.onglet; afficherOngletCaisses(); }
    });

    // ---------------- Produits ----------------
    function majCompteurs() {
        const meta = $("#produits-meta");
        if (!meta) return;
        const valeurs = { tous: meta.dataset.total, faible: meta.dataset.faibles, rupture: meta.dataset.ruptures, non_remisable: meta.dataset.nonRemisables };
        $$("[data-filtre-produit]").forEach((b) => { const c = $(".mg-compte", b); if (c) c.textContent = valeurs[b.dataset.filtreProduit] || 0; });
    }
    function pageProduits() {
        filtres.produits = { q: "", etat: "tous", page: 1 };
        const bouton = (cle, nom) => '<button type="button" class="mg-segment-bouton' + (cle === "tous" ? " actif" : "") + '" data-filtre-produit="' + cle + '">' + nom + ' <span class="mg-compte">·</span></button>';
        pageAvecListe("produits", U.urlProduits,
            '<div class="mg-barre-outils"><label class="mg-recherche">' + icone("search") + '<input type="search" id="produits-recherche" placeholder="Rechercher un produit ou un code-barres…" autocomplete="off" aria-label="Rechercher un produit"></label>' +
            '<div class="mg-segment" role="group" aria-label="Filtrer">' + bouton("tous", "Tous") + bouton("faible", "Stock faible") + bouton("rupture", "Rupture") + bouton("non_remisable", "Exclus des remises") + "</div>" +
            '<span class="grow"></span><button type="button" class="mg-btn mg-btn-primary" data-action="nouveau-produit">' + icone("plus") + "Ajouter un produit</button></div>").then(majCompteurs);
    }
    let minuteurRecherche;
    zone.addEventListener("input", (e) => {
        if (e.target.id !== "produits-recherche") return;
        clearTimeout(minuteurRecherche);
        minuteurRecherche = setTimeout(() => { filtres.produits.q = e.target.value.trim(); filtres.produits.page = 1; chargerListe("produits", $("#liste-produits"), U.urlProduits).then(majCompteurs); }, 250);
    });
    zone.addEventListener("click", (e) => {
        const f = e.target.closest("[data-filtre-produit]");
        if (f) {
            $$("[data-filtre-produit]").forEach((b) => b.classList.toggle("actif", b === f));
            filtres.produits.etat = f.dataset.filtreProduit; filtres.produits.page = 1;
            chargerListe("produits", $("#liste-produits"), U.urlProduits).then(majCompteurs);
        }
    });

    // ---------------- Remises ----------------
    async function pageRemises() {
        zone.innerHTML = '<div class="mg-barre-outils"><div class="mg-segment" role="group" aria-label="Filtrer">' +
            ["toutes:Toutes", "active:Actives", "expiree:Expirées", "desactivee:Désactivées"].map((s, i) => '<button type="button" class="mg-segment-bouton' + (i ? "" : " actif") + '" data-filtre-remise="' + s.split(":")[0] + '">' + s.split(":")[1] + "</button>").join("") + "</div>" +
            '<span class="grow"></span><button type="button" class="mg-btn mg-btn-primary" data-action="nouvelle-remise">' + icone("plus") + 'Nouvelle remise</button></div>' +
            '<div class="mg-table-wrap mg-entree"><table class="mg-table"><thead><tr><th>Remise</th><th>Type</th><th>Valeur</th><th>Période</th><th>Statut</th><th class="mg-r"><span class="mg-sr">Actions</span></th></tr></thead><tbody id="remises-corps"></tbody></table></div>';
        try { $("#remises-corps").innerHTML = await lireTexte(U.urlRemises); } catch (e) { if (e.message !== "session") $("#remises-corps").innerHTML = '<tr><td colspan="6">' + erreurPage() + "</td></tr>"; }
    }
    zone.addEventListener("click", (e) => {
        const f = e.target.closest("[data-filtre-remise]");
        if (!f) return;
        $$("[data-filtre-remise]").forEach((b) => b.classList.toggle("actif", b === f));
        $$("#remises-corps tr[data-statut]").forEach((tr) => { tr.hidden = f.dataset.filtreRemise !== "toutes" && tr.dataset.statut !== f.dataset.filtreRemise; });
    });

    // ---------------- Règles et apparence ----------------
    async function pageRegles() {
        try {
            if (!donnees) await chargerDonnees();
            const r = donnees.regles;
            const carte = (t, v, u, note) => '<div class="mg-regle"><span>' + t + '</span><strong class="mg-num">' + v + (u ? " <small class=\"mg-sous\">" + u + "</small>" : "") + "</strong><em>" + note + "</em></div>";
            zone.innerHTML =
                '<article class="mg-carte mg-entree" style="margin-bottom:18px"><div class="mg-carte-tete"><div><h2>Les garde-fous de la caisse</h2><p>Ces règles protègent votre magasin sans freiner vos caissiers. Elles se règlent dans le fichier de configuration du serveur.</p></div></div><div class="mg-regles">' +
                carte("Bon d'achat sans validation", fmt(r.bon_sans_validation), DEVISE, "Au-delà, l'accord d'un gestionnaire est demandé.") +
                carte("Bons par service", r.bons_max_par_session, "", "Au-delà, chaque bon demande votre accord.") +
                carte("Plafond de bons par service", fmt(r.bons_plafond_session), DEVISE, "Valeur cumulée avant demande d'accord.") +
                carte("Validité d'un bon", r.validite_bon_jours, "jours", "Passé ce délai, le bon expire.") +
                carte("Remise maximale", r.remise_max_pourcent, "%", "Aucune ligne ni ticket ne peut dépasser ce plafond.") +
                carte("Stock faible", r.stock_faible, "unités", "Seuil à partir duquel un produit est signalé.") +
                carte("Stock mis à jour par les ventes", r.decrementer_stock ? "Oui" : "Non", "", "Chaque vente décompte automatiquement les produits.") + "</div></article>" +
                '<article class="mg-carte mg-entree"><div class="mg-carte-tete"><div><h2>Apparence</h2><p>Choisissez le thème qui vous repose les yeux.</p></div></div><div class="mg-theme-choix">' +
                '<button type="button" class="mg-theme-carte" data-theme-choix="light"><div class="mg-theme-apercu clair"></div>Clair</button><button type="button" class="mg-theme-carte" data-theme-choix="dark"><div class="mg-theme-apercu sombre"></div>Sombre</button></div></article>';
            $$("[data-theme-choix]").forEach((b) => b.classList.toggle("actif", b.dataset.themeChoix === themeActuel()));
        } catch (e) { if (e.message !== "session") zone.innerHTML = erreurPage(); }
    }
    zone.addEventListener("click", (e) => { const t = e.target.closest("[data-theme-choix]"); if (t) appliquerTheme(t.dataset.themeChoix); });

    // ------------------------------------------------------------------
    // Notifications (cloche)
    // ------------------------------------------------------------------
    const panneau = $("#mg-notif-panel");
    $("#mg-notifs").addEventListener("click", async (e) => {
        e.stopPropagation();
        if (!donnees) { try { await chargerDonnees(); } catch (err) { /* rien */ } }
        panneau.hidden = !panneau.hidden;
        $("#mg-notifs").setAttribute("aria-expanded", String(!panneau.hidden));
    });
    document.addEventListener("click", (e) => {
        const lien = e.target.closest("#mg-notif-panel [data-aller]");
        if (lien) { panneau.hidden = true; aller(lien.dataset.aller); return; }
        if (!e.target.closest(".mg-notif-wrap")) panneau.hidden = true;
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") { panneau.hidden = true; fermerMenu(); } });

    // ------------------------------------------------------------------
    // Fenêtre (formulaires produit et remise, confirmations)
    // ------------------------------------------------------------------
    const elModal = $("#mgModal");
    let modal = null;
    let action = null;   // { type: 'ajoutProduit' | 'modifProduit' | 'supprProduit' | 'creerRemise' | 'modifRemise' | 'supprRemise', id, remise }

    function ouvrirModal(titre, html, grand) {
        $("#mgModalTitre").textContent = titre;
        $("#mgModalCorps").innerHTML = html;
        $("#mgModalDialog").classList.toggle("modal-lg", !!grand);
        modal = modal || bootstrap.Modal.getOrCreateInstance(elModal);
        modal.show();
    }
    const fermerModal = () => { if (modal) modal.hide(); };
    elModal.addEventListener("hidden.bs.modal", () => { $("#mgModalCorps").innerHTML = ""; action = null; });

    async function ouvrirFormulaire(titre, url, nouvelleAction, grand) {
        try {
            action = nouvelleAction;
            const html = await lireTexte(url);
            ouvrirModal(titre, html, grand);
            if (nouvelleAction.type === "creerRemise" || nouvelleAction.type === "modifRemise") initFormulaireRemise();
        } catch (e) { if (e.message !== "session") toast("Impossible d'ouvrir le formulaire.", "erreur"); }
    }

    const urlProduit = (modele, id) => modele.replace("/0/", "/" + id + "/");
    const urlRemise = (modele, type, id) => modele.replace("TYPE", type).replace("/0/", "/" + id + "/");

    function rechargerPageActive() {
        if (pageActive === "products") chargerListe("produits", $("#liste-produits"), U.urlProduits).then(majCompteurs);
        else if (pageActive === "remises") pageRemises();
        else if (pageActive === "dashboard") pageDashboard();
    }

    document.addEventListener("click", (e) => {
        if (e.target.closest('[data-action="nouveau-produit"]') || e.target.closest("#mg-nouveau-produit")) {
            ouvrirFormulaire("Ajouter un produit", U.urlAjoutProduit, { type: "ajoutProduit" });
            return;
        }
        if (e.target.closest('[data-action="nouvelle-remise"]')) {
            ouvrirFormulaire("Nouvelle remise", U.urlCreerRemise, { type: "creerRemise" }, true);
            return;
        }
        const mp = e.target.closest(".updateProductBtn");
        if (mp) { ouvrirFormulaire("Modifier le produit", urlProduit(U.urlModifProduit, mp.dataset.id), { type: "modifProduit", id: mp.dataset.id }); return; }
        const sp = e.target.closest(".deleteProductBtn");
        if (sp) { ouvrirFormulaire("Supprimer le produit", urlProduit(U.urlSupprProduit, sp.dataset.id), { type: "supprProduit", id: sp.dataset.id }); return; }
        const mr = e.target.closest(".updateRemiseBtn");
        if (mr) { ouvrirFormulaire("Modifier la remise", urlRemise(U.urlModifRemise, mr.dataset.type, mr.dataset.id), { type: "modifRemise", id: mr.dataset.id, remise: mr.dataset.type }, true); return; }
        const sr = e.target.closest(".deleteRemiseBtn");
        if (sr) { ouvrirFormulaire("Supprimer la remise", urlRemise(U.urlSupprRemise, sr.dataset.type, sr.dataset.id), { type: "supprRemise", id: sr.dataset.id, remise: sr.dataset.type }); return; }
    });

    // Envoi des formulaires de la fenêtre
    $("#mgModalCorps").addEventListener("submit", async (e) => {
        if (!action) return;
        e.preventDefault();
        const form = e.target;
        let url = null, succes = "Enregistré";
        switch (action.type) {
            case "ajoutProduit": url = U.urlAjoutProduit; succes = "Produit ajouté"; break;
            case "modifProduit": url = urlProduit(U.urlModifProduit, action.id); succes = "Produit modifié"; break;
            case "supprProduit": url = urlProduit(U.urlSupprProduit, action.id); succes = "Produit supprimé"; break;
            case "creerRemise": url = U.urlCreerRemise; succes = "Remise créée"; break;
            case "modifRemise": url = urlRemise(U.urlModifRemise, action.remise, action.id); succes = "Remise modifiée"; break;
            case "supprRemise": url = urlRemise(U.urlSupprRemise, action.remise, action.id); succes = "Remise supprimée"; break;
            default: return;
        }
        const bouton = $('[type="submit"]', form);
        if (bouton) bouton.disabled = true;
        try {
            const donneesForm = new FormData(form);
            const jeton = $('[name="csrfmiddlewaretoken"]', form);
            const reponse = await requete(url, { method: "POST", body: donneesForm, headers: { "X-CSRFToken": jeton ? jeton.value : "", "X-Requested-With": "XMLHttpRequest" } });
            const data = await reponse.json();
            if (data.success) { fermerModal(); toast(succes); rechargerPageActive(); return; }
            let zoneErreurs = $(".mg-form-erreurs", form);
            if (!zoneErreurs) { zoneErreurs = document.createElement("div"); zoneErreurs.className = "mg-form-erreurs"; form.prepend(zoneErreurs); }
            zoneErreurs.innerHTML = typeof data.errors === "string" ? data.errors : '<div class="alert alert-danger">Merci de vérifier les champs du formulaire.</div>';
            toast("Le formulaire contient des erreurs.", "erreur");
        } catch (err) { if (err.message !== "session") toast("L'enregistrement a échoué. Réessayez.", "erreur"); }
        if (bouton) bouton.disabled = false;
    });

    // ---------------- Formulaire de remise : champs selon le type, choix des produits ----------------
    function initFormulaireRemise() {
        const type = $("#id_type_remise");
        const dynamique = $("#dynamic-fields");
        if (!type || !dynamique) return;
        const idRemise = $('#remiseForm input[name="remise_id"]');
        const typeInitial = type.value;

        if (idRemise) {                              // en modification, le type ne peut plus changer : la remise reste dans sa table
            type.disabled = true;
            const cache = document.createElement("input");
            cache.type = "hidden"; cache.name = "type_remise"; cache.value = typeInitial;
            type.parentNode.appendChild(cache);
        }

        async function chargerChamps(valeur) {
            if (!valeur) { dynamique.innerHTML = '<p class="text-muted">Sélectionnez un type de remise pour voir les champs spécifiques</p>'; return; }
            const params = { type: valeur };
            if (idRemise && valeur === typeInitial) params.id = idRemise.value;
            try { dynamique.innerHTML = await lireTexte(avecParams(U.urlChampsRemise, params)); initSelectionProduits(); }
            catch (e) { dynamique.innerHTML = '<p class="text-danger">Erreur lors du chargement du formulaire.</p>'; }
        }
        type.addEventListener("change", () => chargerChamps(type.value));
        if (type.value) chargerChamps(type.value);
    }

    function initSelectionProduits() {
        const champ = $("#search-product"), resultats = $("#product-search-results"), choisis = $("#selected-products-list"), ids = $("#selected-product-ids");
        if (!champ) return;
        let selection = [];
        let minuteur;

        const rechercher = async () => {
            const terme = champ.value.trim();
            if (terme.length < 2) { resultats.innerHTML = ""; return; }
            const categorie = ($("#category-filter") || {}).value || "all";
            try { const data = await lireJson(avecParams(U.urlRechercheProduits, { q: terme, category_id: categorie })); afficherResultats(data.results); } catch (e) { /* rien */ }
        };
        function afficherResultats(produits) {
            if (!produits || !produits.length) { resultats.innerHTML = '<p class="text-muted">Aucun produit trouvé</p>'; return; }
            resultats.innerHTML = '<ul class="list-group">' + produits.map((p) => {
                const pris = selection.some((s) => s.id === p.id);
                return '<li class="list-group-item d-flex justify-content-between align-items-center"><div><strong>' + esc(p.name) + '</strong> <span class="text-muted ms-2">' + esc(p.barcode) + '</span> <span class="badge bg-primary ms-2">' + fmt(p.price) + " " + DEVISE +
                    '</span> <span class="badge bg-secondary ms-2">' + esc(p.category_name || "Sans catégorie") + '</span></div><button type="button" class="btn btn-sm ' + (pris ? "btn-danger" : "btn-success") + ' select-product-btn" data-id="' + p.id +
                    '" data-name="' + esc(p.name) + '" data-price="' + esc(p.price) + '">' + (pris ? "Retirer" : "Ajouter") + "</button></li>";
            }).join("") + "</ul>";
            $$(".select-product-btn", resultats).forEach((b) => b.addEventListener("click", () => {
                const id = parseInt(b.dataset.id, 10);
                selection = selection.some((s) => s.id === id) ? selection.filter((s) => s.id !== id) : selection.concat([{ id: id, name: b.dataset.name, price: parseFloat(b.dataset.price) }]);
                afficherSelection(); majIds(); afficherResultats(produits);
            }));
        }
        function afficherSelection() {
            if (!choisis) return;
            choisis.innerHTML = selection.length ? selection.map((p) => '<span class="badge bg-success m-1 p-2">' + esc(p.name) + " (" + fmt(p.price) + " " + DEVISE + ')<button type="button" class="btn-close btn-close-white ms-2 remove-selected-btn" style="font-size:10px" data-id="' + p.id + '" aria-label="Retirer"></button></span>').join("") : '<p class="text-muted">Aucun produit sélectionné</p>';
            $$(".remove-selected-btn", choisis).forEach((b) => b.addEventListener("click", () => { selection = selection.filter((s) => s.id !== parseInt(b.dataset.id, 10)); afficherSelection(); majIds(); rechercher(); }));
        }
        const majIds = () => { if (ids) ids.value = selection.map((p) => p.id).join(","); };

        if (ids && ids.value) {          // produits déjà liés à la remise (modification)
            lireJson(avecParams(U.urlProduitsIds, { ids: ids.value })).then((data) => { selection = data.results || []; afficherSelection(); }).catch(() => { /* rien */ });
        }
        champ.addEventListener("input", () => { clearTimeout(minuteur); minuteur = setTimeout(rechercher, 300); });
        const cat = $("#category-filter");
        if (cat) cat.addEventListener("change", rechercher);
    }

    // ------------------------------------------------------------------
    // Actualisation douce (sans clignotement) et démarrage
    // ------------------------------------------------------------------
    setInterval(async () => {
        if (document.hidden || document.querySelector(".modal.show")) return;
        try {
            if (pageActive === "dashboard") { await chargerDonnees(); const y = window.scrollY; afficherDashboard(); window.scrollTo(0, y); }
            else if (pageActive === "cashiers") { await chargerDonnees(); $("#caisses-cartes").innerHTML = htmlCaisses(donnees.caisses, true); if (ongletCaisses === "direct") rafraichirCaissiers(); }
            else await chargerDonnees();
        } catch (e) { /* hors ligne : on réessaiera */ }
    }, ACTUALISATION_MS);

    appliquerTheme(themeActuel());
    chargerDonnees().catch(() => { /* la page active se chargera elle-même */ });
    aller(parHash[location.hash.slice(1)] || "dashboard", false);
})();