"""Géométrie de référence : plan, axe, point, repère.

Méthodes : solids.py (plan), refgeom.py, refplanes.py, refaxes.py.
"""

from engine.ops._base import Op, Req


OPS = (
    # Phase B — références et ossature.
    Op("add_datum_plane", undo=True, preview=True,
       no_replay="AttachmentSupport, pas une cote"),
                                       # optional: base (XY|XZ|YZ) | face, offset, angle
                                       # mode : points (vertices) | edge (edge,
                                       # face | base, angle) | normal (edge |
                                       # curve, at) | tangent (cylinder,
                                       # face | base, angle, flip) | middle (faces)
    Op("add_datum_axis", Req(optional={"axis": str, "edge": int,
                                       "points": list, "planes": list,
                                       "cylinder": int, "normal": list}),
       undo=True, preview=True,
       no_replay="AttachmentSupport ou Placement, pas une cote"),
                                       # points : deux points ; planes : deux
                                       # plans ; cylinder : une face ronde ;
                                       # normal : [plan, point] (refaxes.py)
    Op("add_datum_point", Req(optional={"point": list, "vertex": list,
                                        "edge": int, "face": int}),
       undo=True, preview=True,
       no_replay="AttachmentSupport ou Placement, pas une cote"),
    Op("add_datum_cs", Req(optional={"point": list, "vertex": list}),
       undo=True, preview=True,
       no_replay="AttachmentSupport ou Placement, pas une cote"),
)
