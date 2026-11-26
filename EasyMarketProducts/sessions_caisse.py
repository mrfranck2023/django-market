"""
Suivi des services de caisse, visible par chaque profil :
  - le caissier consulte SES services (fond trouvé à l'ouverture, fond laissé à la clôture, chiffre d'affaires) ;
  - le gestionnaire et l'administrateur voient ceux de tous les caissiers.
"""
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from EasyMarketUsers.models import SessionCaisse


def _nombre(valeur):
    if valeur is None:
        return None
    valeur = Decimal(valeur)
    return int(valeur) if valeur == valeur.to_integral_value() else float(valeur)


def _heure(valeur):
    return timezone.localtime(valeur).strftime("%d/%m/%Y %H:%M") if valeur else None


def _session_en_json(session):
    return {
        "id": session.id,
        "caisse": session.caisse.numero if session.caisse else "?",
        "caissier": (session.caissier.get_full_name() or session.caissier.username) if session.caissier else "",
        "ouverture": _heure(session.date_ouverture),
        "fermeture": _heure(session.date_fermeture),
        "fond_ouverture": _nombre(session.fond_ouverture),
        "fond_fermeture": _nombre(session.fond_fermeture),
        "chiffre_affaires": _nombre(session.chiffre_affaires),
        "nombre_tickets": session.nombre_tickets,
        "nombre_bons": session.nombre_bons,
        "montant_bons": _nombre(session.montant_bons),
        "ouverte": session.est_ouverte,
    }


@login_required
@require_GET
def ma_session(request):
    """Le service en cours du caissier (affiché dans la fenêtre « Ma session » de l'écran de caisse)."""
    session = (
        SessionCaisse.objects.select_related("caisse", "caissier")
        .filter(id=request.session.get("session_caisse_id"), caissier=request.user, date_fermeture__isnull=True)
        .first()
    )
    if session is None:
        return JsonResponse({"ok": False, "erreur": "Aucune session ouverte."}, status=404)
    return JsonResponse({"ok": True, "session": _session_en_json(session)})


@login_required
@require_GET
def mes_sessions(request):
    """
    Historique des services. Un caissier ne voit que les siens ;
    le gestionnaire et l'administrateur voient tous les caissiers.
    """
    sessions = SessionCaisse.objects.select_related("caisse", "caissier").order_by("-date_ouverture")
    voit_tout = getattr(request.user, "statut", "") in ("gestionnaire", "admin")
    if not voit_tout:
        sessions = sessions.filter(caissier=request.user)
    sessions = list(sessions[:200])
    return render(request, "EasyMarketProducts/mes_sessions.html", {
        "sessions": sessions,
        "voit_tout": voit_tout,
        "total_ca": sum((s.chiffre_affaires for s in sessions), Decimal("0")),
    })