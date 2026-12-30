"""Tests du moteur de remises (sans base de données). Lancement : python manage.py test EasyMarketProducts"""
import unittest
from decimal import Decimal as D
from types import SimpleNamespace

from .moteur_remises import Regle, calculer


def produit(id, prix, nom=None, remisable=True):
    return SimpleNamespace(id=id, name=nom or "P%d" % id, barcode=str(id), price=D(prix), remisable=remisable)


LAIT, OEUFS, COCA, SAVON = produit(1, 1000, "Lait"), produit(2, 2500, "Oeufs"), produit(3, 500, "Coca"), produit(4, 800, "Savon", remisable=False)
PRODUITS = {p.id: p for p in (LAIT, OEUFS, COCA, SAVON)}


def pct(id, valeur, produits, **kw):
    return Regle(id=id, type="PRODUIT", nom="Promo%d" % id, valeur=D(valeur), unite="PERCENT", produits=frozenset(produits), **kw)


def fixe(id, valeur, produits, **kw):
    return Regle(id=id, type="PRODUIT", nom="Fixe%d" % id, valeur=D(valeur), unite="FIXED", produits=frozenset(produits), **kw)


def qte(id, cible, minimum, offre, valeur=0, offert=None, **kw):
    return Regle(id=id, type="QUANTITE", nom="Qte%d" % id, valeur=D(valeur), produit_cible=cible, quantite_minimale=minimum,
                 type_offre=offre, produit_offert=offert, **kw)


def ticket(id, valeur, unite="PERCENT", minimum=None, **kw):
    return Regle(id=id, type="TICKET", nom="Ticket%d" % id, valeur=D(valeur), unite=unite,
                 montant_minimum=None if minimum is None else D(minimum), **kw)


class SansRemise(unittest.TestCase):
    def test_total_simple(self):
        r = calculer({1: 2, 2: 1}, PRODUITS, [])
        self.assertEqual((r["sous_total"], r["total"], r["total_remises"]), (D(4500), D(4500), D(0)))

    def test_arrondi_par_ligne(self):
        cher = {9: produit(9, "99.5")}
        r = calculer({9: 1}, cher, [])
        self.assertEqual(r["total"], D(100))


class RemisesProduit(unittest.TestCase):
    def test_pourcentage(self):
        r = calculer({1: 2}, PRODUITS, [pct(1, 10, [1])])
        ligne = r["lignes"][0]
        self.assertEqual((ligne["montant_brut"], ligne["montant"], ligne["remise"]), (D(2000), D(1800), D(200)))
        self.assertEqual(ligne["remises"][0]["libelle"], "−10 %")
        self.assertEqual(r["total"], D(1800))

    def test_montant_fixe_par_unite(self):
        r = calculer({1: 3}, PRODUITS, [fixe(1, 150, [1])])
        self.assertEqual(r["total"], D(2550))

    def test_cumul_sequentiel(self):
        r = calculer({1: 1}, PRODUITS, [pct(1, 10, [1]), pct(2, 5, [1])])
        self.assertEqual(r["total"], D("855"))            # 1000 -> 900 -> 855
        self.assertEqual([f["economie"] for f in r["lignes"][0]["remises"]], [D(100), D(45)])

    def test_non_cumulable_meilleure_offre_pour_le_client(self):
        regles = [pct(1, 10, [1]), pct(2, 5, [1]), pct(3, 30, [1], cumulable=False)]
        r = calculer({1: 1}, PRODUITS, regles)
        self.assertEqual(r["total"], D(700))              # 30 % seul bat 10 % + 5 % cumulés (855)
        self.assertEqual(len(r["lignes"][0]["remises"]), 1)
        regles = [pct(1, 10, [1]), pct(2, 5, [1]), pct(3, 8, [1], cumulable=False)]
        self.assertEqual(calculer({1: 1}, PRODUITS, regles)["total"], D(855))   # le cumul reste plus avantageux

    def test_produit_exclu(self):
        r = calculer({4: 1}, PRODUITS, [pct(1, 50, [4])])
        self.assertEqual(r["total"], D(800))
        self.assertEqual(r["lignes"][0]["remises"], [])

    def test_plafond_par_ligne(self):
        r = calculer({1: 1}, PRODUITS, [pct(1, 40, [1]), pct(2, 40, [1])])         # 1000 -> 600 -> 360, plafonné à 500
        self.assertEqual(r["total"], D(500))

    def test_remise_fixe_superieure_au_prix(self):
        r = calculer({3: 1}, PRODUITS, [fixe(1, 9999, [3])])
        self.assertEqual(r["total"], D(250))              # plafond 50 %

    def test_valeur_nulle_ou_negative_ignoree(self):
        self.assertEqual(calculer({1: 1}, PRODUITS, [pct(1, 0, [1]), pct(2, -5, [1])])["total"], D(1000))


class RemisesQuantite(unittest.TestCase):
    def test_pourcentage_des_la_quantite_minimale(self):
        regle = qte(1, 3, 3, "REMISE_POURCENTAGE", 20)
        self.assertEqual(calculer({3: 2}, PRODUITS, [regle])["total"], D(1000))      # pas atteint
        self.assertEqual(calculer({3: 3}, PRODUITS, [regle])["total"], D(1200))      # 1 500 - 20 %

    def test_montant_fixe_par_unite(self):
        self.assertEqual(calculer({3: 4}, PRODUITS, [qte(1, 3, 4, "REMISE_FIXE", 50)])["total"], D(1800))

    def test_produit_offert_par_groupe(self):
        regle = qte(1, 1, 3, "PRODUIT_OFFERT", offert=COCA)
        r = calculer({1: 7}, PRODUITS, [regle])                  # 7 laits -> 2 groupes de 3 -> 2 Coca offerts
        cadeau = [l for l in r["lignes"] if l["offert"]]
        self.assertEqual(len(cadeau), 1)
        self.assertEqual((cadeau[0]["quantite"], cadeau[0]["montant"], cadeau[0]["remise"]), (2, D(0), D(1000)))
        self.assertEqual(r["total"], D(7000))                    # les cadeaux ne coûtent rien
        self.assertEqual(r["valeur_offerte"], D(1000))

    def test_produit_offert_absent_ou_exclu(self):
        self.assertEqual(len(calculer({1: 3}, PRODUITS, [qte(1, 1, 3, "PRODUIT_OFFERT", offert=None)])["lignes"]), 1)
        regle = qte(1, 4, 2, "PRODUIT_OFFERT", offert=COCA)
        self.assertEqual(len(calculer({4: 4}, PRODUITS, [regle])["lignes"]), 1)

    def test_indice_prochain_palier(self):
        r = calculer({1: 2}, PRODUITS, [qte(1, 1, 3, "REMISE_POURCENTAGE", 10)])
        self.assertIn("Plus que 1", r["lignes"][0]["indices"][0])

    def test_cumul_avec_une_remise_produit(self):
        regles = [pct(1, 10, [3]), qte(2, 3, 2, "REMISE_POURCENTAGE", 10)]
        self.assertEqual(calculer({3: 2}, PRODUITS, regles)["total"], D(810))       # 1 000 -> 900 -> 810


class RemisesTicket(unittest.TestCase):
    def test_seuil_verifie_avant_remises(self):
        # 25 000 d'articles dont 10 000 à -20 % : net 23 000, mais le seuil de 25 000 est atteint sur le brut
        prods = {1: produit(1, 10000), 2: produit(2, 15000)}
        regles = [pct(1, 20, [1]), ticket(2, 5, minimum=25000)]
        r = calculer({1: 1, 2: 1}, prods, regles)
        self.assertEqual(r["sous_total"], D(25000))
        self.assertEqual(r["remises_lignes"], D(2000))
        self.assertEqual(r["montant_remises_ticket"], D(1150))   # 5 % de 23 000
        self.assertEqual(r["total"], D(21850))

    def test_seuil_non_atteint(self):
        r = calculer({1: 1}, PRODUITS, [ticket(1, 10, minimum=5000)])
        self.assertEqual(r["total"], D(1000))
        self.assertEqual(r["disponibles"][0]["manque"], D(4000))
        self.assertFalse(r["disponibles"][0]["eligible"])

    def test_remise_manuelle_uniquement_si_choisie(self):
        regle = ticket(1, 10, application="MANUELLE")
        self.assertEqual(calculer({2: 2}, PRODUITS, [regle])["total"], D(5000))
        r = calculer({2: 2}, PRODUITS, [regle], choisies={1})
        self.assertEqual(r["total"], D(4500))
        self.assertTrue(r["disponibles"][0]["appliquee"])

    def test_remise_manuelle_non_eligible_refusee(self):
        regle = ticket(1, 10, minimum=99999, application="MANUELLE")
        self.assertEqual(calculer({2: 2}, PRODUITS, [regle], choisies={1})["total"], D(5000))

    def test_cumul_de_deux_remises_ticket(self):
        r = calculer({2: 4}, PRODUITS, [ticket(1, 10), ticket(2, 500, unite="FIXED")])      # 10 000 -> 9 000 -> 8 500
        self.assertEqual(r["total"], D(8500))

    def test_non_cumulable_sur_le_ticket(self):
        regles = [ticket(1, 5), ticket(2, 20, cumulable=False)]
        r = calculer({2: 4}, PRODUITS, regles)
        self.assertEqual(r["total"], D(8000))
        self.assertTrue([d for d in r["disponibles"] if d["id"] == 1][0]["ecartee"])

    def test_plafond_sur_le_ticket(self):
        r = calculer({2: 4}, PRODUITS, [ticket(1, 40), ticket(2, 40)])                      # plafonné à 50 %
        self.assertEqual(r["total"], D(5000))

    def test_produits_exclus_hors_base(self):
        r = calculer({2: 1, 4: 1}, PRODUITS, [ticket(1, 10)])        # base = 2 500 (le savon est exclu)
        self.assertEqual(r["montant_remises_ticket"], D(250))
        self.assertEqual(r["total"], D(3050))

    def test_remise_fixe_jamais_superieure_au_ticket(self):
        r = calculer({3: 1}, PRODUITS, [ticket(1, 5000, unite="FIXED")])
        self.assertEqual(r["total"], D(250))                      # plafond 50 %


if __name__ == "__main__":
    unittest.main()