from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import ConfigMagasin, SessionCaisse


def timeout_inactivite():
    """Durée sans signe de vie au bout de laquelle une session de caisse est abandonnée."""
    return timedelta(seconds=getattr(settings, "SESSION_CAISSE_TIMEOUT", 120))


def fermer_sessions_perimees():
    """
    Ferme (et libère la caisse de) toutes les sessions qui n'ont plus lieu d'être :
      - le magasin est fermé  -> toutes les sessions ouvertes sont fermées ;
      - sinon, celles dont la page n'a plus donné signe de vie depuis trop longtemps.
    """
    ouvertes = SessionCaisse.objects.ouvertes().select_related("caisse")

    if not ConfigMagasin.charger().est_ouvert():
        motif = "heure_fermeture"
        a_fermer = ouvertes
    else:
        motif = "inactivite"
        a_fermer = ouvertes.filter(derniere_activite__lt=timezone.now() - timeout_inactivite())

    for session_caisse in a_fermer:
        session_caisse.fermer_session(motif=motif)