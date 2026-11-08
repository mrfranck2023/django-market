from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse

from .models import SessionCaisse
from .services import fermer_sessions_perimees

MESSAGES_FERMETURE = {
    "inactivite": "Votre session de caisse a été fermée car votre page est restée inactive.",
    "heure_fermeture": "Le magasin est fermé : votre session de caisse a été clôturée.",
    "manuel": "Votre session de caisse est terminée. Veuillez vous reconnecter.",
}


class SessionCaisseMiddleware:
    """
    À chaque requête :
      1. ferme les sessions de caisse périmées (page fermée, magasin fermé) ;
      2. si l'utilisateur est un caissier, vérifie que SA session de caisse est toujours
         ouverte (sinon : déconnexion) et enregistre un signe de vie.

    À placer dans MIDDLEWARE après Session, Authentication et Message.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(settings.STATIC_URL):
            return self.get_response(request)

        fermer_sessions_perimees()

        user = request.user
        if user.is_authenticated and getattr(user, "statut", None) == "caissier":
            session_id = request.session.get("session_caisse_id")
            session_caisse = (
                SessionCaisse.objects.filter(id=session_id, caissier=user).first()
                if session_id else None
            )

            if session_caisse is None or session_caisse.date_fermeture is not None:
                motif = session_caisse.motif_fermeture if session_caisse else "manuel"
                logout(request)
                # Le "ping" JavaScript attend une réponse JSON, pas une redirection HTML
                if request.path == reverse("EasyMarketUsers:ping_session"):
                    return JsonResponse({"active": False}, status=401)
                messages.warning(request, MESSAGES_FERMETURE.get(motif, MESSAGES_FERMETURE["manuel"]))
                return redirect("EasyMarketUsers:login")

            session_caisse.toucher()

        return self.get_response(request)