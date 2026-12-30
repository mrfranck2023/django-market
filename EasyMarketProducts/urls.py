from django.urls import path
from . import views
from . import recherche
from . import ventes, sessions_caisse
from . import dashboard_gestionnaire as dg

app_name = "EasyMarketProducts" 

urlpatterns = [
    # path('scan/', views.scan_view, name='scan_view'),

    # path('stop-scan/', views.stop_scan, name='stop_scan'),
    
    path('caissier-index/', views.show_caissier, name='caissier'),
    
    path('caissiers/list/', views.caissiers_list_partial, name='caissiers_list_partial'),
    
    path('dashboard-gestionnaire/', views.ManagerDashboardView.as_view(), name='manager_dashboard'),

    path('produits/list/', views.ProductListPartialView.as_view(), name='product_list'),
    
    path('produits/add-product/', views.add_product, name='add_product'),
    
    path("produits/<int:pk>/modifier/", views.product_update, name='product_update'),
    
    path("produits/<int:pk>/supprimer/", views.product_delete, name='product_delete'),
    # --- URLs existantes pour les caissiers ---
    path('caissiers/list/', views.caissiers_list_tbody, name='caissiers_list_tbody'),
    
    # --- NOUVELLES URLs pour les remises ---
    # Liste des remises (tbody)
    path('remises/list/', views.remises_list_tbody, name='remises_list_tbody'),
    
    # Création d'une remise (affiche le formulaire)
    path('remises/create/', views.create_remise, name='create_remise'),

    # Modification / suppression : le type de remise fait partie de l'URL
    path('remises/<str:type_remise>/<int:id>/edit/', views.edit_remise, name='edit_remise'),
    
    path('remises/<str:type_remise>/<int:id>/delete/', views.delete_remise, name='delete_remise'),
   
    # Champs dynamiques du formulaire (AJAX)
    path('remises/get-form/', views.get_remise_form_fields, name='get_remise_form_fields'),
    
    # Recherche de produits (AJAX)
    path('remises/search-products/', views.search_products, name='search_products'),
    
    # Récupération des produits sélectionnés (AJAX)
    path('remises/get-products/', views.get_products_by_ids, name='get_products_by_ids'),

    path('produits/recherche/', recherche.recherche_produits, name='recherche_produits'),

    path('ticket/encaisser/', ventes.encaisser, name='encaisser'),
    
    path('ticket/<int:pk>/recu/', ventes.ticket_recu, name='ticket_recu'),

    path('ticket/encaisser/', ventes.encaisser, name='encaisser'),
    path('ticket/apercu/', ventes.apercu, name='apercu'),
    
    path('ticket/<int:pk>/recu/', ventes.ticket_recu, name='ticket_recu'),
    
    path('ma-session/', sessions_caisse.ma_session, name='ma_session'),
    
    path('mes-sessions/', sessions_caisse.mes_sessions, name='mes_sessions'),

    path('dashboard-gestionnaire/', dg.TableauDeBordView.as_view(), name='manager_dashboard'),
    
    path('dashboard-gestionnaire/donnees/', dg.donnees_dashboard, name='dashboard_donnees'),
    
    path('dashboard-gestionnaire/stats/', dg.donnees_stats, name='dashboard_stats'),
    
    path('produits/liste/', dg.produits_liste, name='produits_liste'),
    
    path('ventes/liste/', dg.ventes_liste, name='ventes_liste'),
    
    path('bons/liste/', dg.bons_liste, name='bons_liste'),
    
    path('services/liste/', dg.services_liste, name='services_liste'),
]