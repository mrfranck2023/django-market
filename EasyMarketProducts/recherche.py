import threading

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .models import Product
from .moteur_recherche import IndexRecherche

LIMITE_RESULTATS = 8

# L'index de recherche est construit une fois puis gardé en mémoire. Il est reconstruit
# automatiquement quand le catalogue change : on compare une "signature" (nombre de
# produits + date de dernière modification) à chaque recherche, ce qui coûte une requête
# très légère. Pas de signal à brancher, pas de migration.
_verrou = threading.Lock()
_etat = {"signature": None, "index": None}


def _signature_du_catalogue():
    resume = Product.objects.aggregate(nombre=Count("id"), derniere_maj=Max("updated_at"))
    return resume["nombre"], resume["derniere_maj"]


def _index_courant():
    signature = _signature_du_catalogue()
    if _etat["signature"] != signature:
        with _verrou:
            if _etat["signature"] != signature:
                produits = Product.objects.values_list("id", "name", "barcode")
                _etat["index"] = IndexRecherche(produits)
                _etat["signature"] = signature
    return _etat["index"]


@login_required
@require_GET
def recherche_produits(request):
    """
    Suggestions pour la saisie du caissier : /produits/recherche/?q=lai
    L'index sert à TROUVER les produits ; les données affichées (prix, stock...) sont
    relues en base pour être toujours à jour.
    """
    saisie = request.GET.get("q", "")[:100]
    ids, approximatif = _index_courant().rechercher(saisie, limite=LIMITE_RESULTATS)

    produits = Product.objects.select_related("category").in_bulk(ids)
    resultats = [
        {
            "id": p.id,
            "name": p.name,
            "barcode": p.barcode,
            "price": float(p.price),
            "stock": p.stock,
            "category": p.category.name if p.category else "",
        }
        for p in (produits.get(pid) for pid in ids) if p is not None
    ]
    return JsonResponse({"results": resultats, "approximatif": approximatif})