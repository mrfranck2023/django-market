from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from EasyMarketUsers.models import Utilisateurs, Caisse, SessionCaisse
from EasyMarketUsers.services import cloturer_session


@admin.register(Utilisateurs)
class UtilisateursAdmin(BaseUserAdmin):
    """
    Même administration que les utilisateurs standard de Django : les mots de passe sont chiffrés
    à la création et un formulaire dédié permet de les réinitialiser. On y ajoute les champs
    propres à la caisse (statut, nombre de caisses).
    """
    list_display = ("username", "email", "statut", "nbr_caisse", "is_active", "last_login")
    list_filter = ("statut", "is_active", "is_staff")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Rôle dans la caisse", {"fields": ("statut", "nbr_caisse")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Rôle dans la caisse", {"fields": ("statut", "nbr_caisse")}),
    )


@admin.register(Caisse)
class CaisseAdmin(admin.ModelAdmin):
    # « montant » = espèces présentes dans le tiroir-caisse (fond de caisse). Il se modifie ici,
    # directement dans la liste ; les ventes le mettent ensuite à jour automatiquement.
    list_display = ('numero', 'etat', 'montant')
    list_editable = ('montant',)


@admin.register(SessionCaisse)
class SessionCaisseAdmin(admin.ModelAdmin):
    """Les services des caissiers : heures, fonds de caisse, chiffre d'affaires, bons d'achat."""
    list_display = ('caisse', 'caissier', 'date_ouverture', 'date_fermeture', 'fond_ouverture', 'fond_fermeture',
                    'chiffre_affaires', 'nombre_tickets', 'nombre_bons', 'montant_bons', 'motif_fermeture')
    list_filter = ('caisse', 'caissier', 'motif_fermeture')
    date_hierarchy = 'date_ouverture'
    readonly_fields = ('caisse', 'caissier', 'date_ouverture', 'date_fermeture', 'fond_ouverture', 'fond_fermeture',
                       'chiffre_affaires', 'nombre_tickets', 'nombre_bons', 'montant_bons', 'montant_session',
                       'derniere_activite', 'motif_fermeture')
    actions = ['cloturer_les_sessions']

    def has_add_permission(self, request):
        return False   # une session s'ouvre uniquement quand un caissier se connecte

    @admin.action(description="Clôturer les sessions sélectionnées (clôture forcée)")
    def cloturer_les_sessions(self, request, queryset):
        nombre = 0
        for session in queryset.filter(date_fermeture__isnull=True).select_related('caisse', 'caissier'):
            if cloturer_session(session, motif='forcee'):
                nombre += 1
        self.message_user(request, f"{nombre} session(s) clôturée(s).")