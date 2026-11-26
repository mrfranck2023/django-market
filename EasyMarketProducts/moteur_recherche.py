"""
Moteur de recherche de produits "à la volée" (autocomplétion).

Ce fichier ne dépend ni de Django ni de la base de données : il reçoit une liste
(id, nom, code-barres) et construit un index en mémoire. Il suit la recette des
moteurs de recherche des boutiques en ligne :

  1. NORMALISATION      : minuscules, accents retirés, ponctuation ignorée
                          ("Thé" = "the", "Coca-Cola" = "coca cola", "Œufs" = "oeufs").
  2. INDEX INVERSÉ      : mot -> ensemble de produits qui le contiennent.
  3. CORRESPONDANCE     : chaque mot tapé doit correspondre à un mot du produit
                          (mot exact > début de mot > milieu de mot), dans n'importe quel
                          ordre : "1l lait" trouve "Lait entier 1L".
  4. CLASSEMENT         : score de pertinence (début du nom, nom court favorisé...).
  5. TOLÉRANCE AUX FAUTES : s'il y a peu de résultats, on accepte 1 ou 2 fautes de frappe
                          (distance de Damerau-Levenshtein) et les mots collés ("cocacola").
  6. CODE-BARRES        : recherche par préfixe (dichotomie) sur les codes triés.
"""
import re
import unicodedata
from bisect import bisect_left
from collections import defaultdict

NB_MAX_MOTS = 6               # on ignore les mots au-delà du 6e dans la saisie
SEUIL_RESULTATS_EXACTS = 3    # en dessous, on active la tolérance aux fautes
LONGUEUR_MIN_FAUTES = 4       # tolérance aux fautes à partir de 4 lettres tapées


def normaliser(texte):
    """'  Thé Vert  Lipton™ ' -> 'the vert lipton'"""
    texte = (texte or "").casefold().replace("œ", "oe").replace("æ", "ae")
    texte = texte.replace("™", "").replace("®", "").replace("©", "")   # sinon NFKD en ferait "tm"
    texte = unicodedata.normalize("NFKD", texte)
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", " ", texte).strip()


def distance_bornee(a, b, maxi):
    """
    Distance de Damerau-Levenshtein (insertion, suppression, remplacement, inversion de
    deux lettres voisines) entre a et b. S'arrête dès que la distance dépasse `maxi`
    et renvoie alors maxi + 1 (inutile de calculer plus précisément).
    """
    la, lb = len(a), len(b)
    if abs(la - lb) > maxi:
        return maxi + 1
    avant_avant = None
    avant = list(range(lb + 1))
    for i in range(1, la + 1):
        ligne = [i] + [0] * lb
        minimum = i
        for j in range(1, lb + 1):
            cout = 0 if a[i - 1] == b[j - 1] else 1
            v = min(avant[j] + 1, ligne[j - 1] + 1, avant[j - 1] + cout)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                v = min(v, avant_avant[j - 2] + 1)
            ligne[j] = v
            if v < minimum:
                minimum = v
        if minimum > maxi:
            return maxi + 1
        avant_avant, avant = avant, ligne
    return min(avant[lb], maxi + 1)


class IndexRecherche:
    def __init__(self, produits):
        """produits : itérable de (id, nom, code_barres)"""
        self.nom_norm = {}                 # id -> nom normalisé
        self.compact = {}                  # id -> nom normalisé sans espaces
        inverse = defaultdict(set)         # mot -> {ids}
        codes = []
        for pid, nom, code in produits:
            nom_norm = normaliser(nom)
            self.nom_norm[pid] = nom_norm
            self.compact[pid] = nom_norm.replace(" ", "")
            for mot in set(nom_norm.split()):
                inverse[mot].add(pid)
            code = (code or "").strip().casefold()
            if code:
                codes.append((code, pid))
        codes.sort()
        self.codes = codes
        self.inverse = dict(inverse)
        self.par_initiale = defaultdict(list)    # lettre -> mots commençant par elle
        for mot in self.inverse:
            self.par_initiale[mot[0]].append(mot)

    # ------------------------------------------------------------------
    def _scores_du_mot(self, q, floue):
        """Pour un mot tapé q : {id_produit: meilleur score}."""
        scores = {}

        def retenir(ids, score):
            for pid in ids:
                if score > scores.get(pid, 0):
                    scores[pid] = score

        for mot, ids in self.inverse.items():
            if mot == q:
                retenir(ids, 100)                                        # mot exact
            elif mot.startswith(q):
                retenir(ids, 80 - min(len(mot) - len(q), 20) * 0.5)      # début de mot
            elif len(q) >= 3 and q in mot:
                retenir(ids, 40)                                         # milieu de mot

        if floue and len(q) >= LONGUEUR_MIN_FAUTES:
            maxi = 1 if len(q) <= 5 else 2
            # Fautes de frappe : on compare au mot entier ET à son début (le caissier
            # est peut-être en train de taper). On exige la même initiale : c'est rare
            # de se tromper sur la première lettre et ça évite de comparer tout l'index.
            for mot in self.par_initiale.get(q[0], ()):
                d = distance_bornee(q, mot, maxi)
                if len(mot) > len(q):
                    d = min(d, distance_bornee(q, mot[:len(q)], maxi))
                if d <= maxi:
                    retenir(self.inverse[mot], 30 - 5 * d)
            # Mots collés : "cocacola" doit trouver "Coca-Cola"
            for pid, compact in self.compact.items():
                if q in compact:
                    if 35 > scores.get(pid, 0):
                        scores[pid] = 35
        return scores

    def _classer(self, mots, phrase, floue):
        """Produits qui contiennent TOUS les mots tapés, avec leur score : {id: score}."""
        par_mot = [self._scores_du_mot(q, floue) for q in mots]
        communs = set(par_mot[0]).intersection(*par_mot[1:])
        resultats = {}
        for pid in communs:
            nom = self.nom_norm[pid]
            score = sum(s[pid] for s in par_mot)
            if nom == phrase:
                score += 60            # le nom EST ce qui est tapé
            elif nom.startswith(phrase):
                score += 30            # le nom COMMENCE par ce qui est tapé
            elif phrase in nom:
                score += 15            # la phrase tapée apparaît telle quelle
            score -= 0.3 * len(nom)    # à pertinence égale, le nom court passe avant
            resultats[pid] = score
        return resultats

    def _scores_code_barres(self, saisie):
        scores = {}
        code = saisie.strip().casefold()
        if len(code) < 3 or " " in code:
            return scores
        i = bisect_left(self.codes, (code,))
        while i < len(self.codes) and len(scores) < 30 and self.codes[i][0].startswith(code):
            trouve, pid = self.codes[i]
            scores[pid] = 1000 if trouve == code else 500 - (len(trouve) - len(code))
            i += 1
        return scores

    # ------------------------------------------------------------------
    def rechercher(self, saisie, limite=8):
        """
        Retourne (liste d'ids classés du plus au moins pertinent, approximatif).
        `approximatif` vaut True quand AUCUN résultat exact n'existe et que la liste
        provient de la tolérance aux fautes ("résultats approchants").
        """
        phrase = normaliser(saisie)
        mots = phrase.split()[:NB_MAX_MOTS]
        scores = {}
        approximatif = False

        if mots:
            exacts = self._classer(mots, phrase, floue=False)
            scores = exacts
            if len(exacts) < SEUIL_RESULTATS_EXACTS:
                flous = self._classer(mots, phrase, floue=True)
                if len(flous) > len(exacts):
                    scores = flous
                    approximatif = not exacts

        codes = self._scores_code_barres(saisie)
        if codes:
            approximatif = False
            for pid, s in codes.items():
                if s > scores.get(pid, float("-inf")):
                    scores[pid] = s

        classes = sorted(scores, key=lambda pid: (-scores[pid], self.nom_norm[pid]))
        return classes[:limite], approximatif