"""
Clôture d'une session de caisse et récapitulatif envoyé au caissier.

Il n'y a PAS de fermeture automatique : une session reste ouverte jusqu'à ce que le caissier se
déconnecte (ou qu'un responsable la clôture depuis l'administration).
"""
import logging
import threading

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

logger = logging.getLogger(__name__)


def _fcfa(montant):
    if montant is None:
        return "—"
    return "{:,.0f} FCFA".format(montant).replace(",", " ")


def _date(valeur):
    return timezone.localtime(valeur).strftime("%d/%m/%Y à %H:%M") if valeur else "—"


def contenu_recap(session):
    """(sujet, corps) du récapitulatif de service."""
    caissier = session.caissier
    nom = (caissier.get_full_name() or caissier.username) if caissier else ""
    numero = session.caisse.numero if session.caisse else "?"
    lignes = [
        "Bonjour %s," % nom,
        "",
        "Voici le récapitulatif de votre service sur la caisse N°%s." % numero,
        "",
        "Prise de service : %s" % _date(session.date_ouverture),
        "Fin de service : %s" % _date(session.date_fermeture),
        "",
        "Fond de caisse trouvé à l'ouverture : %s" % _fcfa(session.fond_ouverture),
        "Fond de caisse laissé à la clôture : %s" % _fcfa(session.fond_fermeture),
        "",
        "Chiffre d'affaires de votre service : %s (%d ticket%s)" % (
            _fcfa(session.chiffre_affaires), session.nombre_tickets, "s" if session.nombre_tickets > 1 else ""),
    ]
    if session.nombre_bons:
        lignes.append("Bons d'achat émis : %d, pour un total de %s" % (session.nombre_bons, _fcfa(session.montant_bons)))
    if session.motif_fermeture == "forcee":
        lignes += ["", "Votre session a été clôturée par un responsable."]
    lignes += ["", "Ce message est envoyé automatiquement : conservez-le pour la traçabilité de vos transactions."]
    return "Récapitulatif de votre service - caisse N°%s" % numero, "\n".join(lignes)


def _envoyer(sujet, corps, destinataire):
    try:
        send_mail(sujet, corps, None, [destinataire], fail_silently=False)
    except Exception:                      # un problème de messagerie ne doit jamais bloquer la caisse
        logger.exception("Envoi du récapitulatif de service impossible (%s)", destinataire)


def envoyer_recap_session(session):
    """Envoie le récapitulatif au caissier, en arrière-plan (la déconnexion n'attend pas la messagerie)."""
    if not getattr(settings, "CAISSE_ENVOYER_RECAP_EMAIL", True):
        return False
    caissier = session.caissier
    if caissier is None or not caissier.email:
        return False
    sujet, corps = contenu_recap(session)
    threading.Thread(target=_envoyer, args=(sujet, corps, caissier.email), daemon=True).start()
    return True


def cloturer_session(session, motif="manuel"):
    """Ferme la session (heure + fond de caisse enregistrés) puis envoie le récapitulatif. Retourne True si elle a été fermée."""
    if not session.est_ouverte:
        return False
    session.fermer_session(motif=motif)
    envoyer_recap_session(session)
    return True