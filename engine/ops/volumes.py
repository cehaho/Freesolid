"""Corps et fonctions volumiques : extrusions, révolutions, lissage,
balayage, hélice, perçage, texte, Combiner.

Méthodes : solids.py, text.py, sketchshare.py, directedit.py, rib.py,
extrudeends.py, extrudeaxis.py, wrap.py (géométrie dans wrapgeom.py).
"""

from engine.ops._base import Op, Req

#: Conditions de fin d'extrusion communes au bossage et à l'enlèvement.
_EXTRUDE_OPTIONAL = {"cond": str, "face": int, "offset": float, "taper": float, "midplane": bool, "reversed": bool, "cond2": str, "length2": float, "face2": int, "offset2": float, "taper2": float, "sketch": str, "thin": dict, "vertex": list, "to_body": str, "start": str, "start_offset": float, "start_face": int, "start_vertex": list, "axis": str}
#: axis : la direction, edge:<n> (arête droite de la pièce) | datum:<nom> |
#: X | Y | Z ; absente, la normale de l'esquisse (engine/extrudeaxis.py).


# Le rejeu ne fond ni ne creuse aucun autre corps (``bodies=[]``) : il
# bâtit dans un corps provisoire, au contact du corps hôte.
def _rejouer_extrusion(kernel, feat, sketch, cote):
    kernel.add_pad(
        length=cote("Length"),
        sketch=sketch,
        reversed=feat["reversed"],
        midplane=feat["midplane"],
        bodies=[])


def _rejouer_enlevement(kernel, feat, sketch, cote):
    if feat["through"]:
        kernel.add_pocket(through=True, sketch=sketch,
                          reversed=feat["reversed"], bodies=[])
    else:
        kernel.add_pocket(
            length=cote("Length"),
            sketch=sketch, reversed=feat["reversed"], bodies=[])


def _rejouer_revolution(kernel, feat, sketch, cote):
    kernel.add_revolution(
        angle=cote("Angle"),
        sketch=sketch,
        axis=feat.get("axis") or "vertical",
        reversed=bool(feat.get("reversed")),
        midplane=bool(feat.get("midplane")),
        angle2=feat.get("angle2"),
        bodies=[])


def _rejouer_enlevement_revolution(kernel, feat, sketch, cote):
    kernel.add_groove(
        angle=cote("Angle"),
        sketch=sketch,
        axis=feat.get("axis") or "vertical",
        reversed=bool(feat.get("reversed")),
        midplane=bool(feat.get("midplane")),
        angle2=feat.get("angle2"),
        bodies=[])


def _rejouer_helice(kernel, feat, sketch, cote):
    # L'axe est toujours l'axe vertical de l'esquisse (add_helix).
    try:
        angle = cote("Angle")
    except Exception:  # noqa: BLE001 — une hélice d'avant l'angle
        angle = 0.0
    kernel.add_helix(pitch=cote("Pitch"), height=cote("Height"),
                     sketch=sketch, angle=angle)


def _rejouer_percage(kernel, feat, sketch, cote):
    # add_hole consomme _latest_sketch — le profil a été cloné juste avant.
    # ``hole`` : sa tête et sa norme (taille, taraudage, ajustement).
    hole = feat.get("hole") or {}
    head = {}
    if hole.get("cut", "none") != "none":
        head["cut"] = hole["cut"]
        if hole.get("headCustom"):
            head["cut_diameter"] = cote("HoleCutDiameter")
            if hole["cut"] == "lamage":
                head["cut_depth"] = cote("HoleCutDepth")
            else:
                head["cut_angle"] = cote("HoleCutCountersinkAngle")
    if hole.get("size"):
        head.update(size=hole["size"], tapped=hole["std"] == "taraude",
                    fit=hole["fit"])
        if hole.get("threadDepth"):
            head["thread_depth"] = cote("ThreadDepth")
    diameter = cote("Diameter")
    if feat["through"]:
        kernel.add_hole(diameter=diameter, through=True, bodies=[], **head)
    else:
        kernel.add_hole(
            diameter=diameter,
            depth=cote("Depth"), bodies=[], **head)


OPS = (
    # Phase C — multi-corps.
    Op("add_body", undo=True,          # optional: name — devient le corps actif
       no_replay="pas une fonction du groupe"),
    Op("set_active_body", Req(("body", str))),
    Op("set_body_color", Req(("body", str), "color", optional={"solid": int}),
       undo=True),                     # "#rrggbb" | null | "" (défaut)
    Op("add_boolean", Req(optional={"tool": str, "tools": list,
                                    "type": str}),
       undo=True, preview=True, no_replay="corps outil, pas un profil"),
                                       # tools (ou tool, un seul) ;
                                       # type (cut|fuse|common)
    Op("add_remove_bodies", Req(("targets", list), optional={"keep": bool}),
       undo=True, creates="App::DocumentObject",
       no_replay="des corps choisis, pas des cotes"),
                                       # targets: [{name, solid?}]
    Op("remove_bodies_info", Req(("feature", str))),
                                       # lecture : les cases au rang de la fonction
    Op("rank_view", Req(("feature", str))),
                                       # la pièce au rang de la fonction, le
                                       # temps de la rééditer ; sans pas
                                       # d'annulation
    Op("rank_view_end"),               # la barre revient où elle était
    Op("edit_remove_bodies", Req(("feature", str), ("targets", list),
                                 optional={"keep": bool}), undo=True),
    # Conditions de fin : engine/extrude.py. Sans length : jusqu'à…
    # merge faux : un nouveau corps ; body : le corps où fusionner ;
    # bodies : d'autres corps qui s'y fondent. Sans body ni bodies : ceux
    # qu'il touche.
    Op("add_pad", Req(optional={"length": float, "contours": list,
                                "zones": list,
                                "merge": bool, "body": str, "bodies": list,
                                **_EXTRUDE_OPTIONAL}),
       undo=True, preview=True, creates="PartDesign::Pad",
       replay=_rejouer_extrusion),
    # Sans profondeur ni condition = à travers tout.
    # bodies : les autres corps qu'il creuse — absent, ceux qu'il traverse.
    # keep_inside : ôte ce qui entoure le profil, et garde l'intérieur.
    Op("add_pocket", Req(optional={"length": float, "through": bool,
                                   "contours": list, "zones": list,
                                   "bodies": list,
                                   "keep_inside": bool,
                                   **_EXTRUDE_OPTIONAL}),
       undo=True, preview=True, creates="PartDesign::Pocket",
       replay=_rejouer_enlevement),
    # Palier 2 — fonctions volumiques, aucune interaction nouvelle.
    Op("add_revolution", Req(optional={
        "angle": float,          # degrés, défaut 360
        "axis": str,             # vertical | horizontal | line:<id> | X | Y | Z
                                 # | edge:<n> (arête droite de la pièce)
        "reversed": bool,
        "midplane": bool,
        "angle2": float,         # deux directions : angle de la seconde
        "cond": str,             # angle | face
        "face": int,             # la face d'arrivée (cond « face »)
        "thin": dict,            # paroi mince, comme l'extrusion
        "contours": list,        # index des contours de l'esquisse pris
        "zones": list,           # ou des zones, numéros de sketch_zones
        "merge": bool,           # faux : un nouveau corps
        "body": str,             # le corps où fusionner (défaut : l'actif)
        "bodies": list,          # corps à y fondre (sans body ni bodies :
                                 # ceux touchés)
    }),
       undo=True, preview=True, creates="PartDesign::Revolution",
       replay=_rejouer_revolution),    # sketch reste libre (nom d'esquisse)
    Op("add_groove", Req(optional={
        "angle": float,
        "axis": str,
        "reversed": bool,
        "midplane": bool,
        "angle2": float,
        "cond": str,             # angle | face
        "face": int,             # la face d'arrivée (cond « face »)
        "thin": dict,            # paroi mince, comme l'extrusion
        "contours": list,
        "zones": list,
        "bodies": list,          # corps creusés (absent : ceux traversés)
    }),
       undo=True, preview=True, creates="PartDesign::Groove",
       replay=_rejouer_enlevement_revolution),
    Op("set_profile_contours", Req(("feature", str), ("contours", list)),
       undo=True),
                                       # [] : toute l'esquisse
    Op("set_profile_zones", Req(("feature", str), ("zones", list)),
       undo=True, preview=True),
                                       # [] : toute l'esquisse
    Op("add_loft", Req(("sketches", list),
                       optional={"merge": bool, "body": str,
                                 "bodies": list, "start": str, "end": str,
                                 "guides": list}),
       undo=True, preview=True,
       no_replay="plusieurs profils (Sections), pas get_params"),
                                       # optional: subtractive, ruled, closed
                                       # start, end : none | normal
                                       # guides : esquisses, courbes 3D
    # orientation follow | fixed | curvature | guide (avec ``guide``) ;
    # corner miter | round. ``diameter`` : un profil rond, sans ``profile``.
    Op("add_sweep", Req(("spine", str),
                        optional={"profile": str, "diameter": float,
                                  "twist": float, "merge": bool, "body": str,
                                  "bodies": list, "orientation": str,
                                  "guide": str, "corner": str}),
       undo=True, preview=True,
       no_replay="Profile + Spine, pas get_params"),  # optional: subtractive
    Op("add_helix", Req(("pitch", float), ("height", float),
                        optional={"angle": float}),
       undo=True, preview=True, creates="PartDesign::AdditiveHelix",
       replay=_rejouer_helice),        # optional: sketch
    Op("add_hole", Req(("diameter", float), optional={"face": int, "points": list,
                                                     "bodies": list,
                                                     "dims": list,
                                                     "size": str,
                                                     "tapped": bool,
                                                     "thread_depth": float}),
       undo=True, preview=True, creates="PartDesign::Hole",
       replay=_rejouer_percage),
                                       # optional: depth | through, cut
                                       # (none|lamage|fraisage), cut_diameter,
                                       # cut_depth, cut_angle ; face + points :
                                       # les centres cliqués sur la face ;
                                       # size (« M6 »), tapped, fit
                                       # (etroit|normal|large) et
                                       # thread_depth : perçage normalisé ;
                                       # dims : un booléen par centre, vrai
                                       # = coté depuis l'origine
    # Nervure : esquisse ouverte (sinon la dernière libre), épaisseur ;
    # direction parallel | normal, flip : l'autre côté.
    Op("add_rib", Req(("thickness", float), optional={
        "sketch": str, "direction": str, "flip": bool}),
       undo=True, preview=True,
       no_replay="forme posée par le moteur, pas get_params"),
    # Enroulement sur une face cylindrique : sketch (sinon la dernière
    # libre ; flip : l'autre côté) ou text (size, angle autour de l'axe,
    # offset le long de lui, turn sur la face) ; emboss : relief ou creux.
    Op("add_wrap", Req(("face", int), optional={
        "sketch": str, "text": str, "depth": float, "emboss": bool,
        "flip": bool, "size": float, "angle": float, "offset": float,
        "turn": float, "font": str}),
       undo=True, preview=True,
       no_replay="forme posée par le moteur, pas get_params"),
    Op("add_text", Req(("text", str), ("face", int)), undo=True, preview=True,
       no_replay="propriétés FreeSolid* hors get_params"),
                                       # optional: size, depth, x, y, emboss, font
    Op("edit_text", Req(("feature", str)), undo=True),
                                       # optional: text, size, depth, x, y,
                                       # face, emboss — absents = inchangés
    Op("face_frame", Req(("face", int))),
    # Flèche de direction d'une répétition linéaire (lecture seule).
    Op("pattern_frame", Req(optional={"edge": int, "axis": str,
                                      "reversed": bool, "edge_body": str})),
                                       # lecture : centre et normale d'une face
    Op("face_drag_info", Req(("face", int))),
                                       # lecture : la face se tire-t-elle
    Op("feature_drag_info", Req(("feature", str))),
                                       # lecture : la flèche d'une réédition
)
