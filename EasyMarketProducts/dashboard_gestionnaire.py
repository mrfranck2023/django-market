"""
Tableau de bord du gestionnaire : pilotage de l'activité (ventes, caisses, bons d'achat, alertes).

Les pages « Produits » et « Remises » continuent d'utiliser les vues existantes (création, modification,
suppression). Ce module ajoute ce qui permet au gestionnaire de SURVEILLER ce que font les caissiers :
chiffre d'affaires, caisses en direct avec leur fond, ventes, remises accordées, bons d'achat, services.

Accès : gestionnaires et administrateurs uniquement.
"""
from datetime import datetime, time, timedelta
from decimal import Decimal
from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.paginator import Paginator
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

from EasyMarketUsers.models import Caisse, SessionCaisse, Utilisateurs

from .models import (BonAchat, LigneTicket, Product, RemiseProduit, RemiseQuantite, RemiseTicket, Ticket)

JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]
JOURS_LONGS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


# ----------------------------------------------------------------------
# Accès
# ----------------------------------------------------------------------
def est_responsable(utilisateur):
    return utilisateur.is_authenticated and getattr(utilisateur, "statut", "") in ("gestionnaire", "admin")


def responsable_requis(vue):
    """Gestionnaires et administrateurs uniquement (les caissiers n'ont pas accès au tableau de bord)."""
    @wraps(vue)
    @login_required
    def enveloppe(request, *args, **kwargs):
        if not est_responsable(request.user):
            return HttpResponseForbidden("Vous n'avez pas les droits pour accéder à cette page.")
        return vue(request, *args, **kwargs)
    return enveloppe


# ----------------------------------------------------------------------
# Petits outils (sans base de données : faciles à tester)
# ----------------------------------------------------------------------
def nombre(valeur):
    """Decimal -> nombre JSON (entier quand il n'y a pas de centimes)."""
    if valeur is None:
        return 0
    valeur = Decimal(valeur)
    return int(valeur) if valeur == valeur.to_integral_value() else float(valeur)


def variation(actuel, precedent):
    """Évolution en % par rapport à la période précédente (None s'il n'y a rien à comparer)."""
    precedent = Decimal(precedent or 0)
    if precedent == 0:
        return None
    return int(round((Decimal(actuel or 0) - precedent) / precedent * 100))


def libelle_jour(jour):
    return "%s %d" % (JOURS[jour.weekday()], jour.day)


def date_en_francais(jour):
    return "%s %d %s %d" % (JOURS_LONGS[jour.weekday()].capitalize(), jour.day, MOIS[jour.month - 1], jour.year)


def salutation(heure):
    if heure < 12:
        return "Bonjour"
    if heure < 18:
        return "Bon après-midi"
    return "Bonsoir"


def duree_en_texte(debut, fin):
    minutes = int((fin - debut).total_seconds() // 60)
    return "%d h %02d" % (minutes // 60, minutes % 60)


def etat_du_bon(bon, maintenant):
    """('actif' | 'utilise' | 'expire' | 'annule', libellé) d'un bon d'achat."""
    if bon.statut == "UTILISE":
        return "utilise", "Utilisé"
    if bon.statut == "ANNULE":
        return "annule", "Annulé"
    if bon.date_expiration <= maintenant:
        return "expire", "Expiré"
    return "actif", "Actif"


def etat_du_stock(stock, seuil):
    if stock <= 0:
        return "rupture"
    if stock <= seuil:
        return "faible"
    return "ok"


def seuil_stock_faible():
    return int(getattr(settings, "CAISSE_STOCK_FAIBLE", 5))


def bornes_du_jour(jour):
    debut = timezone.make_aware(datetime.combine(jour, time.min))
    return debut, debut + timedelta(days=1)


def bornes_periode(jours):
    """Début (minuit il y a `jours - 1` jours) et fin (demain minuit) d'une période se terminant aujourd'hui."""
    aujourdhui = timezone.localdate()
    debut, _ = bornes_du_jour(aujourdhui - timedelta(days=jours - 1))
    _, fin = bornes_du_jour(aujourdhui)
    return debut, fin


# ----------------------------------------------------------------------
# Calculs
# ----------------------------------------------------------------------
def _ventes(debut, fin):
    return Ticket.objects.filter(statut="PAYE", date_creation__gte=debut, date_creation__lt=fin)


def _synthese(debut, fin):
    r = _ventes(debut, fin).aggregate(ca=Sum("total"), n=Count("id"), remises=Sum("total_remises"))
    ca, n, remises = r["ca"] or Decimal(0), r["n"] or 0, r["remises"] or Decimal(0)
    return {"ca": ca, "tickets": n, "remises": remises, "panier": (ca / n) if n else Decimal(0)}


def _serie(jours):
    debut, fin = bornes_periode(jours)
    lignes = (_ventes(debut, fin).annotate(j=TruncDate("date_creation")).values("j")
              .annotate(ca=Sum("total"), n=Count("id")))
    par_jour = {l["j"]: l for l in lignes}
    premier = timezone.localdate() - timedelta(days=jours - 1)
    serie = []
    for i in range(jours):
        jour = premier + timedelta(days=i)
        donnees = par_jour.get(jour)
        serie.append({
            "jour": jour.isoformat(), "label": libelle_jour(jour),
            "ca": nombre(donnees["ca"]) if donnees else 0, "tickets": donnees["n"] if donnees else 0,
        })
    return serie


def _top_produits(debut, fin, limite):
    lignes = (LigneTicket.objects
              .filter(ticket__statut="PAYE", ticket__date_creation__gte=debut, ticket__date_creation__lt=fin, offert=False)
              .values("produit_nom").annotate(quantite=Sum("quantite"), ca=Sum("montant"))
              .order_by("-quantite", "-ca")[:limite])
    return [{"nom": l["produit_nom"], "quantite": l["quantite"], "ca": nombre(l["ca"])} for l in lignes]


def _cle_caisse(caisse):
    return (0, int(caisse.numero)) if caisse.numero.isdigit() else (1, caisse.numero)


def _caisses():
    sessions = {s.caisse_id: s for s in SessionCaisse.objects.ouvertes().select_related("caissier")}
    resultat = []
    for caisse in sorted(Caisse.objects.all(), key=_cle_caisse):
        s = sessions.get(caisse.id)
        elem = {"numero": caisse.numero, "etat": "ouverte" if s else "fermee", "fond": nombre(caisse.montant),
                "caissier": None, "depuis": None, "ca": 0, "tickets": 0, "bons": 0, "montant_bons": 0}
        if s:
            elem.update({
                "caissier": (s.caissier.get_full_name() or s.caissier.username) if s.caissier else "—",
                "depuis": timezone.localtime(s.date_ouverture).strftime("%H:%M"),
                "ca": nombre(s.chiffre_affaires), "tickets": s.nombre_tickets,
                "bons": s.nombre_bons, "montant_bons": nombre(s.montant_bons),
            })
        resultat.append(elem)
    return resultat


def _alertes():
    """Les quelques points qui méritent l'attention du gestionnaire (jamais plus de 6)."""
    alertes = []
    maintenant = timezone.now()
    seuil = seuil_stock_faible()

    ruptures = Product.objects.filter(stock=0).count()
    if ruptures:
        alertes.append({"niveau": "attention", "icone": "box", "page": "produits",
                        "titre": "%d produit%s en rupture de stock" % (ruptures, "s" if ruptures > 1 else ""),
                        "detail": "À réapprovisionner pour ne pas manquer de ventes."})
    faibles = Product.objects.filter(stock__gt=0, stock__lte=seuil).count()
    if faibles:
        alertes.append({"niveau": "info", "icone": "box", "page": "produits",
                        "titre": "%d produit%s bientôt épuisé%s" % (faibles, "s" if faibles > 1 else "", "s" if faibles > 1 else ""),
                        "detail": "Stock de %d unités ou moins." % seuil})

    maxi = int(getattr(settings, "CAISSE_BONS_MAX_PAR_SESSION", 10))
    plafond = Decimal(str(getattr(settings, "CAISSE_BONS_PLAFOND_SESSION", 20000)))
    depuis = maintenant - timedelta(hours=24)
    for s in SessionCaisse.objects.filter(date_ouverture__gte=depuis, nombre_bons__gt=0).select_related("caissier", "caisse"):
        if s.nombre_bons >= max(3, maxi // 2) or Decimal(s.montant_bons) >= plafond / 2:
            nom = (s.caissier.get_full_name() or s.caissier.username) if s.caissier else "Un caissier"
            alertes.append({"niveau": "attention", "icone": "ticket", "page": "bons",
                            "titre": "%s a émis %d bon%s d'achat" % (nom, s.nombre_bons, "s" if s.nombre_bons > 1 else ""),
                            "detail": "Pour %s FCFA sur ce service : à contrôler." % "{:,.0f}".format(s.montant_bons).replace(",", " ")})

    longue = maintenant - timedelta(hours=int(getattr(settings, "CAISSE_SESSION_LONGUE_HEURES", 12)))
    for s in SessionCaisse.objects.ouvertes().filter(date_ouverture__lte=longue).select_related("caissier", "caisse"):
        nom = (s.caissier.get_full_name() or s.caissier.username) if s.caissier else "Un caissier"
        alertes.append({"niveau": "info", "icone": "register", "page": "caisses",
                        "titre": "Caisse N°%s ouverte depuis longtemps" % (s.caisse.numero if s.caisse else "?"),
                        "detail": "%s est connecté depuis %s : le service est-il terminé ?" % (nom, duree_en_texte(s.date_ouverture, maintenant))})

    bientot = maintenant + timedelta(days=3)
    expirent = sum(
        modele.objects.filter(est_active=True, date_fin__gte=maintenant, date_fin__lte=bientot).count()
        for modele in (RemiseProduit, RemiseQuantite, RemiseTicket)
    )
    if expirent:
        alertes.append({"niveau": "info", "icone": "tag", "page": "remises",
                        "titre": "%d remise%s se termine%s bientôt" % (expirent, "s" if expirent > 1 else "", "nt" if expirent > 1 else ""),
                        "detail": "Dans les 3 prochains jours."})

    ordre = {"attention": 0, "info": 1}
    return sorted(alertes, key=lambda a: ordre[a["niveau"]])[:6]


def _regles():
    return {
        "bon_sans_validation": nombre(getattr(settings, "CAISSE_BON_SANS_VALIDATION_JUSQUA", 2000)),
        "bons_max_par_session": int(getattr(settings, "CAISSE_BONS_MAX_PAR_SESSION", 10)),
        "bons_plafond_session": nombre(getattr(settings, "CAISSE_BONS_PLAFOND_SESSION", 20000)),
        "validite_bon_jours": int(getattr(settings, "CAISSE_VALIDITE_BON_JOURS", 90)),
        "remise_max_pourcent": nombre(getattr(settings, "CAISSE_REMISE_MAX_POURCENT", 50)),
        "stock_faible": seuil_stock_faible(),
        "decrementer_stock": bool(getattr(settings, "CAISSE_DECREMENTER_STOCK", True)),
    }


# ----------------------------------------------------------------------
# Page principale
# ----------------------------------------------------------------------
class TableauDeBordView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = "EasyMarketProducts/dashboard.html"

    def test_func(self):
        return est_responsable(self.request.user)

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        maintenant = timezone.localtime()
        contexte["salutation"] = salutation(maintenant.hour)
        contexte["date_du_jour"] = date_en_francais(maintenant.date())
        contexte["nom_affiche"] = self.request.user.get_full_name() or self.request.user.username
        return contexte


# ----------------------------------------------------------------------
# Données JSON
# ----------------------------------------------------------------------
@responsable_requis
@require_GET
def donnees_dashboard(request):
    """Tout ce qu'affiche la « Vue d'ensemble » : chiffres du jour, courbe, top produits, caisses, alertes."""
    aujourdhui = timezone.localdate()
    debut, fin = bornes_du_jour(aujourdhui)
    hier_debut, hier_fin = bornes_du_jour(aujourdhui - timedelta(days=1))
    aujourdhui_s, hier_s = _synthese(debut, fin), _synthese(hier_debut, hier_fin)
    maintenant = timezone.now()

    bons = BonAchat.objects.filter(statut="ACTIF", date_expiration__gt=maintenant).aggregate(total=Sum("montant"), n=Count("id"))
    caisses = _caisses()
    serie = _serie(7)

    return JsonResponse({
        "ok": True,
        "heure": timezone.localtime().strftime("%H:%M"),
        "kpis": {
            "ca": {"valeur": nombre(aujourdhui_s["ca"]), "hier": nombre(hier_s["ca"]), "variation": variation(aujourdhui_s["ca"], hier_s["ca"])},
            "tickets": {"valeur": aujourdhui_s["tickets"], "hier": hier_s["tickets"], "variation": variation(aujourdhui_s["tickets"], hier_s["tickets"]),
                        "panier": nombre(aujourdhui_s["panier"])},
            "remises": {"valeur": nombre(aujourdhui_s["remises"]),
                        "part_ca": int(round(aujourdhui_s["remises"] / (aujourdhui_s["ca"] + aujourdhui_s["remises"]) * 100))
                        if (aujourdhui_s["ca"] + aujourdhui_s["remises"]) else 0},
            "bons": {"valeur": nombre(bons["total"]), "nombre": bons["n"] or 0},
        },
        "serie": serie,
        "top_produits": _top_produits(debut - timedelta(days=6), fin, 5),
        "caisses": caisses,
        "caisses_ouvertes": sum(1 for c in caisses if c["etat"] == "ouverte"),
        "alertes": _alertes(),
        "regles": _regles(),
    })


@responsable_requis
@require_GET
def donnees_stats(request):
    """Statistiques sur 7, 30 ou 90 jours : courbe, classement des caissiers, produits les plus vendus."""
    try:
        jours = int(request.GET.get("jours", 7))
    except ValueError:
        jours = 7
    jours = jours if jours in (7, 30, 90) else 7
    debut, fin = bornes_periode(jours)
    precedent_debut, precedent_fin = debut - timedelta(days=jours), debut
    synthese, precedent = _synthese(debut, fin), _synthese(precedent_debut, precedent_fin)

    caissiers = {}
    for l in (_ventes(debut, fin).values("caissier_id", "caissier__username")
              .annotate(ca=Sum("total"), n=Count("id"), remises=Sum("total_remises"))):
        caissiers[l["caissier_id"]] = {"nom": l["caissier__username"] or "—", "ca": nombre(l["ca"]), "tickets": l["n"],
                                       "panier": nombre(Decimal(l["ca"]) / l["n"]) if l["n"] else 0,
                                       "remises": nombre(l["remises"]), "bons": 0, "montant_bons": 0}
    for l in (BonAchat.objects.filter(date_creation__gte=debut, date_creation__lt=fin)
              .values("cree_par_id", "cree_par__username").annotate(n=Count("id"), total=Sum("montant"))):
        elem = caissiers.setdefault(l["cree_par_id"], {"nom": l["cree_par__username"] or "—", "ca": 0, "tickets": 0, "panier": 0,
                                                       "remises": 0, "bons": 0, "montant_bons": 0})
        elem["bons"], elem["montant_bons"] = l["n"], nombre(l["total"])

    return JsonResponse({
        "ok": True, "jours": jours,
        "synthese": {
            "ca": nombre(synthese["ca"]), "variation_ca": variation(synthese["ca"], precedent["ca"]),
            "tickets": synthese["tickets"], "panier": nombre(synthese["panier"]), "remises": nombre(synthese["remises"]),
        },
        "serie": _serie(jours),
        "caissiers": sorted(caissiers.values(), key=lambda c: -c["ca"]),
        "top_produits": _top_produits(debut, fin, 10),
    })


# ----------------------------------------------------------------------
# Listes (fragments HTML chargés dans la page)
# ----------------------------------------------------------------------
def _pagination(request, queryset, taille=15):
    try:
        numero = int(request.GET.get("page", 1))
    except ValueError:
        numero = 1
    return Paginator(queryset, taille).get_page(numero)


@responsable_requis
@require_GET
def produits_liste(request):
    """Tableau des produits avec recherche, filtres et pagination."""
    seuil = seuil_stock_faible()
    requete = (request.GET.get("q") or "").strip()
    etat = request.GET.get("etat", "tous")

    produits = Product.objects.select_related("category").order_by("name")
    if requete:
        produits = produits.filter(name__icontains=requete) | produits.filter(barcode__icontains=requete)
    if etat == "rupture":
        produits = produits.filter(stock=0)
    elif etat == "faible":
        produits = produits.filter(stock__gt=0, stock__lte=seuil)
    elif etat == "non_remisable":
        produits = produits.filter(remisable=False)

    page = _pagination(request, produits.order_by("name"))
    for p in page:
        p.etat_stock = etat_du_stock(p.stock, seuil)

    return render(request, "EasyMarketProducts/partials/produits_liste.html", {
        "page": page, "q": requete, "etat": etat,
        "total": Product.objects.count(),
        "nb_faibles": Product.objects.filter(stock__gt=0, stock__lte=seuil).count(),
        "nb_ruptures": Product.objects.filter(stock=0).count(),
        "nb_non_remisables": Product.objects.filter(remisable=False).count(),
    })


@responsable_requis
@require_GET
def ventes_liste(request):
    """Les tickets encaissés : qui a vendu quoi, avec quelles remises, quel paiement."""
    periode = request.GET.get("periode", "jour")
    jours = {"jour": 1, "7": 7, "30": 30}.get(periode, 1)
    if periode not in ("jour", "7", "30"):
        periode = "jour"
    debut, fin = bornes_periode(jours)

    tickets = (Ticket.objects.filter(date_creation__gte=debut, date_creation__lt=fin)
               .select_related("caissier").prefetch_related("paiements", "bons_emis").order_by("-date_creation"))
    caissier = request.GET.get("caissier") or ""
    if caissier.isdigit():
        tickets = tickets.filter(caissier_id=int(caissier))

    totaux = tickets.filter(statut="PAYE").aggregate(ca=Sum("total"), n=Count("id"), remises=Sum("total_remises"))
    page = _pagination(request, tickets, 20)
    for t in page:
        paiement = next(iter(t.paiements.all()), None)
        t.paiement = paiement
        t.bon = next(iter(t.bons_emis.all()), None)

    return render(request, "EasyMarketProducts/partials/ventes_liste.html", {
        "page": page, "periode": periode, "caissier": caissier,
        "caissiers": Utilisateurs.objects.filter(statut="caissier").order_by("username"),
        "total_ca": totaux["ca"] or 0, "total_tickets": totaux["n"] or 0, "total_remises": totaux["remises"] or 0,
    })


@responsable_requis
@require_GET
def bons_liste(request):
    """Les bons d'achat émis à la place de la monnaie : montant, auteur, validation, état."""
    maintenant = timezone.now()
    filtre = request.GET.get("etat", "tous")
    bons = BonAchat.objects.select_related("cree_par", "valide_par", "ticket_origine").order_by("-date_creation")
    if filtre == "actifs":
        bons = bons.filter(statut="ACTIF", date_expiration__gt=maintenant)
    elif filtre == "utilises":
        bons = bons.filter(statut="UTILISE")
    elif filtre == "expires":
        bons = bons.filter(statut="ACTIF", date_expiration__lte=maintenant)
    elif filtre == "annules":
        bons = bons.filter(statut="ANNULE")
    else:
        filtre = "tous"

    en_circulation = BonAchat.objects.filter(statut="ACTIF", date_expiration__gt=maintenant).aggregate(total=Sum("montant"), n=Count("id"))
    page = _pagination(request, bons, 20)
    for b in page:
        b.etat, b.etat_libelle = etat_du_bon(b, maintenant)

    return render(request, "EasyMarketProducts/partials/bons_liste.html", {
        "page": page, "filtre": filtre,
        "en_circulation": en_circulation["total"] or 0, "nombre_en_circulation": en_circulation["n"] or 0,
        "seuil_validation": _regles()["bon_sans_validation"],
    })


@responsable_requis
@require_GET
def services_liste(request):
    """Historique des services : heures, fond trouvé et laissé, chiffre d'affaires de chaque caissier."""
    try:
        jours = int(request.GET.get("jours", 30))
    except ValueError:
        jours = 30
    debut, _ = bornes_periode(max(1, min(jours, 365)))
    sessions = (SessionCaisse.objects.filter(date_ouverture__gte=debut).select_related("caisse", "caissier")
                .order_by("-date_ouverture"))
    maintenant = timezone.now()
    page = _pagination(request, sessions, 15)
    for s in page:
        s.duree = duree_en_texte(s.date_ouverture, s.date_fermeture or maintenant)
    return render(request, "EasyMarketProducts/partials/services_liste.html", {"page": page})