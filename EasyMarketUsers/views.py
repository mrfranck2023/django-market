from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Caisse, ConfigMagasin, SessionCaisse
from .services import fermer_sessions_perimees, timeout_inactivite

User = get_user_model()


def index(request):
    return render(request, "EasyMarketUsers/index.html")


def _nombre_de_caisses():
    gestionnaire = User.objects.filter(statut="gestionnaire").first()
    return (gestionnaire.nbr_caisse or 0) if gestionnaire else 0


def _redirection_selon_statut(user):
    if user.statut == "gestionnaire":
        return redirect("EasyMarketProducts:manager_dashboard")
    if user.statut == "caissier":
        return redirect("EasyMarketProducts:caissier")
    return redirect("EasyMarketUsers:index")


def _ouvrir_session_caissier(request, user, numero_caisse):
    """
    Tente d'ouvrir une session de caisse pour ce caissier.
    Retourne la SessionCaisse créée, ou None (avec un message d'erreur) si c'est refusé.
    """
    if not ConfigMagasin.charger().est_ouvert():
        messages.error(request, "Le magasin est fermé : connexion impossible pour le moment.")
        return None

    # Le choix de la caisse vient du navigateur : on ne lui fait jamais confiance
    numero = (numero_caisse or "").strip()
    if not numero.isdigit() or not 1 <= int(numero) <= _nombre_de_caisses():
        messages.error(request, "Veuillez sélectionner une caisse valide avant de vous connecter.")
        return None
    numero = str(int(numero))  # "01" -> "1"

    # Libère d'abord les caisses abandonnées (page fermée, etc.)
    fermer_sessions_perimees()

    # Ce caissier est-il déjà connecté à une caisse (autre navigateur, autre poste) ?
    deja = SessionCaisse.objects.ouvertes().filter(caissier=user).select_related("caisse").first()
    if deja:
        reste = int((deja.derniere_activite + timeout_inactivite() - timezone.now()).total_seconds())
        messages.error(
            request,
            f"Vous êtes déjà connecté à la caisse N°{deja.caisse.numero if deja.caisse else '?'}. "
            f"Déconnectez-vous d'abord ; si vous avez simplement fermé la page, "
            f"réessayez dans environ {max(reste, 1)} secondes."
        )
        return None

    try:
        # atomic + contraintes d'unicité de la base : même si deux caissiers cliquent
        # sur la même caisse au même instant, un seul des deux passera.
        with transaction.atomic():
            caisse, _ = Caisse.objects.get_or_create(numero=numero)
            session_caisse = SessionCaisse.objects.create(caisse=caisse, caissier=user)
            session_caisse.ouvrir_session()
    except IntegrityError:
        messages.error(request, f"La caisse N°{numero} est déjà occupée par un autre caissier.")
        return None

    return session_caisse


def login_user(request):
    # Déjà connecté dans ce navigateur : on ne rouvre surtout pas une seconde session
    if request.user.is_authenticated:
        return _redirection_selon_statut(request.user)

    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)

        if user is None:
            messages.error(request, "Nom d'utilisateur ou mot de passe incorrect")

        elif user.statut == "caissier":
            session_caisse = _ouvrir_session_caissier(request, user, request.POST.get("caisse_select"))
            if session_caisse:
                # On ne connecte l'utilisateur QU'APRÈS la réussite de toutes les vérifications
                login(request, user)
                request.session["session_caisse_id"] = session_caisse.id
                return redirect("EasyMarketProducts:caissier")

        elif user.statut in ("gestionnaire", "admin"):
            login(request, user)
            return _redirection_selon_statut(user)

        else:
            messages.error(request, "Votre rôle n'est pas reconnu.")

    nbre_caisse = _nombre_de_caisses()
    donnee = {"nbre_caisse": nbre_caisse, "caisse_range": list(range(1, nbre_caisse + 1))}
    return render(request, "EasyMarketUsers/login.html", {"donnee": donnee})


def etat_caisse(request):
    numero = request.GET.get("numero")
    if not numero:
        return JsonResponse({"etat": None, "message": ""})

    try:
        caisse = Caisse.objects.get(numero=numero)
        if caisse.etat == "ouverte":
            return JsonResponse({"etat": "occupee", "message": f"La caisse {numero} est déjà occupée"})
        else:
            return JsonResponse({"etat": "libre", "message": f"La caisse {numero} est libre"})
    except Caisse.DoesNotExist:
        return JsonResponse({"etat": "inexistante", "message": f"La caisse {numero} n'existe pas"})


def check_user(request):
    numero = request.GET.get("numero")
    code_admin = "123"
    code_gestionnaire = "321"
    code_caissier = "12345"
    if not numero:
        return JsonResponse({"etat": None, "message": "Le code que vous venez d'entrer est invalide"})

    try:
        if numero == code_caissier:
            return JsonResponse({"etat": "", "is_caissier": True})
        elif numero == code_admin:
            return JsonResponse({"etat": "", "is_admin": True})
        elif numero == code_gestionnaire:
            return JsonResponse({"etat": "", "is_gestionnaire": True})
        else:
            return JsonResponse({"etat": "", "is_caissier": False})
    except Caisse.DoesNotExist:
        return JsonResponse({"etat": "inexistante", "message": f"Le numero {numero} n'existe pas"})


@login_required
@require_POST
def ping_session(request):
    """
    Signe de vie envoyé régulièrement par la page du caissier.
    Le travail (vérification + mise à jour de derniere_activite) est fait par le middleware ;
    si la session de caisse n'est plus valide, il répond 401 avant même d'arriver ici.
    """
    return JsonResponse({"active": True})


@login_required
def logout_user(request):
    if request.user.statut == "caissier":
        # On ferme TOUTES les sessions ouvertes de ce caissier, sans dépendre de ce qui
        # est (ou n'est plus) stocké dans son cookie de session.
        for session_caisse in SessionCaisse.objects.ouvertes().filter(caissier=request.user):
            session_caisse.fermer_session(motif="manuel")

    logout(request)  # logout() vide déjà la session
    return redirect("EasyMarketUsers:login")


def register_user(request):
    code_admin = "123"
    code_gestionnaire = "321"
    code_caissier = "12345"
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        statut = request.POST.get("statut")
        nbre_caisse = request.POST.get("caisse_numbers", 1)
        code_utilisateur = request.POST.get("token")

        if statut == "admin":
            if code_utilisateur == code_admin:
                user = User.objects.create_user(username=username, password=password, statut=statut)
                login(request, user)
                return redirect("EasyMarketUsers:index")
            else:
                messages.info(request, "Ce code ne vous appartient pas !")

        elif statut == "gestionnaire":
            if code_utilisateur == code_gestionnaire:
                user = User.objects.create_user(username=username, password=password, statut=statut, nbr_caisse=nbre_caisse)
                login(request, user)
                return redirect("EasyMarketUsers:index")
            else:
                messages.info(request, "Ce code ne vous appartient pas !")

        elif statut == "caissier":
            if code_utilisateur == code_caissier:
                user = User.objects.create_user(username=username, password=password, statut=statut)
                login(request, user)
                return redirect("EasyMarketUsers:index")
            else:
                messages.info(request, "Ce code ne vous appartient pas !")

    return render(request, "EasyMarketUsers/register.html")