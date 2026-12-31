"""Pièce insérée qui suit son fichier.

La géométrie d'une pièce insérée est gardée dans la pièce (elle s'ouvre
seule), avec la date et la taille du fichier lu (``stamp``). Quand le
fichier a changé depuis, l'arbre le dit (``file_state``) et l'application
relit : à l'ouverture et sur « Reconstruire ». Une relecture qui échoue
laisse la pièce comme elle était.

Les fonctions posées sur un corps inséré prennent ses arêtes et ses faces.
Pour qu'elles les retrouvent quand la pièce d'origine change, chaque
élément porte un numéro à lui, gardé d'une lecture à l'autre
(``ELEMENTS_PROP``) et donné à FreeCAD comme nom topologique : l'élément
resté le même, celui qui porte le même nom dans le fichier, ou à défaut le
seul qui lui corresponde (face tournée pareil, arête entre les mêmes
faces), garde son numéro. Un élément disparu n'en laisse aucun : la fonction qui le prenait
le dit, au lieu de passer sans un mot à une arête voisine.
"""

import json

#: Sur la forme d'un corps inséré : son nom dans le fichier et les numéros
#: de ses éléments (JSON).
ELEMENTS_PROP = "FreeSolidSourceElements"

KINDS = (("Face", "Faces"), ("Edge", "Edges"), ("Vertex", "Vertexes"))

#: Au-delà, l'élément qui a bougé ne se cherche plus de proche en proche.
_MAX_PAIRS = 2000


def match_ids(old, new, start, overlaps=None):
    """Numéros des éléments ``new`` d'après ceux de ``old``.

    ``old`` : ``[(numéro, clés)]`` ; ``new`` : ``[clés]``. Les clés vont
    de la plus sûre à la moins sûre, None quand on ne sait pas ; une clé
    ne décide que si elle désigne un seul élément de chaque côté.
    ``overlaps(i, j)`` compare de près le i-ième ancien et le j-ième
    nouveau, avant la dernière clé. ``start`` : premier numéro libre.
    Retour : ``(numéros, prochain numéro libre)``."""
    ids = [None] * len(new)
    free = set(range(len(old)))

    def take(i, j):
        ids[j] = old[i][0]
        free.discard(i)

    def settle(rank):
        left, right = {}, {}
        for i in sorted(free):
            left.setdefault(old[i][1][rank], []).append(i)
        for j, keys in enumerate(new):
            if ids[j] is None:
                right.setdefault(keys[rank], []).append(j)
        for key, js in right.items():
            found = left.get(key, ())
            if key is not None and len(js) == 1 and len(found) == 1:
                take(found[0], js[0])

    def near():
        lost = [j for j, value in enumerate(ids) if value is None]
        if overlaps is None or len(lost) * len(free) > _MAX_PAIRS:
            return
        pairs = [(i, j) for i in sorted(free) for j in lost
                 if overlaps(i, j)]
        for i, j in pairs:
            if (sum(1 for p in pairs if p[0] == i) == 1
                    and sum(1 for p in pairs if p[1] == j) == 1):
                take(i, j)

    ranks = len(new[0]) if new else 0
    for rank in range(ranks):
        if rank == ranks - 1:
            near()
        settle(rank)
    for j, value in enumerate(ids):
        if value is None:
            ids[j] = start
            start += 1
    return ids, start


def _nature(element):
    """Le genre de courbe ou de surface d'un élément."""
    for attribute in ("Surface", "Curve"):
        try:
            return getattr(element, attribute).TypeId
        except Exception:  # noqa: BLE001 — sommet, arête dégénérée
            continue
    return ""


def _mark(element):
    """Le repère géométrique d'un élément : position et taille."""
    if element.ShapeType == "Vertex":
        point, size = element.Point, 0
    else:
        point = element.CenterOfMass
        size = element.Area if element.ShapeType == "Face" else element.Length
    return (_nature(element),) + tuple(
        round(v, 4) + 0.0 for v in (*point, size))


def _facing(face):
    """Vers où regarde une face plane, None pour les autres."""
    if _nature(face) != "Part::GeomPlane":
        return None
    u0, u1, v0, v1 = face.ParameterRange
    normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
    return tuple(round(v, 4) + 0.0 for v in normal)


def _around(shape, many, face_ids):
    """Pour chaque élément ``many`` de ``shape`` : les numéros des faces
    qui s'y touchent, None s'il n'y en a pas deux."""
    where = {}
    for i, element in enumerate(getattr(shape, many)):
        where.setdefault(element.hashCode(), i)
    around = [set() for _ in getattr(shape, many)]
    for face, number in zip(shape.Faces, face_ids):
        for element in getattr(face, many):
            i = where.get(element.hashCode())
            if i is not None:
                around[i].add(number)
    return [tuple(sorted(a)) if len(a) > 1 else None for a in around]


def shape_marks(shape):
    """Tout ce qui se voit d'une forme, pour dire si elle a changé."""
    return [sorted(_mark(e) for e in getattr(shape, many))
            for _, many in KINDS]


def source_names(shape):
    """Noms des éléments dans leur fichier : ``{genre: [nom ou None]}``.
    FreeCAD 1.x les renumérote à chaque cote : ils n'y disent rien."""
    import FreeCAD as App
    reverse = {} if App.Version()[0] == "1" else shape.ElementReverseMap
    out = {}
    for kind, many in KINDS:
        names = [reverse.get("{}{}".format(kind, i + 1))
                 for i in range(len(getattr(shape, many)))]
        out[kind] = [n if isinstance(n, str) else (n[0] if n else None)
                     for n in names]
    return out


class InsertFollowMixin:
    """Lire, comparer et reposer les corps d'une pièce insérée."""

    #: {(document, fonction, fichier): date} des fichiers relus sans
    #: différence : ils ne sont pas à relire, et la pièce reste intacte.
    _inserted_same = None

    # ---------- état ----------

    @staticmethod
    def _file_stamp(path):
        import os
        stat = os.stat(path)
        return [stat.st_mtime_ns, stat.st_size]

    def _inserted_state(self, host, spec):
        """``ok`` | ``changed`` (le fichier a changé depuis la lecture) |
        ``missing`` | ``locked`` (ne suit plus son fichier)."""
        from engine.kernel import KernelError
        if spec.get("follow") is False:
            return "locked"
        try:
            path = self._inserted_path(spec)
            stamp = self._file_stamp(path)
        except (KernelError, OSError):
            return "missing"
        known = (self._inserted_same or {}).get(
            (self._doc.Name, host.Name, path))
        return "ok" if stamp in (spec.get("stamp"), known) else "changed"

    def inserted_parts_check(self):
        """Les pièces insérées dont le fichier a changé, manque ou ne se
        lit pas : ``{"parts": [{name, label, file, state, error?}]}``.
        ``changed`` : ses corps sont vraiment différents, fichier relu. Une
        pièce désactivée ou sous la barre attend."""
        import ntpath
        from engine.kernel import KernelError
        self._require_doc()
        found = []
        if self._assembly:
            return {"parts": found}
        for host in self._body_op_hosts():
            spec = self._body_op_spec(host)
            if (spec is None or spec["op"] != "insert"
                    or self._is_disabled(host)
                    or self._is_rolled_back(host)):
                continue
            state = self._inserted_state(host, spec)
            if state not in ("changed", "missing"):
                continue
            row = {"name": host.Name, "label": host.Label,
                   "file": ntpath.basename(spec["path"]), "state": state}
            if state == "changed":
                try:
                    path = self._inserted_path(spec)
                    stamp = self._file_stamp(path)
                    if self._inserted_unchanged(host, spec):
                        self._inserted_same = self._inserted_same or {}
                        self._inserted_same[
                            (self._doc.Name, host.Name, path)] = stamp
                        continue
                except (KernelError, OSError) as exc:
                    row.update(state="unreadable", error=str(exc))
            found.append(row)
        return {"parts": found}

    def _inserted_unchanged(self, host, spec):
        """Le fichier donne-t-il les corps déjà posés ?"""
        read = self._inserted_bodies(spec, self._inserted_path(spec))
        born = self._body_pattern_copies(host)
        keys, doomed = self._inserted_keys(born, read)
        if doomed or any(key not in born for key in keys):
            return False
        matrix = self._inserted_matrix(spec)
        return all(
            shape_marks(self._born_shape(born[key]).Shape)
            == shape_marks(one["shape"].transformed(matrix, True))
            for key, one in zip(keys, read))

    def update_inserted_part(self, feature):
        """Relit le fichier d'une pièce insérée. Un refus la laisse comme
        elle était ; ce qui demanderait confirmation est refusé, « Relire
        le fichier » de son panneau pose la question."""
        from engine.kernel import KernelError, NeedsConfirm
        host = self._require_doc().getObject(str(feature))
        spec = self._body_op_spec(host) if host is not None else None
        if spec is None or spec["op"] != "insert":
            raise KernelError("fonction inconnue : {}".format(feature))
        if self._is_disabled(host) or self._is_rolled_back(host):
            raise KernelError(
                "{} est reculé ou désactivé".format(host.Label))
        try:
            return self._set_body_op_params(host, {"reload": True})
        except NeedsConfirm as exc:
            raise KernelError(str(exc)) from None

    # ---------- corps ----------

    def _inserted_bodies(self, spec, path):
        """Les corps du fichier que prend une pièce insérée : tous, ou le
        seul que nomme ``only``."""
        from engine.kernel import KernelError
        read = self._read_part_bodies(path)
        only = spec.get("only")
        if not only:
            return read
        read = [one for one in read if one["name"] == only]
        if not read:
            raise KernelError(
                "le corps suivi n'est plus dans {}".format(path))
        return read

    @staticmethod
    def _inserted_matrix(spec, sign=1):
        import FreeCAD as App
        matrix = App.Matrix()
        matrix.move(App.Vector(*[sign * spec[k] for k in "xyz"]))
        return matrix

    def _inserted_record(self, body):
        """Ce qu'on a retenu d'un corps inséré, ``{}`` si rien."""
        try:
            return json.loads(
                getattr(self._born_shape(body), ELEMENTS_PROP, "") or "{}")
        except ValueError:
            return {}

    def _inserted_keys(self, born, read):
        """Quel corps du fichier va dans quel corps de la pièce : par son
        nom dans le fichier, sinon par son rang.
        Retour : ``(repères de read, repères qui n'ont plus de corps)``."""
        named = {}
        for key, body in born.items():
            name = self._inserted_record(body).get("body")
            if name:
                named[name] = key
        taken = {named[one["name"]] for one in read if one["name"] in named}
        spare = [k for k in born if k not in taken
                 and k not in named.values()]
        number = max([int(k[1]) for k in born] or [0])
        # Un seul corps de chaque côté : le même, sous un autre nom.
        if len(born) == len(read) == 1:
            return list(born), []
        keys = []
        for one in read:
            key = named.get(one["name"])
            if key is None and spare:
                key = spare.pop(0)
            if key is None:
                number += 1
                key = ("file", str(number))
            keys.append(key)
        return keys, [k for k in born if k not in keys]

    def _sync_inserted(self, host, spec, moved, renamed):
        """Pose les corps du fichier : ceux qu'on connaît changent de forme
        sur place, les autres naissent, ceux qui n'y sont plus partent.
        ``moved`` : les réglages d'avant (None à la création) ;
        ``renamed`` : un autre fichier, ses noms ne veulent rien dire."""
        path = self._inserted_path(spec)
        stamp = self._file_stamp(path)
        read = self._inserted_bodies(spec, path)
        born = self._body_pattern_copies(host)
        keys, doomed = self._inserted_keys(born, read)
        self._confirm_dropped_copies(host, [born[k] for k in doomed])
        for key in doomed:
            self._remove_body_copy(born[key])
        matrix = self._inserted_matrix(spec)
        for number, (key, one) in enumerate(zip(keys, read), start=1):
            shape = one["shape"]
            body = born.get(key)
            if body is None:
                body = self._add_born_body(host, key, number, shape,
                                           one["label"], one["looks"])
                record = {}
            else:
                record = self._inserted_record(body)
            before = (self._born_shape(body).Shape.transformed(
                self._inserted_matrix(moved, -1), True)
                if record and moved else None)
            if renamed:
                record.pop("names", None)
            self._pose_inserted(body, shape.transformed(matrix, True),
                                self._renumbered(one, record, before))
        spec["stamp"] = stamp
        self._store_body_op(host, spec)
        return True

    @staticmethod
    def _renumbered(one, record, before):
        """Ce qu'on retient du corps ``one`` du fichier, ses éléments
        numérotés d'après ``record`` et ``before``, la forme d'avant."""
        from engine.pickrepair import same_edge, same_face
        shape = one["shape"]
        out = {"body": one["name"], "names": one["names"], "ids": {},
               "next": record.get("next", 1)}
        for kind, many in KINDS:
            news = list(getattr(shape, many))
            olds = list(getattr(before, many)) if before is not None else []
            ids = (record.get("ids") or {}).get(kind) or []
            if len(ids) != len(olds):
                olds, ids = [], []
            names = (record.get("names") or {}).get(kind) or [None] * len(ids)
            same = {"Face": same_face, "Edge": same_edge}.get(kind)
            if kind == "Face":
                last = ([_facing(e) for e in olds], [_facing(e) for e in news])
            else:
                last = tuple(
                    _around(whole, many, faces) if faces else [None] * n
                    for whole, faces, n in (
                        (before, (record.get("ids") or {}).get("Face")
                         if olds else None, len(olds)),
                        (shape, out["ids"]["Face"], len(news))))

            def overlaps(i, j, olds=olds, news=news, same=same):
                try:
                    return (_nature(olds[i]) == _nature(news[j])
                            and same(olds[i], news[j]))
                except Exception:  # noqa: BLE001 — incomparables
                    return False

            def keys(element, name, rest):
                return (_mark(element),
                        (name, _nature(element)) if name else None, rest)

            out["ids"][kind], out["next"] = match_ids(
                [(ids[i], keys(e, names[i], last[0][i]))
                 for i, e in enumerate(olds)],
                [keys(e, one["names"][kind][j], last[1][j])
                 for j, e in enumerate(news)],
                out["next"], overlaps if same else None)
        return out

    def _pose_inserted(self, body, shape, record):
        """Pose ``shape`` comme base de ``body``, ses éléments nommés par
        leurs numéros."""
        from engine.bodyops import _plain
        frozen = self._born_shape(body)
        shape = _plain(shape)
        shape.ElementMap = {
            "FS{}{}".format(kind[0], number): "{}{}".format(kind, i + 1)
            for kind, _ in KINDS
            for i, number in enumerate(record["ids"][kind])}
        frozen.Shape = shape
        self._stamp_text(frozen, ELEMENTS_PROP, json.dumps(record))

    def _shift_inserted(self, born, spec, before):
        """Redépose une pièce insérée sans relire son fichier."""
        if before is None or all(spec[k] == before[k] for k in "xyz"):
            return False
        back = self._inserted_matrix(before, -1)
        matrix = self._inserted_matrix(spec)
        for body in born.values():
            frozen = self._born_shape(body)
            shape = frozen.Shape.transformed(back, True).transformed(
                matrix, True)
            record = self._inserted_record(body)
            if record:
                self._pose_inserted(body, shape, record)
            else:
                frozen.Shape = shape
        return True

    def _inserted_snapshot(self, host):
        """Les formes d'une pièce insérée, pour les rendre après un refus."""
        return [(self._born_shape(body), self._born_shape(body).Shape,
                 getattr(self._born_shape(body), ELEMENTS_PROP, None))
                for body in self._body_pattern_copies(host).values()]

    def _restore_inserted(self, snapshot):
        doc = self._require_doc()
        for frozen, shape, record in snapshot:
            if frozen not in doc.Objects:
                continue  # parti avec son corps : la transaction le rend
            frozen.Shape = shape
            if record is not None:
                setattr(frozen, ELEMENTS_PROP, record)
