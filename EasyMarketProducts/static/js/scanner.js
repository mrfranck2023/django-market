// Scanner de codes-barres intégré à la page du caissier.
// La webcam est celle du navigateur du caissier (et non celle du serveur).
// Dépend de la bibliothèque ZXing (chargée avant ce fichier dans caissier_index.html).
(function () {
    const video = document.getElementById("scanner-video");
    const bouton = document.getElementById("scanner-toggle");
    const statut = document.getElementById("scanner-statut");
    if (!video || !bouton || !statut) return;

    // Une même étiquette restée devant la caméra ne compte qu'une fois : tant que les
    // détections se suivent à moins de 1,5 s d'intervalle, c'est le même passage.
    const PAUSE_ENTRE_PASSAGES_MS = 1500;

    const lecteur = new ZXing.BrowserMultiFormatReader();
    let socket = null;
    let actif = false;
    let dernierCode = null;
    let derniereDetection = 0;
    let audio = null;
    let tentatives = 0;

    function afficher(message, couleur) {
        statut.textContent = message;
        statut.className = "badge bg-" + couleur;
    }

    function majBouton() {
        bouton.textContent = actif ? "⏹ Éteindre le scanner" : "▶ Allumer le scanner";
        bouton.className = "btn " + (actif ? "btn-danger" : "btn-success");
    }

    function bip() {
        try {
            audio = audio || new (window.AudioContext || window.webkitAudioContext)();
            if (audio.state === "suspended") audio.resume();
            const son = audio.createOscillator();
            son.frequency.value = 1200;
            son.connect(audio.destination);
            son.start();
            son.stop(audio.currentTime + 0.12);
        } catch (e) { /* pas de son : ce n'est pas grave */ }
    }

    function ouvrirSocket() {
        const protocole = location.protocol === "https:" ? "wss://" : "ws://";
        socket = new WebSocket(protocole + location.host + "/ws/socket-server/");
        socket.onopen = () => { tentatives = 0; };
        socket.onmessage = (e) => {
            const data = JSON.parse(e.data);
            if (data.error) afficher(data.error, "warning");
            else if (data.product) afficher("Ajouté : " + data.product.name, "success");
        };
        socket.onclose = (e) => {
            // 4001 = le serveur nous dit que la session de caisse est fermée
            if (e.code === 4001) {
                eteindre();
                afficher("Session de caisse fermée : scanner éteint", "danger");
                return;
            }
            // Connexion perdue alors que le scanner est allumé : on réessaie (5 fois au maximum)
            if (actif && tentatives++ < 5) setTimeout(ouvrirSocket, 2000);
        };
    }

    function envoyer(code) {
        const maintenant = Date.now();
        const memePassage = code === dernierCode && (maintenant - derniereDetection) < PAUSE_ENTRE_PASSAGES_MS;
        dernierCode = code;
        derniereDetection = maintenant;
        if (memePassage) return;

        if (socket && socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ barcode: code }));
            bip();
        } else {
            afficher("Connexion au serveur indisponible : scan non transmis", "danger");
        }
    }

    async function allumer() {
        if (actif) return;
        tentatives = 0;
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            afficher("Caméra indisponible : la page doit être en HTTPS (ou localhost)", "danger");
            return;
        }
        try {
            actif = true;
            video.classList.remove("d-none");
            ouvrirSocket();
            await lecteur.decodeFromVideoDevice(null, "scanner-video", (resultat) => {
                // Sans résultat = image sans code-barres : c'est normal, on ignore
                if (resultat) envoyer(resultat.getText());
            });
            majBouton();
            afficher("Scanner actif", "success");
        } catch (erreur) {
            eteindre();
            const refuse = erreur && erreur.name === "NotAllowedError";
            afficher(refuse ? "Autorisez l'accès à la caméra dans le navigateur" : "Caméra introuvable ou déjà utilisée", "danger");
        }
    }

    function eteindre() {
        actif = false;               // en premier, pour que onclose ne relance pas le socket
        lecteur.reset();             // arrête la caméra
        if (socket) { socket.close(); socket = null; }
        video.classList.add("d-none");
        dernierCode = null;
        majBouton();
        afficher("Scanner éteint", "secondary");
    }

    bouton.addEventListener("click", () => (actif ? eteindre() : allumer()));

    // Quand la page se ferme ou change (déconnexion comprise), la caméra est libérée
    window.addEventListener("pagehide", () => { if (actif) eteindre(); });

    // Démarrage automatique dès que le caissier arrive sur sa page
    majBouton();
    allumer();
})();