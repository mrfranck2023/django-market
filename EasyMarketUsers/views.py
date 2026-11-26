from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render

from .models import Caisse, SessionCaisse
from .services import cloturer_session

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
    Ouvre (ou reprend) la session de caisse de ce caissier.
    Retourne la SessionCaisse, ou None (avec un message d'erreur) si la connexion est refusée.
    """
    # Une session restée ouverte (page fermée sans déconnexion, par exemple) est simplement reprise :
    # aucune session n'est fermée automatiquement.
    deja = SessionCaisse.objects.ouvertes().filter(caissier=user).select_related("caisse").first()
    if deja:
        return deja

    # Le choix de la caisse vient du navigateur : on ne lui fait jamais confiance
    numero = (numero_caisse or "").strip()
    if not numero.isdigit() or not 1 <= int(numero) <= _nombre_de_caisses():
        messages.error(request, "Veuillez sélectionner une caisse valide avant de vous connecter.")
        return None
    numero = str(int(numero))  # "01" -> "1"

    try:
        # atomic + contraintes d'unicité de la base : même si deux caissiers cliquent
        # sur la même caisse au même instant, un seul des deux passera.
        with transaction.atomic():
            caisse, _ = Caisse.objects.get_or_create(numero=numero)
            session_caisse = SessionCaisse.objects.create(
                caisse=caisse, caissier=user,
                fond_ouverture=caisse.montant,          # le fond trouvé en prenant son service
            )
            session_caisse.ouvrir_session()
    except IntegrityError:
        messages.error(
            request,
            f"La caisse N°{numero} est déjà occupée par un autre caissier. "
            f"Si son service est terminé, un responsable peut clôturer sa session dans l'administration.",
        )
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
def logout_user(request):
    if request.user.statut == "caissier":
        # On ferme TOUTES les sessions ouvertes de ce caissier, sans dépendre de ce qui
        # est (ou n'est plus) stocké dans son cookie de session.
        for session_caisse in SessionCaisse.objects.ouvertes().filter(caissier=request.user).select_related("caisse", "caissier"):
            cloturer_session(session_caisse, motif="manuel")      # heure + fond de caisse enregistrés, récapitulatif envoyé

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
        email = (request.POST.get("email") or "").strip()

        if statut == "admin":
            if code_utilisateur == code_admin:
                user = User.objects.create_user(username=username, password=password, statut=statut, email=email)
                login(request, user)
                return redirect("EasyMarketUsers:index")
            else:
                messages.info(request, "Ce code ne vous appartient pas !")

        elif statut == "gestionnaire":
            if code_utilisateur == code_gestionnaire:
                user = User.objects.create_user(username=username, password=password, statut=statut, nbr_caisse=nbre_caisse, email=email)
                login(request, user)
                return redirect("EasyMarketUsers:index")
            else:
                messages.info(request, "Ce code ne vous appartient pas !")

        elif statut == "caissier":
            if code_utilisateur == code_caissier:
                user = User.objects.create_user(username=username, password=password, statut=statut, email=email)
                login(request, user)
                return redirect("EasyMarketUsers:index")
            else:
                messages.info(request, "Ce code ne vous appartient pas !")

    return render(request, "EasyMarketUsers/register.html")