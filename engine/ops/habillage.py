"""Habillage : congé, chanfrein, coque, dépouille, chanfrein de sommet,
déplacement de face, congé plein.

Méthodes : solids.py, multifillet.py, multishell.py, vertexchamfer.py,
moveface.py (géométrie dans facemove.py), roundface.py (géométrie dans
fullround.py).
"""

from engine.ops._base import Op, Req


def _rejouer_conge(kernel, feat, sketch, cote):
    from engine.kernel import KernelError
    radius = cote("Radius")
    if feat["edges"] or feat["faces"]:
        kernel.add_fillet(radius=radius, edges=feat["edges"] or None,
                          faces=feat["faces"] or None)
    else:
        raise KernelError(
            "congé sans arête ni face : {}".format(feat["name"]))


def _rejouer_chanfrein(kernel, feat, sketch, cote):
    from engine.kernel import KernelError
    size = cote("Size")
    kind = feat.get("chamfer_type") or "egale"
    extra = {}
    if kind == "deux":
        extra["size2"] = cote("Size2")
        extra["chamfer_type"] = "deux"
        extra["flip"] = bool(feat.get("flip"))
    elif kind == "angle":
        extra["angle"] = cote("Angle")
        extra["chamfer_type"] = "angle"
        extra["flip"] = bool(feat.get("flip"))
    if feat["edges"] or feat["faces"]:
        kernel.add_chamfer(size=size, edges=feat["edges"] or None,
                           faces=feat["faces"] or None, **extra)
    else:
        raise KernelError(
            "chanfrein sans arête ni face : {}".format(feat["name"]))


def _rejouer_coque(kernel, feat, sketch, cote):
    from engine.kernel import KernelError
    if not feat["faces"]:
        raise KernelError("coque sans face : {}".format(feat["name"]))
    kernel.add_thickness(
        faces=feat["faces"],
        thickness=cote("Value"),
        outward=not feat["reversed"])


def _rejouer_depouille(kernel, feat, sketch, cote):
    from engine.kernel import KernelError
    if not feat["faces"]:
        raise KernelError(
            "dépouille sans face : {}".format(feat["name"]))
    extra = {}
    if feat.get("neutral_face") is not None:
        extra["neutral_face"] = feat["neutral_face"]
    if feat.get("reversed"):
        extra["reversed"] = True
    if len(feat["faces"]) > 1:
        extra["faces"] = feat["faces"]
    else:
        extra["face"] = feat["faces"][0]
    kernel.add_draft(
        angle=cote("Angle"),
        neutral=feat.get("neutral", "XY"), **extra)


OPS = (
    # radii : le rayon propre de certains éléments, [{edge|face, radius}] ;
    # radius2 : celui de l'autre bout d'une arête.
    Op("add_fillet", Req(("radius", float), optional={"radii": list}),
       undo=True, preview=True, creates="PartDesign::Fillet", indexed=True,
       replay=_rejouer_conge),  # edges et faces (listes d'ids), ou face
    Op("add_chamfer", Req(("size", float), optional={
        "size2": float,          # deux distances
        "angle": float,          # distance et angle, degrés
        "chamfer_type": str,     # egale | deux | angle
        "flip": bool,            # échange les deux côtés
    }),
       undo=True, preview=True, creates="PartDesign::Chamfer", indexed=True,
       replay=_rejouer_chanfrein),  # edges et faces, ou face
    # face (une) ou faces (plusieurs) ; outward : coque vers l'extérieur ;
    # thicknesses : l'épaisseur propre de certaines faces,
    # [{face, thickness}] ; closed : aucune face ouverte.
    Op("add_thickness", Req(("thickness", float),
                            optional={"face": int, "faces": list,
                                      "outward": bool,
                                      "thicknesses": list,
                                      "closed": bool}),
       undo=True, preview=True, creates="PartDesign::Thickness", indexed=True,
       replay=_rejouer_coque),
    # face (une) ou faces (plusieurs) ; plan neutre : un plan d'origine
    # (neutral : XY|XZ|YZ) ou une face plane (neutral_face) ; reversed :
    # sens de la dépouille inversé.
    Op("add_draft", Req(("angle", float),
                        optional={"face": int, "faces": list,
                                  "neutral": str, "neutral_face": int,
                                  "reversed": bool}),
       undo=True, preview=True, creates="PartDesign::Draft", indexed=True,
       replay=_rejouer_depouille),
    Op("add_vertex_chamfer", Req(("distances", list), optional={
        "point": list, "vertex": int}), undo=True, preview=True,
       no_replay="forme figée (FrozenShape), pas get_params"),
    # Mode offset : distance ; translate : dx, dy, dz ; rotate : angle, et
    # axis (X|Y|Z) ou edge ; tangent : avec les faces raccordées sans angle.
    Op("add_move_face", Req(("faces", list), optional={
        "mode": str, "distance": float, "dx": float, "dy": float,
        "dz": float, "axis": str, "edge": int, "angle": float,
        "tangent": bool}), undo=True, preview=True,
       no_replay="forme figée (FrozenShape), pas get_params"),
    # Un flanc, la face centrale, l'autre flanc.
    Op("add_full_round", Req(("side1", list), ("center", list),
                             ("side2", list)), undo=True, preview=True,
       no_replay="forme figée (FrozenShape), pas get_params"),
    Op("edit_vertex_chamfer", Req(("feature", str), ("distances", list)),
       undo=True),
)
