from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone



class Utilisateurs(AbstractUser):
    nbr_caisse = models.IntegerField(null=True, blank=True)
    statut = models.CharField(max_length= 64)

    def __str__(self):
        return self.username

    class Meta:
        verbose_name = "Utilisateur"
        verbose_name_plural = "Utilisateurs"

class Caisse(models.Model):
    numero = models.CharField(max_length=10, unique=True)
    etat = models.CharField(max_length=10, default="fermée")  # fermée / ouverte
    montant = models.DecimalField(max_digits=20, decimal_places=2, default=0)
    
    def __str__(self):
        return f"Caisse {self.numero}"

class ConfigMagasin(models.Model):
    """
    Réglages du magasin (une seule ligne), modifiables par le gestionnaire.
    Si l'une des deux heures est vide, aucune restriction horaire n'est appliquée.
    """
    heure_ouverture = models.TimeField(null=True, blank=True)
    heure_fermeture = models.TimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Configuration du magasin"
        verbose_name_plural = "Configuration du magasin"

    def __str__(self):
        return f"Ouvert de {self.heure_ouverture} à {self.heure_fermeture}"

    @classmethod
    def charger(cls):
        return cls.objects.first() or cls.objects.create()

    def est_ouvert(self):
        if not self.heure_ouverture or not self.heure_fermeture:
            return True
        maintenant = timezone.localtime().time()
        if self.heure_ouverture <= self.heure_fermeture:
            return self.heure_ouverture <= maintenant < self.heure_fermeture
        # Horaires qui passent minuit (ex. 20h -> 04h)
        return maintenant >= self.heure_ouverture or maintenant < self.heure_fermeture


class SessionCaisseQuerySet(models.QuerySet):
    def ouvertes(self):
        return self.filter(date_fermeture__isnull=True)

class SessionCaisse(models.Model):
    caisse = models.ForeignKey(Caisse, on_delete=models.SET_NULL, null=True)
    caissier = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    date_ouverture = models.DateTimeField(auto_now_add=True)
    date_fermeture = models.DateTimeField(null=True, blank=True)
    montant_session = models.DecimalField(max_digits=20, decimal_places=2, default=0)
    # Dernier "signe de vie" envoyé par la page du caissier (heartbeat)
    derniere_activite = models.DateTimeField(default=timezone.now)
    # manuel / inactivite / heure_fermeture
    motif_fermeture = models.CharField(max_length=20, blank=True)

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

    def ouvrir_session(self):
        self.caisse.etat = "ouverte"
        self.caisse.save()

    def fermer_session(self, montant_final=None, motif="manuel"):
        """Ferme la session et libère la caisse. Sans effet si elle est déjà fermée."""
        with transaction.atomic():
            if self.date_fermeture is None:
                self.date_fermeture = timezone.now()
                self.motif_fermeture = motif
                if montant_final is not None:
                    self.montant_session = montant_final
                self.save()
                if self.caisse:
                    self.caisse.etat = "fermée"
                    self.caisse.save()

    def toucher(self):
        """Enregistre un signe de vie (au plus une écriture toutes les 10 secondes)."""
        maintenant = timezone.now()
        if maintenant - self.derniere_activite >= timedelta(seconds=10):
            SessionCaisse.objects.filter(
                pk=self.pk, date_fermeture__isnull=True
            ).update(derniere_activite=maintenant)