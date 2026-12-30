"""
Tests de l'encaissement. Lancement :  python manage.py test EasyMarketProducts
"""
import json
from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from EasyMarketUsers.models import Caisse, SessionCaisse, Utilisateurs

from django.utils import timezone
from datetime import timedelta

from .models import BonAchat, Product, RemiseAppliquee, RemiseProduit, Ticket
from .tarification import ErreurTicket, arrondir_fcfa, calculer_ticket, normaliser_demande


class TarificationTests(SimpleTestCase):
    def test_arrondi_au_franc(self):
        self.assertEqual(arrondir_fcfa(Decimal("298.5")), Decimal("299"))
        self.assertEqual(arrondir_fcfa(Decimal("298.49")), Decimal("298"))

    def test_fusion_des_lignes_du_meme_produit(self):
        self.assertEqual(normaliser_demande([{"id": 3, "quantite": 2}, {"id": 3, "quantite": 1}]), {3: 3})

    def test_les_prix_envoyes_sont_ignores(self):
        self.assertEqual(normaliser_demande([{"id": 1, "quantite": 1, "prix": 1}]), {1: 1})

    def test_donnees_invalides(self):
        for mauvais in (None, [], "x", [{"id": 1}], [{"id": 1, "quantite": 0}], [{"id": 1, "quantite": 10000}],
                        [{"id": "a", "quantite": 1}]):
            with self.assertRaises(ErreurTicket):
                normaliser_demande(mauvais)

    def test_calcul_du_total(self):
        produits = {1: SimpleNamespace(name="Lait", barcode="1", price=Decimal("1100")),
                    2: SimpleNamespace(name="Oeufs", barcode="2", price=Decimal("2500.50"))}
        calcul = calculer_ticket({1: 2, 2: 2}, produits)
        self.assertEqual(calcul["sous_total"], Decimal("7201.00"))
        self.assertEqual(calcul["total"], Decimal("7201"))

    def test_produit_disparu(self):
        with self.assertRaises(ErreurTicket):
            calculer_ticket({9: 1}, {})


class EncaissementTests(TestCase):
    def setUp(self):
        self.caissier = Utilisateurs.objects.create_user("caissier1", password="x", statut="caissier")
        self.caisse = Caisse.objects.create(numero="1", etat="ouverte", montant=Decimal("50000"))   # fond de caisse
        self.chef = Utilisateurs.objects.create_user("chef", password="mdp-chef", statut="gestionnaire")
        self.session = SessionCaisse.objects.create(caisse=self.caisse, caissier=self.caissier)
        self.lait = Product.objects.create(name="Lait 1L", barcode="611000001", price=Decimal("1100"), stock=10)
        self.client.force_login(self.caissier)
        session = self.client.session
        session["session_caisse_id"] = self.session.id
        session.save()
        self.url = reverse("EasyMarketProducts:encaisser")

    def envoyer(self, **donnees):
        corps = {"cle": "cle-1", "mode": "ESPECES", "montant_recu": 5000, "total_affiche": 2200,
                 "lignes": [{"id": self.lait.id, "quantite": 2}]}
        corps.update(donnees)
        return self.client.post(self.url, data=json.dumps(corps), content_type="application/json")

    def test_vente_en_especes(self):
        reponse = self.envoyer()
        self.assertEqual(reponse.status_code, 200)
        donnees = reponse.json()
        self.assertTrue(donnees["ok"])
        self.assertEqual(donnees["ticket"]["total"], 2200)
        self.assertEqual(donnees["ticket"]["monnaie_rendue"], 2800)
        ticket = Ticket.objects.get()
        self.assertTrue(ticket.numero.startswith("1-"))
        self.assertEqual(ticket.lignes.count(), 1)
        self.assertEqual(ticket.session_caisse, self.session)
        self.lait.refresh_from_db()
        self.assertEqual(self.lait.stock, 8)
        self.caisse.refresh_from_db()
        self.assertEqual(self.caisse.montant, Decimal("52200"))   # 50 000 + (5 000 reçus - 2 800 rendus)

    def test_le_prix_envoye_par_le_navigateur_est_ignore(self):
        reponse = self.envoyer(lignes=[{"id": self.lait.id, "quantite": 2, "prix": 1}])
        self.assertEqual(reponse.json()["ticket"]["total"], 2200)

    def test_montant_insuffisant(self):
        reponse = self.envoyer(montant_recu=2000)
        self.assertEqual(reponse.status_code, 400)
        self.assertEqual(Ticket.objects.count(), 0)

    def test_double_envoi_avec_la_meme_cle(self):
        self.envoyer()
        deuxieme = self.envoyer()
        self.assertTrue(deuxieme.json()["doublon"])
        self.assertEqual(Ticket.objects.count(), 1)
        self.lait.refresh_from_db()
        self.assertEqual(self.lait.stock, 8)   # décompté une seule fois

    def test_prix_modifie_en_cours_de_ticket(self):
        Product.objects.filter(pk=self.lait.pk).update(price=Decimal("1200"))
        reponse = self.envoyer()
        self.assertEqual(reponse.status_code, 409)
        self.assertEqual(reponse.json()["code"], "TOTAL_DIFFERENT")
        self.assertEqual(reponse.json()["total"], 2400)
        self.assertEqual(Ticket.objects.count(), 0)

    def test_le_stock_ne_devient_pas_negatif(self):
        Product.objects.filter(pk=self.lait.pk).update(stock=1)
        self.envoyer(lignes=[{"id": self.lait.id, "quantite": 3}], total_affiche=3300, montant_recu=5000)
        self.lait.refresh_from_db()
        self.assertEqual(self.lait.stock, 0)

    def test_ticket_vide(self):
        self.assertEqual(self.envoyer(lignes=[]).status_code, 400)

    def test_un_caissier_ne_voit_pas_le_ticket_d_un_autre(self):
        self.envoyer()
        ticket = Ticket.objects.get()
        autre = Utilisateurs.objects.create_user("caissier2", password="x", statut="caissier")
        caisse2 = Caisse.objects.create(numero="2", etat="ouverte")
        session2 = SessionCaisse.objects.create(caisse=caisse2, caissier=autre)
        self.client.force_login(autre)
        s = self.client.session
        s["session_caisse_id"] = session2.id
        s.save()
        self.assertEqual(self.client.get(reverse("EasyMarketProducts:ticket_recu", args=[ticket.pk])).status_code, 404)


    # ---------- fond de caisse et bon d'achat ----------

    def vider_le_fond(self, montant="100"):
        Caisse.objects.filter(pk=self.caisse.pk).update(montant=Decimal(montant))

    def test_fond_insuffisant_la_vente_est_refusee_sans_bon(self):
        self.vider_le_fond()
        reponse = self.envoyer(montant_recu=20000)          # monnaie 17 800 > fond 100
        self.assertEqual(reponse.status_code, 409)
        donnees = reponse.json()
        self.assertEqual(donnees["code"], "FOND_INSUFFISANT")
        self.assertEqual(donnees["monnaie"], 17800)
        self.assertNotIn("100", json.dumps(donnees))        # le solde du tiroir n'est pas communiqué
        self.assertEqual(Ticket.objects.count(), 0)

    def test_bon_achat_valide_par_un_gestionnaire(self):
        self.vider_le_fond()
        reponse = self.envoyer(montant_recu=20000, bon_achat=True,
                               validation={"identifiant": "chef", "mot_de_passe": "mdp-chef"})
        self.assertEqual(reponse.status_code, 200)
        bon = BonAchat.objects.get()
        self.assertEqual(bon.montant, Decimal("17800"))      # calculé par le serveur
        self.assertEqual(bon.valide_par, self.chef)
        self.assertEqual(bon.cree_par, self.caissier)
        self.assertEqual(reponse.json()["ticket"]["bon"]["montant"], 17800)
        self.assertEqual(reponse.json()["ticket"]["monnaie_rendue"], 0)
        self.caisse.refresh_from_db()
        self.assertEqual(self.caisse.montant, Decimal("20100"))   # 100 + les 20 000 reçus, rien rendu en espèces

    def test_bon_refuse_avec_un_mauvais_mot_de_passe(self):
        self.vider_le_fond()
        reponse = self.envoyer(montant_recu=20000, bon_achat=True,
                               validation={"identifiant": "chef", "mot_de_passe": "faux"})
        self.assertEqual(reponse.status_code, 403)
        self.assertEqual(BonAchat.objects.count(), 0)
        self.assertEqual(Ticket.objects.count(), 0)

    def test_un_caissier_ne_peut_pas_valider_son_propre_bon(self):
        self.vider_le_fond()
        reponse = self.envoyer(montant_recu=20000, bon_achat=True,
                               validation={"identifiant": "caissier1", "mot_de_passe": "x"})
        self.assertEqual(reponse.status_code, 403)

    def test_petit_bon_a_la_guise_du_caissier_meme_si_le_fond_suffit(self):
        reponse = self.envoyer(montant_recu=3000, bon_achat=True)         # monnaie 800 <= seuil de 2 000
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(BonAchat.objects.get().montant, Decimal("800"))
        self.assertIsNone(BonAchat.objects.get().valide_par)              # aucun gestionnaire nécessaire
        self.session.refresh_from_db()
        self.assertEqual((self.session.nombre_bons, self.session.montant_bons), (1, Decimal("800")))

    def test_bon_eleve_demande_l_accord_d_un_gestionnaire(self):
        reponse = self.envoyer(montant_recu=20000, bon_achat=True)        # monnaie 17 800 > 2 000
        self.assertEqual(reponse.status_code, 409)
        self.assertEqual(reponse.json()["code"], "VALIDATION_REQUISE")
        self.assertEqual(Ticket.objects.count(), 0)

    def test_trop_de_bons_dans_la_session_demandent_l_accord_d_un_gestionnaire(self):
        SessionCaisse.objects.filter(pk=self.session.pk).update(nombre_bons=10)
        reponse = self.envoyer(montant_recu=3000, bon_achat=True)         # petit montant, mais 10 bons déjà émis
        self.assertEqual(reponse.status_code, 409)
        self.assertEqual(reponse.json()["code"], "VALIDATION_REQUISE")

    def test_bon_sans_monnaie_a_rendre_refuse(self):
        self.assertEqual(self.envoyer(montant_recu=2200, bon_achat=True).status_code, 400)

    def test_paiement_exact_toujours_possible_avec_un_fond_vide(self):
        self.vider_le_fond("0")
        reponse = self.envoyer(montant_recu=2200)
        self.assertEqual(reponse.status_code, 200)
        self.caisse.refresh_from_db()
        self.assertEqual(self.caisse.montant, Decimal("2200"))

    # ---------- compteurs de session et remises ----------

    def test_la_session_memorise_le_chiffre_d_affaires(self):
        self.envoyer()
        self.session.refresh_from_db()
        self.assertEqual((self.session.chiffre_affaires, self.session.nombre_tickets), (Decimal("2200"), 1))

    def creer_remise(self, valeur=10):
        maintenant = timezone.now()
        remise = RemiseProduit.objects.create(
            nom="Promo lait", type_remise="PRODUIT", valeur=Decimal(valeur), unite="PERCENT",
            date_debut=maintenant - timedelta(days=1), date_fin=maintenant + timedelta(days=1),
            est_active=True, cree_par=self.chef)
        remise.produits.add(self.lait)
        return remise

    def test_les_remises_sont_calculees_par_le_serveur(self):
        self.creer_remise(10)
        reponse = self.envoyer(total_affiche=1980)                # 2 x 1 100 - 10 %
        self.assertEqual(reponse.status_code, 200)
        ticket = Ticket.objects.get()
        self.assertEqual((ticket.sous_total, ticket.total_remises, ticket.total), (Decimal("2200"), Decimal("220"), Decimal("1980")))
        applique = RemiseAppliquee.objects.get()
        self.assertEqual((applique.nom, applique.montant, applique.ligne.produit), ("Promo lait", Decimal("220"), self.lait))

    def test_remise_expiree_ou_desactivee_ignoree(self):
        remise = self.creer_remise(10)
        RemiseProduit.objects.filter(pk=remise.pk).update(date_fin=timezone.now() - timedelta(hours=1))
        self.assertEqual(self.envoyer(total_affiche=2200).status_code, 200)       # aucune remise : 2 200

    def test_apercu(self):
        self.creer_remise(10)
        reponse = self.client.post(reverse("EasyMarketProducts:apercu"), data=json.dumps({"lignes": [{"id": self.lait.id, "quantite": 2}]}),
                                   content_type="application/json")
        donnees = reponse.json()
        self.assertEqual((donnees["total"], donnees["total_remises"]), (1980, 220))
        self.assertEqual(donnees["lignes"][0]["remises"][0]["nom"], "Promo lait")

    def test_produit_non_remisable_ne_recoit_pas_de_remise(self):
        self.creer_remise(10)
        Product.objects.filter(pk=self.lait.pk).update(remisable=False)
        self.assertEqual(self.client.post(reverse("EasyMarketProducts:apercu"), data=json.dumps({"lignes": [{"id": self.lait.id, "quantite": 2}]}),
                                          content_type="application/json").json()["total"], 2200)


class ClotureDeSessionTests(TestCase):
    """Heures, fonds de caisse et récapitulatif d'un service."""

    def setUp(self):
        self.caissier = Utilisateurs.objects.create_user("caissier1", password="x", statut="caissier", email="c1@exemple.cm")
        self.caisse = Caisse.objects.create(numero="1", etat="ouverte", montant=Decimal("30000"))
        self.session = SessionCaisse.objects.create(caisse=self.caisse, caissier=self.caissier, fond_ouverture=Decimal("30000"))

    def test_la_cloture_enregistre_l_heure_et_le_fond_laisse(self):
        Caisse.objects.filter(pk=self.caisse.pk).update(montant=Decimal("42500"))
        self.session.fermer_session(motif="manuel")
        self.session.refresh_from_db()
        self.assertIsNotNone(self.session.date_fermeture)
        self.assertEqual(self.session.fond_ouverture, Decimal("30000"))
        self.assertEqual(self.session.fond_fermeture, Decimal("42500"))
        self.caisse.refresh_from_db()
        self.assertEqual(self.caisse.etat, "fermée")

    def test_aucune_fermeture_automatique(self):
        SessionCaisse.objects.filter(pk=self.session.pk).update(derniere_activite=timezone.now() - timedelta(days=3))
        self.client.force_login(self.caissier)
        s = self.client.session
        s["session_caisse_id"] = self.session.id
        s.save()
        self.client.get(reverse("EasyMarketProducts:mes_sessions"))
        self.session.refresh_from_db()
        self.assertIsNone(self.session.date_fermeture)

    def test_contenu_du_recapitulatif(self):
        from EasyMarketUsers.services import contenu_recap
        SessionCaisse.objects.filter(pk=self.session.pk).update(chiffre_affaires=Decimal("125400"), nombre_tickets=18)
        self.session.refresh_from_db()
        self.session.fermer_session()
        sujet, corps = contenu_recap(self.session)
        self.assertIn("caisse N°1", sujet)
        self.assertIn("30 000 FCFA", corps)
        self.assertIn("125 400 FCFA", corps)
        self.assertIn("18 tickets", corps)

    def test_un_caissier_ne_voit_que_ses_services(self):
        autre = Utilisateurs.objects.create_user("caissier2", password="x", statut="caissier")
        caisse2 = Caisse.objects.create(numero="2")
        SessionCaisse.objects.create(caisse=caisse2, caissier=autre)
        self.client.force_login(self.caissier)
        s = self.client.session
        s["session_caisse_id"] = self.session.id
        s.save()
        reponse = self.client.get(reverse("EasyMarketProducts:mes_sessions"))
        self.assertEqual(len(reponse.context["sessions"]), 1)