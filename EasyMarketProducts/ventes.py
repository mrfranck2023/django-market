"""
Encaissement : aperçu du ticket (remises), enregistrement d'une vente payée en espèces, ticket de caisse.

Le navigateur envoie seulement des identifiants de produits, des quantités, les remises choisies et
le montant reçu. Les prix et les remises sont relus en base et le total est recalculé ici
(voir tarification.py et moteur_remises.py).
"""
import json
import secrets
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import F, IntegerField
from django.db.models.functions import Greatest
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_GET, require_POST

from EasyMarketUsers.models import Caisse, SessionCaisse

from .models import BonAchat, LigneTicket, Paiement, Product, RemiseAppliquee, Ticket
from .regles_remises import charger_regles
from .tarification import (ErreurTicket, calculer_ticket, lire_montant, normaliser_choix,
                           normaliser_demande)

ALPHABET_BON = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"    # sans 0/O, 1/I/L : pas de confusion à la lecture
TENTATIVES_MAX_VALIDATION = 5


# ----------------------------------------------------------------------
# Outils
# ----------------------------------------------------------------------
def _nombre(valeur):
    """Decimal -> nombre JSON (entier quand il n'y a pas de centimes)."""
    valeur = Decimal(valeur)
    return int(valeur) if valeur == valeur.to_integral_value() else float(valeur)


def _erreur(message, statut=400):
    return JsonResponse({"ok": False, "erreur": message}, status=statut)


def _plafond_remise():
    return Decimal(str(getattr(settings, "CAISSE_REMISE_MAX_POURCENT", 50)))


def _lire_json(request):
    try:
        donnees = json.loads(request.body.decode("utf-8"))
        return donnees if isinstance(donnees, dict) else None
    except (ValueError, UnicodeDecodeError):
        return None


def _session_ouverte(request):
    session_id = request.session.get("session_caisse_id")
    if not session_id:
        return None
    return (
        SessionCaisse.objects.select_related("caisse")
        .filter(id=session_id, caissier=request.user, date_fermeture__isnull=True)
        .first()
    )


def _serialiser_calcul(calcul):
    """Résultat du moteur de remises -> JSON (aucun Decimal)."""
    def fiche(f):
        return dict(f, economie=_nombre(f["economie"]))

    return {
        "lignes": [
            {
                "id": l["produit"].id, "nom": l["produit"].name, "quantite": l["quantite"], "offert": l["offert"],
                "prix_unitaire": _nombre(l["prix_unitaire"]), "montant_brut": _nombre(l["montant_brut"]),
                "remise": _nombre(l["remise"]), "montant": _nombre(l["montant"]),
                "remises": [fiche(f) for f in l["remises"]], "indices": l["indices"],
            }
            for l in calcul["lignes"]
        ],
        "sous_total": _nombre(calcul["sous_total"]),
        "remises_lignes": _nombre(calcul["remises_lignes"]),
        "remises_ticket": [fiche(f) for f in calcul["remises_ticket"]],
        "montant_remises_ticket": _nombre(calcul["montant_remises_ticket"]),
        "total_remises": _nombre(calcul["total_remises"]),
        "valeur_offerte": _nombre(calcul["valeur_offerte"]),
        "total": _nombre(calcul["total"]),
        "disponibles": [dict(d, minimum=_nombre(d["minimum"]), manque=_nombre(d["manque"])) for d in calcul["disponibles"]],
    }


def _calculer(donnees):
    """Lit la demande du navigateur et calcule le ticket. Retourne (calcul, produits)."""
    quantites = normaliser_demande(donnees.get("lignes"))
    produits = Product.objects.in_bulk(list(quantites))
    calcul = calculer_ticket(
        quantites, produits, charger_regles(), normaliser_choix(donnees.get("remises_choisies")), _plafond_remise(),
    )
    return calcul


# ----------------------------------------------------------------------
# Bons d'achat
# ----------------------------------------------------------------------
def _generer_code_bon():
    brut = "".join(secrets.choice(ALPHABET_BON) for _ in range(10))
    return brut[:5] + "-" + brut[5:]


def _validation_requise(session_caisse, monnaie):
    """
    Un bon d'achat se fait « à la guise » du caissier, mais l'accord d'un gestionnaire devient obligatoire :
      - au-delà d'un montant (CAISSE_BON_SANS_VALIDATION_JUSQUA, 2 000 par défaut) ;
      - quand le caissier a déjà émis trop de bons pendant sa session (CAISSE_BONS_MAX_PAR_SESSION, 10) ;
      - ou que la valeur cumulée de ses bons dépasse un plafond (CAISSE_BONS_PLAFOND_SESSION, 20 000).
    """
    seuil = Decimal(str(getattr(settings, "CAISSE_BON_SANS_VALIDATION_JUSQUA", 2000)))
    maximum = int(getattr(settings, "CAISSE_BONS_MAX_PAR_SESSION", 10))
    plafond = Decimal(str(getattr(settings, "CAISSE_BONS_PLAFOND_SESSION", 20000)))
    if monnaie > seuil:
        return True
    if session_caisse is not None:
        if session_caisse.nombre_bons >= maximum:
            return True
        if Decimal(session_caisse.montant_bons) + monnaie > plafond:
            return True
    return False


def _valider_gestionnaire(request, validation):
    """
    Un gestionnaire (ou l'administrateur) confirme avec son identifiant et son mot de passe.
    On ne le connecte pas : on vérifie seulement ses identifiants. Retourne l'utilisateur qui valide.
    """
    cle_essais = "bon-validation-%s" % request.user.pk
    if cache.get(cle_essais, 0) >= TENTATIVES_MAX_VALIDATION:
        raise ErreurTicket("Trop de tentatives incorrectes. Réessayez dans 5 minutes.")
    if not isinstance(validation, dict):
        raise ErreurTicket("La validation d'un gestionnaire est requise pour émettre ce bon d'achat.")

    gestionnaire = authenticate(
        request,
        username=str(validation.get("identifiant") or "").strip(),
        password=str(validation.get("mot_de_passe") or ""),
    )
    valide = (
        gestionnaire is not None
        and getattr(gestionnaire, "statut", "") in ("gestionnaire", "admin")
        and gestionnaire.pk != request.user.pk          # on ne peut pas se valider soi-même
    )
    if not valide:
        cache.set(cle_essais, cache.get(cle_essais, 0) + 1, 300)
        raise ErreurTicket("Identifiants du gestionnaire invalides.")
    cache.delete(cle_essais)
    return gestionnaire


def _creer_bon(ticket, montant, cree_par, valide_par):
    expiration = timezone.now() + timedelta(days=getattr(settings, "CAISSE_VALIDITE_BON_JOURS", 90))
    for _ in range(5):                                    # un code déjà pris est quasi impossible, mais on se protège
        try:
            with transaction.atomic():
                return BonAchat.objects.create(
                    code=_generer_code_bon(), montant=montant, date_expiration=expiration,
                    ticket_origine=ticket, cree_par=cree_par, valide_par=valide_par,
                )
        except IntegrityError:
            continue
    raise RuntimeError("Impossible de générer un code de bon d'achat unique.")


# ----------------------------------------------------------------------
# Ticket -> JSON
# ----------------------------------------------------------------------
def _ticket_en_json(ticket):
    paiement = ticket.paiements.first()
    bon = ticket.bons_emis.first()
    if ticket.caissier:
        caissier = ticket.caissier.get_full_name() or ticket.caissier.username
    else:
        caissier = ""
    return {
        "id": ticket.id,
        "numero": ticket.numero,
        "date": timezone.localtime(ticket.date_creation).strftime("%d/%m/%Y %H:%M"),
        "caisse": ticket.caisse_numero,
        "caissier": caissier,
        "lignes": [
            {
                "nom": ligne.produit_nom, "quantite": ligne.quantite, "offert": ligne.offert,
                "prix_unitaire": _nombre(ligne.prix_unitaire), "remise": _nombre(ligne.remise_montant),
                "montant": _nombre(ligne.montant),
            }
            for ligne in ticket.lignes.all()
        ],
        "sous_total": _nombre(ticket.sous_total),
        "total_remises": _nombre(ticket.total_remises),
        "total": _nombre(ticket.total),
        "mode": paiement.mode if paiement else "",
        "montant_recu": _nombre(paiement.montant_recu) if paiement else 0,
        "monnaie_rendue": _nombre(paiement.monnaie_rendue) if paiement else 0,
        "monnaie_en_bon": _nombre(paiement.monnaie_en_bon) if paiement else 0,
        "bon": (
            {
                "code": bon.code,
                "montant": _nombre(bon.montant),
                "expire": timezone.localtime(bon.date_expiration).strftime("%d/%m/%Y"),
            }
            if bon else None
        ),
        "url_recu": reverse("EasyMarketProducts:ticket_recu", args=[ticket.pk]),
    }


def _reponse_ticket(ticket, doublon=False):
    return JsonResponse({"ok": True, "doublon": doublon, "ticket": _ticket_en_json(ticket)})


# ----------------------------------------------------------------------
# Aperçu du ticket (prix, remises, total) : le navigateur affiche ce que calcule le serveur
# ----------------------------------------------------------------------
@login_required
@require_POST
def apercu(request):
    donnees = _lire_json(request)
    if donnees is None:
        return _erreur("Requête illisible.")
    try:
        calcul = _calculer(donnees)
    except ErreurTicket as erreur:
        return _erreur(str(erreur))
    return JsonResponse(dict(_serialiser_calcul(calcul), ok=True))


# ----------------------------------------------------------------------
# Encaissement
# ----------------------------------------------------------------------
@login_required
@require_POST
def encaisser(request):
    """
    Corps JSON attendu :
      {"cle": "...", "mode": "ESPECES", "montant_recu": 20000, "total_affiche": 15500,
       "lignes": [{"id": 3, "quantite": 2}, ...], "remises_choisies": [4],
       "bon_achat": true, "validation": {"identifiant": "...", "mot_de_passe": "..."}}
    """
    donnees = _lire_json(request)
    if donnees is None:
        return _erreur("Requête illisible.")

    # Cette vente a-t-elle déjà été enregistrée ? (double clic, nouvel essai après une coupure)
    cle = str(donnees.get("cle") or "")[:64]
    if cle:
        existant = Ticket.objects.filter(cle_idempotence=cle, caissier=request.user).first()
        if existant:
            return _reponse_ticket(existant, doublon=True)

    if donnees.get("mode") != "ESPECES":
        return _erreur("Ce mode de paiement n'est pas encore disponible.")

    session_caisse = _session_ouverte(request)
    if session_caisse is None and getattr(request.user, "statut", "") == "caissier":
        return _erreur("Votre session de caisse n'est plus ouverte.", 403)

    # --- Le serveur recalcule tout à partir des prix et des remises de la base ---
    try:
        calcul = _calculer(donnees)
        montant_recu = lire_montant(donnees.get("montant_recu"), "Le montant reçu est invalide.")
    except ErreurTicket as erreur:
        return _erreur(str(erreur))

    # Un prix ou une remise a-t-il changé pendant que le ticket était en cours ? On prévient avant d'encaisser.
    total_affiche = donnees.get("total_affiche")
    if total_affiche is not None:
        try:
            total_affiche = lire_montant(total_affiche, "")
        except ErreurTicket:
            total_affiche = None
        if total_affiche is not None and total_affiche != calcul["total"]:
            return JsonResponse({
                "ok": False,
                "code": "TOTAL_DIFFERENT",
                "erreur": "Les prix ou les remises ont changé depuis l'ajout des articles. Vérifiez le nouveau total.",
                "calcul": _serialiser_calcul(calcul),
            }, status=409)

    total = calcul["total"]
    if montant_recu < total:
        return _erreur("Le montant reçu est inférieur au total à payer.")
    monnaie = montant_recu - total

    caisse = session_caisse.caisse if session_caisse else None
    caisse_numero = caisse.numero if caisse else ""

    # --- Monnaie : en espèces, ou en bon d'achat si le caissier le choisit (ou si le tiroir ne suffit pas) ---
    # On compare avec l'argent présent dans le tiroir AVANT cette vente (le billet qu'on vient de
    # recevoir ne peut pas servir à faire la monnaie dessus).
    bon_demande = bool(donnees.get("bon_achat"))
    en_bon = False
    valide_par = None

    if monnaie > 0 and caisse is not None and not bon_demande and monnaie > Decimal(caisse.montant):
        return JsonResponse({
            "ok": False,
            "code": "FOND_INSUFFISANT",
            "erreur": "Le fond de caisse ne permet pas de rendre cette monnaie.",
            "monnaie": _nombre(monnaie),                      # le solde du tiroir n'est volontairement pas communiqué
            "validation_requise": _validation_requise(session_caisse, monnaie),
        }, status=409)

    if bon_demande:
        if monnaie <= 0:
            return _erreur("Aucune monnaie à rendre : un bon d'achat n'est pas nécessaire.")
        if _validation_requise(session_caisse, monnaie):
            if not donnees.get("validation"):
                return JsonResponse({
                    "ok": False, "code": "VALIDATION_REQUISE", "monnaie": _nombre(monnaie),
                    "erreur": "L'accord d'un gestionnaire est requis pour ce bon d'achat.",
                }, status=409)
            try:
                valide_par = _valider_gestionnaire(request, donnees.get("validation"))
            except ErreurTicket as erreur:
                return _erreur(str(erreur), 403)
        en_bon = True

    try:
        with transaction.atomic():
            ticket = Ticket.objects.create(
                cle_idempotence=cle or None,
                caissier=request.user,
                session_caisse=session_caisse,
                caisse_numero=caisse_numero,
                sous_total=calcul["sous_total"],
                total_remises=calcul["total_remises"],
                total=total,
            )
            ticket.numero = "%s-%06d" % (caisse_numero or "0", ticket.pk)
            ticket.save(update_fields=["numero"])

            for ligne in calcul["lignes"]:
                ligne_ticket = LigneTicket.objects.create(
                    ticket=ticket,
                    produit=ligne["produit"],
                    produit_nom=ligne["produit"].name,
                    produit_code_barres=ligne["produit"].barcode,
                    prix_unitaire=ligne["prix_unitaire"],
                    quantite=ligne["quantite"],
                    remise_montant=ligne["remise"],
                    offert=ligne["offert"],
                    montant=ligne["montant"],
                )
                for fiche in ligne["remises"]:
                    RemiseAppliquee.objects.create(
                        ticket=ticket, ligne=ligne_ticket, type_remise=fiche["type"], remise_id=fiche["id"],
                        nom=fiche["nom"], libelle=fiche["libelle"], montant=fiche["economie"],
                    )
            for fiche in calcul["remises_ticket"]:
                RemiseAppliquee.objects.create(
                    ticket=ticket, type_remise=fiche["type"], remise_id=fiche["id"],
                    nom=fiche["nom"], libelle=fiche["libelle"], montant=fiche["economie"],
                )

            Paiement.objects.create(
                ticket=ticket, mode="ESPECES", montant=total, montant_recu=montant_recu,
                monnaie_rendue=Decimal("0") if en_bon else monnaie,
                monnaie_en_bon=monnaie if en_bon else Decimal("0"),
            )
            if en_bon:
                _creer_bon(ticket, monnaie, request.user, valide_par)

            # Le tiroir-caisse reçoit tout l'argent encaissé, moins la monnaie rendue en espèces.
            # La session mémorise son chiffre d'affaires et ses bons : c'est ce qui sert au suivi et au récapitulatif.
            if caisse is not None:
                espece_rendue = Decimal("0") if en_bon else monnaie
                Caisse.objects.filter(pk=caisse.pk).update(montant=F("montant") + (montant_recu - espece_rendue))
            if session_caisse is not None:
                SessionCaisse.objects.filter(pk=session_caisse.pk).update(
                    chiffre_affaires=F("chiffre_affaires") + total,
                    nombre_tickets=F("nombre_tickets") + 1,
                    nombre_bons=F("nombre_bons") + (1 if en_bon else 0),
                    montant_bons=F("montant_bons") + (monnaie if en_bon else Decimal("0")),
                )

            # Le stock baisse de la quantité vendue (articles offerts compris), sans jamais passer sous zéro
            # (un stock inexact en base ne doit pas empêcher une vente).
            if getattr(settings, "CAISSE_DECREMENTER_STOCK", True):
                for ligne in calcul["lignes"]:
                    Product.objects.filter(pk=ligne["produit"].pk).update(
                        stock=Greatest(F("stock") - ligne["quantite"], 0, output_field=IntegerField())
                    )
    except IntegrityError:
        # Deux envois simultanés avec la même clé : le premier a gagné, on renvoie son ticket
        existant = Ticket.objects.filter(cle_idempotence=cle).first() if cle else None
        if existant:
            return _reponse_ticket(existant, doublon=True)
        raise

    return _reponse_ticket(ticket)


# ----------------------------------------------------------------------
# Ticket de caisse imprimable
# ----------------------------------------------------------------------
@login_required
@require_GET
@xframe_options_sameorigin
def ticket_recu(request, pk):
    """Ticket de caisse imprimable. Un caissier ne peut voir que ses propres tickets."""
    ticket = get_object_or_404(Ticket.objects.select_related("caissier"), pk=pk)
    if getattr(request.user, "statut", "") == "caissier" and ticket.caissier_id != request.user.id:
        raise Http404()
    lignes = list(ticket.lignes.all())
    valeur_offerte = sum((l.remise_montant for l in lignes if l.offert), Decimal("0"))
    return render(request, "EasyMarketProducts/ticket_recu.html", {
        "ticket": ticket,
        "lignes": lignes,
        "remises_ticket": ticket.remises_appliquees.filter(ligne__isnull=True),
        "paiement": ticket.paiements.first(),
        "bons": ticket.bons_emis.all(),
        "economie": ticket.total_remises + valeur_offerte,      # remises + valeur des articles offerts
        "nom_magasin": getattr(settings, "NOM_MAGASIN", "SHOPFORT"),
        "adresse_magasin": getattr(settings, "ADRESSE_MAGASIN", ""),
        "telephone_magasin": getattr(settings, "TELEPHONE_MAGASIN", ""),
    })