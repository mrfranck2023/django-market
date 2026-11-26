// Écran caissier : ticket, totaux, recherche, notifications, état de la connexion.
// Aucune dépendance (ni jQuery ni Bootstrap). Le scanner de la caméra est dans scanner.js.
(function () {
    "use strict";

    const body = document.body;
    const $ = (sel, ctx) => (ctx || document).querySelector(sel);
    const DEVISE = "FCFA";
    const QTE_MAX = 9999;

    const fmt = (n) => Math.round(Number(n) || 0).toLocaleString("fr-FR").replace(/\u202f/g, "\u00a0");
    const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

    const el = {
        recherche: $("#recherche-produit"),
        zoneRecherche: $("#zone-recherche"),
        corps: $("#produits-liste"),
        table: $("#table-lignes"),
        vide: $("#etat-vide"),
        wrap: $("#lignes-wrap"),
        nbArticles: $("#nb-articles"),
        btnVider: $("#btn-vider"),
        btnPayer: $("#btn-payer"),
        total: $("#t-total"),
        totalMontant: $("#t-total-montant"),
        sousTotal: $("#t-soustotal"),
        articles: $("#t-articles"),
        dernier: $("#dernier"),
        dernierNom: $("#dernier-nom"),
        dernierPrix: $("#dernier-prix"),
        dernierQte: $("#dernier-qte"),
        remisesLigne: $("#t-remises-ligne"),
        remises: $("#t-remises"),
        offertLigne: $("#t-offert-ligne"),
        offert: $("#t-offert"),
        economie: $("#t-economie"),
        economieMontant: $("#t-economie-montant"),
        btnRemises: $("#btn-remises"),
        btnRemisesCompte: $("#btn-remises-compte"),
    };

    // ------------------------------------------------------------------
    // Notifications et confirmation
    // ------------------------------------------------------------------
    const ICONES = { success: "check", warning: "alert", danger: "alert", info: "info" };

    function toast(message, type, options) {
        type = type || "info";
        options = options || {};
        const boite = $("#toasts");
        if (!boite) return;
        while (boite.children.length >= 3) boite.firstChild.remove();

        const t = document.createElement("div");
        t.className = "toast toast-" + type;
        t.setAttribute("role", "status");
        t.innerHTML = '<svg class="ic"><use href="#i-' + (ICONES[type] || "info") + '"/></svg><span>' + esc(message) + "</span>";

        const fermer = () => { t.classList.add("sortie"); setTimeout(() => t.remove(), 220); };
        if (options.action) {
            const b = document.createElement("button");
            b.type = "button";
            b.textContent = options.action;
            b.addEventListener("click", () => { if (options.onAction) options.onAction(); fermer(); });
            t.appendChild(b);
        }
        boite.appendChild(t);
        setTimeout(fermer, options.duree || (options.action ? 6000 : 3500));
    }

    function confirmer(o) {
        const dlg = $("#dlg-confirm");
        $("#dlg-titre").textContent = o.titre;
        $("#dlg-message").textContent = o.message;
        const ok = $("#dlg-ok");
        ok.textContent = o.bouton || "Confirmer";
        ok.className = "btn " + (o.danger === false ? "btn-primary" : "btn-danger");
        return new Promise((resolve) => {
            dlg.returnValue = "";
            dlg.addEventListener("close", () => {
                setTimeout(() => { el.recherche.blur(); el.recherche.focus(); }, 0);
                resolve(dlg.returnValue === "ok");
            }, { once: true });
            dlg.showModal();
        });
    }

    window.caisse = { toast: toast };

    // ------------------------------------------------------------------
    // Le ticket (conservé dans l'onglet : un rafraîchissement ne le fait pas perdre)
    //  - `lignes`  : ce que le caissier a ajouté (produit, quantité) ;
    //  - `calcul`  : ce que le SERVEUR a calculé (prix, remises, articles offerts, total).
    //    L'écran affiche toujours le calcul du serveur ; tant qu'il n'est pas arrivé, il affiche le prix brut.
    // ------------------------------------------------------------------
    const CLE = "caisse:ticket:" + (body.dataset.session || "0");

    function charger() {
        try {
            const brut = JSON.parse(sessionStorage.getItem(CLE) || "[]");
            const liste = Array.isArray(brut) ? brut : (brut.lignes || []);
            return {
                lignes: liste.filter((l) => l && l.id != null).map((l) => ({
                    id: l.id,
                    name: String(l.name || ""),
                    barcode: l.barcode || "",
                    price: Number(l.price) || 0,
                    qty: Math.min(QTE_MAX, Math.max(1, parseInt(l.qty, 10) || 1)),
                    stock: l.stock == null ? null : Number(l.stock),
                })),
                choisies: Array.isArray(brut.choisies) ? brut.choisies.map(Number).filter(Boolean) : [],
            };
        } catch (e) { return { lignes: [], choisies: [] }; }
    }
    function sauver() {
        try { sessionStorage.setItem(CLE, JSON.stringify({ lignes: lignes, choisies: choisies })); } catch (e) { /* stockage indisponible */ }
    }

    const etatInitial = charger();
    let lignes = etatInitial.lignes;
    let choisies = etatInitial.choisies;      // remises sur ticket « au choix du caissier » cochées
    let calcul = null;                        // dernier calcul reçu du serveur
    let numeroCalcul = 0;
    let minuteurCalcul = null;

    const signature = () => JSON.stringify([lignes.map((l) => [l.id, l.qty]), choisies]);
    const calculValide = () => !!calcul && calcul.signature === signature();
    const trouver = (id) => lignes.find((l) => String(l.id) === String(id));
    const sousTotal = () => lignes.reduce((s, l) => s + l.price * l.qty, 0);
    const nbArticles = () => lignes.reduce((s, l) => s + l.qty, 0);

    // Lignes à afficher : celles du serveur (avec remises et articles offerts) ou, à défaut, les lignes brutes
    function lignesAffichees() {
        if (calculValide()) {
            return calcul.lignes.map((s) => {
                const l = s.offert ? null : trouver(s.id);
                return {
                    id: s.id, name: s.nom, barcode: l ? l.barcode : "", price: s.prix_unitaire, qty: s.quantite,
                    stock: l ? l.stock : null, offert: s.offert, brut: s.montant_brut, net: s.montant,
                    remises: s.remises, indices: s.indices,
                };
            });
        }
        return lignes.map((l) => ({
            id: l.id, name: l.name, barcode: l.barcode, price: l.price, qty: l.qty, stock: l.stock, offert: false,
            brut: l.price * l.qty, net: Math.round(l.price * l.qty), remises: [], indices: [],
        }));
    }

    function ligneHtml(a) {
        const aRemise = a.remises && a.remises.length;
        const sous = a.offert ? "Article offert" : ["Réf. " + a.id, a.barcode].filter(Boolean).map(esc).join(" · ");
        let alerte = "";
        if (!a.offert && a.stock != null && a.qty > Math.max(a.stock, 0)) {
            alerte = '<div class="l-alerte">' + (a.stock <= 0 ? "Rupture de stock" : "Stock disponible : " + a.stock) + "</div>";
        }
        const indices = (a.indices || []).map((t) => '<div class="l-indice">' + esc(t) + "</div>").join("");
        let icone = "";
        if (a.offert) icone = '<button type="button" class="btn-remise offert" data-act="remise" aria-label="Voir le détail de l\'article offert"><svg class="ic"><use href="#i-gift"/></svg></button>';
        else if (aRemise) icone = '<button type="button" class="btn-remise" data-act="remise" aria-label="Voir les remises de cette ligne"><svg class="ic"><use href="#i-tag"/></svg></button>';

        const quantite = a.offert
            ? '<span class="qte-fixe">× ' + a.qty + "</span>"
            : '<div class="qte">' +
                '<button type="button" data-act="moins" aria-label="Diminuer la quantité"><svg class="ic"><use href="#i-minus"/></svg></button>' +
                '<input class="qte-input" type="text" inputmode="numeric" value="' + a.qty + '" aria-label="Quantité de ' + esc(a.name) + '">' +
                '<button type="button" data-act="plus" aria-label="Augmenter la quantité"><svg class="ic"><use href="#i-plus"/></svg></button>' +
              "</div>";
        const puces = aRemise ? a.remises.map((r) => '<span class="chip-remise">' + esc(r.libelle) + "</span>").join("") : "";
        const barre = a.brut > a.net ? '<div class="prix-barre num">' + fmt(a.brut) + "</div>" : "";
        const supprimer = a.offert ? "" : '<button type="button" class="btn-icon" data-act="supprimer" aria-label="Supprimer la ligne"><svg class="ic"><use href="#i-trash"/></svg></button>';

        return '<tr data-id="' + esc(a.id) + '"' + (a.offert ? ' data-offert="1" class="ligne-offerte"' : "") + ">" +
            '<td class="gutter">' + icone + "</td>" +
            '<td><div class="l-nom">' + esc(a.name) + (a.offert ? ' <span class="badge-offert">OFFERT</span>' : "") + '</div><div class="l-sub">' + sous + "</div>" + alerte + indices + "</td>" +
            '<td class="c">' + quantite + "</td>" +
            '<td class="r num">' + fmt(a.price) + "</td>" +
            '<td class="r num"><div class="montant">' + fmt(a.net) + "</div>" + barre + (puces ? '<div class="puces">' + puces + "</div>" : "") + "</td>" +
            '<td class="r">' + supprimer + "</td>" +
            "</tr>";
    }

    function majTotaux() {
        const valide = calculValide();
        const n = nbArticles();
        const total = valide ? calcul.total : Math.round(sousTotal());
        const texte = fmt(total);
        el.totalMontant.textContent = texte;
        el.total.dataset.taille = texte.length > 11 ? "xs" : texte.length > 8 ? "s" : "m";
        el.sousTotal.textContent = fmt(valide ? calcul.sous_total : sousTotal()) + " " + DEVISE;
        el.articles.textContent = n;

        const remises = valide ? calcul.total_remises : 0;
        const offert = valide ? calcul.valeur_offerte : 0;
        el.remisesLigne.hidden = !(remises > 0);
        el.remises.textContent = "−" + fmt(remises) + " " + DEVISE;
        el.offertLigne.hidden = !(offert > 0);
        el.offert.textContent = fmt(offert) + " " + DEVISE;
        el.economie.hidden = !(remises + offert > 0);
        el.economieMontant.textContent = fmt(remises + offert) + " " + DEVISE;

        const disponibles = valide ? calcul.disponibles : [];
        const appliquees = valide ? calcul.remises_ticket.length : 0;
        el.btnRemises.hidden = !disponibles.length;
        el.btnRemisesCompte.hidden = !appliquees;
        el.btnRemisesCompte.textContent = appliquees;

        el.nbArticles.textContent = n === 0 ? "Aucun article" : n + (n > 1 ? " articles" : " article");
        el.btnPayer.disabled = n === 0;
        el.btnVider.hidden = n === 0;
        el.table.hidden = n === 0;
        el.vide.hidden = n !== 0;
    }

    function majDernier(l) {
        if (!l) {
            el.dernier.dataset.vide = "true";
            el.dernierNom.textContent = "Aucun article pour le moment";
            el.dernierPrix.textContent = "—";
            el.dernierQte.textContent = "";
            return;
        }
        el.dernier.dataset.vide = "false";
        el.dernierNom.textContent = l.name;
        el.dernierPrix.textContent = fmt(l.price);
        el.dernierQte.textContent = "× " + l.qty;
        el.dernier.classList.remove("pop");
        void el.dernier.offsetWidth;                // relance l'animation
        el.dernier.classList.add("pop");
    }

    function render() {
        el.corps.innerHTML = lignesAffichees().map(ligneHtml).join("");
        majTotaux();
        renderRemises();
    }

    function ligneDom(id) {
        return el.corps.querySelector('tr[data-id="' + CSS.escape(String(id)) + '"]:not([data-offert])');
    }

    function flash(id) {
        const tr = ligneDom(id);
        if (!tr) return;
        tr.classList.add("flash");
        tr.scrollIntoView({ block: "nearest" });
        setTimeout(() => tr.classList.remove("flash"), 1000);
    }

    // ------------------------------------------------------------------
    // Calcul du ticket par le serveur (prix, remises, produits offerts, total)
    // ------------------------------------------------------------------
    function demanderCalcul(immediat) {
        clearTimeout(minuteurCalcul);
        if (!lignes.length) {
            calcul = null;
            majTotaux();
            return Promise.resolve();
        }
        return new Promise((resolve) => {
            const lancer = async () => {
                const sig = signature();
                const mien = ++numeroCalcul;
                try {
                    const reponse = await fetch(body.dataset.apercuUrl, {
                        method: "POST",
                        credentials: "same-origin",
                        headers: { "Content-Type": "application/json", "X-CSRFToken": body.dataset.csrf },
                        body: JSON.stringify({ lignes: lignes.map((l) => ({ id: l.id, quantite: l.qty })), remises_choisies: choisies }),
                    });
                    if (reponse.redirected) { window.location.href = reponse.url; return resolve(); }   // session de caisse terminée
                    const data = await reponse.json();
                    if (mien !== numeroCalcul) return resolve();                                        // réponse périmée
                    if (data && data.ok) {
                        calcul = data;
                        calcul.signature = sig;
                        // une remise « au choix » qui n'existe plus (expirée) ne doit plus rester cochée
                        const connues = new Set(data.disponibles.map((d) => d.id));
                        const gardees = choisies.filter((id) => connues.has(id));
                        if (gardees.length !== choisies.length) { choisies = gardees; sauver(); calcul.signature = signature(); }
                    } else {
                        calcul = null;
                        if (data && data.erreur) toast(data.erreur, "warning");
                    }
                } catch (e) { /* serveur injoignable : l'écran garde l'affichage brut */ }
                render();
                resolve();
            };
            if (immediat) lancer(); else minuteurCalcul = setTimeout(lancer, 60);
        });
    }

    // ------------------------------------------------------------------
    // Actions sur le ticket
    // ------------------------------------------------------------------
    function ajouterProduit(p) {
        if (!p || p.id == null) return;
        let l = trouver(p.id);
        if (l) {
            l.qty = Math.min(QTE_MAX, l.qty + 1);
            if (p.stock != null) l.stock = Number(p.stock);
        } else {
            l = {
                id: p.id,
                name: String(p.name || ""),
                barcode: p.barcode || "",
                price: Number(p.price) || 0,
                qty: 1,
                stock: p.stock == null ? null : Number(p.stock),
            };
            lignes.push(l);
        }
        sauver();
        render();
        flash(l.id);
        majDernier(l);
        demanderCalcul();
        if (l.stock != null && l.stock <= 0 && l.qty === 1) {
            toast("« " + l.name + " » est en rupture de stock", "warning");
        }
    }

    function changerQuantite(id, qte) {
        const l = trouver(id);
        if (!l) return;
        if (qte < 1) { supprimer(id); return; }
        l.qty = Math.min(QTE_MAX, qte);
        sauver();
        render();
        flash(l.id);
        majDernier(l);
        demanderCalcul();
    }

    function supprimer(id) {
        const index = lignes.findIndex((l) => String(l.id) === String(id));
        if (index < 0) return;
        const [l] = lignes.splice(index, 1);
        sauver();
        render();
        majDernier(lignes.length ? lignes[lignes.length - 1] : null);
        demanderCalcul();
        toast("« " + l.name + " » retiré du ticket", "info", {
            action: "Annuler",
            onAction: () => {
                lignes.splice(Math.min(index, lignes.length), 0, l);
                sauver();
                render();
                flash(l.id);
                majDernier(l);
                demanderCalcul();
            },
        });
    }

    async function vider() {
        if (!lignes.length) return;
        const ok = await confirmer({
            titre: "Vider le ticket ?",
            message: "Les " + nbArticles() + " article(s) du ticket en cours seront retirés.",
            bouton: "Vider le ticket",
        });
        if (!ok) return;
        lignes = [];
        choisies = [];
        calcul = null;
        sauver();
        render();
        majDernier(null);
        el.recherche.focus();
    }

    // ------------------------------------------------------------------
    // Détail d'une remise : clic sur l'icône à gauche d'une ligne
    // ------------------------------------------------------------------
    const pop = $("#pop-remise");

    function fermerPopover() { pop.hidden = true; }

    function ouvrirPopover(bouton) {
        const tr = bouton.closest("tr");
        const a = lignesAffichees().find((x) => String(x.id) === tr.dataset.id && !!x.offert === (tr.dataset.offert === "1"));
        if (!a || !a.remises.length) return;
        pop.innerHTML = '<div class="pop-titre">' + esc(a.name) + "</div>" + a.remises.map((r) =>
            '<div class="pop-remise-item"><div class="pop-ligne"><b>' + esc(r.nom) + '</b><span class="chip-remise">' + esc(r.libelle) + "</span></div>" +
            '<div class="pop-detail">Économie : <b>' + fmt(r.economie) + " " + DEVISE + "</b></div>" +
            (r.periode ? '<div class="pop-detail">' + esc(r.periode) + "</div>" : "") +
            (r.motif ? '<div class="pop-detail">' + esc(r.motif) + "</div>" : "") +
            (r.cumulable ? "" : '<div class="pop-detail">Non cumulable avec d\'autres remises</div>') + "</div>"
        ).join("");
        pop.hidden = false;
        const rect = bouton.getBoundingClientRect();
        pop.style.left = Math.max(8, Math.min(rect.left, window.innerWidth - pop.offsetWidth - 12)) + "px";
        pop.style.top = Math.max(8, Math.min(rect.bottom + 6, window.innerHeight - pop.offsetHeight - 12)) + "px";
    }

    document.addEventListener("click", (e) => { if (!e.target.closest('#pop-remise, [data-act="remise"]')) fermerPopover(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") fermerPopover(); });

    // ------------------------------------------------------------------
    // Remises du ticket : automatiques, au choix du caissier, presque débloquées
    // ------------------------------------------------------------------
    const dlgRemises = $("#dlg-remises");

    function renderRemises() {
        if (!dlgRemises.open) return;
        const contenu = $("#remises-contenu");
        const disponibles = calculValide() ? calcul.disponibles : [];
        const economies = {};
        if (calculValide()) calcul.remises_ticket.forEach((f) => { economies[f.id] = f.economie; });

        const auto = disponibles.filter((d) => d.appliquee && d.application === "AUTO");
        const choix = disponibles.filter((d) => d.application === "MANUELLE");
        const proches = disponibles.filter((d) => d.application === "AUTO" && !d.eligible);
        let html = "";

        if (auto.length) {
            html += '<div class="remise-bloc"><h4>Appliquées automatiquement</h4>' + auto.map((d) =>
                '<div class="remise-item auto"><div><div class="nom">' + esc(d.nom) + '</div><div class="sous">' + esc(d.libelle) +
                (d.periode ? " · " + esc(d.periode) : "") + '</div></div><b class="num">−' + fmt(economies[d.id] || 0) + " " + DEVISE + "</b></div>"
            ).join("") + "</div>";
        }
        if (choix.length) {
            html += '<div class="remise-bloc"><h4>Au choix du caissier</h4>' + choix.map((d) => {
                const actif = d.eligible;
                const note = !d.eligible ? "Plus que " + fmt(d.manque) + " " + DEVISE + " d'achats pour la débloquer"
                    : d.ecartee ? "Non cumulable : une meilleure remise est déjà appliquée" : (d.periode || "");
                return '<label class="remise-item remise-choix' + (actif ? "" : " inactive") + '"><span class="remise-gauche">' +
                    '<input type="checkbox" data-remise="' + d.id + '"' + (d.appliquee || choisies.indexOf(d.id) >= 0 ? " checked" : "") + (actif ? "" : " disabled") + ">" +
                    '<span><span class="nom">' + esc(d.nom) + " (" + esc(d.libelle) + ')</span><span class="sous" style="display:block">' + esc(note) + "</span></span></span>" +
                    (d.appliquee ? '<b class="num">−' + fmt(economies[d.id] || 0) + " " + DEVISE + "</b>" : "") + "</label>";
            }).join("") + "</div>";
        }
        if (proches.length) {
            html += '<div class="remise-bloc"><h4>Presque débloquées</h4>' + proches.map((d) =>
                '<div class="remise-item proche"><div><div class="nom">' + esc(d.nom) + " (" + esc(d.libelle) + ')</div><div class="sous">Plus que ' +
                fmt(d.manque) + " " + DEVISE + " d'achats pour la débloquer</div></div></div>"
            ).join("") + "</div>";
        }
        if (!html) html = '<div class="remises-vide">Aucune remise sur ticket disponible pour le moment.</div>';
        contenu.innerHTML = html;
    }

    $("#remises-contenu").addEventListener("change", (e) => {
        const caseACocher = e.target.closest("[data-remise]");
        if (!caseACocher) return;
        const id = Number(caseACocher.dataset.remise);
        choisies = choisies.filter((x) => x !== id);
        if (caseACocher.checked) choisies.push(id);
        sauver();
        demanderCalcul(true);
    });
    el.btnRemises.addEventListener("click", () => { if (!document.querySelector("dialog[open]")) { dlgRemises.showModal(); renderRemises(); } });
    $("#remises-fermer").addEventListener("click", () => dlgRemises.close());
    dlgRemises.addEventListener("close", () => setTimeout(() => { el.recherche.blur(); el.recherche.focus(); }, 0));

    // ------------------------------------------------------------------
    // Ma session : fond de caisse trouvé, chiffre d'affaires du service
    // ------------------------------------------------------------------
    $("#btn-session").addEventListener("click", async () => {
        if (document.querySelector("dialog[open]")) return;
        const dlg = $("#dlg-session");
        const contenu = $("#session-contenu");
        contenu.textContent = "Chargement…";
        dlg.showModal();
        try {
            const reponse = await fetch(body.dataset.maSessionUrl, { credentials: "same-origin" });
            if (reponse.redirected) { window.location.href = reponse.url; return; }
            const data = await reponse.json();
            if (!data.ok) throw new Error(data.erreur);
            const s = data.session;
            const f = (v) => (v == null ? "—" : fmt(v) + " " + DEVISE);
            contenu.innerHTML = '<div class="session-grille">' +
                '<div class="session-case"><span>Caisse</span><b>N°' + esc(s.caisse) + "</b></div>" +
                '<div class="session-case"><span>Prise de service</span><b>' + esc(s.ouverture) + "</b></div>" +
                '<div class="session-case"><span>Fond trouvé à l\'ouverture</span><b class="num">' + f(s.fond_ouverture) + "</b></div>" +
                '<div class="session-case"><span>Chiffre d\'affaires</span><b class="num">' + f(s.chiffre_affaires) + "</b></div>" +
                '<div class="session-case"><span>Tickets</span><b class="num">' + s.nombre_tickets + "</b></div>" +
                '<div class="session-case"><span>Bons d\'achat émis</span><b class="num">' + s.nombre_bons + (s.nombre_bons ? " (" + fmt(s.montant_bons) + ")" : "") + "</b></div>" +
                '</div><p class="session-note">Le fond de caisse laissé en fin de service sera enregistré à votre déconnexion.</p>';
        } catch (e) { contenu.textContent = "Impossible de charger votre session pour le moment."; }
    });
    $("#session-fermer").addEventListener("click", () => $("#dlg-session").close());
    $("#dlg-session").addEventListener("close", () => setTimeout(() => { el.recherche.blur(); el.recherche.focus(); }, 0));

    // ------------------------------------------------------------------
    // Paiement en espèces
    //  - le navigateur n'envoie que des identifiants, des quantités et le montant reçu ;
    //  - le serveur relit les prix, recalcule le total, met à jour le fond de caisse et enregistre la vente ;
    //  - si le fond de caisse ne permet pas de rendre la monnaie, le caissier peut remettre un bon d'achat,
    //    validé par un gestionnaire (le montant du bon est calculé par le serveur, jamais saisi ici).
    // ------------------------------------------------------------------
    const pay = {
        dlg: $("#dlg-paiement"),
        saisie: $("#pay-saisie"),
        succes: $("#pay-succes"),
        total: $("#pay-total"),
        recu: $("#pay-recu"),
        monnaie: $("#pay-monnaie"),
        monnaieLabel: $("#pay-monnaie-label"),
        monnaieMontant: $("#pay-monnaie-montant"),
        erreur: $("#pay-erreur"),
        valider: $("#pay-valider"),
        actions: $("#pay-actions"),
        bon: $("#pay-bon"),
        bonValidation: $("#bon-validation"),
        bonId: $("#bon-id"),
        bonMdp: $("#bon-mdp"),
        bonEmettre: $("#bon-emettre"),
        bonChoix: $("#pay-bon-choix"),
    };
    let vente = null;   // { cle, total, recu, envoi, termine, ticket, bon }

    function genererCle() {
        if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
        return Date.now().toString(16) + Math.random().toString(16).slice(2);
    }

    function afficherErreurPaiement(message, type) {
        pay.erreur.textContent = message;
        pay.erreur.dataset.type = type || "erreur";
        pay.erreur.hidden = false;
    }

    function majMonnaie() {
        const manque = vente.total - vente.recu;
        if (!vente.recu) {
            pay.monnaie.dataset.etat = "vide";
            pay.monnaieLabel.textContent = "Monnaie à rendre";
            pay.monnaieMontant.textContent = "—";
        } else if (manque > 0) {
            pay.monnaie.dataset.etat = "manque";
            pay.monnaieLabel.textContent = "Il manque";
            pay.monnaieMontant.textContent = fmt(manque) + " " + DEVISE;
        } else {
            pay.monnaie.dataset.etat = "ok";
            pay.monnaieLabel.textContent = "Monnaie à rendre";
            pay.monnaieMontant.textContent = fmt(-manque) + " " + DEVISE;
        }
        pay.valider.disabled = vente.envoi || vente.recu < vente.total;
        pay.bonChoix.hidden = !(vente.recu > vente.total) || !!vente.bon;      // monnaie à rendre : le bon d'achat est possible
    }

    function masquerBon() {
        vente.bon = null;
        pay.bon.hidden = true;
        pay.actions.hidden = false;
        pay.bonId.value = "";
        pay.bonMdp.value = "";
    }

    // Panneau du bon d'achat : choix du caissier, ou fond de caisse insuffisant, ou accord d'un gestionnaire requis
    function afficherBon(data, forcer) {
        vente.bon = { montant: data.monnaie, validation: !!data.validation_requise };
        $("#bon-titre").textContent = forcer
            ? "Le fond de caisse ne permet pas de rendre " + fmt(data.monnaie) + " " + DEVISE + "."
            : "Remettre un bon d'achat de " + fmt(data.monnaie) + " " + DEVISE + " à la place de la monnaie ?";
        pay.monnaie.dataset.etat = "bon";
        pay.monnaieLabel.textContent = "À rendre en bon d'achat";
        pay.bonValidation.hidden = !vente.bon.validation;
        pay.actions.hidden = true;
        pay.bonChoix.hidden = true;
        pay.bon.hidden = false;
        (vente.bon.validation ? pay.bonId : pay.bonEmettre).focus();
    }

    async function encaisser() {
        if (!lignes.length || document.querySelector("dialog[open]")) return;
        await demanderCalcul(true);                       // le total payé est celui que calcule le serveur
        if (!lignes.length || document.querySelector("dialog[open]")) return;
        const total = calculValide() ? calcul.total : Math.round(sousTotal());
        vente = { cle: genererCle(), total: total, recu: 0, envoi: false, termine: false, ticket: null, bon: null };
        pay.total.textContent = fmt(total);
        pay.saisie.hidden = false;
        pay.succes.hidden = true;
        pay.erreur.hidden = true;
        pay.recu.value = "";
        masquerBon();
        majMonnaie();
        pay.dlg.showModal();
        pay.recu.focus();
    }

    // Un prix ou une remise a changé pendant que le ticket était en cours : on affiche le calcul du serveur
    function appliquerPrixServeur(data) {
        calcul = data.calcul;
        calcul.lignes.forEach((ligne) => {
            const l = ligne.offert ? null : trouver(ligne.id);
            if (l) l.price = Number(ligne.prix_unitaire) || 0;
        });
        calcul.signature = signature();
        sauver();
        render();
        vente.total = Number(calcul.total) || 0;
        pay.total.textContent = fmt(vente.total);
        masquerBon();
        majMonnaie();
        afficherErreurPaiement("Les prix ou les remises ont changé depuis l'ajout des articles. Le nouveau total est " + fmt(vente.total) + " " + DEVISE + " : vérifiez, puis validez de nouveau.", "avertissement");
    }

    function afficherSucces(ticket) {
        vente.termine = true;
        vente.ticket = ticket;
        // La vente est enregistrée : on vide tout de suite le ticket en cours, pour qu'un
        // rafraîchissement de la page ne permette jamais de l'encaisser une deuxième fois.
        lignes = [];
        choisies = [];
        calcul = null;
        sauver();
        render();
        majDernier(null);

        $("#succes-numero").textContent = ticket.numero;
        $("#succes-total").textContent = fmt(ticket.total) + " " + DEVISE;
        $("#succes-recu").textContent = fmt(ticket.montant_recu) + " " + DEVISE;
        $("#succes-monnaie").textContent = fmt(ticket.monnaie_rendue) + " " + DEVISE;
        const bon = ticket.bon;
        $("#succes-monnaie-bloc").hidden = !!bon;
        $("#succes-bon").hidden = !bon;
        if (bon) {
            $("#succes-bon-montant").textContent = fmt(bon.montant) + " " + DEVISE;
            $("#succes-bon-code").textContent = bon.code;
            $("#succes-bon-expire").textContent = bon.expire;
        }
        pay.saisie.hidden = true;
        pay.succes.hidden = false;
        $("#succes-nouvelle").focus();
    }

    async function envoyerPaiement(avecBon) {
        if (!vente || vente.envoi || vente.termine || vente.recu < vente.total) return;

        let validation = null;
        if (avecBon && vente.bon && vente.bon.validation) {
            validation = { identifiant: pay.bonId.value.trim(), mot_de_passe: pay.bonMdp.value };
            if (!validation.identifiant || !validation.mot_de_passe) {
                afficherErreurPaiement("Saisissez l'identifiant et le mot de passe du gestionnaire.");
                return;
            }
        }

        vente.envoi = true;
        pay.erreur.hidden = true;
        pay.valider.disabled = true;
        pay.bonEmettre.disabled = true;
        try {
            const charge = {
                cle: vente.cle,
                mode: "ESPECES",
                montant_recu: vente.recu,
                total_affiche: vente.total,
                lignes: lignes.map((l) => ({ id: l.id, quantite: l.qty })),
                remises_choisies: choisies,
            };
            if (avecBon) {
                charge.bon_achat = true;
                if (validation) charge.validation = validation;
            }
            const reponse = await fetch(body.dataset.encaisserUrl, {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json", "X-CSRFToken": body.dataset.csrf },
                body: JSON.stringify(charge),
            });
            if (reponse.redirected) { window.location.href = reponse.url; return; }   // session de caisse terminée
            let data = null;
            try { data = await reponse.json(); } catch (e) { data = null; }

            if (data && data.ok) { pay.bonMdp.value = ""; afficherSucces(data.ticket); return; }
            if (data && data.code === "TOTAL_DIFFERENT") { appliquerPrixServeur(data); return; }
            if (data && data.code === "FOND_INSUFFISANT") { afficherBon(data, true); return; }
            if (data && data.code === "VALIDATION_REQUISE") {
                afficherBon({ monnaie: data.monnaie, validation_requise: true }, false);
                afficherErreurPaiement(data.erreur, "avertissement");
                return;
            }
            afficherErreurPaiement((data && data.erreur) || "Le paiement n'a pas pu être enregistré (erreur du serveur).");
            pay.bonMdp.value = "";
        } catch (erreur) {
            // Le ticket ne sera pas enregistré deux fois : la même clé est renvoyée à chaque essai
            afficherErreurPaiement("Connexion au serveur interrompue. Vérifiez la connexion puis validez de nouveau : la vente ne sera enregistrée qu'une seule fois.");
        } finally {
            vente.envoi = false;
            pay.bonEmettre.disabled = false;
            if (!vente.termine) majMonnaie();
        }
    }

    function imprimerRecu(url) {
        let cadre = $("#cadre-recu");
        if (!cadre) {
            cadre = document.createElement("iframe");
            cadre.id = "cadre-recu";
            cadre.setAttribute("aria-hidden", "true");
            cadre.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0";
            document.body.appendChild(cadre);
        }
        cadre.onload = () => {
            try { cadre.contentWindow.focus(); cadre.contentWindow.print(); }
            catch (e) { window.open(url, "_blank"); }
        };
        cadre.src = url + (url.indexOf("?") < 0 ? "?" : "&") + "t=" + Date.now();
    }

    // Le caissier saisit lui-même ce que le client lui a remis
    pay.recu.addEventListener("input", () => {
        const chiffres = pay.recu.value.replace(/\D/g, "").slice(0, 9);
        vente.recu = chiffres ? parseInt(chiffres, 10) : 0;
        pay.recu.value = chiffres ? fmt(vente.recu) : "";
        pay.erreur.hidden = true;
        if (vente.bon) masquerBon();          // le montant a changé : le bon proposé n'est plus valable
        majMonnaie();
    });
    pay.recu.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); envoyerPaiement(false); } });
    pay.valider.addEventListener("click", () => envoyerPaiement(false));
    pay.bonEmettre.addEventListener("click", () => envoyerPaiement(true));
    pay.bonChoix.addEventListener("click", () => afficherBon({ monnaie: vente.recu - vente.total, validation_requise: false }, false));
    pay.bonMdp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); envoyerPaiement(true); } });
    $("#bon-corriger").addEventListener("click", () => { masquerBon(); majMonnaie(); pay.erreur.hidden = true; pay.recu.focus(); pay.recu.select(); });
    $("#pay-annuler").addEventListener("click", () => pay.dlg.close());
    $("#pay-fermer").addEventListener("click", () => pay.dlg.close());
    $("#succes-nouvelle").addEventListener("click", () => pay.dlg.close());
    $("#succes-imprimer").addEventListener("click", () => { if (vente && vente.ticket) imprimerRecu(vente.ticket.url_recu); });
    pay.dlg.addEventListener("cancel", (e) => { if (vente && vente.envoi) e.preventDefault(); });   // pas de fermeture pendant l'envoi
    pay.dlg.addEventListener("close", () => {
        vente = null;
        pay.bonMdp.value = "";
        // Le navigateur remet lui-même le focus après la fermeture d'une fenêtre modale : on repasse
        // juste après, sinon la recherche semble active mais ne reçoit plus les frappes.
        setTimeout(() => { el.recherche.blur(); el.recherche.focus(); }, 0);
    });

    // ------------------------------------------------------------------
    // Événements du ticket
    // ------------------------------------------------------------------
    el.corps.addEventListener("click", (e) => {
        const bouton = e.target.closest("[data-act]");
        if (!bouton) return;
        const act = bouton.dataset.act;
        if (act === "remise") { ouvrirPopover(bouton); return; }
        const id = bouton.closest("tr").dataset.id;
        const l = trouver(id);
        if (!l) return;
        if (act === "plus") changerQuantite(id, l.qty + 1);
        else if (act === "moins") changerQuantite(id, l.qty - 1);
        else if (act === "supprimer") supprimer(id);
        el.recherche.focus();
    });

    el.corps.addEventListener("change", (e) => {
        if (!e.target.classList.contains("qte-input")) return;
        const id = e.target.closest("tr").dataset.id;
        const l = trouver(id);
        const saisie = parseInt(e.target.value, 10);
        if (!l) return;
        if (!saisie || saisie < 1) { e.target.value = l.qty; return; }   // saisie invalide : on garde l'ancienne valeur
        changerQuantite(id, saisie);
    });

    el.corps.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && e.target.classList.contains("qte-input")) {
            e.preventDefault();
            e.target.blur();
            el.recherche.focus();
        }
    });
    el.corps.addEventListener("focusin", (e) => {
        if (e.target.classList.contains("qte-input")) e.target.select();
    });

    el.btnVider.addEventListener("click", vider);
    el.btnPayer.addEventListener("click", encaisser);

    // Déconnexion : on prévient s'il reste un ticket non encaissé
    const lienDeconnexion = $("[data-logout]");
    if (lienDeconnexion) {
        lienDeconnexion.addEventListener("click", async (e) => {
            if (!lignes.length) { try { sessionStorage.removeItem(CLE); } catch (err) { /* rien */ } return; }
            e.preventDefault();
            const ok = await confirmer({
                titre: "Ticket en cours",
                message: "Il reste " + nbArticles() + " article(s) non encaissé(s). Se déconnecter effacera ce ticket.",
                bouton: "Se déconnecter",
            });
            if (ok) {
                try { sessionStorage.removeItem(CLE); } catch (err) { /* rien */ }
                window.location.href = lienDeconnexion.href;
            }
        });
    }

    // ------------------------------------------------------------------
    // Recherche rapide (le moteur est dans autocomplete.js)
    // ------------------------------------------------------------------
    if (typeof initRechercheProduits !== "function") {
        console.error("[recherche] autocomplete.js n'est pas chargé : vérifie la balise <script> (elle doit être placée AVANT script.js).");
    } else {
        initRechercheProduits({
            conteneur: el.zoneRecherche,
            selecteur: "#recherche-produit",
            url: body.dataset.rechercheUrl,
            devise: DEVISE,
            onSelection: (produit, input) => {
                ajouterProduit(produit);
                input.value = "";
                input.focus();
            },
        });
    }

    // ------------------------------------------------------------------
    // Raccourcis clavier et focus
    // ------------------------------------------------------------------
    document.addEventListener("keydown", (e) => {
        if (e.key === "F2") { e.preventDefault(); el.recherche.focus(); el.recherche.select(); }
        else if (e.key === "F4") { e.preventDefault(); encaisser(); }
        else if (e.key === "Escape" && document.activeElement === el.recherche && el.recherche.value) {
            el.recherche.value = "";
        }
    });

    // Pistolet USB : si une rafale de frappes très rapides arrive alors que le curseur n'est pas
    // dans la recherche (par exemple dans une case Quantité), on la redirige vers la recherche.
    // Un pistolet tape un caractère toutes les 1 à 30 ms ; un humain ne dépasse jamais ce rythme.
    const RAFALE_ECART_MAX_MS = 50;
    const RAFALE_MIN_CARACTERES = 4;
    let rafale = { texte: "", dernier: 0, avant: "", champ: null };

    document.addEventListener("keydown", (e) => {
        const cible = e.target;
        if (cible === el.recherche || e.ctrlKey || e.metaKey || e.altKey || e.key.length !== 1) return;
        if (document.querySelector("dialog[open]")) return;               // pendant un paiement, on ne touche à rien
        const dansQuantite = cible.classList && cible.classList.contains("qte-input");
        if (!dansQuantite && cible !== document.body) return;             // autres champs : on ne touche à rien

        const maintenant = performance.now();
        const rapide = maintenant - rafale.dernier <= RAFALE_ECART_MAX_MS;
        rafale.dernier = maintenant;

        if (!rapide) {      // début d'une nouvelle saisie : on mémorise la valeur d'origine de la case
            rafale = { texte: e.key, dernier: maintenant, avant: dansQuantite ? cible.value : "", champ: dansQuantite ? cible : null };
            return;
        }
        rafale.texte += e.key;
        if (rafale.texte.length < RAFALE_MIN_CARACTERES) return;

        // C'est un pistolet : on remet la case Quantité comme elle était, et on bascule dans la recherche.
        // Les caractères suivants arriveront directement dans la recherche (elle a le focus).
        e.preventDefault();
        if (rafale.champ) rafale.champ.value = rafale.avant;
        el.recherche.focus();
        el.recherche.value = rafale.texte;
        el.recherche.dispatchEvent(new Event("input", { bubbles: true }));
        rafale = { texte: "", dernier: 0, avant: "", champ: null };
    }, true);

    // Le champ de recherche reprend le focus quand on clique dans le vide (utile pour les pistolets code-barres)
    document.addEventListener("click", (e) => {
        if (!e.target.closest("input, button, a, dialog, textarea, select, .ac-liste")) el.recherche.focus();
    });

    // ------------------------------------------------------------------
    // Barre du haut : horloge, connexion
    // ------------------------------------------------------------------
    function tick() {
        $("#horloge").textContent = new Date().toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    }

    function etatConnexion(etat) {
        const chip = $("#chip-connexion");
        chip.dataset.etat = etat;
        $("#connexion-texte").textContent = { ok: "En ligne", reconnexion: "Reconnexion…", "hors-ligne": "Hors ligne" }[etat];
    }

    // ------------------------------------------------------------------
    // WebSocket : reçoit les produits scannés par ce caissier
    // ------------------------------------------------------------------
    let tentatives = 0;
    let socket = null;

    function connecterSocket() {
        const protocole = location.protocol === "https:" ? "wss://" : "ws://";
        etatConnexion("reconnexion");
        socket = new WebSocket(protocole + location.host + "/ws/socket-server/");

        socket.onopen = () => { tentatives = 0; etatConnexion("ok"); };
        socket.onmessage = (event) => {
            const data = JSON.parse(event.data);
            if (data.product) ajouterProduit(data.product);
            // Les erreurs de scan (produit introuvable...) sont affichées par scanner.js
        };
        socket.onclose = (event) => {
            if (event.code === 4001) { etatConnexion("hors-ligne"); return; }      // session de caisse fermée
            if (tentatives++ < 5) { etatConnexion("reconnexion"); setTimeout(connecterSocket, 2000); }
            else etatConnexion("hors-ligne");
        };
    }

    $("#chip-connexion").addEventListener("click", () => {
        if ($("#chip-connexion").dataset.etat === "hors-ligne") { tentatives = 0; connecterSocket(); }
    });
    window.addEventListener("offline", () => etatConnexion("hors-ligne"));

    // ------------------------------------------------------------------
    // Démarrage
    // ------------------------------------------------------------------
    console.log("[caisse] script.js chargé : écran caissier v4 (remises)");
    render();
    majDernier(lignes.length ? lignes[lignes.length - 1] : null);
    demanderCalcul(true);                  // ticket restauré : on redemande les prix et remises au serveur
    tick();
    setInterval(tick, 15000);
    connecterSocket();
    el.recherche.focus();
})();