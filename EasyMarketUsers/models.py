from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone


class Utilisateurs(AbstractUser):
    nbr_caisse = models.IntegerField(null=True, blank=True)
    statut = models.CharField(max_length=64)

    def __str__(self):
        return self.username

    class Meta:
        verbose_name = "Utilisateur"
        verbose_name_plural = "Utilisateurs"


class Caisse(models.Model):
    # unique=True : on ne peut plus avoir deux "caisse 1" (get_or_create plantait dans ce cas)
    numero = models.CharField(max_length=10, unique=True)
    etat = models.CharField(max_length=10, default="fermée")  # fermée / ouverte
    # Espèces présentes dans le tiroir-caisse (fond de caisse). Chaque vente le met à jour automatiquement.
    montant = models.DecimalField(max_digits=20, decimal_places=2, default=0)

    def __str__(self):
        return f"Caisse {self.numero}"


class SessionCaisseQuerySet(models.QuerySet):
    def ouvertes(self):
        return self.filter(date_fermeture__isnull=True)


class SessionCaisse(models.Model):
    """Le service d'un caissier sur une caisse : de sa connexion jusqu'à sa déconnexion."""

    caisse = models.ForeignKey(Caisse, on_delete=models.SET_NULL, null=True)
    caissier = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    date_ouverture = models.DateTimeField(auto_now_add=True)
    date_fermeture = models.DateTimeField(null=True, blank=True)
    montant_session = models.DecimalField(max_digits=20, decimal_places=2, default=0)
    derniere_activite = models.DateTimeField(default=timezone.now)
    # manuel (le caissier se déconnecte) / forcee (clôturée par un responsable)
    motif_fermeture = models.CharField(max_length=20, blank=True)

    # --- Suivi du service : ce que le caissier a trouvé, fait et laissé ---
    fond_ouverture = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)   # fond trouvé en prenant son service
    fond_fermeture = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)   # fond laissé en terminant
    chiffre_affaires = models.DecimalField(max_digits=20, decimal_places=2, default=0)             # total des tickets de la session
    nombre_tickets = models.PositiveIntegerField(default=0)
    nombre_bons = models.PositiveIntegerField(default=0)                                           # bons d'achat émis
    montant_bons = models.DecimalField(max_digits=20, decimal_places=2, default=0)

    objects = SessionCaisseQuerySet.as_manager()

    class Meta:
        constraints = [
            # La base de données elle-même garantit : 1 seule session ouverte par caisse...
            models.UniqueConstraint(
                fields=["caisse"],
                condition=Q(date_fermeture__isnull=True),
                name="une_session_ouverte_par_caisse",
            ),
            # ... et 1 seule session ouverte par caissier.
            models.UniqueConstraint(
                fields=["caissier"],
                condition=Q(date_fermeture__isnull=True),
                name="une_session_ouverte_par_caissier",
            ),
        ]

    def __str__(self):
        numero = self.caisse.numero if self.caisse else "?"
        return f"Session {self.id} - caisse {numero} ({self.caissier})"

    @property
    def est_ouverte(self):
        return self.date_fermeture is None

    def ouvrir_session(self):
        self.caisse.etat = "ouverte"
        self.caisse.save()

    def fermer_session(self, montant_final=None, motif="manuel"):
        """
        Ferme la session : enregistre l'heure de fermeture et le fond de caisse laissé, puis libère la caisse.
        Sans effet si la session est déjà fermée.
        """
        with transaction.atomic():
            if self.date_fermeture is None:
                self.date_fermeture = timezone.now()
                self.motif_fermeture = motif
                if montant_final is not None:
                    self.montant_session = montant_final
                if self.caisse:
                    self.caisse.refresh_from_db(fields=["montant"])
                    self.fond_fermeture = self.caisse.montant
                self.save()
                if self.caisse:
                    self.caisse.etat = "fermée"
                    self.caisse.save()

    def toucher(self):
        """Enregistre un signe d'activité (au plus une écriture toutes les 10 secondes)."""
        maintenant = timezone.now()
        if maintenant - self.derniere_activite >= timedelta(seconds=10):
            SessionCaisse.objects.filter(
                pk=self.pk, date_fermeture__isnull=True
            ).update(derniere_activite=maintenant)