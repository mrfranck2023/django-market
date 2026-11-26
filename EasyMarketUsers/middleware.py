from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect

from .models import SessionCaisse

MESSAGES_FERMETURE = {
    "manuel": "Votre session de caisse est terminée. Veuillez vous reconnecter.",
    "forcee": "Votre session de caisse a été clôturée par un responsable.",
}


class SessionCaisseMiddleware:
    """
    Vérifie, à chaque requête d'un caissier, que SA session de caisse est toujours ouverte
    (elle peut avoir été clôturée par un responsable). Aucune fermeture automatique n'est faite ici.

    À placer dans MIDDLEWARE après Session, Authentication et Message.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(settings.STATIC_URL):
            return self.get_response(request)

        user = request.user
        if user.is_authenticated and getattr(user, "statut", None) == "caissier":
            session_id = request.session.get("session_caisse_id")
            session_caisse = (
                SessionCaisse.objects.filter(id=session_id, caissier=user).first() if session_id else None
            )
            if session_caisse is None or session_caisse.date_fermeture is not None:
                motif = session_caisse.motif_fermeture if session_caisse else "manuel"
                logout(request)
                messages.warning(request, MESSAGES_FERMETURE.get(motif, MESSAGES_FERMETURE["manuel"]))
                return redirect("EasyMarketUsers:login")
            session_caisse.toucher()

        return self.get_response(request)