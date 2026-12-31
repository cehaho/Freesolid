"""Face et arêtes que prend un travail sur des corps (``engine/bodyops.py``) :
la face qui coupe, la face à remplir, les arêtes que suit une répétition.

Elles sont celles d'un corps de la pièce (``on``) au rang de la fonction.
L'hôte garde un lien caché vers elles, sans dépendance, donc sans boucle
possible, et leur géométrie : FreeCAD les retrouve par leur nom quand une
cote change ; quand une fonction se glisse avant l'hôte, elles se cherchent
par leur géométrie.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""

PICKS_LINK = "FreeSolidBodyPicks"
PICKS_SHAPE = "FreeSolidBodyPicksShape"


def picks_of(spec):
    """``(faces, arêtes)`` prises par ``spec``, des numéros."""
    held = spec.get("chosen") or spec
    if spec.get("op") == "split":
        return ([] if spec.get("face") is None else [spec["face"]]), []
    if spec.get("op") != "repeat":
        return [], []
    faces = [held["face"]] if held.get("face") is not None else []
    edges = list(held.get("edges") or ())
    if held.get("edge") is not None:
        edges.append(held["edge"])
    return faces, edges


def with_picks(spec, faces, edges):
    """``spec`` avec ces numéros à la place des siens. Une arête suivie
    peut s'être coupée en plusieurs."""
    if spec["op"] == "split":
        return {**spec, "face": faces[0]}
    held = dict(spec["chosen"])
    if held.get("face") is not None:
        held["face"] = faces[0]
    if held.get("edges"):
        held["edges"] = list(edges)
    elif held.get("edge") is not None:
        held["edge"] = edges[0]
    return {**spec, "chosen": held}


class BodyPicksMixin:

    def _picks_feature(self, host, spec):
        """La fonction du corps ``on`` juste avant ``host``."""
        from engine.kernel import KernelError
        body = self._require_doc().getObject(str(spec.get("on") or ""))
        if body is None or body.TypeId != "PartDesign::Body":
            raise KernelError("corps inconnu : {}".format(spec.get("on")))
        at = (self._pattern_source_at(host, body) if host is not None
              else body.Tip or body)
        shape = getattr(at, "Shape", None)
        if at is body or shape is None or shape.isNull():
            raise KernelError("« {} » n'a pas de volume à ce rang".format(
                self._body_title(body)))
        return at

    def _link_body_picks(self, host, spec, at=None):
        """Range sur ``host`` le lien vers ce que ``spec`` prend, et sa
        géométrie ; rien à prendre : le lien se vide."""
        import Part
        faces, edges = picks_of(spec)
        if not faces and not edges:
            if PICKS_LINK in host.PropertiesList:
                setattr(host, PICKS_LINK, None)
            return
        at = at or self._picks_feature(host, spec)
        if PICKS_LINK not in host.PropertiesList:
            host.addProperty("App::PropertyLinkSubHidden", PICKS_LINK,
                             "FreeSolid", "Face et arêtes prises")
            host.addProperty("Part::PropertyPartShape", PICKS_SHAPE,
                             "FreeSolid", "Leur géométrie")
            host.setEditorMode(PICKS_LINK, 2)
            host.setEditorMode(PICKS_SHAPE, 2)
        setattr(host, PICKS_LINK, (
            at, ["Face{}".format(i + 1) for i in faces]
            + ["Edge{}".format(i + 1) for i in edges]))
        setattr(host, PICKS_SHAPE, Part.makeCompound(
            [at.Shape.Faces[i].copy() for i in faces]
            + [at.Shape.Edges[i].copy() for i in edges]))

    @staticmethod
    def _body_picks_snapshot(host):
        """Le lien et la géométrie rangés, pour les rendre après un refus."""
        if PICKS_LINK not in host.PropertiesList:
            return None, None
        return getattr(host, PICKS_LINK), getattr(host, PICKS_SHAPE)

    @staticmethod
    def _restore_body_picks(host, snapshot):
        if PICKS_LINK in host.PropertiesList:
            setattr(host, PICKS_LINK, snapshot[0])
            if snapshot[1] is not None:
                setattr(host, PICKS_SHAPE, snapshot[1])

    def _follow_body_picks(self, host, spec):
        """``spec`` avec sa face et ses arêtes telles que la pièce les
        numérote maintenant ; une disparue est refusée."""
        import json
        from engine.bodyops import BODYOP_PROP
        from engine.curvepattern import _matching_edges
        from engine.kernel import KernelError
        from engine.pickrepair import split_sub
        faces, edges = picks_of(spec)
        link = getattr(host, PICKS_LINK, None)
        if not link or not (faces or edges):
            return spec
        at = self._picks_feature(host, spec)
        olds = list(getattr(host, PICKS_SHAPE).SubShapes)
        chain = bool((spec.get("chosen") or {}).get("edges"))
        now = {"Face": [], "Edge": []}
        for sub, old in zip(link[1], olds):
            pick = split_sub(sub)
            if (link[0] is at and pick is not None
                    and not str(sub).startswith("?")):
                found = [pick[1] - 1]
            elif chain:
                found = _matching_edges(old, at.Shape)
            else:
                found = [self._found_again(old, at.Shape)]
            known = (at.Shape.Faces if old.ShapeType == "Face"
                     else at.Shape.Edges)
            if not found or any(not 0 <= i < len(known) for i in found):
                raise KernelError(
                    "la face prise n'existe plus — choisissez-la à nouveau"
                    if old.ShapeType == "Face" else
                    "une arête prise n'existe plus — choisissez-la à nouveau")
            now[old.ShapeType] += [i for i in found
                                   if i not in now[old.ShapeType]]
        moved = with_picks(spec, now["Face"], now["Edge"])
        items = ([at.Shape.Faces[i] for i in now["Face"]]
                 + [at.Shape.Edges[i] for i in now["Edge"]])
        if (moved != spec or link[0] is not at or len(items) != len(olds)
                or any(not new.isSame(old) and not self._same_place(new, old)
                       for new, old in zip(items, olds))):
            self._link_body_picks(host, moved, at)
        if moved != spec:
            setattr(host, BODYOP_PROP, json.dumps(moved))
        return moved

    def _pick_owner_state(self, spec, prefix):
        """``<prefix>_body`` et ``<prefix>_label`` d'une réédition ; None
        quand c'est le corps actif, que le seul numéro désigne."""
        owner = self._require_doc().getObject(str(spec.get("on") or ""))
        if owner is None or owner is self._require_body():
            return {prefix + "_body": None}
        return {prefix + "_body": owner.Name,
                prefix + "_label": self._body_title(owner)}
