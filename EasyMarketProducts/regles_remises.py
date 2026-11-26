"""
Chargement des remises en vigueur depuis la base de données.

Transforme les remises (RemiseProduit, RemiseQuantite, RemiseTicket) en règles simples pour
le moteur de calcul (moteur_remises.py). Seules les remises ACTIVES et dans leurs DATES sont
retenues : une remise expirée ou désactivée ne s'applique jamais.
"""
from django.utils import timezone

from .models import RemiseProduit, RemiseQuantite, RemiseTicket
from .moteur_remises import Regle


def _periode(remise):
    debut = timezone.localtime(remise.date_debut).strftime("%d/%m/%Y")
    fin = timezone.localtime(remise.date_fin).strftime("%d/%m/%Y")
    return "Du %s au %s" % (debut, fin)


def charger_regles(maintenant=None):
    maintenant = maintenant or timezone.now()
    en_vigueur = {"est_active": True, "date_debut__lte": maintenant, "date_fin__gte": maintenant}
    regles = []

    for r in RemiseProduit.objects.filter(**en_vigueur).prefetch_related("produits"):
        regles.append(Regle(
            id=r.id, type="PRODUIT", nom=r.nom, valeur=r.valeur, unite=r.unite, cumulable=r.cumulable,
            motif=r.motif, periode=_periode(r), produits=frozenset(p.id for p in r.produits.all()),
        ))

    for r in RemiseQuantite.objects.filter(**en_vigueur).select_related("produit_offert"):
        regles.append(Regle(
            id=r.id, type="QUANTITE", nom=r.nom, valeur=r.valeur, unite=r.unite, cumulable=r.cumulable,
            motif=r.motif, periode=_periode(r), produit_cible=r.produit_cible_id,
            quantite_minimale=r.quantite_minimale, type_offre=r.type_offre, produit_offert=r.produit_offert,
        ))

    for r in RemiseTicket.objects.filter(**en_vigueur):
        regles.append(Regle(
            id=r.id, type="TICKET", nom=r.nom, valeur=r.valeur, unite=r.unite, cumulable=r.cumulable,
            application=r.application, motif=r.motif, periode=_periode(r), montant_minimum=r.montant_minimum,
        ))

    return regles