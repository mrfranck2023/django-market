from django.shortcuts import render, HttpResponse, redirect, get_object_or_404
from django.http import HttpResponseForbidden, JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from datetime import timedelta
from django.utils import timezone
from django.db.models import Sum, Count, Q
from django.db import models as django_models
from django.core.paginator import Paginator
from django.forms import modelform_factory
from django.template.loader import render_to_string
from django.views.generic import TemplateView
import time
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView
from django.urls import reverse

from EasyMarketUsers.models import SessionCaisse
from EasyMarketUsers.views import User

from .forms import (
    ProductForm, 
    RemiseProduitForm, 
    RemiseQuantiteForm, 
    RemiseTicketForm,
)
from .models import Product, Category, RemiseProduit, RemiseQuantite, RemiseTicket
import cv2
from pyzbar.pyzbar import decode
import threading
import pygame
import os
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync



# ============================================================
# DÉCORATEUR PERSONNALISÉ POUR GESTIONNAIRE
# ============================================================

def gestionnaire_required(view_func):
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.statut != 'gestionnaire':
            return HttpResponseForbidden("Vous n'avez pas les droits pour accéder à cette page.")
        return view_func(request, *args, **kwargs)
    return wrapper

#------------------------------------- implémentation du scan de QR code ------------------------------------------------------
# Initialize pygame mixer
# pygame.mixer.init()
# sound_file_path = os.path.join(os.path.dirname(__file__), 'be.wav')

# # Dictionnaire pour suivre l'état du scan par utilisateur
# scanning_active_by_user = {}
# last_scan_time_by_user = {}
# lock = threading.Lock()  # Verrou pour protéger l'accès au dictionnaire

# def play_sound():
#     pygame.mixer.music.load(sound_file_path)
#     pygame.mixer.music.play()

# def barcode_scanner(request):
#     channel_layer = get_channel_layer()
#     user_id = request.user.id
#     scanned_barcodes = request.session.get('scanned_barcodes', [])
#     print(f"Début du scan pour l'utilisateur {user_id}")

#     cap = cv2.VideoCapture(0)
#     if not cap.isOpened():
#         print("Erreur : Impossible d'ouvrir la webcam")
#         return

#     with lock:
#         scanning_active_by_user[user_id] = True  # Initialiser l'état pour cet utilisateur

#     while cap.isOpened():
#         time.sleep(0.01)
#         with lock:
#             if not scanning_active_by_user.get(user_id, False):
#                 break  # Arrêter si scanning_active_by_user[user_id] est False

#         success, frame = cap.read()
#         if not success:
#             print("Erreur : Impossible de lire le flux vidéo")
#             break

#         frame = cv2.flip(frame, 1)
#         frame = cv2.resize(frame, (640, 480))

#         detectedBarcode = decode(frame)

#         if not detectedBarcode:
#             print("Aucun code-barres détecté")
#         else:
#             for barcode in detectedBarcode:
#                 barcode_data = str(barcode.data.decode('utf-8'))
#                 if barcode_data:
#                     cv2.putText(frame, barcode_data, (50, 50), cv2.FONT_HERSHEY_COMPLEX, 2, (0, 255, 255), 2)
#                     print(f"Code-barres détecté : {barcode_data}")
#                     scanned_barcodes.append(barcode_data)
#                     request.session['scanned_barcodes'] = scanned_barcodes
#                     request.session.modified = True
#                     now = time.time()
#                     last_time = last_scan_time_by_user.get(user_id, 0)

#                     if now - last_time > 5:   # 1 seconde entre scans
#                         valeur = now - last_time
   
#                         last_scan_time_by_user[user_id] = now
#                         print(f"[SCAN] envoi vers barcode_group_{user_id}")
#                         async_to_sync(channel_layer.group_send)(
#                             f"barcode_group_{user_id}",
#                             {
#                                 'type': 'product_message',
#                                 'barcode': barcode_data
#                             }
#                         )
#                         play_sound()

#     cap.release()
#     with lock:
#         scanning_active_by_user.pop(user_id, None)  # Nettoyer après arrêt

# @login_required
# def scan_view(request):

#     user_id = request.user.id

#     # IMPORTANT : réactiver le scan pour cet utilisateur
#     with lock:
#         scanning_active_by_user[user_id] = True

#     scanning_thread = threading.Thread(
#         target=barcode_scanner,
#         args=(request,),
#         daemon=True   # évite les bugs au redémarrage
#     )

#     scanning_thread.start()

#     return HttpResponse("Scan démarré")

# @login_required
# def stop_scan(request):
#     user_id = request.user.id
#     with lock:
#         scanning_active_by_user[user_id] = False  # Arrêter le scan pour cet utilisateur
#     return HttpResponse("Barcode scanning stopped.")


#------------------------------------- implémentation du scan de QR code ------------------------------------------------------



@login_required
def show_caissier(request):
    scanned_barcodes = request.session.get('scanned_barcodes', [])
    products = Product.objects.filter(barcode__in=scanned_barcodes)
    return render(request, "EasyMarketProducts/caissier_index.html", {"produits": products})


# dans ce code on utilise les session pour scanner et garder pour chaque utilisateur les produits qu'ili a scanné dans sa propre session

def add_product(request):
    if request.method == "POST":
        form = ProductForm(request.POST)
        if form.is_valid():
            product = form.save()
            print("oui")
            return JsonResponse({
                "success": True,
                "product": {
                    "id": product.id,
                    "name": product.name,
                    "price": str(product.price),
                    "stock": product.stock,
                }
            })
        else:
            return JsonResponse({"success": False, "errors": form.errors})
    else:
        form = ProductForm()
        return render(request, "EasyMarketProducts/add_product_form.html", {"form": form})



def product_update(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, instance=product)
    if form.is_valid():
        form.save()
        return JsonResponse({'success': True})
    return render(request, "EasyMarketProducts/add_product_form.html", {"form": form})

def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        product.delete()
        return JsonResponse({'success': True})
    return render(request, "EasyMarketProducts/delete.html", {"product": product})




@login_required
def show_dashboard_gestionnaire(request):
    products = Product.objects.all()
    return render(request, "EasyMarketProducts/gestionnaire_index.html", {"products": products})



class ManagerDashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'EasyMarketProducts/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Données pour le dashboard
        context['products'] = Product.objects.all().order_by('name')
        context['total_products'] = context['products'].count()
        
        return context
    
class ProductListPartialView(TemplateView):
    template_name = 'EasyMarketProducts/partials/product_list_tbody.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['products'] = Product.objects.all().order_by('name')
        return context
    
@login_required
def caissiers_list_partial(request):
    caissiers = User.objects.filter(statut='caissier').order_by('username')
    caissiers_data = []
    
    for caissier in caissiers:
        # On récupère la session la plus récente de ce caissier, qu'elle soit fermée ou non
        derniere_session = SessionCaisse.objects.filter(caissier=caissier).order_by('-date_ouverture').first()
        
        caissiers_data.append({
            'caissier': caissier,
            'session': derniere_session # J'ai renommé en 'session' pour plus de clarté
        })
        
    return render(request, 'EasyMarketProducts/partials/caissiers_list_tbody.html', {'caissiers_data': caissiers_data})


# ============================================================
# VUES EXISTANTES (PRODUITS ET CAISSIERS)
# ============================================================

def product_list_tbody(request):
    """Retourne le tbody de la table des produits (AJAX)"""
    products = Product.objects.all().order_by('name')
    return render(request, 'EasyMarketProducts/product_list_tbody.html', {'products': products})

@gestionnaire_required
def add_product(request):
    """Ajouter un produit (AJAX)"""
    if request.method == 'POST':
        form = ProductForm(request.POST)
        if form.is_valid():
            form.save()
            return JsonResponse({'success': True})
        else:
            # Retourner les erreurs du formulaire
            errors = render_to_string('EasyMarketProducts/form_errors.html', {'form': form})
            return JsonResponse({'success': False, 'errors': errors})
    else:
        form = ProductForm()
        return render(request, 'EasyMarketProducts/add_product_form.html', {'form': form})

@gestionnaire_required
def update_product(request, id):
    """Modifier un produit (AJAX)"""
    product = get_object_or_404(Product, id=id)
    if request.method == 'POST':
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            form.save()
            return JsonResponse({'success': True})
        else:
            errors = render_to_string('EasyMarketProducts/form_errors.html', {'form': form})
            return JsonResponse({'success': False, 'errors': errors})
    else:
        form = ProductForm(instance=product)
        return render(request, 'EasyMarketProducts/add_product_form.html', {'form': form})

@gestionnaire_required
def delete_product(request, id):
    """Supprimer un produit (AJAX)"""
    product = get_object_or_404(Product, id=id)
    if request.method == 'POST':
        product.delete()
        return JsonResponse({'success': True})
    else:
        return render(request, 'EasyMarketProducts/delete.html', {'product': product})

def caissiers_list_tbody(request):
    """Retourne le tbody de la table des caissiers (AJAX)"""
    from EasyMarketUsers.models import Utilisateurs
    from .models import SessionCaisse
    
    caissiers = Utilisateurs.objects.filter(statut='caissier')
    caissiers_data = []
    
    for caissier in caissiers:
        session = SessionCaisse.objects.filter(
            caissier=caissier, 
            date_fermeture__isnull=True
        ).first()
        caissiers_data.append({
            'caissier': caissier,
            'session': session
        })
    
    return render(request, 'EasyMarketProducts/caissiers_list_tbody.html', {'caissiers_data': caissiers_data})


# ============================================================
# NOUVELLES VUES POUR LES REMISES
# ============================================================

def remises_list_tbody(request):
    """Retourne le tbody de la table des remises (AJAX)"""
    remises_produit = RemiseProduit.objects.all()
    remises_quantite = RemiseQuantite.objects.all()
    remises_ticket = RemiseTicket.objects.all()
    
    remises = list(remises_produit) + list(remises_quantite) + list(remises_ticket)
    remises.sort(key=lambda x: x.date_creation, reverse=True)
    
    return render(request, 'EasyMarketProducts/remises_list_tbody.html', {
        'remises': remises,
        'now': timezone.now()
    })

@gestionnaire_required
def create_remise(request):
    """Création d'une remise (GET = affiche, POST = enregistre)"""
    
    if request.method == 'POST':
        # === LOGIQUE DE SAUVEGARDE ===
        type_remise = request.POST.get('type_remise')
        
        if type_remise == 'PRODUIT':
            form = RemiseProduitForm(request.POST)
            if form.is_valid():
                remise = form.save(commit=False)
                remise.type_remise = 'PRODUIT'
                remise.cree_par = request.user
                remise.save()
                
                selected_product_ids = request.POST.get('selected_product_ids', '')
                if selected_product_ids:
                    ids = [int(id) for id in selected_product_ids.split(',') if id]
                    remise.produits.set(ids)
                else:
                    remise.produits.clear()
                
                return JsonResponse({'success': True})
            else:
                errors = {}
                for field, field_errors in form.errors.items():
                    errors[field] = [str(error) for error in field_errors]
                return JsonResponse({'success': False, 'errors': errors})
        
        elif type_remise == 'QUANTITE':
            form = RemiseQuantiteForm(request.POST)
            if form.is_valid():
                remise = form.save(commit=False)
                remise.type_remise = 'QUANTITE'
                remise.cree_par = request.user
                remise.save()
                return JsonResponse({'success': True})
            else:
                errors = {}
                for field, field_errors in form.errors.items():
                    errors[field] = [str(error) for error in field_errors]
                return JsonResponse({'success': False, 'errors': errors})
        
        elif type_remise == 'TICKET':
            form = RemiseTicketForm(request.POST)
            if form.is_valid():
                remise = form.save(commit=False)
                remise.type_remise = 'TICKET'
                remise.cree_par = request.user
                remise.save()
                return JsonResponse({'success': True})
            else:
                errors = {}
                for field, field_errors in form.errors.items():
                    errors[field] = [str(error) for error in field_errors]
                return JsonResponse({'success': False, 'errors': errors})
        
        else:
            return JsonResponse({'success': False, 'errors': 'Type de remise invalide'})
    
    # === GET : Afficher le formulaire ===
    categories = Category.objects.all().order_by('name')
    
    return render(request, 'EasyMarketProducts/remise_form.html', {
        'action': 'create',
        'categories': categories,
        'selected_products': [],
        'selected_ids': '',
        'form_action': '/easyMarketProducts/remises/create/'  # ← La même URL pour GET et POST
    })


@gestionnaire_required
def edit_remise(request, type_remise, id):
    """Modification d'une remise (GET = affiche, POST = enregistre)"""
    
    # Récupérer la remise
    remise = get_remise(type_remise, id)
    if not remise:
        return JsonResponse({'success': False, 'errors': 'Remise introuvable'})
    
    if request.method == 'POST':
        # === LOGIQUE DE SAUVEGARDE ===
        type_remise = request.POST.get('type_remise')
        
        if type_remise == 'PRODUIT':
            form = RemiseProduitForm(request.POST, instance=remise)
            if form.is_valid():
                remise = form.save(commit=False)
                remise.type_remise = 'PRODUIT'
                remise.save()
                
                selected_product_ids = request.POST.get('selected_product_ids', '')
                if selected_product_ids:
                    ids = [int(id) for id in selected_product_ids.split(',') if id]
                    remise.produits.set(ids)
                else:
                    remise.produits.clear()
                
                return JsonResponse({'success': True})
            else:
                errors = {}
                for field, field_errors in form.errors.items():
                    errors[field] = [str(error) for error in field_errors]
                return JsonResponse({'success': False, 'errors': errors})
        
        elif type_remise == 'QUANTITE':
            form = RemiseQuantiteForm(request.POST, instance=remise)
            if form.is_valid():
                remise = form.save(commit=False)
                remise.type_remise = 'QUANTITE'
                remise.save()
                return JsonResponse({'success': True})
            else:
                errors = {}
                for field, field_errors in form.errors.items():
                    errors[field] = [str(error) for error in field_errors]
                return JsonResponse({'success': False, 'errors': errors})
        
        elif type_remise == 'TICKET':
            form = RemiseTicketForm(request.POST, instance=remise)
            if form.is_valid():
                remise = form.save(commit=False)
                remise.type_remise = 'TICKET'
                remise.save()
                return JsonResponse({'success': True})
            else:
                errors = {}
                for field, field_errors in form.errors.items():
                    errors[field] = [str(error) for error in field_errors]
                return JsonResponse({'success': False, 'errors': errors})
        
        else:
            return JsonResponse({'success': False, 'errors': 'Type de remise invalide'})
    
    # === GET : Afficher le formulaire pré-rempli ===
    selected_products = []
    selected_ids = ''
    
    if hasattr(remise, 'produits'):
        selected_products = remise.produits.all()
        selected_ids = ','.join([str(p.id) for p in selected_products])
    
    if isinstance(remise, RemiseProduit):
        form = RemiseProduitForm(instance=remise)
    elif isinstance(remise, RemiseQuantite):
        form = RemiseQuantiteForm(instance=remise)
    elif isinstance(remise, RemiseTicket):
        form = RemiseTicketForm(instance=remise)
    else:
        return JsonResponse({'success': False, 'errors': 'Type de remise inconnu'})
    
    categories = Category.objects.all().order_by('name')
    
    return render(request, 'EasyMarketProducts/remise_form.html', {
        'form': form,
        'remise': remise,
        'action': 'update',
        'categories': categories,
        'selected_products': selected_products,
        'selected_ids': selected_ids,
        'form_action': reverse('EasyMarketProducts:edit_remise', args=[type_remise, id]),  # ← La même URL pour GET et POST
    })


@gestionnaire_required
def delete_remise(request, type_remise, id):
    """Affiche la confirmation de suppression (GET) ou supprime (POST)."""
    remise = get_remise(type_remise, id)
    if not remise:
        return JsonResponse({'success': False, 'errors': 'Remise introuvable'})

    if request.method == 'POST':
        remise.delete()
        return JsonResponse({'success': True})

    return render(request, 'EasyMarketProducts/remise_confirm_delete.html', {'remise': remise})



@gestionnaire_required
def get_remise_form_fields(request):
    """Retourne les champs spécifiques au type de remise (AJAX)"""
    type_remise = request.GET.get('type', '')
    remise_id = request.GET.get('id', None)
    
    instance = None
    selected_products = []
    selected_ids = ''
    
    if remise_id:
        if type_remise == 'PRODUIT':
            instance = RemiseProduit.objects.filter(id=remise_id).first()
            if instance:
                selected_products = instance.produits.all()
                selected_ids = ','.join([str(p.id) for p in selected_products])
        elif type_remise == 'QUANTITE':
            instance = RemiseQuantite.objects.filter(id=remise_id).first()
        elif type_remise == 'TICKET':
            instance = RemiseTicket.objects.filter(id=remise_id).first()
    
    if type_remise == 'PRODUIT':
        form = RemiseProduitForm(instance=instance) if instance else RemiseProduitForm()
        categories = Category.objects.all().order_by('name')
        return render(request, 'EasyMarketProducts/remise_produit_fields.html', {
            'form': form,
            'categories': categories,
            'selected_products': selected_products,
            'selected_ids': selected_ids
        })
    
    elif type_remise == 'QUANTITE':
        form = RemiseQuantiteForm(instance=instance) if instance else RemiseQuantiteForm()
        return render(request, 'EasyMarketProducts/remise_quantite_fields.html', {'form': form})
    
    elif type_remise == 'TICKET':
        form = RemiseTicketForm(instance=instance) if instance else RemiseTicketForm()
        return render(request, 'EasyMarketProducts/remise_ticket_fields.html', {'form': form})
    
    else:
        return JsonResponse({'error': 'Type de remise invalide'}, status=400)


@gestionnaire_required
def search_products(request):
    """Recherche de produits avec filtres (AJAX)"""
    search_term = request.GET.get('q', '').strip()
    category_id = request.GET.get('category_id', 'all')
    page = int(request.GET.get('page', 1))
    page_size = 20
    
    produits = Product.objects.select_related('category')
    
    if category_id != 'all':
        try:
            produits = produits.filter(category_id=category_id)
        except ValueError:
            pass
    
    if search_term:
        produits = produits.filter(
            django_models.Q(name__icontains=search_term) |
            django_models.Q(barcode__icontains=search_term)
        )
    
    produits = produits.order_by('name')
    paginator = Paginator(produits, page_size)
    produits_page = paginator.get_page(page)
    
    results = []
    for p in produits_page:
        results.append({
            'id': p.id,
            'name': p.name,
            'barcode': p.barcode,
            'price': str(p.price),
            'stock': p.stock,
            'category_name': p.category.name if p.category else 'Sans catégorie',
            'category_id': p.category.id if p.category else None,
        })
    
    return JsonResponse({
        'results': results,
        'total': paginator.count,
        'page': page,
        'pages': paginator.num_pages,
        'has_next': produits_page.has_next(),
        'has_previous': produits_page.has_previous(),
    })


@gestionnaire_required
def get_products_by_ids(request):
    """Récupère les produits par leurs IDs (AJAX)"""
    ids_param = request.GET.get('ids', '')
    if not ids_param:
        return JsonResponse({'results': []})
    
    ids = [int(id) for id in ids_param.split(',') if id]
    produits = Product.objects.filter(id__in=ids)
    
    results = []
    for p in produits:
        results.append({
            'id': p.id,
            'name': p.name,
            'barcode': p.barcode,
            'price': str(p.price),
        })
    
    return JsonResponse({'results': results})


# ============================================================
# VUE POUR LA SOUMISSION DU FORMULAIRE
# ============================================================

@gestionnaire_required
def save_remise(request, remise_id=None):
    """Sauvegarde une remise (création ou modification)"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'errors': 'Méthode non autorisée'})
    
    type_remise = request.POST.get('type_remise')
    
    if type_remise == 'PRODUIT':
        if remise_id:
            remise = get_object_or_404(RemiseProduit, id=remise_id)
            form = RemiseProduitForm(request.POST, instance=remise)
        else:
            form = RemiseProduitForm(request.POST)
        
        if form.is_valid():
            remise = form.save(commit=False)
            remise.type_remise = 'PRODUIT'
            remise.cree_par = request.user
            remise.save()
            
            selected_product_ids = request.POST.get('selected_product_ids', '')
            if selected_product_ids:
                ids = [int(id) for id in selected_product_ids.split(',') if id]
                remise.produits.set(ids)
            else:
                remise.produits.clear()
            
            return JsonResponse({'success': True})
        else:
            errors = render_to_string('EasyMarketProducts/form_errors.html', {'form': form})
            return JsonResponse({'success': False, 'errors': errors})
    
    elif type_remise == 'QUANTITE':
        if remise_id:
            remise = get_object_or_404(RemiseQuantite, id=remise_id)
            form = RemiseQuantiteForm(request.POST, instance=remise)
        else:
            form = RemiseQuantiteForm(request.POST)
        
        if form.is_valid():
            remise = form.save(commit=False)
            remise.type_remise = 'QUANTITE'
            remise.cree_par = request.user
            remise.save()
            return JsonResponse({'success': True})
        else:
            errors = render_to_string('EasyMarketProducts/form_errors.html', {'form': form})
            return JsonResponse({'success': False, 'errors': errors})
    
    elif type_remise == 'TICKET':
        if remise_id:
            remise = get_object_or_404(RemiseTicket, id=remise_id)
            form = RemiseTicketForm(request.POST, instance=remise)
        else:
            form = RemiseTicketForm(request.POST)
        
        if form.is_valid():
            remise = form.save(commit=False)
            remise.type_remise = 'TICKET'
            remise.cree_par = request.user
            remise.save()
            return JsonResponse({'success': True})
        else:
            errors = render_to_string('EasyMarketProducts/form_errors.html', {'form': form})
            return JsonResponse({'success': False, 'errors': errors})
    
    else:
        return JsonResponse({'success': False, 'errors': 'Type de remise invalide'})


REMISE_MODELS = {
    'PRODUIT': RemiseProduit,
    'QUANTITE': RemiseQuantite,
    'TICKET': RemiseTicket,
}

def get_remise(type_remise, id):
    """Récupère une remise dans la table correspondant à son type."""
    model = REMISE_MODELS.get(type_remise)
    if model is None:
        return None
    return model.objects.filter(id=id).first()