from django.contrib import admin

from .models import Product, Category, RemiseProduit, RemiseQuantite, RemiseTicket, Ticket, LigneTicket, Paiement, BonAchat, RemiseAppliquee


@admin.register(Product) #ce decorateur permet de se passer de ce code admin.site.register(Book, BookAdmin)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'barcode', 'price', 'stock', 'category')

@admin.register(Category) #ce decorateur permet de se passer de ce code admin.site.register(Book, BookAdmin)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'description', 'parent', 'created_at')

@admin.register(RemiseProduit) #ce decorateur permet de se passer de ce code admin.site.register(Book, BookAdmin)
class RemiseProduitAdmin(admin.ModelAdmin):
    list_display = ('nom', 'type_remise', 'valeur', 'unite', 'date_debut', 'date_fin', 'est_active', 'cree_par', 'date_creation', 'motif')

@admin.register(RemiseQuantite) #ce decorateur permet de se passer de ce code admin.site.register(Book, BookAdmin)
class RemiseQuantiteAdmin(admin.ModelAdmin):
    list_display = ('nom', 'type_remise', 'valeur', 'unite', 'date_debut', 'date_fin', 'est_active', 'cree_par', 'date_creation', 'motif', 'produit_cible', 'quantite_minimale', 'produit_offert', 'type_offre')

@admin.register(RemiseTicket) #ce decorateur permet de se passer de ce code admin.site.register(Book, BookAdmin)
class RemiseTicketAdmin(admin.ModelAdmin):
    list_display = ('nom', 'type_remise', 'valeur', 'unite', 'date_debut', 'date_fin', 'est_active', 'cree_par', 'date_creation', 'motif', 'montant_minimum')

@admin.register(LigneTicket)
class LigneTicketAdmin(admin.ModelAdmin):
    list_display = ('ticket', 'produit', 'produit_nom', 'produit_code_barres', 'prix_unitaire', 'quantite', 'montant')

@admin.register(Paiement)
class PaiementAdmin(admin.ModelAdmin):
    list_display = ('ticket', 'mode', 'montant', 'montant_recu', 'monnaie_rendue', 'date')






















# Facultatif : affiche les ventes dans l'admin Django (consultation seulement).
# Pour l'activer, ajoute cette ligne dans EasyMarketProducts/admin.py :
#     from . import admin_ventes  # noqa



class LigneTicketInline(admin.TabularInline):
    model = LigneTicket
    extra = 0
    can_delete = False
    readonly_fields = ("produit", "produit_nom", "produit_code_barres", "prix_unitaire", "quantite", "remise_montant", "offert", "montant")

    def has_add_permission(self, request, obj=None):
        return False


class PaiementInline(admin.TabularInline):
    model = Paiement
    extra = 0
    can_delete = False
    readonly_fields = ("mode", "montant", "montant_recu", "monnaie_rendue", "monnaie_en_bon", "date")

    def has_add_permission(self, request, obj=None):
        return False


class RemiseAppliqueeInline(admin.TabularInline):
    model = RemiseAppliquee
    extra = 0
    can_delete = False
    readonly_fields = ("ligne", "type_remise", "remise_id", "nom", "libelle", "montant")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ('numero', 'cle_idempotence', 'caissier', 'session_caisse', 'caisse_numero', 'date_creation', 'sous_total', 'total', 'statut')
    list_filter = ("statut", "caisse_numero")
    date_hierarchy = "date_creation"
    search_fields = ("numero", "caissier__username")
    readonly_fields = ("numero", "cle_idempotence", "caissier", "session_caisse", "caisse_numero",
                       "date_creation", "sous_total", "total_remises", "total")
    inlines = [LigneTicketInline, RemiseAppliqueeInline, PaiementInline]

    def has_add_permission(self, request):
        return False   # les tickets ne se créent qu'en caisse


@admin.register(BonAchat)
class BonAchatAdmin(admin.ModelAdmin):
    """Suivi des bons d'achat : qui les a créés, qui les a validés, lesquels n'ont pas été utilisés."""
    list_display = ("code", "montant", "statut", "date_creation", "date_expiration", "cree_par", "valide_par", "ticket_origine")
    list_filter = ("statut", "cree_par", "valide_par")
    date_hierarchy = "date_creation"
    search_fields = ("code", "ticket_origine__numero")
    readonly_fields = ("code", "montant", "date_creation", "date_expiration", "ticket_origine", "cree_par", "valide_par")

    def has_add_permission(self, request):
        return False   # un bon ne se crée qu'à la caisse