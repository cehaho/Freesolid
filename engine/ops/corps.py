"""Travail sur les corps entiers : déplacer, tourner, copier, fractionner,
mettre à l'échelle, insérer une pièce, répéter ; enregistrer les corps.

Méthodes : bodyops.py, bodyrepeat.py, insertfollow.py, savebodies.py.
"""

from engine.ops._base import Op, Req

_NO_REPLAY = "des corps entiers, pas des cotes"

OPS = (
    # bodies : les corps pris (sinon le corps actif). mode translate :
    # dx, dy, dz ; mode rotate : angle autour d'un axe d'origine (axis,
    # passant par about : centroid | origin) ou d'une arête droite (edge).
    # copies : 0 déplace le corps ; n garde l'original et en pose n copies.
    Op("add_move_bodies", Req(optional={
        "bodies": list, "mode": str, "dx": float, "dy": float, "dz": float,
        "angle": float, "axis": str, "edge": int, "edge_body": str,
        "about": str, "copies": int}),
       undo=True, preview=True, no_replay=_NO_REPLAY),
    # factor, ou fx, fy, fz (un facteur par axe) ; about : le point fixe.
    Op("add_scale_bodies", Req(optional={
        "bodies": list, "factor": float, "fx": float, "fy": float,
        "fz": float, "about": str}),
       undo=True, preview=True, no_replay=_NO_REPLAY),
    # L'outil : plane (XY|XZ|YZ), datum (plan de référence), surface ou
    # face (de face_body, sinon du corps actif).
    # Les deux côtés restent, chacun son corps.
    Op("add_split_bodies", Req(optional={
        "bodies": list, "plane": str, "datum": str, "surface": str,
        "face": int, "face_body": str}),
       undo=True, preview=True, no_replay=_NO_REPLAY),
    # Les corps d'un autre fichier, posés à x, y, z. Leur géométrie est
    # gardée dans la pièce ; set_params reload=True relit le fichier,
    # follow=False cesse de le suivre, path en prend un autre.
    Op("add_part", Req("path", optional={
        "x": float, "y": float, "z": float, "only": str}),
       undo=True, preview=True, no_replay=_NO_REPLAY),
    # by : sketch | table | curve | fill, puis les mots de
    # add_sketch_pattern, add_table_pattern, add_curve_pattern ou
    # add_fill_pattern (face : celle de face_body, edges : celles de
    # edge_body, sinon du corps actif).
    Op("add_repeat_bodies", Req(("by", str), optional={
        "bodies": list, "sketch": str, "offsets": list, "curve": str,
        "edges": list, "edge_body": str, "count": int, "spacing": float, "reversed": bool,
        "align": str, "face": int, "face_body": str, "margin": float,
        "layout": str, "axis": str, "edge": int, "skip": list}),
       undo=True, preview=True, no_replay=_NO_REPLAY),
    # Un fichier par corps à côté de la pièce, et leur assemblage.
    Op("save_bodies", Req(optional={"bodies": list, "assembly": bool})),
    # Pièces insérées dont le fichier a changé (lecture), et la mise à
    # jour de l'une d'elles.
    Op("inserted_parts_check"),
    Op("update_inserted_part", Req("feature"), undo=True),
)
