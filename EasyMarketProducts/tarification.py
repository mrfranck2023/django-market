"""
Calcul d'un ticket côté serveur.

C'est le SEUL endroit où l'on calcule un prix. Le navigateur n'envoie jamais de prix :
il envoie des identifiants de produits et des quantités, et le serveur relit les prix dans
la base de données. Ce fichier ne dépend pas de Django (seulement de `decimal`), ce qui le
rend simple à tester. Les remises sont calculées par moteur_remises.py.
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .moteur_remises import PLAFOND_PAR_DEFAUT, calculer

QTE_MAX = 9999
LIGNES_MAX = 200
MONTANT_MAX = Decimal("999999999")


class ErreurTicket(Exception):
    """Erreur de validation : le message peut être montré tel quel au caissier."""


def arrondir_fcfa(montant):
    """Arrondi au franc le plus proche (0,5 est arrondi vers le haut). Le FCFA n'a pas de centimes."""
    return Decimal(montant).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def lire_montant(valeur, message):
    """Convertit une valeur reçue du navigateur en Decimal positif, ou lève ErreurTicket(message)."""
    try:
        montant = Decimal(str(valeur))
    except (InvalidOperation, ValueError):
        raise ErreurTicket(message)
    if not montant.is_finite() or montant < 0 or montant > MONTANT_MAX:
        raise ErreurTicket(message)
    return montant


def normaliser_demande(lignes_brutes):
    """
    [{'id': 3, 'quantite': 2}, {'id': 3, 'quantite': 1}] -> {3: 3}
    Valide les données reçues et fusionne les lignes qui concernent le même produit.
    Tout autre champ envoyé par le navigateur (un prix, par exemple) est ignoré.
    """
    if not isinstance(lignes_brutes, list) or not lignes_brutes:
        raise ErreurTicket("Le ticket est vide.")
    if len(lignes_brutes) > LIGNES_MAX:
        raise ErreurTicket("Le ticket contient trop de lignes.")

    quantites = {}
    for brute in lignes_brutes:
        try:
            produit_id = int(brute["id"])
            quantite = int(brute["quantite"])
        except (KeyError, TypeError, ValueError):
            raise ErreurTicket("Une ligne du ticket est invalide.")
        if quantite < 1 or quantite > QTE_MAX:
            raise ErreurTicket("Une quantité est invalide (entre 1 et %d)." % QTE_MAX)
        quantites[produit_id] = quantites.get(produit_id, 0) + quantite
    return quantites


def normaliser_choix(identifiants):
    """Identifiants des remises « au choix du caissier » cochées : [3, "5", None] -> {3, 5}."""
    choisies = set()
    for brut in identifiants if isinstance(identifiants, list) else []:
        try:
            choisies.add(int(brut))
        except (TypeError, ValueError):
            continue
    return choisies


def calculer_ticket(quantites, produits, regles=(), choisies=(), plafond=PLAFOND_PAR_DEFAUT):
    """
    quantites : {id_produit: quantite}
    produits  : {id_produit: objet avec .name, .barcode, .price, .remisable}  (lu en base par l'appelant)
    regles    : remises en vigueur (voir regles_remises.charger_regles)
    choisies  : remises sur ticket « au choix du caissier » sélectionnées

    Retourne le résultat détaillé du moteur de remises (voir moteur_remises.calculer) : lignes
    (avec remises, produits offerts), sous-total, remises, total arrondi au franc.
    """
    for produit_id in quantites:
        if produits.get(produit_id) is None:
            raise ErreurTicket("Le produit n°%s n'existe plus : retirez cette ligne du ticket." % produit_id)
    return calculer(quantites, produits, list(regles), choisies, plafond)