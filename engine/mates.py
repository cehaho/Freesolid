"""Contraintes d'assemblage respectées : poser, vérifier, retirer.

Le solveur natif part de la position des pièces. Deux faces planes à 90°
exactement (une pièce juste insérée) sont pour lui un point mort : il ne
bouge rien, sans le dire. On tourne donc la pièce avant de résoudre, et on
vérifie après que les contraintes tiennent.

Mixin de ``Kernel``. Pas d'import FreeCAD au niveau du module.
"""

#: Liaisons natives dont les deux repères ont la même direction.
_ALIGNED = frozenset({"Parallel", "Cylindrical", "Revolute", "Slider"})
#: Celles dont les deux repères ont aussi le même axe.
_SAME_AXIS = _ALIGNED - {"Parallel"}
#: Élan donné à la pièce quand le solveur reste bloqué : (axe, degrés).
_NUDGES = (((1, 2, 3), 7.0), ((-3, 1, 2), 23.0), ((2, -3, 1), -41.0))
_TOL_DIR = 1e-4
_TOL_MM = 1e-3


class MatesMixin:

    # -- lecture ----------------------------------------------------------

    @staticmethod
    def _joint_frames(joint):
        """Les deux repères de la liaison dans l'assemblage, ou None (face
        disparue, FreeCAD 1.0)."""
        try:
            import UtilsAssembly
            refs = (joint.Reference1, joint.Reference2)
            if any(ref is None or ref[0].TypeId != "App::Link"
                   for ref in refs):
                return None
            return [UtilsAssembly.getJcsGlobalPlc(plc, ref) for plc, ref in
                    zip((joint.Placement1, joint.Placement2), refs)]
        except Exception:  # noqa: BLE001
            return None

    def _z_axes(self, frames):
        up = self._app().Vector(0, 0, 1)
        return [frame.Rotation.multVec(up) for frame in frames]

    def _outward_normals(self, joint):
        """Normales sortantes des deux faces si elles sont planes, sinon
        None."""
        import Part
        normals = []
        for link, sub in self._read_joint_ends(joint):
            try:
                face = Part.getShape(link).getElement(sub)
                if face.Surface.TypeId != "Part::GeomPlane":
                    return None
                normals.append(face.normalAt(0, 0))
            except Exception:  # noqa: BLE001 — arête, sommet, face perdue
                return None
        return normals

    def _is_aligned_kind(self, joint):
        """La liaison impose-t-elle la même direction aux deux repères ?"""
        native = str(joint.JointType)
        return native in _ALIGNED or (
            native == "Distance" and self._outward_normals(joint) is not None)

    def _mate_unmet(self, joint, limits=True):
        """Vrai si une contrainte vérifiable n'est pas respectée, butées
        comprises avec ``limits``."""
        if getattr(joint, "Suppressed", False):
            return False
        frames = self._joint_frames(joint)
        if frames is None:
            return False
        if limits and self._beyond_limits(joint, frames):
            return True
        native = str(joint.JointType)
        z1, z2 = self._z_axes(frames)
        gap = frames[1].Base - frames[0].Base
        if native == "Perpendicular":
            return abs(z1.dot(z2)) > _TOL_DIR
        if not self._is_aligned_kind(joint):
            return False
        if z1.cross(z2).Length > _TOL_DIR:
            return True
        if native in _SAME_AXIS:
            return gap.cross(z1).Length > _TOL_MM
        if native == "Distance":
            return abs(abs(gap.dot(z1)) - abs(float(joint.Distance))
                       ) > _TOL_MM
        return False

    def _unmet_mates(self):
        """Noms des contraintes non respectées dont les pièces tiennent au
        bâti : le solveur ne traite pas les autres."""
        asm = self._assembly_object()
        return {o.Name for o in self._joint_group().Group
                if hasattr(o, "JointType") and self._mate_unmet(o)
                and any(link is not None and self._connected(asm, link)
                        for link, _sub in self._read_joint_ends(o))}

    def _mate_sense(self, joint):
        """1 si les deux repères vont dans le même sens, -1 sinon. À 90°,
        deux faces planes se mettent face à face ; None si illisible."""
        frames = self._joint_frames(joint)
        if frames is None:
            return None
        z1, z2 = self._z_axes(frames)
        dot = z1.dot(z2)
        if abs(dot) > 1e-3:
            return 1 if dot > 0 else -1
        normals = self._outward_normals(joint)
        if normals is None:
            return 1
        # Chaque repère suit sa normale, ou lui est opposé.
        same = (z1.dot(normals[0]) > 0) == (z2.dot(normals[1]) > 0)
        return -1 if same else 1

    # -- mouvement --------------------------------------------------------

    def _placements(self):
        return [(link, link.Placement.copy())
                for link in self._components(self._require_assembly())]

    @staticmethod
    def _put_back(placements):
        for link, placement in placements:
            if not link.Placement.isSame(placement, 1e-9):
                link.Placement = placement

    def _mover(self, joint):
        """``(rang de l'élément, pièces à tourner)`` : la pièce qui ne tient
        pas au bâti sans cette contrainte, avec ce qui la suit ; à défaut
        la seconde, sauf fixée."""
        asm = self._assembly_object()
        links = [link for link, _sub in self._read_joint_ends(joint)]
        fixed = {link.Name for link, _p in
                 self._grounded_placements(self._require_assembly())}
        saved = joint.Suppressed
        joint.Suppressed = True
        try:
            for rank in (1, 0):
                if self._connected(asm, links[rank]):
                    continue
                parts = [links[rank]]
                try:
                    parts += [p for p in asm.getDownstreamParts(
                        links[rank], joint) if p.Name not in fixed]
                except Exception:  # noqa: BLE001 — absent en 1.0
                    pass
                return rank, parts
        finally:
            joint.Suppressed = saved
        for rank in (1, 0):
            if links[rank].Name not in fixed:
                return rank, [links[rank]]
        return None, []

    def _spin(self, parts, rotation, center):
        """Tourne des composants d'un bloc autour de ``center``."""
        App = self._app()
        turn = App.Placement(App.Vector(), rotation, center)
        for part in {p.Name: p for p in parts}.values():
            part.Placement = turn.multiply(part.Placement)

    def _orient(self, joint, sense, nudge=None):
        """Met les deux repères dans la direction voulue, sans déplacer
        l'élément choisi ; ``nudge`` écarte la pièce d'un point mort."""
        App = self._app()
        frames = self._joint_frames(joint)
        rank, parts = self._mover(joint)
        if frames is None or rank is None:
            return
        center = frames[rank].Base
        axes = self._z_axes(frames)
        source, target = axes[rank], axes[1 - rank] * sense
        if source.dot(target) < -1 + 1e-9:
            # Demi-tour : autour de l'axe X du repère, l'axe reste en place.
            turn = App.Rotation(frames[rank].Rotation.multVec(
                App.Vector(1, 0, 0)), 180)
        else:
            turn = App.Rotation(source, target)
        self._spin(parts, turn, center)
        if nudge is not None:
            self._spin(parts, App.Rotation(App.Vector(*nudge[0]), nudge[1]),
                       center)

    # -- résolution vérifiée ----------------------------------------------

    def _settle_joint(self, held, joint, flip, unmet, before):
        """Résout, et refuse une contrainte qui ne peut pas tenir : pièce
        fixée déplacée, contrainte non respectée ou qui en défait une autre.

        ``unmet`` : les contraintes déjà en défaut avant celle-ci ;
        ``before`` : les positions d'avant."""
        from engine.kernel import KernelError
        doc = self._require_assembly()
        doc.recompute()
        if str(joint.JointType) in ("Distance", "Parallel"):
            # FreeCAD a déjà résolu, d'une position peut-être bloquée. Les
            # autres liaisons, il les oriente lui-même : on garde.
            self._put_back(before)
        aligned = self._is_aligned_kind(joint)
        sense = self._mate_sense(joint) if aligned else None
        if flip and sense is not None:
            sense = -sense
        elif flip:
            self._turn_over(joint)
        start = self._placements()
        problem = None
        for nudge in (None,) + (_NUDGES if sense is not None else ()):
            self._put_back(start)
            if sense is not None:
                self._orient(joint, sense, nudge)
            try:
                self._solve_assembly()
                if self._enter_limits(joint):
                    self._solve_assembly()
            except KernelError as exc:
                problem = exc
                continue
            if any(not link.Placement.isSame(placement, 1e-6)
                   for link, placement in held):
                problem = KernelError(
                    "contrainte refusée : elle déplacerait une pièce fixée")
                continue
            if self._unmet_mates() - unmet - {joint.Name}:
                problem = KernelError(
                    "contrainte refusée : elle en contredit une autre")
                continue
            if joint.Name in self._unmet_mates():
                problem = KernelError(
                    "contrainte refusée : les autres contraintes et les "
                    "pièces fixées l'empêchent")
                continue
            if flip and sense is not None and (
                    self._mate_sense(joint) != sense):
                problem = KernelError(
                    "alignement non retourné : d'autres contraintes "
                    "tiennent déjà les deux pièces")
                continue
            return
        raise problem

    def _turn_over(self, joint):
        """Retourne la pièce libre bout pour bout (tangente à un cylindre)."""
        App = self._app()
        frames = self._joint_frames(joint)
        rank, parts = self._mover(joint)
        if frames is None or rank is None:
            return
        self._spin(parts, App.Rotation(frames[rank].Rotation.multVec(
            App.Vector(1, 0, 0)), 180), frames[rank].Base)

    def _mate_state(self):
        """À prendre avant un déplacement, pour ``_solve_after_move``."""
        joints = [o for o in self._joint_group().Group
                  if hasattr(o, "JointType")]
        return (self._placements(), self._unmet_mates(),
                {o.Name: self._mate_sense(o) for o in joints
                 if self._is_aligned_kind(o)})

    def _solve_after_move(self, state):
        """Résout après un déplacement à la main ; une position d'où le
        solveur ne revient pas est corrigée, sinon refusée."""
        from engine.kernel import KernelError
        before, unmet, senses = state
        doc = self._require_assembly()
        for attempt in range(3):
            try:
                self._solve_assembly()
            except KernelError:
                return  # sur-contraint : la position saisie reste
            lost = self._unmet_mates() - unmet
            if not lost:
                return
            if attempt == 2:
                break
            for name in sorted(lost):
                joint = doc.getObject(name)
                if self._beyond_limits(joint):
                    self._enter_limits(joint)
                elif senses.get(name) is not None:
                    self._orient(joint, senses[name])
        stopped = any(self._beyond_limits(doc.getObject(n)) for n in lost)
        self._put_back(before)
        raise KernelError(
            "déplacement refusé : une butée arrête la pièce" if stopped
            else "déplacement refusé : une contrainte l'empêche")

    # -- suppression ------------------------------------------------------

    def _drop_component_joints(self, link):
        """Les contraintes d'un composant et sa fixation partent avec lui."""
        doc = self._require_assembly()
        for joint in list(self._joint_group().Group):
            if hasattr(joint, "ObjectToGround"):
                mine = joint.ObjectToGround is link
            else:
                mine = hasattr(joint, "JointType") and any(
                    end is link for end, _sub in self._read_joint_ends(joint))
            if mine:
                doc.removeObject(joint.Name)
