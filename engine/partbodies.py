"""Un composant d'assemblage emporte tous les corps de sa pièce.

Une pièce à un corps : le composant (``App::Link``) vise ce corps, dans le
fichier de la pièce. À plusieurs : il vise un ``Part::Compound`` de
l'assemblage, le « porteur », qui réunit un lien caché par corps. Tout est
natif : FreeCAD seul ouvre le fichier, et ses noms d'éléments suivent la
pièce quand elle change. Les composants d'une même pièce partagent leur
porteur.

Le nombre de corps peut changer dans la pièce : ``_refresh_components``
le relit à l'ouverture de l'assemblage et au retour d'une pièce modifiée.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""

#: Marque un porteur.
CARRIER_PROP = "FreeSolidPartBodies"


def count_bodies(path):
    """Combien de corps déclare un .FCStd, lu dans le fichier ; 0 s'il est
    illisible."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as archive:
            return archive.read("Document.xml").count(
                b'<Object type="PartDesign::Body"')
    except (OSError, KeyError, zipfile.BadZipFile):
        return 0


def is_carrier(obj):
    """Vrai pour un porteur. Un lien répond aussi des propriétés de ce
    qu'il vise : le type d'abord."""
    return obj.TypeId == "Part::Compound" and hasattr(obj, CARRIER_PROP)


class PartBodiesMixin:

    @staticmethod
    def _carriers(doc):
        return [o for o in doc.Objects if is_carrier(o)]

    def _components(self, doc):
        """Les composants : les liens, sans ceux des porteurs."""
        inner = {h.Name for c in self._carriers(doc) for h in c.Links}
        return [o for o in doc.Objects
                if o.TypeId == "App::Link" and o.Name not in inner]

    @staticmethod
    def _component_sources(link):
        """Les objets de la pièce que montre un composant, le premier
        posé d'abord ; vide si elle est introuvable."""
        target = link.LinkedObject
        if target is None:
            return []
        if not is_carrier(target):
            return [target]
        return [h.LinkedObject for h in target.Links
                if h.LinkedObject is not None]

    def _target_for(self, doc, bodies):
        """Ce que vise un composant fait de ``bodies``."""
        if len(bodies) == 1:
            return bodies[0]
        for carrier in self._carriers(doc):
            if [h.LinkedObject for h in carrier.Links] == bodies:
                return carrier
        carrier = doc.addObject("Part::Compound", "PartBodies")
        carrier.addProperty("App::PropertyBool", CARRIER_PROP, "FreeSolid",
                            "Réunit les corps d'une pièce", 4)  # 4 : cachée
        # Pas de nom à elle : les libellés sont uniques, celui de la pièce
        # va au composant.
        carrier.Visibility = False
        self._fill_carrier(carrier, bodies)
        return carrier

    @staticmethod
    def _fill_carrier(carrier, bodies):
        """Les liens d'un porteur, dans l'ordre de ``bodies`` ; ceux qui
        visent déjà un de ces corps sont gardés."""
        doc = carrier.Document
        old = list(carrier.Links)
        kept = {h.LinkedObject.Name: h for h in old
                if h.LinkedObject is not None}
        links = []
        for body in bodies:
            holder = kept.get(body.Name)
            if holder is None:
                holder = doc.addObject("App::Link", "PartBody")
                holder.LinkTransform = True  # la place du corps compte
                holder.LinkedObject = body
                holder.Visibility = False
            links.append(holder)
        carrier.Links = links
        for holder in old:
            if holder not in links:
                doc.removeObject(holder.Name)

    def _drop_unused_carriers(self, doc):
        """Un porteur que plus aucun composant ne vise part avec ses liens."""
        used = {o.LinkedObject.Name for o in self._components(doc)
                if o.LinkedObject is not None}
        for carrier in self._carriers(doc):
            if carrier.Name not in used:
                holders = [h.Name for h in carrier.Links]
                doc.removeObject(carrier.Name)
                for name in holders:
                    doc.removeObject(name)

    # -- suivre la pièce --------------------------------------------------

    def _whole_part(self, part, doc):
        """La pièce chargée en entier. FreeCAD n'ouvre, pour un lien, que
        ce qu'il vise : les autres corps du fichier manqueraient."""
        if not getattr(part, "Partial", False):
            return part
        path = part.FileName
        if count_bodies(path) < 2:
            return part
        return self._reload_part(path, doc, self._component_links(doc))

    def _refresh_components(self, doc):
        """Remet chaque composant sur les corps que sa pièce a maintenant :
        un corps ajouté vient, un corps fondu ou supprimé part. Les
        contraintes retrouvent leurs faces par leur position.

        Returns:
            Vrai si des composants ont changé de corps."""
        parts = {}
        for link in self._components(doc):
            sources = self._component_sources(link)
            if (sources and sources[0].Document is not doc
                    and sources[0].TypeId == "PartDesign::Body"):
                parts.setdefault(sources[0].Document.Name, []).append(link)
        changed = False
        for name, links in parts.items():
            part = self._app().getDocument(name)
            try:
                part = self._whole_part(part, doc)
            except Exception:  # noqa: BLE001 - relecture impossible
                continue  # le composant garde ce qu'il montrait
            living = self._living_bodies(part)
            for link in links:
                changed = self._follow_bodies(link, living) or changed
        for carrier in self._carriers(doc):
            carrier.touch()  # FreeCAD ne le voit pas périmé à l'ouverture
        if changed:
            self._drop_unused_carriers(doc)
        return changed

    def _follow_bodies(self, link, living):
        """Pose ``link`` sur les corps ``living``, ceux qu'il a d'abord :
        leurs faces gardent leur rang."""
        doc = link.Document
        target = link.LinkedObject
        sources = self._component_sources(link)
        bodies = []
        for body in sources:
            if body in living and body not in bodies:
                bodies.append(body)
        bodies += [b for b in living if b not in bodies]
        if not bodies or (bodies == sources and (
                not is_carrier(target)
                or len(target.Links) == len(bodies))):
            return False
        ends = self._joint_elements(link)
        if is_carrier(target):
            # Partagé : ses autres composants changent avec lui.
            for other in self._components(doc):
                if other is not link and other.LinkedObject is target:
                    ends += self._joint_elements(other)
            self._fill_carrier(target, bodies)
        else:
            link.LinkedObject = self._target_for(doc, bodies)
        doc.recompute()
        self._restore_elements(ends)
        return True

    def _joint_elements(self, link):
        """``[(contrainte, propriété, composant, sous-élément, forme)]`` :
        ce que les contraintes prennent sur ``link``."""
        import Part
        found = []
        for joint in link.Document.Objects:
            if not hasattr(joint, "JointType"):
                continue
            for prop, (end, sub) in zip(("Reference1", "Reference2"),
                                        self._read_joint_ends(joint)):
                if end is not link or not sub:
                    continue
                try:
                    shape = Part.getShape(link).getElement(sub).copy()
                except Exception:  # noqa: BLE001 - déjà perdue
                    continue
                found.append((joint, prop, link, sub, shape))
        for pattern in self._component_patterns(link.Document):
            end, sub = self._pattern_axis_ref(pattern)
            if end is link and sub:
                try:
                    shape = Part.getShape(link).getElement(sub).copy()
                except Exception:  # noqa: BLE001 - déjà perdu
                    continue
                found.append((pattern, "Axis", link, sub, shape))
        return found

    @staticmethod
    def _restore_elements(ends):
        """Repose les contraintes sur les mêmes éléments, renumérotés. Un
        élément disparu reste tel quel : l'assemblage le signale."""
        import Part
        from engine.pickrepair import match_pick, split_sub
        for joint, prop, link, sub, shape in ends:
            kind = split_sub(sub)
            now = Part.getShape(link)
            if kind is None:  # un sommet : par sa position
                names = ["Vertex{}".format(i + 1)
                         for i, v in enumerate(now.Vertexes)
                         if shape.ShapeType == "Vertex"
                         and (v.Point - shape.Point).Length < 1e-4]
            else:
                pick = (kind[0], shape)
                names = match_pick(pick, now, True) or match_pick(pick, now)
            # Rien de semblable : un nom que rien ne porte, plutôt qu'une
            # autre face qui aurait pris ce rang.
            name = names[0] if names else "{}{}".format(
                shape.ShapeType, len(getattr(
                    now, {"Vertex": "Vertexes", "Edge": "Edges"}.get(
                        shape.ShapeType, "Faces"))) + 1)
            setattr(joint, prop, (link, [name] if prop == "Axis"
                                  else [name, name]))
