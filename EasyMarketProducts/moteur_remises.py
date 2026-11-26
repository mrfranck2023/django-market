"""
Moteur de remises : calcule les prix d'un ticket en appliquant les remises en vigueur.

Ce fichier ne dépend ni de Django ni de la base de données : il reçoit des objets simples
(les produits, les règles de remise) et renvoie un résultat détaillé. C'est ce qui permet de
le tester à fond. Le chargement des remises depuis la base est dans `regles_remises.py`.

RÈGLES (décidées avec toi)
  - Cumul : par défaut, toutes les remises applicables s'appliquent, l'une après l'autre
    (10 % puis 5 % sur 1 000 donnent 900 puis 855). Une remise marquée « non cumulable » entre
    en concurrence avec l'ensemble des autres : on retient ce qui avantage le plus le client.
  - Seuil d'une remise sur ticket : vérifié sur le montant AVANT remises (le client n'est jamais
    pénalisé d'avoir profité d'une promotion). Le pourcentage s'applique ensuite sur le montant
    déjà réduit.
  - Produits exclus : un produit non « remisable » ne reçoit aucune remise de prix, aucun produit
    offert, et n'entre pas dans la base de calcul des remises sur ticket.
  - Plafond : une remise (par ligne, ou sur le ticket) ne peut pas dépasser un pourcentage maximal
    (50 % par défaut) du montant concerné.
  - Arrondi : chaque ligne est arrondie au franc ; le total est donc la somme des lignes affichées.
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal(100)
PLAFOND_PAR_DEFAUT = Decimal(50)


def arrondir(montant):
    """Arrondi au franc le plus proche (0,5 vers le haut)."""
    return Decimal(montant).quantize(Decimal(1), rounding=ROUND_HALF_UP)


@dataclass
class Regle:
    """Une remise, telle que le moteur la voit."""
    id: int
    type: str                       # 'PRODUIT' | 'QUANTITE' | 'TICKET'
    nom: str
    valeur: Decimal
    unite: str = "PERCENT"          # 'PERCENT' | 'FIXED'   (PRODUIT et TICKET)
    cumulable: bool = True
    application: str = "AUTO"       # 'AUTO' | 'MANUELLE'   (TICKET seulement)
    motif: str = ""
    periode: str = ""               # texte affiché : « Du 01/11/2026 au 30/11/2026 »
    # PRODUIT
    produits: frozenset = frozenset()
    # QUANTITE
    produit_cible: int = None
    quantite_minimale: int = 0
    type_offre: str = ""            # 'PRODUIT_OFFERT' | 'REMISE_POURCENTAGE' | 'REMISE_FIXE'
    produit_offert: object = None   # objet produit (id, name, barcode, price)
    # TICKET
    montant_minimum: Decimal = None


# ----------------------------------------------------------------------
# Libellés
# ----------------------------------------------------------------------
def _nombre(valeur):
    valeur = Decimal(valeur)
    return str(int(valeur)) if valeur == valeur.to_integral_value() else str(valeur.normalize())


def _est_pourcentage(regle):
    if regle.type == "QUANTITE":
        return regle.type_offre == "REMISE_POURCENTAGE"
    return regle.unite == "PERCENT"


def libelle(regle):
    if regle.type == "QUANTITE" and regle.type_offre == "PRODUIT_OFFERT":
        return "1 offert"
    if _est_pourcentage(regle):
        return "−%s %%" % _nombre(regle.valeur)
    return "−%s FCFA" % _nombre(regle.valeur)


def _fiche(regle, economie):
    return {
        "id": regle.id, "type": regle.type, "nom": regle.nom, "libelle": libelle(regle),
        "economie": economie, "periode": regle.periode, "motif": regle.motif,
        "cumulable": regle.cumulable,
    }


# ----------------------------------------------------------------------
# Choix de la meilleure combinaison (cumul / non cumulable)
# ----------------------------------------------------------------------
def _ordre(regle):
    return (0 if regle.type == "PRODUIT" else 1, regle.id)


def _combinaison(candidates, depart, appliquer):
    """
    Retourne (règles retenues dans l'ordre d'application, règles écartées).
    Option 1 : toutes les remises cumulables ensemble ; option 2 : chaque remise non cumulable seule.
    On garde l'option qui donne le résultat le plus bas pour le client.
    """
    cumulables = sorted((r for r in candidates if r.cumulable), key=_ordre)
    seules = sorted((r for r in candidates if not r.cumulable), key=_ordre)
    options = ([cumulables] if cumulables else []) + [[r] for r in seules]
    retenue, meilleur = [], None
    for option in options:
        valeur = depart
        for r in option:
            valeur = appliquer(valeur, r)
        if meilleur is None or valeur < meilleur:       # à égalité, on garde la 1re (les cumulables)
            retenue, meilleur = option, valeur
    return retenue, [r for r in candidates if r not in retenue]


# ----------------------------------------------------------------------
# Remises sur les lignes (produit et quantité)
# ----------------------------------------------------------------------
def _prix_apres(prix, regle):
    """Prix unitaire après une remise de prix (produit ou quantité)."""
    valeur = max(Decimal(regle.valeur), Decimal(0))
    if _est_pourcentage(regle):
        return prix * (1 - min(valeur, CENT) / CENT)
    return max(Decimal(0), prix - valeur)


def _applicable_a_la_ligne(regle, produit, quantite):
    if Decimal(regle.valeur) <= 0 and regle.type_offre != "PRODUIT_OFFERT":
        return False
    if not getattr(produit, "remisable", True):
        return False
    if regle.type == "PRODUIT":
        return produit.id in regle.produits
    if regle.type == "QUANTITE":
        return (regle.produit_cible == produit.id and regle.quantite_minimale > 0
                and quantite >= regle.quantite_minimale and regle.type_offre != "PRODUIT_OFFERT")
    return False


def _ligne(produit, quantite, regles, plafond):
    prix = Decimal(produit.price)
    brut = arrondir(prix * quantite)
    candidates = [r for r in regles if _applicable_a_la_ligne(r, produit, quantite)]
    retenues, ecartees = _combinaison(candidates, prix, _prix_apres)

    plancher_net = arrondir(prix * quantite * (1 - plafond / CENT))
    courant, precedent_net, fiches = prix, brut, []
    for r in retenues:
        courant = _prix_apres(courant, r)
        net = max(arrondir(courant * quantite), plancher_net)
        net = min(net, precedent_net)
        fiches.append(_fiche(r, precedent_net - net))
        precedent_net = net
    return {
        "produit": produit, "quantite": quantite, "prix_unitaire": prix, "offert": False,
        "montant_brut": brut, "montant": precedent_net, "remise": brut - precedent_net,
        "remises": fiches, "ecartees": [r.nom for r in ecartees], "indices": [],
    }


def _lignes_offertes(lignes, regles):
    """Produits offerts : 1 article offert par groupe de `quantite_minimale` articles achetés."""
    offertes = []
    for ligne in lignes:
        produit = ligne["produit"]
        if not getattr(produit, "remisable", True):
            continue
        for r in sorted(regles, key=_ordre):
            if (r.type == "QUANTITE" and r.type_offre == "PRODUIT_OFFERT" and r.produit_cible == produit.id
                    and r.produit_offert is not None and r.quantite_minimale > 0
                    and ligne["quantite"] >= r.quantite_minimale):
                nombre = ligne["quantite"] // r.quantite_minimale
                cadeau = r.produit_offert
                valeur = arrondir(Decimal(cadeau.price) * nombre)
                offertes.append({
                    "produit": cadeau, "quantite": nombre, "prix_unitaire": Decimal(cadeau.price), "offert": True,
                    "montant_brut": valeur, "montant": Decimal(0), "remise": valeur,
                    "remises": [_fiche(r, valeur)], "ecartees": [], "indices": [],
                })
    return offertes


def _indices(lignes, regles):
    """« Plus qu'un article pour obtenir … » : prochain palier de quantité à portée sur chaque ligne."""
    for ligne in lignes:
        produit = ligne["produit"]
        if not getattr(produit, "remisable", True):
            continue
        paliers = [r for r in regles if r.type == "QUANTITE" and r.produit_cible == produit.id
                   and r.quantite_minimale > ligne["quantite"]]
        if paliers:
            r = min(paliers, key=lambda x: (x.quantite_minimale, x.id))
            reste = r.quantite_minimale - ligne["quantite"]
            ligne["indices"].append("Plus que %d pour : %s (%s)" % (reste, r.nom, libelle(r)))


# ----------------------------------------------------------------------
# Remises sur le ticket
# ----------------------------------------------------------------------
def _remises_ticket(regles, choisies, brut_total, base, plafond):
    tickets = sorted((r for r in regles if r.type == "TICKET" and Decimal(r.valeur) > 0), key=_ordre)
    candidates, disponibles = [], []
    for r in tickets:
        minimum = Decimal(r.montant_minimum) if r.montant_minimum is not None else Decimal(0)
        seuil_atteint = brut_total >= minimum
        selectionnee = r.application == "AUTO" or r.id in choisies
        etat = {
            "id": r.id, "nom": r.nom, "libelle": libelle(r), "periode": r.periode, "motif": r.motif,
            "application": r.application, "cumulable": r.cumulable,
            "minimum": minimum, "manque": max(minimum - brut_total, Decimal(0)),
            "eligible": seuil_atteint, "appliquee": False, "ecartee": False,
        }
        disponibles.append((r, etat))
        if seuil_atteint and selectionnee:
            candidates.append(r)

    def appliquer(courant, r):
        valeur = Decimal(r.valeur)
        if r.unite == "PERCENT":
            return courant - arrondir(courant * min(valeur, CENT) / CENT)
        return courant - min(valeur, courant)

    retenues, ecartees = _combinaison(candidates, base, appliquer)
    plancher = arrondir(base * (1 - plafond / CENT))
    courant, fiches = base, []
    for r in retenues:
        suivant = max(appliquer(courant, r), plancher)
        suivant = min(suivant, courant)
        fiches.append(_fiche(r, courant - suivant))
        courant = suivant

    ids_retenues, ids_ecartees = {r.id for r in retenues}, {r.id for r in ecartees}
    for r, etat in disponibles:
        etat["appliquee"] = r.id in ids_retenues
        etat["ecartee"] = r.id in ids_ecartees
    return fiches, base - courant, [etat for _, etat in disponibles]


# ----------------------------------------------------------------------
# Point d'entrée
# ----------------------------------------------------------------------
def calculer(quantites, produits, regles, choisies=(), plafond=PLAFOND_PAR_DEFAUT):
    """
    quantites : {id_produit: quantité}      produits : {id_produit: objet produit}
    regles    : liste de Regle (déjà filtrées : actives et dans leurs dates)
    choisies  : identifiants des remises sur ticket « au choix du caissier » sélectionnées
    """
    plafond = Decimal(plafond)
    lignes = [_ligne(produits[pid], qte, regles, plafond) for pid, qte in quantites.items()]
    offertes = _lignes_offertes(lignes, regles)
    _indices(lignes, regles)

    sous_total = sum((l["montant_brut"] for l in lignes), Decimal(0))
    net_lignes = sum((l["montant"] for l in lignes), Decimal(0))
    remises_lignes = sum((l["remise"] for l in lignes), Decimal(0))
    base_remisable = sum((l["montant"] for l in lignes if getattr(l["produit"], "remisable", True)), Decimal(0))

    fiches_ticket, remises_ticket, disponibles = _remises_ticket(regles, set(choisies), sous_total, base_remisable, plafond)
    total = net_lignes - remises_ticket
    valeur_offerte = sum((l["remise"] for l in offertes), Decimal(0))

    return {
        "lignes": lignes + offertes,
        "sous_total": sous_total,
        "remises_lignes": remises_lignes,
        "remises_ticket": fiches_ticket,
        "montant_remises_ticket": remises_ticket,
        "total_remises": remises_lignes + remises_ticket,
        "valeur_offerte": valeur_offerte,
        "total": total,
        "disponibles": disponibles,
    }