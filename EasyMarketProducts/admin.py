from django.contrib import admin

from EasyMarketProducts.models import Product, Category, RemiseProduit, RemiseQuantite, RemiseTicket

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



