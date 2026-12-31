"""Répétitions : symétrie, répétitions linéaire et circulaire, réseau de
corps, répétitions pilotées par esquisse, par table et par courbe, remplissage.

Méthodes : solids.py, bodypattern.py, bodymirror.py,
sketchpattern.py, curvepattern.py, fillpattern.py.
"""

from engine.ops._base import Op, Req


OPS = (
    # Répétition pilotée par esquisse : les fonctions (sinon la dernière)
    # recopiées sur chaque point de l'esquisse (sinon la dernière libre).
    Op("add_sketch_pattern", Req(optional={"sketch": str, "features": list,
                                           "skip": list}),
       undo=True, preview=True,
       no_replay="forme figée (FrozenShape), pas get_params"),
    # Répétition pilotée par table : un décalage [x, y, z] par copie,
    # depuis l'original.
    Op("add_table_pattern", Req(("offsets", list), optional={"features": list,
                                                             "skip": list}),
       undo=True, preview=True,
       no_replay="forme figée (FrozenShape), pas get_params"),
    # Répétition le long d'une courbe : ``curve``, une esquisse ou une
    # courbe 3D, ou des arêtes de la pièce qui se suivent ; ``spacing`` :
    # le pas le long de la courbe, sinon des copies réparties dessus ;
    # ``align`` : follow | keep.
    Op("add_curve_pattern", Req(("count", int),
                                optional={"curve": str, "edges": list,
                                          "spacing": float, "reversed": bool,
                                          "align": str, "features": list,
                                          "skip": list}),
       undo=True, preview=True,
       no_replay="forme figée (FrozenShape), pas get_params"),
    # Répétition de remplissage : une trame sur toute une face plane, à
    # ``margin`` mm de ses bords ; ``layout`` : hex | square | rings ;
    # ``axis`` (ou une arête droite) : la direction de la trame.
    Op("add_fill_pattern", Req(("face", int), ("spacing", float),
                               optional={"margin": float, "layout": str,
                                         "axis": str, "edge": int,
                                         "skip": list, "features": list}),
       undo=True, preview=True,
       no_replay="forme figée (FrozenShape), pas get_params"),
    Op("add_mirror", Req(optional={"features": list, "scope": list,
                                   "face": int}),
       undo=True, preview=True,
       no_replay="Originals n'est pas une cote"),
                                       # optional: plane (XY|XZ|YZ), features
    Op("add_linear_pattern", Req(("length", float), ("count", int),
                                 optional={"features": list, "axis": str,
                                           "edge": int, "spacing": bool,
                                           "reversed": bool,
                                           "length2": float, "count2": int,
                                           "axis2": str, "edge2": int,
                                           "reversed2": bool,
                                           "scope": list, "skip": list,
                                           "edge_body": str}),
       undo=True, preview=True,
       no_replay="Originals n'est pas une cote"),
                                       # optional: axis (X|Y|Z), features
    Op("add_polar_pattern", Req(("count", int),
                                optional={"features": list, "axis": str,
                                          "edge": int, "angle": float,
                                          "reversed": bool, "scope": list,
                                          "skip": list, "edge_body": str}),
       undo=True, preview=True,
       no_replay="Originals n'est pas une cote"),
                                       # optional: angle (°), axis, features
    Op("add_body_pattern", Req(("kind", str), ("bodies", list),
                               optional={"length": float, "count": int,
                                         "axis": str, "edge": int,
                                         "spacing": bool, "reversed": bool,
                                         "length2": float, "count2": int,
                                         "axis2": str, "edge2": int,
                                         "reversed2": bool, "angle": float,
                                         "plane": str, "skip": list,
                                         "face": int, "datum": str,
                                         "merge": bool, "edge_body": str}),
       undo=True, preview=True, creates="App::DocumentObjectGroup",
       no_replay="des corps entiers, pas des cotes"),
                                       # kind: linear | polar | mirror ;
                                       # mirror : plane, face ou datum ;
                                       # merge : la copie fond dans le corps
)
