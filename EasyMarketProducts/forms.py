from django import forms
from django.utils import timezone
from .models import Product, Category, RemiseProduit, RemiseQuantite, RemiseTicket


# ============================================================
# FORMULAIRE POUR LES PRODUITS (existant)
# ============================================================

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'barcode', 'price', 'stock', 'category', 'remisable']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'barcode': forms.TextInput(attrs={'class': 'form-control'}),
            'price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'stock': forms.NumberInput(attrs={'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-control'}),
            'remisable': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


# ============================================================
# FORMULAIRES POUR LES REMISES
# ============================================================

class RemiseProduitForm(forms.ModelForm):
    """Formulaire pour RemiseProduit"""
    
    class Meta:
        model = RemiseProduit
        fields = ['nom', 'type_remise', 'valeur', 'unite', 'date_debut', 'date_fin', 'est_active', 'cumulable', 'motif']
        widgets = {
            'nom': forms.TextInput(attrs={'class': 'form-control'}),
            'type_remise': forms.Select(attrs={'class': 'form-control', 'id': 'id_type_remise'}),
            'valeur': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'unite': forms.Select(attrs={'class': 'form-control'}),
            'date_debut': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'date_fin': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'est_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'cumulable': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'motif': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }
    
    def clean(self):
        cleaned_data = super().clean()
        date_debut = cleaned_data.get('date_debut')
        date_fin = cleaned_data.get('date_fin')
        
        if date_debut and date_fin and date_debut > date_fin:
            raise forms.ValidationError('La date de début ne peut pas être postérieure à la date de fin.')
        
        return cleaned_data


class RemiseQuantiteForm(forms.ModelForm):
    """Formulaire pour RemiseQuantite"""
    
    class Meta:
        model = RemiseQuantite
        fields = [
            'nom', 'type_remise', 'valeur', 'unite', 'date_debut', 'date_fin', 
            'est_active', 'cumulable', 'motif', 'produit_cible', 'quantite_minimale', 
            'produit_offert', 'type_offre'
        ]
        widgets = {
            'nom': forms.TextInput(attrs={'class': 'form-control'}),
            'type_remise': forms.Select(attrs={'class': 'form-control', 'id': 'id_type_remise'}),
            'valeur': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'unite': forms.Select(attrs={'class': 'form-control'}),
            'date_debut': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'date_fin': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'est_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'cumulable': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'motif': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'produit_cible': forms.Select(attrs={'class': 'form-control'}),
            'quantite_minimale': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'produit_offert': forms.Select(attrs={'class': 'form-control'}),
            'type_offre': forms.Select(attrs={'class': 'form-control', 'id': 'id_type_offre'}),
        }
    
    def clean(self):
        cleaned_data = super().clean()
        date_debut = cleaned_data.get('date_debut')
        date_fin = cleaned_data.get('date_fin')
        
        if date_debut and date_fin and date_debut > date_fin:
            raise forms.ValidationError('La date de début ne peut pas être postérieure à la date de fin.')
        
        return cleaned_data


class RemiseTicketForm(forms.ModelForm):
    """Formulaire pour RemiseTicket"""
    
    class Meta:
        model = RemiseTicket
        fields = [
            'nom', 'type_remise', 'valeur', 'unite', 'date_debut', 'date_fin', 
            'est_active', 'cumulable', 'motif', 'montant_minimum', 'application'
        ]
        widgets = {
            'nom': forms.TextInput(attrs={'class': 'form-control'}),
            'type_remise': forms.Select(attrs={'class': 'form-control', 'id': 'id_type_remise'}),
            'valeur': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'unite': forms.Select(attrs={'class': 'form-control'}),
            'date_debut': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'date_fin': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'est_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'cumulable': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'motif': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'montant_minimum': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'application': forms.Select(attrs={'class': 'form-control'}),
        }
    
    def clean(self):
        cleaned_data = super().clean()
        date_debut = cleaned_data.get('date_debut')
        date_fin = cleaned_data.get('date_fin')
        
        if date_debut and date_fin and date_debut > date_fin:
            raise forms.ValidationError('La date de début ne peut pas être postérieure à la date de fin.')
        
        return cleaned_data