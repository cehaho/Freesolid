"""Assemblage : composants, contraintes, solveur, interférences.

Méthodes : assembly.py, mates.py, jointdrive.py, componentpattern.py,
opencomponent.py.
"""

from engine.ops._base import Op, Req


#: Répétition de composants : au pas (dx, dy, dz), ou selon un élément.
_PATTERN = {"dx": float, "dy": float, "dz": float, "kind": str,
            "axis_component": str, "axis_sub": str, "step": float,
            "angle": float, "reverse": bool, "others": list}


OPS = (
    # Phase C — assemblage v1 (placements directs, sans solveur).
    Op("new_assembly"),                # optional: name
    Op("insert_component", Req(("path", str)), undo=True),
                                       # .FCStd — App::Link vers son corps
    Op("move_component", Req(("component", str)), undo=True),
                                       # optional: x, y, z, yaw, pitch, roll
    Op("move_components", Req(("moves", list)), undo=True),
                                       # fin d'un glisser : [{component,
                                       # position, rotation (quaternion)}]
    Op("set_component_grounded", Req(("component", str),
                                     optional={"grounded": bool}), undo=True),
    Op("array_component", Req(("component", str), ("count", int),
                              optional=_PATTERN), undo=True),
    Op("component_pattern_params", Req(("pattern", str))),   # lecture
    Op("edit_component_pattern", Req(("pattern", str), ("count", int),
                                     optional=dict(_PATTERN, component=str)),
       undo=True),
    Op("preview_component_pattern", Req(("component", str), ("count", int),
                                        optional=dict(_PATTERN,
                                                      pattern=str))),
                                       # lecture : où iraient les copies
    Op("assembly_edges"),              # lecture : arêtes à cliquer (axe)
    Op("assembly_tree"),
    Op("tessellate_assembly"),         # optional: deviation
    # Phase C3 — contraintes d'assemblage (joints natifs + solveur MbD).
    Op("add_joint", Req(("component1", str), ("component2", str),
                        optional={"angle": float, "flip": bool}), undo=True,
       no_replay="assemblage"),
                                       # optional: type (fixe|pivot|
                                       # cylindrique|glissiere|rotule|
                                       # distance), sub1, sub2, distance
    Op("joint_params", Req(("joint", str))),   # lecture, pour la rééditer
    Op("edit_joint", Req(("joint", str), ("component1", str),
                         ("component2", str), ("type", str),
                         optional={"angle": float, "flip": bool}), undo=True),
                                       # optional : ceux d'add_joint ; une
                                       # limite absente est levée
    Op("open_component", Req(("component", str))),
                                       # sa pièce, l'assemblage de côté
    Op("return_to_assembly", Req(optional={"discard": bool})),
    Op("solve_assembly", undo=True),
    Op("spike_assembly"),              # rapport : joints Assembly headless ?
    Op("check_interference"),          # assemblage : volumes communs par paires
)
