"""Numéros des éléments d'une pièce insérée, sans FreeCAD."""

from engine.insertfollow import match_ids


def _old(*items):
    return [(number, keys) for number, keys in items]


def test_le_meme_element_garde_son_numero_a_un_autre_rang():
    old = _old((1, ("a", "n1", None)), (2, ("b", "n2", None)))
    assert match_ids(old, [("b", "x", None), ("a", "y", None)], 3) \
        == ([2, 1], 3)


def test_le_nom_du_fichier_retrouve_l_element_deplace():
    old = _old((1, ("a", "n1", None)), (2, ("b", "n2", None)))
    assert match_ids(old, [("a", "n1", None), ("c", "n2", None)], 3) \
        == ([1, 2], 3)


def test_un_element_neuf_prend_un_numero_jamais_servi():
    old = _old((1, ("a", None, None)), (7, ("b", None, None)))
    assert match_ids(old, [("a", None, None), ("z", None, None)], 9) \
        == ([1, 9], 10)


def test_une_cle_ambigue_ne_decide_rien():
    # Deux faces tournées pareil : on ne sait pas laquelle a bougé.
    old = _old((1, ("a", None, "haut")), (2, ("b", None, "haut")))
    assert match_ids(old, [("c", None, "haut")], 3) == ([3], 4)
    # Une seule de chaque côté : c'est elle.
    old = _old((1, ("a", None, "haut")), (2, ("b", None, "bas")))
    assert match_ids(old, [("c", None, "haut"), ("b", None, "bas")], 3) \
        == ([1, 2], 3)


def test_le_recouvrement_passe_avant_la_derniere_cle():
    old = _old((1, ("a", None, "haut")), (2, ("b", None, "droite")))
    new = [("c", None, "droite")]
    # Le nouvel élément prolonge le premier, même s'il ressemble au second.
    assert match_ids(old, new, 3, lambda i, j: i == 0) == ([1], 3)
    # Il en prolonge deux : le recouvrement ne tranche pas.
    assert match_ids(old, new, 3, lambda i, j: True) == ([2], 3)


def test_rien_avant_ou_rien_apres():
    assert match_ids([], [("a", None, None)] * 2, 1) == ([1, 2], 3)
    assert match_ids(_old((1, ("a", None, None))), [], 2) == ([], 2)
