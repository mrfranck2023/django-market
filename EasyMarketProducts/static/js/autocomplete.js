// Autocomplétion de produits pour la page du caissier.
// Composant autonome (sans jQuery) : la logique du ticket reste dans script.js,
// qui lui passe ce qu'il faut faire quand un produit est choisi (onSelection).
(function () {
    "use strict";

    const SEUIL_STOCK_FAIBLE = 5;
    const DELAI_SAISIE_MS = 150;     // on attend 150 ms sans frappe avant d'interroger le serveur

    // ---------------------------------------------------------------
    // Outils de texte
    // ---------------------------------------------------------------

    // Minuscules sans accents, SANS changer la longueur du texte
    // (indispensable pour surligner au bon endroit dans le nom d'origine).
    function plier(texte) {
        return texte.split("").map(c => (c.normalize("NFD")[0] || c).toLowerCase()[0]).join("");
    }

    function echapper(texte) {
        return texte.replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    }

    function echapperRegex(texte) {
        return texte.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }

    const SEPARATEURS = "\\s\\-_.,;:'’\"/()";

    // Met en gras (balise <mark>) les lettres tapées dans le nom du produit.
    function surligner(nom, requete) {
        const nomPlie = plier(nom);
        const marques = new Array(nom.length).fill(false);
        const mots = plier(requete).split(new RegExp("[" + SEPARATEURS + "]+")).filter(Boolean);

        mots.forEach(mot => {
            // d'abord au début d'un mot, à défaut n'importe où dans le nom
            const debutDeMot = new RegExp("(^|[" + SEPARATEURS + "])(" + echapperRegex(mot) + ")", "g");
            let trouve = false;
            let m;
            while ((m = debutDeMot.exec(nomPlie)) !== null) {
                const debut = m.index + m[1].length;
                for (let i = debut; i < debut + mot.length; i++) marques[i] = true;
                trouve = true;
            }
            if (!trouve) {
                const pos = nomPlie.indexOf(mot);
                if (pos >= 0) for (let i = pos; i < pos + mot.length; i++) marques[i] = true;
            }
        });

        let html = "";
        let ouvert = false;
        for (let i = 0; i < nom.length; i++) {
            if (marques[i] && !ouvert) { html += "<mark>"; ouvert = true; }
            if (!marques[i] && ouvert) { html += "</mark>"; ouvert = false; }
            html += echapper(nom[i]);
        }
        return html + (ouvert ? "</mark>" : "");
    }

    // ---------------------------------------------------------------
    // Style de la liste (injecté une seule fois)
    // ---------------------------------------------------------------
    function injecterStyle() {
        if (document.getElementById("ac-style")) return;
        const style = document.createElement("style");
        style.id = "ac-style";
        style.textContent = `
            .ac-liste{position:absolute;z-index:2000;background:#fff;border:1px solid #dee2e6;border-radius:.6rem;
                box-shadow:0 .6rem 1.4rem rgba(0,0,0,.18);max-height:360px;overflow-y:auto;font-size:15px;font-family:inherit}
            .ac-item{display:flex;justify-content:space-between;align-items:center;gap:1rem;padding:.55rem .9rem;
                cursor:pointer;border-bottom:1px solid #f1f3f5}
            .ac-actif{background:var(--brand-soft,#e7f0ff)}
            .ac-nom{font-weight:500}
            .ac-nom mark{background:none;color:var(--brand,#0d6efd);font-weight:700;padding:0}
            .ac-meta{font-size:.78rem;color:#6c757d}
            .ac-droite{text-align:right;white-space:nowrap}
            .ac-prix{font-weight:600}
            .ac-stock{font-size:.75rem}
            .ac-ok{color:#198754}.ac-bas{color:#e8590c}.ac-rupture{color:#dc3545;font-weight:600}
            .ac-vide,.ac-entete{padding:.65rem .9rem;color:#6c757d;font-size:.85rem}
            .ac-entete{background:#fff8e1;border-bottom:1px solid #f1f3f5}
            .ac-aide{padding:.4rem .9rem;color:#868e96;font-size:.72rem;background:#f8f9fa;
                position:sticky;bottom:0;border-top:1px solid #f1f3f5}`;
        document.head.appendChild(style);
    }

    // ---------------------------------------------------------------
    // Composant
    // ---------------------------------------------------------------
    function initRechercheProduits(options) {
        const conteneur = options.conteneur;     // élément qui contient les champs (délégation d'événements)
        const selecteur = options.selecteur;     // quels champs déclenchent la recherche
        const url = options.url;
        const devise = options.devise || "";
        const onSelection = options.onSelection;
        if (!conteneur) {
            console.error("[recherche] Tableau introuvable : l'élément #produits-liste n'existe pas dans la page.");
            return;
        }
        if (!url) {
            console.error('[recherche] Attribut data-recherche-url manquant : ajoute-le sur <tbody id="produits-liste">.');
            return;
        }

        injecterStyle();
        console.log("[recherche] Autocomplétion prête (adresse : " + url + ")");

        const liste = document.createElement("div");
        liste.className = "ac-liste";
        liste.id = "ac-liste-produits";
        liste.setAttribute("role", "listbox");
        liste.hidden = true;
        document.body.appendChild(liste);

        let champ = null;            // champ de saisie actuellement relié à la liste
        let resultats = [];
        let actif = -1;              // suggestion en surbrillance
        let minuteur = null;         // attente avant interrogation du serveur
        let controleur = null;       // pour annuler la requête précédente
        let numero = 0;              // numéro de la dernière requête (ignorer les réponses périmées)
        let enCours = false;
        let selectionEnAttente = false;   // Entrée pressée avant l'arrivée des résultats (pistolet code-barres)

        const formatPrix = n => Number(n).toLocaleString("fr-FR", { minimumFractionDigits: 0, maximumFractionDigits: 2 }).replace(/\u202f/g, "\u00a0") + (devise ? "\u00a0" + devise : "");

        function positionner() {
            if (!champ) return;
            const r = champ.getBoundingClientRect();
            const largeur = Math.max(r.width, 400);
            const gauche = Math.max(8, Math.min(r.left, window.innerWidth - largeur - 8));
            liste.style.minWidth = largeur + "px";
            liste.style.left = gauche + window.scrollX + "px";
            liste.style.top = r.bottom + window.scrollY + 2 + "px";
            // Pas de place en dessous ? On ouvre vers le haut.
            const placeEnBas = window.innerHeight - r.bottom;
            if (placeEnBas < liste.offsetHeight + 12 && r.top > placeEnBas) {
                liste.style.top = Math.max(window.scrollY, r.top + window.scrollY - liste.offsetHeight - 2) + "px";
            }
        }

        function fermer() {
            liste.hidden = true;
            resultats = [];
            actif = -1;
            if (champ) {
                champ.setAttribute("aria-expanded", "false");
                champ.removeAttribute("aria-activedescendant");
            }
        }

        function annulerRecherche() {
            clearTimeout(minuteur);
            minuteur = null;
            if (controleur) controleur.abort();
            numero++;
            enCours = false;
            selectionEnAttente = false;
        }

        function activer(index) {
            actif = index;
            liste.querySelectorAll(".ac-item").forEach((el, i) => {
                const estActif = i === index;
                el.classList.toggle("ac-actif", estActif);
                el.setAttribute("aria-selected", estActif ? "true" : "false");
                if (estActif) {
                    // On fait défiler la liste elle-même (jamais la page entière)
                    const haut = el.offsetTop;
                    const bas = haut + el.offsetHeight;
                    if (haut < liste.scrollTop) liste.scrollTop = haut;
                    else if (bas > liste.scrollTop + liste.clientHeight) liste.scrollTop = bas - liste.clientHeight;
                    if (champ) champ.setAttribute("aria-activedescendant", el.id);
                }
            });
        }

        function afficher(approximatif, requete) {
            let html = "";
            if (!resultats.length) {
                html = `<div class="ac-vide">Aucun produit ne correspond à « ${echapper(requete)} »</div>`;
            } else {
                if (approximatif) {
                    html += `<div class="ac-entete">Aucun résultat exact — voici des résultats approchants</div>`;
                }
                resultats.forEach((p, i) => {
                    let etat = `<span class="ac-stock ac-ok">En stock</span>`;
                    if (p.stock <= 0) etat = `<span class="ac-stock ac-rupture">Rupture de stock</span>`;
                    else if (p.stock <= SEUIL_STOCK_FAIBLE) etat = `<span class="ac-stock ac-bas">Plus que ${p.stock}</span>`;
                    const meta = [p.barcode, p.category].filter(Boolean).map(echapper).join(" · ");
                    html += `<div class="ac-item" role="option" id="ac-opt-${i}" data-index="${i}" aria-selected="false">
                                <div><div class="ac-nom">${surligner(p.name, requete)}</div><div class="ac-meta">${meta}</div></div>
                                <div class="ac-droite"><div class="ac-prix">${formatPrix(p.price)}</div>${etat}</div>
                             </div>`;
                });
                html += `<div class="ac-aide">↑ ↓ pour naviguer · Entrée pour choisir · Échap pour fermer</div>`;
            }
            liste.innerHTML = html;
            liste.hidden = false;
            if (champ) champ.setAttribute("aria-expanded", "true");
            positionner();
            if (resultats.length) activer(0);      // le 1er résultat est présélectionné : « lai » + Entrée
        }

        function choisir(index) {
            const produit = resultats[index];
            const saisie = champ;
            if (!produit || !saisie) return;
            annulerRecherche();
            fermer();
            onSelection(produit, saisie);
        }

        async function chercher(valeur) {
            const mien = ++numero;
            if (controleur) controleur.abort();
            controleur = new AbortController();
            enCours = true;
            try {
                const reponse = await fetch(url + "?q=" + encodeURIComponent(valeur), {
                    signal: controleur.signal,
                    credentials: "same-origin",
                    headers: { "X-Requested-With": "XMLHttpRequest" },
                });
                if (reponse.redirected) { window.location.href = reponse.url; return; }   // session de caisse terminée
                if (!reponse.ok) throw new Error("HTTP " + reponse.status);
                const donnees = await reponse.json();
                if (mien !== numero) return;                                              // réponse périmée : on l'ignore
                enCours = false;
                resultats = donnees.results;
                afficher(donnees.approximatif, valeur);
                if (selectionEnAttente) {
                    selectionEnAttente = false;
                    if (resultats.length) choisir(0);
                }
            } catch (erreur) {
                if (erreur.name === "AbortError") return;
                enCours = false;
                selectionEnAttente = false;
                liste.innerHTML = `<div class="ac-vide">Recherche momentanément indisponible</div>`;
                liste.hidden = false;
                positionner();
            }
        }

        // --- Événements (délégués : valables aussi pour les lignes ajoutées plus tard) ---

        conteneur.addEventListener("input", e => {
            if (!e.target.matches(selecteur)) return;
            champ = e.target;
            champ.setAttribute("role", "combobox");
            champ.setAttribute("aria-controls", liste.id);
            champ.setAttribute("aria-autocomplete", "list");
            annulerRecherche();
            const valeur = champ.value.trim();
            if (!valeur) { fermer(); return; }
            minuteur = setTimeout(() => { minuteur = null; chercher(valeur); }, DELAI_SAISIE_MS);
        });

        conteneur.addEventListener("keydown", e => {
            if (!e.target.matches(selecteur)) return;
            champ = e.target;
            const ouverte = !liste.hidden && resultats.length > 0;

            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
                if (ouverte) {
                    e.preventDefault();
                    const n = resultats.length;
                    activer(e.key === "ArrowDown" ? (actif + 1) % n : (actif - 1 + n) % n);
                } else if (champ.value.trim() && !champ.readOnly) {
                    e.preventDefault();
                    chercher(champ.value.trim());
                }
            } else if (e.key === "Enter") {
                e.preventDefault();      // jamais d'envoi du formulaire depuis ces champs
                if (ouverte && actif >= 0) {
                    choisir(actif);
                } else if ((minuteur || enCours) && !champ.readOnly) {
                    // Entrée tapée juste après la saisie (cas d'un pistolet code-barres) :
                    // on lance la recherche tout de suite et on choisira le 1er résultat.
                    if (minuteur) { clearTimeout(minuteur); minuteur = null; chercher(champ.value.trim()); }
                    selectionEnAttente = true;
                }
            } else if (e.key === "Escape") {
                annulerRecherche();
                fermer();
            } else if (e.key === "Tab") {
                fermer();
            }
        });

        conteneur.addEventListener("focusout", e => {
            if (e.target.matches(selecteur)) { annulerRecherche(); fermer(); }
        });

        // mousedown (et non click) + preventDefault : le champ garde le focus, la liste ne se ferme pas avant le choix
        liste.addEventListener("mousedown", e => {
            e.preventDefault();
            const item = e.target.closest(".ac-item");
            if (item) choisir(Number(item.dataset.index));
        });
        liste.addEventListener("mouseover", e => {
            const item = e.target.closest(".ac-item");
            if (item && Number(item.dataset.index) !== actif) activer(Number(item.dataset.index));
        });

        window.addEventListener("resize", () => { if (!liste.hidden) positionner(); });
        window.addEventListener("scroll", () => { if (!liste.hidden) positionner(); }, true);
    }

    initRechercheProduits.utilitaires = { plier, surligner, echapper };
    window.initRechercheProduits = initRechercheProduits;
})();