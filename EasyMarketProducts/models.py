from django.db import models

from EasyMarket import settings



class Category(models.Model):
    """Catégorie de produits"""
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='subcategories'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    #sert uniquement a l'affichage du nom categorie dans le dashboard admin
    class Meta:
        verbose_name = "Catégorie"
        verbose_name_plural = "Catégories"


class Product(models.Model):
    name = models.CharField(max_length=255, verbose_name="Nom du produit")
    barcode = models.CharField(max_length=50, unique=True, verbose_name="Code-barres")
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Prix")
    stock = models.PositiveIntegerField(default=0, verbose_name="Stock")
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='products'
    )
    # Décoché : le produit ne reçoit aucune remise, n'est jamais offert et n'entre pas dans le calcul des remises sur ticket
    remisable = models.BooleanField(default=True, verbose_name="Remisable")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} - {self.barcode}"
    
    #permet de ranger les elements par categories et par ordre alphabetique
    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['category', 'name']),
            models.Index(fields=['name']),
        ]


class Remise(models.Model):
    """Classe abstraite : champs communs à toutes les remises"""
    
    TYPE_REMISE_CHOICES = [
        ('PRODUIT', 'Remise sur produit(s)'),
        ('QUANTITE', 'Remise basée sur la quantité'),
        ('TICKET', 'Remise sur ticket entier'),
    ]
    
    UNITE_CHOICES = [
        ('PERCENT', 'Pourcentage (%)'),
        ('FIXED', 'Montant fixe (€)'),
    ]
    
    nom = models.CharField(max_length=100)
    type_remise = models.CharField(max_length=20, choices=TYPE_REMISE_CHOICES)
    valeur = models.DecimalField(max_digits=10, decimal_places=2)
    unite = models.CharField(max_length=10, choices=UNITE_CHOICES)
    date_debut = models.DateTimeField()
    date_fin = models.DateTimeField()
    est_active = models.BooleanField(default=True)
    cree_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True
    )
    date_creation = models.DateTimeField(auto_now_add=True)
    motif = models.TextField(blank=True)

    APPLICATION_CHOICES = [
        ('AUTO', 'Automatique'),
        ('MANUELLE', 'Au choix du caissier'),
    ]
    # Cumulable (par défaut) : s'ajoute aux autres remises applicables. Sinon, on retient la plus avantageuse pour le client.
    cumulable = models.BooleanField(default=True)
    # Réservé aux remises sur ticket : automatique dès que la condition est remplie, ou choisie par le caissier
    application = models.CharField(max_length=10, choices=APPLICATION_CHOICES, default='AUTO')
    
    #c'est pour mentionner que cette classe est abstraite
    class Meta:
        abstract = True


class RemiseProduit(Remise):
    """Remise qui s'applique directement sur un ou plusieurs produits"""
    
    produits = models.ManyToManyField(
        Product,
        related_name='remises_produit'
    )
    
    def __str__(self):
        return f"RP: {self.nom} - {self.produits.count()} produits"
    

class RemiseQuantite(Remise):
    """Remise basée sur la quantité achetée"""
    
    TYPE_OFFRE_CHOICES = [
        ('PRODUIT_OFFERT', 'Produit offert'),
        ('REMISE_POURCENTAGE', 'Réduction en pourcentage sur tous'),
        ('REMISE_FIXE', 'Réduction fixe sur tous'),
    ]
    
    produit_cible = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='remises_quantite_cible'
    )
    quantite_minimale = models.PositiveIntegerField()
    produit_offert = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='remises_quantite_offert'
    )
    type_offre = models.CharField(
        max_length=20,
        choices=TYPE_OFFRE_CHOICES,
        default='PRODUIT_OFFERT'
    )
    
    def __str__(self):
        return f"RQ: {self.nom} - {self.quantite_minimale}x {self.produit_cible.name}"
    

class RemiseTicket(Remise):
    """Remise qui s'applique sur tout le ticket"""
    
    #Définit un seuil à partir duquel la remise s'applique.
    montant_minimum = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Montant minimum du ticket pour activer la remise"
    )
    
    def __str__(self):
        return f"RT: {self.nom} - {self.valeur}{self.get_unite_display()}"


# ============================================================================
# VENTES : le ticket, ses lignes, le paiement, les remises appliquées, les bons d'achat
# Les prix et les noms sont COPIÉS dans le ticket : l'historique reste exact même si
# un produit ou une remise est modifié ou supprimé plus tard.
# ============================================================================

class Ticket(models.Model):
    """Une vente encaissée."""

    STATUT_CHOICES = [
        ('PAYE', 'Payé'),
        ('ANNULE', 'Annulé'),
    ]

    numero = models.CharField(max_length=30, unique=True, null=True, blank=True)
    # Clé envoyée par le navigateur : si la même vente est envoyée deux fois (double clic,
    # réseau coupé puis nouvel essai), elle n'est enregistrée qu'une seule fois.
    cle_idempotence = models.CharField(max_length=64, unique=True, null=True, blank=True)
    caissier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='tickets'
    )
    session_caisse = models.ForeignKey(
        'EasyMarketUsers.SessionCaisse',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tickets'
    )
    caisse_numero = models.CharField(max_length=10, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    sous_total = models.DecimalField(max_digits=12, decimal_places=2)            # avant toute remise
    total_remises = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)                 # montant payé par le client
    statut = models.CharField(max_length=10, choices=STATUT_CHOICES, default='PAYE')

    class Meta:
        ordering = ['-date_creation']

    def __str__(self):
        return f"Ticket {self.numero} - {self.total}"


class LigneTicket(models.Model):
    """Une ligne du ticket : un produit, une quantité, le prix au moment de la vente."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name='lignes')
    produit = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='lignes_ticket'
    )
    produit_nom = models.CharField(max_length=255)
    produit_code_barres = models.CharField(max_length=50, blank=True)
    prix_unitaire = models.DecimalField(max_digits=10, decimal_places=2)
    quantite = models.PositiveIntegerField()
    remise_montant = models.DecimalField(max_digits=12, decimal_places=2, default=0)   # remises de prix sur cette ligne
    offert = models.BooleanField(default=False)                                         # article offert (montant 0)
    montant = models.DecimalField(max_digits=12, decimal_places=2)                      # après remises

    def __str__(self):
        return f"{self.quantite} x {self.produit_nom}"


class RemiseAppliquee(models.Model):
    """Trace de chaque remise appliquée à un ticket (qui, quoi, combien), même si la remise change ensuite."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name='remises_appliquees')
    ligne = models.ForeignKey(LigneTicket, on_delete=models.CASCADE, null=True, blank=True, related_name='remises_appliquees')
    type_remise = models.CharField(max_length=20)                 # PRODUIT / QUANTITE / TICKET
    remise_id = models.PositiveIntegerField(null=True, blank=True)   # identifiant dans la table de ce type de remise
    nom = models.CharField(max_length=100)
    libelle = models.CharField(max_length=40)
    montant = models.DecimalField(max_digits=12, decimal_places=2)   # économie réalisée par le client

    def __str__(self):
        return f"{self.nom} : {self.montant}"


class Paiement(models.Model):
    """Un règlement du ticket (un ticket pourra plus tard en avoir plusieurs)."""

    MODE_CHOICES = [
        ('ESPECES', 'Espèces'),
    ]

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name='paiements')
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, default='ESPECES')
    montant = models.DecimalField(max_digits=12, decimal_places=2)          # part du ticket réglée
    montant_recu = models.DecimalField(max_digits=12, decimal_places=2)     # espèces données par le client
    monnaie_rendue = models.DecimalField(max_digits=12, decimal_places=2, default=0)   # monnaie rendue en espèces
    monnaie_en_bon = models.DecimalField(max_digits=12, decimal_places=2, default=0)   # monnaie remise sous forme de bon d'achat
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_mode_display()} {self.montant} ({self.ticket.numero})"


class BonAchat(models.Model):
    """
    Bon d'achat remis au client À LA PLACE de la monnaie (le caissier n'a pas la monnaie exacte,
    ou le fond de caisse ne suffit pas). Son montant est calculé par le serveur, jamais saisi.
    """

    STATUT_CHOICES = [
        ('ACTIF', 'Actif'),
        ('UTILISE', 'Utilisé'),
        ('ANNULE', 'Annulé'),
    ]

    code = models.CharField(max_length=20, unique=True)
    montant = models.DecimalField(max_digits=12, decimal_places=2)
    statut = models.CharField(max_length=10, choices=STATUT_CHOICES, default='ACTIF')
    date_creation = models.DateTimeField(auto_now_add=True)
    date_expiration = models.DateTimeField()
    ticket_origine = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name='bons_emis')
    cree_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='bons_crees'
    )
    valide_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='bons_valides'
    )

    def __str__(self):
        return f"Bon {self.code} - {self.montant}"