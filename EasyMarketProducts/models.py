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