from django.contrib import admin

from EasyMarketUsers.models import Utilisateurs, Caisse, SessionCaisse, ConfigMagasin


@admin.register(Utilisateurs)
class UserAdmin(admin.ModelAdmin):
    list_display = ('username', 'statut')


@admin.register(Caisse)
class CaisseAdmin(admin.ModelAdmin):
    list_display = ('numero', 'etat', 'montant')


@admin.register(SessionCaisse)
class SessionCaisseAdmin(admin.ModelAdmin):
    list_display = ('caisse', 'caissier', 'date_ouverture', 'date_fermeture',
                    'derniere_activite', 'motif_fermeture', 'montant_session')


@admin.register(ConfigMagasin)
class ConfigMagasinAdmin(admin.ModelAdmin):
    list_display = ('heure_ouverture', 'heure_fermeture')

    def has_add_permission(self, request):
        # Une seule ligne de configuration
        return not ConfigMagasin.objects.exists()