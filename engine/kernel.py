"""The FreeCAD-headless side of the protocol.

One ``Kernel`` instance owns one document. FreeCAD is imported inside
methods (the module stays importable in CI), and every error surfaces
through ``engine.guard.failure_message`` when a translation exists — the
web UI gets a designer-facing explanation, with the raw text kept
in parentheses when it still helps diagnosis.

Untested-against-FreeCAD code is assumed guilty until the ``selftest`` op
has run on a real install.
"""

import json
import os
import re
import sys

# Make the repo root importable when freecadcmd runs this file from anywhere.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from engine import fonts                          # noqa: E402
from engine.guard import (                       # noqa: E402
    failure_message, friendly_error, shell_too_thick_message,
)
from engine.nodegraph import (  # noqa: E402
    GraphError, classify_shape_instructions, evaluate_instances,
    graph_surface_kind, mixed_output_message, migrate_graph, output_nature,
)
from engine.platform import (                    # noqa: E402
    FREECAD, allow_from_environ, freesolid_version, version_status,
)
from engine.ops import PREVIEWABLE, TRANSACTIONAL  # noqa: E402
from engine.plugins import PluginError           # noqa: E402
from engine.protocol import dangling_deps, visible_dep_subs, visible_deps  # noqa: E402
from engine.scriptnode import evaluate as evaluate_graph  # noqa: E402
from engine.i18n import label as _label_in       # noqa: E402
from engine.i18n import translate as _translate  # noqa: E402
from engine.revolvesides import (                 # noqa: E402
    FACE_AT_START, stops_at_face)
from engine.vocab import label_for_type          # noqa: E402


from engine.drawing import DrawingMixin
from engine.selftest import SelftestMixin
from engine.text import TextMixin
from engine.assembly import AssemblyMixin
from engine.componentpattern import ComponentPatternMixin
from engine.jointdrive import JointDriveMixin
from engine.mates import MatesMixin
from engine.opencomponent import OpenComponentMixin
from engine.recovery import RecoveryMixin
from engine.extensions import ExtensionsMixin
from engine.savebodies import SaveBodiesMixin
from engine.partbodies import PartBodiesMixin
from engine.surfacefeat import SurfaceMixin
from engine.graphfeat import GraphMixin
from engine.files import FilesMixin
from engine.driven import DrivenMixin
from engine.drivencreation import DrivenCreationMixin, has_equations
from engine.equations import EquationsMixin
from engine.sketch import SketchMixin
from engine.sketchdraw import SketchDrawMixin
from engine.sketchedit import SketchEditMixin
from engine.sketchref import SketchRefMixin
from engine.sketchmore import SketchMoreMixin
from engine.sketchshare import SketchShareMixin
from engine.sketchzones import SketchZonesMixin
from engine.sketchlayers import SketchLayersMixin
from engine.docprops import DocPropsMixin
from engine.vertexchamfer import VertexChamferMixin
from engine.multifillet import MultiFilletMixin
from engine.multishell import MultiShellMixin
from engine.rib import RibMixin
from engine.wrap import WrapMixin
from engine.pickrepair import PickRepairMixin
from engine.curvepattern import CurvePatternMixin
from engine.fillpattern import FillPatternMixin
from engine.sketchpattern import SketchPatternMixin
from engine.selectchain import SelectChainMixin
from engine.materials import MaterialsMixin
from engine.refgeom import REFERENCE_TYPES, RefGeomMixin
from engine.refplanes import RefPlaneMixin
from engine.extrudeends import ExtrudeEndsMixin
from engine.extrudeaxis import ExtrudeAxisMixin
from engine.clipboard import ClipboardMixin
from engine.templates import TemplatesMixin
from engine.treeorg import TreeOrgMixin
from engine.directedit import DirectEditMixin
from engine.configs import ConfigsMixin
from engine.splineedit import SplineEditMixin
from engine.sketch3d import Sketch3dMixin
from engine.solids import SolidsMixin
from engine.holestandard import HoleStandardMixin
from engine.threadlines import ThreadLinesMixin
from engine.bodyfuse import BodyFuseMixin
from engine.bodyscope import BodyScopeMixin
from engine.bodyops import BODYOP_OF, BODYOP_PROP, BodyOpsMixin
from engine.bodymirror import BodyMirrorMixin
from engine.moveface import MoveFaceMixin
from engine.roundface import FullRoundMixin
from engine.bodypattern import BodyPatternMixin
from engine.loftends import LoftEndsMixin
from engine.loftguides import LoftGuidesMixin
from engine.lostmatter import LOST_MATTER, LostMatterMixin
from engine.dresscopies import DressCopiesMixin
from engine.sweepshape import SweepShapeMixin
from engine.skipinstances import SkipInstancesMixin
from engine.repeatpattern import RepeatPatternMixin
from engine.bodysolids import BodySolidsMixin
from engine.removebodies import RemoveBodiesMixin
from engine.tree import TreeMixin


class KernelError(Exception):
    """Operation failed; message is designer-facing when translatable."""


class NeedsConfirm(KernelError):
    """Refus qu'une confirmation lève. Le client pose ``question`` ; sur
    « Oui », il renvoie la même requête avec ``confirmed``, que
    ``dispatch`` passe au noyau (``Kernel._confirmed``). Le message dit
    ce qui n'a pas changé, si on répond « Non »."""

    def __init__(self, message, question):
        super().__init__(message)
        self.question = question


_BODY_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def parse_body_color(color):
    """Valide une couleur d'affichage.

    ``None`` / ``""`` reviennent au défaut. Sinon ``#rrggbb``.
    """
    if color is None or color == "":
        return ""
    if not isinstance(color, str) or _BODY_COLOR_RE.fullmatch(color) is None:
        raise KernelError(
            "couleur invalide « {} » — attendu #rrggbb".format(color))
    return color


#: Seuil « face orientée vers le haut » : ``normal.z`` au-delà duquel
#: une face est candidate au sommet. Lu par ``Kernel._top_face_id`` et
#: par la garde d'attache de ``engine.replay`` — une seule valeur, sinon
#: la garde cesse de décrire le choix qu'elle est censée vérifier.
UPWARD_Z = 0.5


_NEUTRAL_PLANES = frozenset({"XY", "XZ", "YZ"})


def parse_neutral_plane(neutral="XY"):
    """Valide le plan neutre d'une dépouille (XY / XZ / YZ)."""
    key = str(neutral).upper()
    if key not in _NEUTRAL_PLANES:
        raise KernelError("plan neutre inconnu : {}".format(neutral))
    return key


def resolve_pattern_originals(names, catalog):
    """Valide la liste ``features`` d'une répétition / symétrie.

    *names* : noms demandés, dans l'ordre. *catalog* : ``{nom: {in_body,
    is_addsub, label}}``. Retour : noms uniques, ordre conservé.

    Fonction pure — le catalogue est fourni par l'appelant (le kernel
    le construit depuis le corps actif ; les tests unitaires le fabriquent).
    """
    if not isinstance(names, (list, tuple)):
        raise KernelError("features doit être une liste de noms")
    if len(names) == 0:
        raise KernelError("aucune fonction à répéter — la liste features "
                          "est vide")
    ordered = []
    seen = set()
    for raw in names:
        if not isinstance(raw, str) or not raw.strip():
            raise KernelError("fonction inconnue : {}".format(raw))
        name = raw.strip()
        entry = catalog.get(name)
        if entry is None:
            raise KernelError("fonction inconnue : {}".format(name))
        label = entry.get("label") or name
        if not entry.get("in_body"):
            raise KernelError(
                "{} n'appartient pas au corps actif".format(label))
        if not entry.get("is_addsub"):
            raise KernelError(
                "{} n'est pas une fonction additive ou soustractive — "
                "une répétition porte sur un bossage, un enlèvement "
                "de matière ou une autre répétition".format(label))
        if name in seen:
            continue
        seen.add(name)
        ordered.append(name)
    return ordered


#: Lignes hors chaîne PartDesign — flag ``FreeSolidRolledBack``.
_ROLLBACK_ROLES = frozenset({"sketch", "surface", "remove", "reference"})

#: Propriété custom persistée dans le .FCStd (source de vérité du recul).
_ROLLED_BACK_PROP = "FreeSolidRolledBack"


def rollback_plan(history, target_name=None):
    """Calcule les flags de recul et le Tip à partir des lignes d'historique.

    *history* : séquence de dicts ``{name, order, role}`` déjà triée par
    ``order``, avec ``role`` ∈ ``{"feature", "sketch", "surface",
    "absorbed", "pattern", "remove", "reference"}``. ``absorbed`` : l'esquisse rangée
    sous sa fonction — la barre peut se poser juste après elle, elle ne
    prend pas de flag. ``pattern`` : un réseau de corps, ni flag ni Tip ;
    la base de chaque copie est une ligne ``feature`` à son rang.
    ``remove`` : une suppression de corps, qui prend un flag comme une
    surface ; ses étapes cachées sont des lignes ``feature`` à son rang.
    ``reference`` : un plan, un axe, un point ou un repère, qui prend un
    flag comme une esquisse libre.
    *target_name* : dernière ligne visible, ou ``None`` (barre en tête).

    Retour : ``(flags, tip)`` — ``flags`` mappe chaque nom d'une ligne à
    flag (esquisse, surface, suppression, référence) vers un booléen reculé ; ``tip`` est le nom de la dernière fonction
    volumique visible, ou ``None``.
    """
    if target_name is None:
        flags = {row["name"]: True
                 for row in history
                 if row["role"] in _ROLLBACK_ROLES}
        return flags, None
    target_order = None
    for row in history:
        if row["name"] == target_name:
            target_order = row["order"]
            break
    if target_order is None:
        raise KernelError(
            "« {} » n'est pas une ligne d'historique — la barre de "
            "retour se pose sur une fonction, une esquisse libre, une "
            "surface ou une référence".format(target_name))
    flags = {}
    tip = None
    for row in history:
        if row["role"] in _ROLLBACK_ROLES:
            flags[row["name"]] = row["order"] > target_order
        elif row["role"] == "feature" and row["order"] <= target_order:
            tip = row["name"]
    return flags, tip


def rollback_tips(history, target_name=None):
    """``rollback_plan`` pour toute la pièce : un Tip par corps.

    Chaque ligne ``feature`` porte ``body``, le nom de son corps. Retour :
    ``(flags, tips)`` — ``tips`` mappe chaque corps qui a des fonctions
    vers sa dernière fonction au-dessus de la barre, ou ``None``.
    """
    flags, _ = rollback_plan(history, target_name)
    features = [row for row in history if row["role"] == "feature"]
    tips = {row["body"]: None for row in features}
    if target_name is not None:
        target_order = next(row["order"] for row in history
                            if row["name"] == target_name)
        for row in features:
            if row["order"] <= target_order:
                tips[row["body"]] = row["name"]
    return flags, tips


def _explain(exc) -> str:
    text = str(exc)
    return friendly_error(text) or text


def weighted_center_of_mass(contributions):
    """Centre de gravité pondéré — contributions ``(masse, (x, y, z))``.

    Fonction pure (sans FreeCAD) pour les solides d'un compound.
    """
    total = 0.0
    cx = cy = cz = 0.0
    for weight, (x, y, z) in contributions:
        weight = float(weight)
        if weight <= 0:
            continue
        total += weight
        cx += float(x) * weight
        cy += float(y) * weight
        cz += float(z) * weight
    if total <= 0:
        return None
    return cx / total, cy / total, cz / total


def _shape_center_of_mass(shape):
    """Centre de gravité d'une forme — les compounds n'ont pas toujours l'attribut."""
    try:
        com = shape.CenterOfMass
        return float(com.x), float(com.y), float(com.z)
    except AttributeError:
        contributions = []
        for solid in shape.Solids:
            volume = float(solid.Volume)
            if volume <= 0:
                continue
            c = solid.CenterOfMass
            contributions.append((volume, (c.x, c.y, c.z)))
        com = weighted_center_of_mass(contributions)
        if com is None:
            raise KernelError("pas de solide à évaluer")
        return com


def selftest_summary(report):
    """Récapitulatif des indicateurs booléens top-niveau d'un rapport.

    Les valeurs non booléennes (étapes, entiers, dicts imbriqués) sont
    ignorées. Retour : ``verifications``, ``ok``, ``echecs`` (noms faux).
    Fonction pure — pas d'import FreeCAD.
    """
    if not isinstance(report, dict):
        report = {}
    echecs = []
    ok = 0
    verifications = 0
    for name, value in report.items():
        if not isinstance(value, bool):
            continue
        verifications += 1
        if value:
            ok += 1
        else:
            echecs.append(name)
    return {
        "verifications": verifications,
        "ok": ok,
        "echecs": echecs,
    }


def parse_user_number(text):
    """« 6,5 » est un nombre (virgule décimale française), pas une équation.

    Retour : float, ou None si le texte n'est pas un nombre — l'appelant
    tente alors le chemin expression. Fonction pure, sans FreeCAD.
    """
    try:
        return float(str(text).strip().replace(",", "."))
    except ValueError:
        return None


def _format_mm(value):
    """Cote affichée : virgule française, zéros inutiles retirés."""
    text = "{:.6f}".format(float(value)).rstrip("0").rstrip(".")
    return text.replace(".", ",") or "0"


class Kernel(MultiShellMixin, MultiFilletMixin, SketchShareMixin, TreeMixin, SolidsMixin, HoleStandardMixin, ThreadLinesMixin, BodyFuseMixin, BodyScopeMixin, BodyPatternMixin, BodyMirrorMixin, MoveFaceMixin, FullRoundMixin, SkipInstancesMixin, RepeatPatternMixin, LoftEndsMixin, LoftGuidesMixin, SweepShapeMixin, LostMatterMixin, DressCopiesMixin, BodyOpsMixin, SaveBodiesMixin, BodySolidsMixin, RemoveBodiesMixin, SketchMixin, SketchDrawMixin, SketchEditMixin, SketchRefMixin, SketchMoreMixin, SketchZonesMixin, SketchLayersMixin, DocPropsMixin, VertexChamferMixin, RibMixin, WrapMixin, PickRepairMixin, SketchPatternMixin, CurvePatternMixin, FillPatternMixin, SelectChainMixin, MaterialsMixin, RefGeomMixin, RefPlaneMixin, ExtrudeEndsMixin, ExtrudeAxisMixin, ClipboardMixin, TemplatesMixin, TreeOrgMixin, DirectEditMixin, ConfigsMixin, SplineEditMixin, Sketch3dMixin, DrivenMixin, DrivenCreationMixin, EquationsMixin, FilesMixin, GraphMixin, SurfaceMixin, AssemblyMixin, ComponentPatternMixin, MatesMixin, JointDriveMixin, OpenComponentMixin, RecoveryMixin, ExtensionsMixin, PartBodiesMixin, TextMixin, DrawingMixin, SelftestMixin):
    """Owns one FreeCAD document and executes protocol operations."""

    def __init__(self):
        self._doc = None
        self._body = None
        self._assembly = False  # le document courant est un assemblage
        self._provisional = None  # son fichier, tant qu'il n'est pas enregistré
        # L'assemblage d'où la pièce courante a été ouverte (opencomponent.py).
        self._parked = None
        # Modifié depuis le dernier « nouveau / ouvrir / enregistrer » :
        # le client demande confirmation avant de l'abandonner.
        self._modified = False
        # Compte des changements : la copie de secours est-elle à jour ?
        self._changes = 0
        # Langue de l'interface (posée par le serveur à chaque requête) :
        # les libellés que le noyau écrit dans le document la suivent.
        self.lang = "fr"
        # Consentement Python : ce document, cette session. Jamais le .FCStd.
        self._scripts_authorized = False
        # Esquisse ouverte : de quoi l'annuler (sketch_cancel), et son
        # numéro, que portent ses transactions (Ctrl+Z dans l'esquisse).
        self._sketch_session = None
        self._sketch_serial = 0
        # L'esquisse d'avant un glisser (sketch_move), pour que le lâcher
        # en fasse un seul pas d'annulation (sketch_drop).
        self._drag_from = None
        # Ctrl+Y : le corps actif d'après chaque op défaite, rangé depuis
        # le bas de la pile de FreeCAD (``_keep_bodies_after``).
        self._redo_bodies = []
        # Réédition au rang d'une fonction : où la barre était avant
        # (``rank_view``), None hors de cette vue.
        self._rank_view = None
        # Corps actif que la barre de retour a quitté, et celui qui le
        # remplace (``_leave_unborn_body``).
        self._unborn_body = None
        # Vrai le temps d'une requête confirmée (``NeedsConfirm``).
        self._confirmed = False
        self._reset_face_match()
        # Callback d'avancement (phase, fait, total) — posé par le
        # transport, jamais importé d'ici. Absent = no-op.
        self._progress = None
        from engine.plugins import default_registry
        self._plugins = default_registry()
        # État par plugin, pour ce document. Remis à zéro ici et à
        # la fermeture — les deux seuls points du cycle de vie.
        self._plugins.reset_state()

    def _report_progress(self, phase, fait=0, total=0):
        """Nourrit l'état d'avancement, la phase dans la langue de
        l'interface. Aucun appel FreeCAD."""
        callback = self._progress
        if not callable(callback):
            return
        try:
            callback(_translate(phase, self.lang), fait, total)
        except Exception:
            pass

    # -- helpers ---------------------------------------------------------

    def _app(self):
        import FreeCAD as App
        return App

    def _user_path(self, path, extensions, must_exist=False):
        """Jail des chemins client — voir ``protocol.resolve_user_path``."""
        from . import protocol
        try:
            return protocol.resolve_user_path(
                path, extensions, must_exist=must_exist)
        except protocol.ProtocolError as exc:
            raise KernelError(str(exc))

    def _user_expression(self, text):
        """Allowlist d'expressions client — voir ``protocol.validate_expression``."""
        from . import protocol
        try:
            return protocol.validate_expression(text)
        except protocol.ProtocolError as exc:
            raise KernelError(str(exc))

    def _require_doc(self):
        if self._doc is None:
            raise KernelError(
                "aucune pièce ouverte — commencez par new_part")
        return self._doc

    def _require_body(self):
        doc = self._require_doc()
        name = _active_body_name(self)
        if self._body is not None and (not name
                                       or doc.getObject(name) is None):
            # Le corps actif a été retiré (Ctrl+Y d'une suppression qui
            # l'emporte) : on revient à celui du dernier objet.
            self._body = self._body_of_newest()
        if self._body is None:
            raise KernelError("aucun corps — commencez par new_part")
        return self._body

    def _body_of_newest(self):
        owners = {}
        for obj in self._require_doc().Objects:
            if (obj.TypeId == "PartDesign::Body"
                    and not self._is_internal_tool(obj)):
                for child in obj.Group:
                    owners[child.Name] = obj
        for obj in reversed(self._require_doc().Objects):
            if obj.Name in owners:
                return owners[obj.Name]
        return next((o for o in self._require_doc().Objects
                     if o.TypeId == "PartDesign::Body"
                     and not self._is_internal_tool(o)), None)

    # Ce que l'arbre numérote comme les modeleurs courants : Esquisse1,
    # Extrusion2, Plan3… Le corps (« Pièce ») et les objets cachés, non.
    _NUMBERED_SKIP = frozenset({
        "PartDesign::Body", "PartDesign::FeatureBase",
        "PartDesign::ShapeBinder", "PartDesign::SubShapeBinder",
    })

    @staticmethod
    def _object_key(obj):
        """Identifiant unique dans le document (``ID``), sinon le nom."""
        return getattr(obj, "ID", None) or obj.Name

    def _number_new_labels(self, doc):
        """Esquisse1, Esquisse2… plutôt qu'« Esquisse », « Esquisse001 » :
        un objet neuf de l'arbre prend le premier numéro libre de son nom.
        Dans la transaction de l'opération : Ctrl+Z le défait avec elle."""
        seen = self.__dict__.setdefault("_label_seen", {})
        known = seen.get(doc.Name)
        if known is None:
            seen[doc.Name] = {self._object_key(o) for o in doc.Objects}
            return
        # Par identifiant, pas par nom : après Ctrl+Z, la fonction suivante
        # reprend le nom interne de la défaite, elle est pourtant neuve.
        fresh = [o for o in doc.Objects if self._object_key(o) not in known]
        known.update(self._object_key(o) for o in fresh)
        labels = None
        for obj in fresh:
            type_id = getattr(obj, "TypeId", "")
            if not (type_id == "Sketcher::SketchObject"
                    or type_id.startswith("PartDesign::")
                    or (self._body_op_spec(obj) or {"op": "insert"})["op"]
                    != "insert"):
                continue
            if (type_id in self._NUMBERED_SKIP or self._is_internal_tool(obj)
                    or getattr(obj, BODYOP_OF, "")):
                continue
            match = re.fullmatch(r"(.*?[^\d\s])(\d{3})?", obj.Label or "")
            if not match or " — " in obj.Label:
                continue
            if labels is None:
                labels = [o.Label for o in doc.Objects]
            obj.Label = self._numbered(match.group(1), labels)
            labels.append(obj.Label)

    def _numbered(self, base, labels=None):
        """``base`` suivi de son premier numéro libre, comme les autres
        fonctions de l'arbre : « Symétrie de corps1 »."""
        if labels is None:
            labels = [o.Label for o in self._require_doc().Objects]
        taken = [int(m.group(1)) for m in (
            re.fullmatch(re.escape(base) + r"(\d+)", label)
            for label in labels) if m]
        return "{}{}".format(base, max(taken, default=0) + 1)

    def _recompute(self, moving_bar=False):
        """Reconstruit, et refuse une fonction en erreur.

        Une fonction sous la barre de retour n'est pas dans la pièce
        affichée : remontée, la barre peut lui ôter ce dont elle dépend
        dans un autre corps (« jusqu'au corps »). ``moving_bar`` l'admet.
        Ensuite, seules celles qui étaient déjà en erreur le restent sans
        refus : une opération n'en casse pas une de plus.
        """
        doc = self._require_doc()
        waiting = set() if moving_bar else self._broken_below_bar()
        self._number_new_labels(doc)
        self._sync_revolution_axes()
        self._sync_bar_booleans()
        doc.recompute()
        self._repair_all_picks()
        for _ in range(4):
            self._follow_features(doc)
            if not self._drive():
                break
        if not self._assembly:
            self._report_progress("Reconstruction de l'arbre")
            self._plugins.run_after_recompute(self)
            doc.recompute()
            self._check_face_stops()
            self._check_lost_matter()
        for name, text in self._driven_failures.items():
            self._frozen_failures.setdefault(name, text)
        broken = [o for o in doc.Objects
                  if ("Invalid" in (o.State or ()) or self._frozen_failed(o))
                  and not self._is_internal_tool(o)
                  and not self._emptied_by_suppression(o)
                  and not self._plugins.run_tolerates_invalid(self, o)]
        if broken and (moving_bar or waiting):
            rolled = self._rolled_names()
            waiting = rolled if moving_bar else waiting & rolled
            for body in self._history_bodies():
                # FreeCAD saute un corps dont une fonction est en erreur,
                # même sous sa pointe : il montrerait sa matière d'avant.
                if any(o.Name in waiting and o in broken for o in body.Group):
                    body.recompute()
            broken = [o for o in broken if o.Name not in waiting]
        if self._driving:
            # Une équation se pose en cours de route : les autres fonctions
            # n'ont peut-être pas encore pris la leur, la reconstruction
            # qui l'a demandée les jugera à la fin.
            settled = not broken
            broken = [o for o in broken if o.Name == self._driving]
            if not broken and not settled:
                return
        if broken:
            raise KernelError(" ; ".join(
                self._broken_message(obj) for obj in broken))
        self._note_picks()

    def _follow_features(self, doc):
        """Les formes figées (suppression de face), les copies d'un réseau
        de corps, les outils des corps concernés suivent les fonctions
        d'avant, une passe par niveau d'imbrication."""
        self._frozen_failures = {}
        turned = set()
        for _ in range(8):
            changed = self._refresh_loft_sense(turned)
            changed = self._refresh_edge_axes() or changed
            changed = self._refresh_zones() or changed
            changed = self._refresh_extrude_axes() or changed
            changed = self._refresh_circle_offsets() or changed
            changed = self._refresh_face_offsets() or changed
            changed = self._refresh_tangent_points() or changed
            changed = self._refresh_body_arrivals() or changed
            changed = self._refresh_frozen_shapes() or changed
            changed = self._refresh_repeat_tools() or changed
            changed = self._refresh_loft_guides() or changed
            changed = self._refresh_sweeps() or changed
            changed = self._refresh_multi_fillets() or changed
            changed = self._refresh_multi_shells() or changed
            changed = self._refresh_removals() or changed
            changed = self._refresh_body_ops() or changed
            changed = self._refresh_repetitions() or changed
            if not changed:
                break
            doc.recompute()
            self._repair_all_picks()

    def _broken_below_bar(self):
        """Fonctions en erreur sous la barre de retour, avant de
        reconstruire."""
        if self._assembly:
            return set()
        broken = {o.Name for o in self._require_doc().Objects
                  if "Invalid" in (o.State or ()) or self._frozen_failed(o)}
        return broken & self._rolled_names() if broken else broken

    def _drop_failed_feature(self, body, doc, feature, previous_tip):
        """Retire une fonction refusée et rend la pointe au solide d'avant.

        ``newObject`` a déjà fait de la fonction la pointe. La supprimer
        sans la rendre laisse le corps sans solide.
        """
        if getattr(body, "Tip", None) is feature or body.Tip is None:
            body.Tip = previous_tip
        doc.removeObject(feature.Name)

    def _broken_message(self, obj) -> str:
        """Ligne d'erreur d'une fonction invalide.

        Phrase utile selon la fonction quand on la connaît, texte brut
        entre parenthèses. Sinon le texte brut, ou « en erreur ».
        """
        refused = self._driven_failures.get(obj.Name)
        if refused:
            return self._fillet_message(obj, refused)
        frozen = getattr(self, "_frozen_failures", {}).get(obj.Name)
        if frozen is not None and (self._is_multi_fillet(obj)
                                   or self._is_multi_shell(obj)):
            return self._fillet_message(obj, frozen)
        if frozen == LOST_MATTER:
            return ("{} : Le modeleur n'a pas su réunir ces formes, de la "
                    "matière manque. Évitez que le balayage ou les copies se "
                    "recoupent d'aussi près.".format(obj.Label))
        if frozen == FACE_AT_START:
            return ("{} : Le profil est déjà dans le plan de la face "
                    "d'arrivée. Choisissez « Une direction » et un angle de "
                    "180°.".format(obj.Label))
        if frozen == self.ZONE_LOST:
            return ("{} : La zone choisie n'existe plus dans l'esquisse. "
                    "Modifiez la fonction et choisissez-la de nouveau."
                    .format(obj.Label))
        if frozen is not None and stops_at_face(obj):
            return ("{} : En tournant, une partie du profil ne rencontre "
                    "pas la face d'arrivée. Choisissez une face plus grande "
                    "ou réduisez le profil.".format(obj.Label))
        if frozen is not None:
            return "{} : sa forme ne se recalcule plus ({})".format(
                obj.Label, frozen)
        text = ""
        try:
            text = obj.getStatusString() or ""
        except Exception:
            pass
        explained = failure_message(
            getattr(obj, "Label", "") or "",
            text,
            getattr(obj, "TypeId", "") or "",
        )
        if explained:
            return explained
        return "{} : {}".format(obj.Label, text or "en erreur")

    def _frozen_failed(self, obj):
        """Vrai si la forme figée de ``obj`` n'a pas pu se recalculer à la
        dernière reconstruction (``_frozen_fail``)."""
        return getattr(obj, "Name", None) in getattr(
            self, "_frozen_failures", {})

    def _force_recompute(self):
        """Recalcul complet, drapeaux « à jour » ignorés."""
        doc = self._require_doc()
        try:
            doc.recompute(None, True, True)
        except TypeError:
            try:
                doc.recompute([], True)
            except TypeError:
                doc.recompute()

    def rebuild(self):
        """Forcer le recalcul de tout l'arbre — dernier recours.

        Tout ce qui est cassé remonte : une fonction qui refuse de se
        reconstruire affiche son message, c'est précisément ce qu'on
        cherche en appuyant sur Reconstruire.
        """
        self._require_doc()
        try:
            self._force_recompute()
            if not self._assembly:
                self._plugins.run_after_recompute(self)
                self._force_recompute()
        except KernelError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise KernelError(_explain(exc)) from exc
        if self._assembly:
            return self.assembly_tree()
        broken = [o for o in self._doc.Objects
                  if "Invalid" in (o.State or ())
                  and not self._is_internal_tool(o)
                  and not self._plugins.run_tolerates_invalid(self, o)]
        messages = [self._broken_message(obj) for obj in broken]
        if messages:
            raise KernelError(" ; ".join(messages))
        return self.get_tree()

    def _reset_face_match(self, faces=0):
        self._face_match = {
            "faces": faces,
            "matched": 0,
            "assigned": 0,
            "hash": 0,
            "same": 0,
            "geo": 0,
            "tip": 0,
            "hash_errors": [],
        }

    def _face_hash(self, face):
        """hashCode OCCT, ou (None, cause) si l'API ne rend rien d'utilisable."""
        hasher = getattr(face, "hashCode", None)
        if not callable(hasher):
            return None, "hashCode absent"
        try:
            return hasher(), None
        except Exception as exc:  # noqa: BLE001 — on compte, on n'avale pas
            return None, type(exc).__name__

    def _face_geo_key(self, face):
        """Empreinte (aire, centre) — distincte pour les faces d'un pavé.

        hashCode et isSame comparent l'identité OCCT. Sur FreeCAD 1.0/1.1
        le Shape du Tip et celui de la fonction sont des copies : les
        hashes ne se recouvrent pas, isSame est faux. L'aire et le centre
        de masse, eux, coïncident (mesuré 6/6 en ~1 ms sur un bossage).
        """
        try:
            com = face.CenterOfMass
            return (round(float(face.Area), 6),
                    round(float(com.x), 4),
                    round(float(com.y), 4),
                    round(float(com.z), 4))
        except Exception:  # noqa: BLE001 — face dégénérée
            return None

    def _face_same(self, left, right):
        try:
            return bool(left.isSame(right))
        except Exception:  # noqa: BLE001 — on tente le repli géométrique
            return False

    def _claim_face(self, unmatched, producer, how, index, name, via):
        if index not in unmatched:
            return False
        producer[index] = name
        how[index] = via
        unmatched.remove(index)
        return True

    def _face_producers(self):
        """Index de face du Tip → nom de la fonction qui l'a introduite.

        Appariement, dans l'ordre : hash OCCT, ``isSame``, empreinte
        (aire + centre). La première fonction de l'historique qui
        porte la face est celle qui l'a produite. Faces restantes :
        le Tip — et le compte ``_face_match`` le dit. Une face venue d'un
        corps fondu désigne la fonction de ce corps qui l'a faite
        (``_fused_face_producers``).
        """
        body = self._require_body()
        shape = getattr(body, "Shape", None)
        faces = list(getattr(shape, "Faces", None) or ())
        self._reset_face_match(len(faces))
        if not faces:
            return {}
        producer, how, hash_errors = self._match_face_producers(body, faces)
        matched = sum(1 for via in how.values() if via != "tip")
        self._face_match = {
            "faces": len(faces),
            "matched": matched,
            "assigned": len(producer),
            "hash": sum(1 for via in how.values() if via == "hash"),
            "same": sum(1 for via in how.values() if via == "same"),
            "geo": sum(1 for via in how.values() if via == "geo"),
            "tip": sum(1 for via in how.values() if via == "tip"),
            "hash_errors": list(dict.fromkeys(hash_errors))[:5],
        }
        return self._fused_face_producers(body, producer)

    def _match_face_producers(self, body, faces):
        """``faces`` (celles de ``body.Shape``) → première fonction de
        ``body`` qui les porte : (producteur, moyen, erreurs de hash)."""
        hash_errors = []
        tip_geo = []
        hash_index = {}
        for index, face in enumerate(faces):
            digest, err = self._face_hash(face)
            if err:
                hash_errors.append(err)
            if digest is not None:
                hash_index[digest] = index
            tip_geo.append(self._face_geo_key(face))

        unmatched = set(range(len(faces)))
        producer = {}
        how = {}
        skip = {
            "Sketcher::SketchObject",
            "PartDesign::Plane",
            "PartDesign::CoordinateSystem",
            "PartDesign::Body",
        }
        for obj in body.Group:
            if obj.TypeId in skip or self._is_repeat_tool(obj):
                continue
            feat_shape = getattr(obj, "Shape", None)
            if feat_shape is None:
                continue
            try:
                if feat_shape.isNull():
                    continue
            except Exception:
                continue
            for feat_face in list(getattr(feat_shape, "Faces", None) or ()):
                digest, err = self._face_hash(feat_face)
                if err:
                    hash_errors.append(err)
                claimed = False
                if digest is not None and digest in hash_index:
                    claimed = self._claim_face(
                        unmatched, producer, how,
                        hash_index[digest], obj.Name, "hash")
                if claimed:
                    continue
                for index in tuple(unmatched):
                    if self._face_same(faces[index], feat_face):
                        self._claim_face(
                            unmatched, producer, how, index, obj.Name, "same")
                        claimed = True
                        break
                if claimed:
                    continue
                key = self._face_geo_key(feat_face)
                if key is None:
                    continue
                for index in tuple(unmatched):
                    if tip_geo[index] == key:
                        self._claim_face(
                            unmatched, producer, how, index, obj.Name, "geo")
                        break
        tip = getattr(body, "Tip", None)
        if tip is not None:
            for index in tuple(unmatched):
                self._claim_face(
                    unmatched, producer, how, index, tip.Name, "tip")
            self._trimmed_face_creators(body, tip, producer, tip_geo, skip)
        return producer, how, hash_errors

    @staticmethod
    def _names_a_face(element):
        """Nom d'élément d'une face : « Face3 » ou nom topologique « …,F »."""
        text = str(element or "")
        return text.startswith("Face") or text.endswith(",F")

    @staticmethod
    def _history_face(obj, elements):
        """La face de ``obj.Shape`` que nomme le premier de ``elements``
        (nom d'élément de l'historique, puis ses intermédiaires), ou None."""
        for element in elements:
            try:
                indexed = obj.Shape.getElementName(str(element))
            except Exception:  # noqa: BLE001
                continue
            match = re.fullmatch(r"Face(\d+)", str(indexed or ""))
            if match:
                try:
                    return obj.Shape.Faces[int(match.group(1)) - 1]
                except IndexError:
                    continue
        return None

    def _trimmed_face_creators(self, body, tip, producer, tip_geo, skip):
        """Une face rognée par une fonction plus tardive (enlèvement qui
        entame le dessus, congé qui mange un flanc) reste à la fonction
        qui l'a créée, comme dans les modeleurs courants : on remonte son
        historique d'élément tant que la face de la fonction plus ancienne
        n'existe plus telle quelle dans la pièce. Si elle y est encore,
        la face du Tip en est une copie (réseau, symétrie) : elle reste à
        la fonction qui l'a copiée."""
        order = {obj.Name: obj for obj in body.Group
                 if obj.TypeId not in skip
                 and not self._is_repeat_tool(obj)}
        members = {obj.Name for obj in body.Group}
        try:
            reverse = tip.Shape.ElementReverseMap
        except Exception:  # noqa: BLE001 — sans carte, rien à remonter
            return
        present = {key for key in tip_geo if key is not None}
        for index, name in list(producer.items()):
            mapped = reverse.get("Face{}".format(index + 1))
            if not mapped:
                continue
            try:
                history = tip.getElementHistory(mapped) or ()
            except Exception:  # noqa: BLE001
                continue
            # Dans ce corps seulement : une face venue d'un autre corps
            # (combiner, réseau de corps) suit ``_fused_face_producers``.
            chain = []
            for step in history:
                step_name = getattr(step[0], "Name", None)
                if step_name not in members:
                    break
                if step_name in order:
                    chain.append((step[0], [step[1], *list(step[2] or ())]))
            names = [obj.Name for obj, _ in chain]
            if name not in names:
                continue
            creator = name
            for older, elements in chain[names.index(name) + 1:]:
                if not self._names_a_face(elements[0]):
                    break  # née d'une arête (congé, chanfrein) : créée ici
                face = self._history_face(older, elements)
                if face is None:
                    continue  # nom intermédiaire : l'étape suivante dira
                if self._face_geo_key(face) in present:
                    break  # encore là, ailleurs : la face du Tip est une copie
                creator = older.Name
            producer[index] = creator

    # Les combiners qui gardent des faces de leurs corps outils.
    _FACE_KEEPING_BOOLEANS = ("Fuse", "Common")

    def _fused_face_producers(self, body, producer, seen=()):
        """Une face qu'un combiner tient d'un corps outil — « Combiner »,
        ou le combiner caché d'un volume qui fond d'autres corps — désigne
        la fonction de ce corps qui l'a faite, même rognée : l'historique
        d'élément de FreeCAD passe par ce corps (``Body001``) et dit sa
        face. Une face d'une copie de réseau de corps désigne le réseau.
        Les faces que la fusion a refaites restent au combiner."""
        doc = self._require_doc()
        keeping = {obj.Name for obj in body.Group
                   if obj.TypeId == "PartDesign::Boolean"
                   and getattr(obj, "Type", "") in self._FACE_KEEPING_BOOLEANS}
        tip = getattr(body, "Tip", None)
        reverse = {}
        if keeping and getattr(tip, "Shape", None) is not None:
            try:
                reverse = tip.Shape.ElementReverseMap
            except Exception:  # noqa: BLE001 — sans carte, rien à suivre
                reverse = {}
        sources = {}
        for index, name in list(producer.items()):
            if name not in keeping:
                continue
            found = self._face_source_body(
                tip, reverse.get("Face{}".format(index + 1)), body)
            if found is None or found[0].Name in seen:
                continue
            other, other_index = found
            if other.Name not in sources:
                sources[other.Name] = self._body_face_producers(
                    other, seen + (body.Name,))
            origin = sources[other.Name].get(other_index)
            if origin:
                producer[index] = origin
        for index, name in list(producer.items()):
            obj = doc.getObject(name)
            if obj is not None and self._is_pattern_base(obj):
                host = self._body_pattern_host_of(obj)
                if host is not None:
                    producer[index] = host.Name
        return producer

    def _body_face_producers(self, body, seen=()):
        """``_face_producers`` d'un autre corps, sans toucher au compte."""
        faces = list(getattr(getattr(body, "Shape", None), "Faces", None)
                     or ())
        if not faces:
            return {}
        producer, _, _ = self._match_face_producers(body, faces)
        return self._fused_face_producers(body, producer, seen)

    @staticmethod
    def _face_source_body(tip, mapped, body):
        """(corps outil, index de sa face) d'où vient la face ``mapped``
        du Tip, ou None : le premier autre corps de son historique."""
        if not mapped:
            return None
        try:
            history = tip.getElementHistory(mapped)
        except Exception:  # noqa: BLE001 — pas d'historique : pas d'origine
            return None
        for step in history or ():
            other, name = step[0], step[1]
            if (other is body
                    or getattr(other, "TypeId", "") != "PartDesign::Body"):
                continue
            try:
                indexed = other.Shape.getElementName(name)
            except Exception:  # noqa: BLE001
                return None
            match = re.fullmatch(r"Face(\d+)", str(indexed or ""))
            return (other, int(match.group(1)) - 1) if match else None
        return None

    # -- operations ------------------------------------------------------

    def _t(self, text):
        """Libellé dans la langue de l'interface (« Esquisse » → « Sketch »)."""
        return _label_in(text, self.lang)

    def ping(self):
        """Identité du moteur — ce que le panneau Paramètres affiche."""
        App = self._app()
        return {
            "freecad": ".".join(str(v) for v in App.Version()[:3]),
            "freecad_reference": FREECAD,
            "freecadcmd": sys.executable or "",
            "freesolid": freesolid_version(),
            "platform": sys.platform,
            # Sans plugin, aucun calcul long à suivre (app/jobs.js).
            "plugins": bool(self._plugins.manifests),
            # Ce que cette version de FreeCAD ne sait pas faire, l'interface
            # le grise : le départ d'une extrusion et le plan à mi-distance
            # datent de la 26.3.
            "extrude_start": int(App.Version()[0]) >= 26,
            "plane_middle": int(App.Version()[0]) >= 26,
            # L'esquisse ouverte, s'il y en a une : la page rechargée y
            # retourne au lieu de la laisser ouverte sans le montrer.
            "sketch": (self._sketch_session or {}).get("sketch", ""),
        }

    def list_plugins(self):
        """Plugins chargés : nom et point d'entrée JS. Aucun FreeCAD."""
        from engine.plugins import client_plugins
        return client_plugins(self._plugins)

    def _close_current(self):
        """Drop the engine's previous document, if any.

        A lingering document keeps recomputing in the background and its
        warnings land in the terminal attributed to a part the user thinks
        is gone — one document per engine, by construction.
        """
        self._close_parked()
        if self._doc is not None:
            try:
                self._app().closeDocument(self._doc.Name)
            except Exception:
                pass
        self._drop_provisional()
        self._doc = self._body = None
        self._assembly = False
        self._scripts_authorized = False
        self._sketch_session = None
        self._drag_from = None
        self._plugins.reset_state()

    def _drop_provisional(self):
        """Efface le fichier provisoire d'un assemblage (son dossier)."""
        path, self._provisional = self._provisional, None
        if path:
            import shutil
            shutil.rmtree(os.path.dirname(path), ignore_errors=True)

    def _setup_doc(self, doc):
        """Active l'undo et borne la pile (mémoire en longue session).

        FreeCAD 1.0.x n'expose pas ``UndoLimit`` / ``setMaxUndoStackSize``
        en Python — la pile C++ est déjà bornée (défaut 20). Sur les
        versions qui exposent l'API, on fixe 80.
        """
        # Les objets déjà là gardent leur nom ; seuls les neufs se
        # numérotent (``_number_new_labels``).
        self.__dict__.setdefault("_label_seen", {})[doc.Name] = {
            self._object_key(o) for o in doc.Objects}
        doc.UndoMode = 1
        if hasattr(doc, "UndoLimit"):
            doc.UndoLimit = 80
        elif hasattr(doc, "setMaxUndoStackSize"):
            doc.setMaxUndoStackSize(80)

    def _undo_limit(self, doc):
        """Limite undo effective, ou None si l'API Python est absente."""
        if hasattr(doc, "UndoLimit"):
            return doc.UndoLimit
        if hasattr(doc, "getMaxUndoStackSize"):
            return doc.getMaxUndoStackSize()
        return None

    def document_status(self):
        """État du document pour le client : ouvert, modifié depuis le
        dernier enregistrement (ou depuis sa création / son ouverture), et
        le fichier .FCStd où il s'enregistre (``path``, None pour un
        document neuf ou importé) : Ctrl+S y écrit sans redemander.
        ``assembly_modified`` : l'assemblage d'où la pièce a été ouverte
        attend de côté, avec des modifications non enregistrées."""
        path = getattr(self._doc, "FileName", "") if self._doc else ""
        # L'enregistrement provisoire d'un assemblage n'est pas le choix de
        # l'utilisateur : Ctrl+S demande encore où écrire.
        if not str(path or "").lower().endswith(".fcstd") or self._provisional:
            path = None
        return {"open": self._doc is not None, "modified": self._modified,
                "path": path,
                "assembly_modified": bool(self._parked is not None
                                          and self._parked.modified)}

    def new_part(self, name=None):
        App = self._app()
        self._close_current()
        self._doc = App.newDocument("FreeSolid")
        self._setup_doc(self._doc)
        self._body = self._doc.addObject("PartDesign::Body", "Body")
        self._body.Label = name or self._t("Pièce")
        self._recompute()
        return self.get_tree()

    # -- phase E : évaluer ------------------------------------------------

    def mass_properties(self, density=None):
        """Volume, masse (densité en g/cm³ : celle donnée, sinon la
        matière du corps, sinon le PLA), surface, centre de gravité,
        encombrement — l'onglet Évaluer."""
        body = self._require_body()
        material = self._material_of(body)
        if density is None:
            density = material["density"] if material else 1.24
        shape = getattr(body, "Shape", None)
        if self._emptied_by_suppression(body):
            shape = None  # FreeCAD garde la dernière forme : elle est partie
        if shape is None:
            raise KernelError("pas de solide à évaluer")
        try:
            solids = shape.Solids
        except Exception:  # noqa: BLE001 — forme OCCT inaccessible
            solids = []
        if not solids:
            raise KernelError("pas de solide à évaluer")
        try:
            volume = float(shape.Volume)  # mm³ — s'additionne sur un compound
            area = float(shape.Area)
            com_x, com_y, com_z = _shape_center_of_mass(shape)
            box = shape.BoundBox
        except KernelError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise KernelError(_explain(exc)) from exc
        return {
            "volume_mm3": volume,
            "area_mm2": area,
            "density": float(density),
            "mass_g": volume / 1000.0 * float(density),
            "center_of_mass": [com_x, com_y, com_z],
            "bounding_box": [box.XLength, box.YLength, box.ZLength],
            "material": material["name"] if material else None,
        }

    def measure(self, a_kind, a_id, b_kind=None, b_id=None, a_body=None,
                b_body=None):
        """Les cotes d'une face ou d'une arête (``a``) et, avec une seconde,
        les siennes (``b``) et ce qui les sépare : ``distance`` la plus
        courte, angle, entraxe (``measuring.relate``). ``a_body``,
        ``b_body`` : le corps de l'élément, sinon le corps actif."""
        from .measuring import describe_edge, describe_face, relate
        describe = {"face": describe_face, "edge": describe_edge}

        def sub(kind, index, name):
            if kind not in describe:
                raise KernelError(
                    "élément inconnu « {} » — face ou edge".format(kind))
            if name is None:
                body = self._require_body()
            else:
                body = self._require_doc().getObject(str(name))
                if body is None or body.TypeId != "PartDesign::Body":
                    raise KernelError("corps inconnu : {}".format(name))
            shape = getattr(body, "Shape", None)
            if shape is None:
                raise KernelError("pas de forme à mesurer")
            sequence = shape.Faces if kind == "face" else shape.Edges
            index = int(index)
            if index < 0 or index >= len(sequence):
                raise KernelError("{} {} inexistant".format(kind, index))
            return sequence[index]

        first = sub(str(a_kind), a_id, a_body)
        second = None
        if b_kind is not None or b_id is not None:
            second = sub(str(b_kind), -1 if b_id is None else b_id, b_body)
        try:
            found, a_ref = describe[str(a_kind)](first)
            result = {"a": found}
            if second is not None:
                result["b"], b_ref = describe[str(b_kind)](second)
                result["distance"] = float(first.distToShape(second)[0])
                result.update(relate(a_ref, b_ref))
        except Exception as exc:  # noqa: BLE001
            raise KernelError(_explain(exc)) from exc
        return result

    def _current_tree(self):
        """Part tree or assembly tree, whichever mode the document is in."""
        return self.assembly_tree() if self._assembly else self.get_tree()

    def undo(self, steps=1, sketch=None):
        """Annuler la dernière opération — une transaction par op UI ;
        ``steps`` : plusieurs d'un coup (liste de l'historique).
        ``sketch`` : depuis l'esquisse ouverte — seuls ses pas se
        défont (jamais l'esquisse elle-même, ni ce qui la précède), et la
        réponse est son état (sketch_state) au lieu de l'arbre."""
        doc = self._require_doc()
        room = self._undo_room(list(doc.UndoNames), sketch)
        if not room and sketch is not None:
            raise KernelError("rien à annuler dans l'esquisse")
        if not room:
            raise KernelError("rien à annuler")
        names = list(doc.UndoNames)
        count = max(1, min(int(steps), room))
        self._keep_bodies_after(names[:count], len(doc.RedoNames))
        for _ in range(count):
            doc.undo()
        if sketch is None:
            self._restore_body_before(names[count - 1])
        return self._after_history(sketch)

    def _restore_body_before(self, name):
        """Ctrl+Z : le corps actif d'avant la plus ancienne op défaite —
        une fusion dans un autre corps, un nouveau corps, y ramènent."""
        from engine.docprops import body_before
        self._activate_if_body(body_before(name))

    def _keep_bodies_after(self, names, at):
        """Avant Ctrl+Z des ops ``names`` (de la plus récente à la plus
        ancienne) : le corps actif d'après chacune — celui d'à présent pour
        la plus récente, pour les autres celui d'avant l'op qui l'a suivie.
        Changer de corps actif n'est pas un pas : Ctrl+Y rend celui qui
        l'était juste avant le pas suivant.
        ``at`` : la hauteur de la pile de rétablissement, où elles vont
        s'empiler ; ce qui est au-dessus est périmé (une op neuve a vidé
        la pile)."""
        from engine.docprops import body_before
        kept = self._redo_bodies[:at]
        kept += [None] * (at - len(kept))  # défaites hors de ``undo``
        after = _active_body_name(self)
        for name in names:
            kept.append((name, after))
            after = body_before(name)
        self._redo_bodies = kept

    def _restore_body_after(self, names, count, activate=True):
        """Ctrl+Y de ``count`` des ops ``names`` (RedoNames, la prochaine
        en tête) : le corps actif d'après la dernière rétablie. Sans
        ``activate`` (Ctrl+Y dans l'esquisse), la pile suit seulement."""
        at = len(names) - count  # sa place, depuis le bas de la pile
        entry = (self._redo_bodies[at] if at < len(self._redo_bodies)
                 else None)
        self._redo_bodies = self._redo_bodies[:at]
        if activate and entry is not None and entry[0] == names[count - 1]:
            self._activate_if_body(entry[1])

    def _activate_if_body(self, name):
        """Rend actif le corps ``name`` s'il est encore un corps de la
        pièce."""
        found = self._doc.getObject(name) if name else None
        if (found is not None and found.TypeId == "PartDesign::Body"
                and not self._is_internal_tool(found)):
            self._body = found

    def redo(self, steps=1, sketch=None):
        """Rétablir ; ``sketch`` : comme pour ``undo``."""
        doc = self._require_doc()
        room = self._undo_room(list(doc.RedoNames), sketch)
        if not room and sketch is not None:
            raise KernelError("rien à rétablir dans l'esquisse")
        if not room:
            raise KernelError("rien à rétablir")
        names = list(doc.RedoNames)
        count = max(1, min(int(steps), room))
        for _ in range(count):
            doc.redo()
        self._restore_body_after(names, count, activate=sketch is None)
        return self._after_history(sketch)

    def _undo_room(self, names, sketch=None):
        """Combien des pas ``names`` (UndoNames ou RedoNames) se défont :
        tous ; avec ``sketch``, ceux de la session de l'esquisse ouverte
        (``transaction_name``), aucun si ce n'est pas elle."""
        from engine.docprops import session_steps
        if sketch is None:
            return len(names)
        session = self._sketch_session
        if not session or session["sketch"] != str(sketch):
            return 0
        return session_steps(names, session["id"])

    def _after_history(self, sketch):
        """Après Ctrl+Z ou Ctrl+Y : l'arbre recalculé ; dans l'esquisse,
        elle seule, et son état."""
        if sketch is None:
            self._require_doc().recompute()
            return self._current_tree()
        self._get_sketch(sketch).recompute()
        return self.sketch_state(sketch)

    _PLANE_ROLES = {"XY": "XY_Plane", "XZ": "XZ_Plane", "YZ": "YZ_Plane"}

    def _origin_feature_or_none(self, role):
        """``_origin_feature`` sans lever — pour l'arbre, où un plan
        introuvable ne doit pas faire échouer tout le payload."""
        try:
            return self._origin_feature(role)
        except KernelError:
            return None

    def _origin_feature(self, role, body=None):
        """One of the body's origin planes/axes, by role (XY_Plane, Z_Axis…)
        — of the active body unless ``body`` is given."""
        body = body or self._require_body()
        origin = getattr(body, "Origin", None)
        features = getattr(origin, "OriginFeatures", None) or ()
        for feature in features:
            if getattr(feature, "Role", "") == role:
                return feature
        raise KernelError("élément d'origine introuvable : {}".format(role))

    #: Ops à aperçu jaune — dérivé du catalogue engine/ops/ (``preview=True``).
    _PREVIEWABLE = PREVIEWABLE

    def preview(self, op, params):
        """Aperçu jaune : exécute la fonction, tesselle, puis annule tout.

        The op runs inside its own transaction which is always aborted —
        the document comes back exactly as it was, whatever happened. The
        client renders the returned mesh as the translucent preview ghost.
        """
        doc = self._require_doc()
        if op not in self._PREVIEWABLE:
            raise KernelError(
                "aperçu non disponible pour {}".format(op))
        if not isinstance(params, dict):
            raise KernelError("params doit être un objet JSON")
        doc.openTransaction("freesolid-preview")
        self._previewing = True
        active = self._body  # une extrusion en nouveau corps le change
        planes = {o.Name for o in doc.Objects
                  if o.TypeId == "PartDesign::Plane"}
        bodies = {o.Name for o in doc.Objects
                  if o.TypeId == "PartDesign::Body"}
        body_ops = {o.Name for o in self._body_op_hosts()}
        # Surfaces, courbes et références d'avant : le fantôme d'une
        # création montre celles qui apparaissent.
        surfaces = {o.Name for o in doc.Objects if self._is_surface_obj(o)}
        references = {o.Name for o in doc.Objects
                      if o.TypeId in REFERENCE_TYPES}
        try:
            if (op in _EDIT_PREVIEWS
                    and getattr(self, "_rank_view", None) is not None):
                # Réédition au rang : la fonction se montre rééditée, la
                # pièce d'après non ; l'annulation rend la vue au rang.
                self._rank_preview_bar(params.get("feature"))
            # Une équation tapée à la création : ici, son nombre suffit.
            params = self._creation_numbers(op, params)
            getattr(self, op)(**params)
            if op == "add_datum_plane":
                # Un plan ne change pas le solide : on renvoie où il se pose.
                made = [o for o in doc.Objects
                        if o.TypeId == "PartDesign::Plane"
                        and o.Name not in planes]
                if not made:
                    raise KernelError("plan de référence introuvable")
                return {"plane": list(made[-1].Placement.Matrix.A)}
            if op in _REFERENCE_PREVIEWS:
                # Axe, point, repère : où il se pose, dessiné comme dans
                # la vue.
                made = [o for o in doc.Objects
                        if o.TypeId in REFERENCE_TYPES
                        and o.Name not in references]
                if not made:
                    raise KernelError("élément de référence introuvable")
                return {"reference": self._reference_ghost(made[-1])}
            if op.startswith(("surface_", "curve_")):
                # Une surface ou une courbe : celles qui apparaissent (une
                # division, un ajustement mutuel en font deux), pas le
                # corps actif.
                return self._bodies_mesh([
                    o for o in doc.Objects
                    if o.Name not in surfaces and self._is_surface_obj(o)
                    and not self._is_internal_tool(o)])
            made = [o for o in self._body_op_hosts()
                    if o.Name not in body_ops]
            if made:
                # Travail sur des corps : ceux qu'il change ou fait naître.
                return self._body_op_preview(made[-1])
            if op == "add_body_pattern" and not params.get("merge"):
                # Le fantôme : les corps qui apparaissent, pas le corps actif.
                # Et où sont ses occurrences, pour celles qu'on saute.
                mesh = self._bodies_mesh([
                    o for o in doc.Objects if o.TypeId == "PartDesign::Body"
                    and o.Name not in bodies and not self._is_internal_tool(o)])
                mesh["occurrences"] = self._instance_points(
                    self._body_pattern_hosts()[-1])
                return mesh
            edited = (doc.getObject(str(params.get("feature") or ""))
                      if op in _EDIT_PREVIEWS else None)
            if getattr(edited, "TypeId", "") == "PartDesign::Plane":
                # Réédition d'un plan : où il se pose, comme à la création.
                return {"plane": list(edited.Placement.Matrix.A)}
            if getattr(edited, "TypeId", "") in REFERENCE_TYPES:
                # D'un axe, d'un point, d'un repère aussi.
                return {"reference": self._reference_ghost(edited)}
            if "FreeSolidBodyPattern" in getattr(edited, "PropertiesList", ()):
                # Réédition d'un réseau de corps : ses copies, telles
                # qu'elles deviennent.
                mesh = self._bodies_mesh(
                    list(self._body_pattern_copies(edited).values()))
                mesh["occurrences"] = self._instance_points(edited)
                return mesh
            if BODYOP_PROP in getattr(edited, "PropertiesList", ()):
                return self._body_op_preview(edited)
            if edited is not None and self._is_surface_obj(edited):
                # Réédition d'une surface : elle-même, rééditée.
                return self._bodies_mesh([edited])
            pattern = (edited if op in _EDIT_PREVIEWS
                       else self._body.Tip if op in _PATTERN_PREVIEWS
                       else None)
            mesh = self.tessellate()
            if pattern is not None and self._repeats_features(pattern):
                mesh["occurrences"] = self._instance_points(pattern)
            return mesh
        finally:
            self._previewing = False
            self._body = active
            _abort(doc)
            doc.recompute()

    def rename(self, feature, label, solid=None):
        """Renommer une fonction, une esquisse ou la pièce. ``solid`` :
        un seul des solides d'un corps qui en garde plusieurs."""
        doc = self._require_doc()
        obj = doc.getObject(feature)
        if obj is None:
            raise KernelError("fonction inconnue : {}".format(feature))
        label = str(label).strip()
        if not label:
            raise KernelError("le nom ne peut pas être vide")
        if obj.TypeId == "PartDesign::Body" and solid is not None:
            self._set_solid(obj, solid, label=label)
        elif obj.TypeId == "PartDesign::Body":
            self._name_body(obj, label)
        else:
            obj.Label = label
        return self._current_tree()


#: Créations dont l'aperçu est une référence (axe, point, repère).
_REFERENCE_PREVIEWS = frozenset({"add_datum_axis", "add_datum_point",
                                 "add_datum_cs"})


#: Répétitions de fonctions dont l'aperçu dit où sont les occurrences.
_PATTERN_PREVIEWS = frozenset({
    "add_linear_pattern", "add_polar_pattern", "add_sketch_pattern",
    "add_table_pattern", "add_curve_pattern", "add_fill_pattern"})


#: Ops recorded as one undo step each. Left out on purpose: document
#: lifecycle (new/open), read-only ops, undo/redo themselves, and
#: sketch_move — a drag streaming at ~20 Hz would shred the undo stack
#: into per-frame steps.
#: Dérivé du catalogue engine/ops/ (``undo=True``). Le nom reste : des
#: plugins l'importent.
_TRANSACTIONAL = TRANSACTIONAL


#: Ops qui laissent un document « propre » : neuf, ouvert ou enregistré.
_CLEAN_OPS = frozenset({"new_part", "new_assembly", "open_part", "save_part",
                        "new_from_template", "open_component"})
#: Ops qui changent le document hors transaction.
_DIRTY_OPS = frozenset({"undo", "redo", "sketch_move",
                        "set_document_properties", "set_hidden"})


#: Les aperçus d'une réédition : la fonction se montre à son rang.
_EDIT_PREVIEWS = ("set_params", "set_profile_zones")

#: Lectures qui gardent la vue au rang d'une fonction (``rank_view``) :
#: celles que le panneau de réédition et la vue font pendant qu'il est
#: ouvert. Toute autre opération rend d'abord la barre où elle était.
#: L'aperçu annule tout ce qu'il fait ; la chaîne d'arêtes, les repères
#: des flèches et la mesure ne font que lire la pièce affichée, dont le
#: client donne les numéros, la flèche de profondeur la fonction rééditée.
_RANK_VIEW_READS = frozenset({
    "rank_view", "rank_view_end", "get_tree", "tessellate",
    "tessellate_edges", "remove_bodies_info", "get_params", "progress",
    "document_status", "undo_history", "material_library", "list_variables",
    "equation_value",
    "preview", "edge_chain", "feature_drag_info", "face_drag_info",
    "pattern_frame", "face_frame", "sketch_frame", "sketch_zones",
    "measure", "list_extensions", "install_extension",
    "set_extension_enabled", "remove_extension",
})


def _keeps_rank_view(op, params):
    """L'opération garde-t-elle la vue au rang ? Une lecture de
    ``_RANK_VIEW_READS`` ; l'aperçu, seulement celui d'une réédition
    (``_EDIT_PREVIEWS``) — celui d'une création voit la pièce d'aujourd'hui."""
    if op == "preview":
        return (isinstance(params, dict)
                and params.get("op") in _EDIT_PREVIEWS)
    return op in _RANK_VIEW_READS


def _track_modified(kernel, op):
    if op in _CLEAN_OPS:
        kernel._modified = False
        if kernel._parked is None or not kernel._parked.modified:
            kernel._forget_copies()
    elif op in _DIRTY_OPS or _transactional(kernel, op):
        kernel._modified = True
        kernel._changes = getattr(kernel, "_changes", 0) + 1


def _abort(doc):
    if doc is None:
        return
    try:
        doc.abortTransaction()
    except Exception:
        pass
    _close_booking(abort=True)


def _settle(doc):
    """Après une op refusée, la transaction défaite rend les objets, pas
    leur état : une fonction cassée en route resterait marquée en erreur
    dans l'arbre. Un recalcul le rend, s'il reste quelque chose à refaire."""
    if doc is None:
        return
    try:
        if any({"Touched", "Invalid"} & set(obj.State or ())
               for obj in doc.Objects):
            doc.recompute()
    except Exception:  # noqa: BLE001 - l'erreur de l'op prime
        pass


def _close_booking(abort=False):
    """Ferme la transaction réservée qui resterait ouverte. FreeCAD ne
    crée une transaction qu'au premier changement : une op refusée
    avant d'avoir rien changé, ou qui ne change rien, laisse la sienne
    réservée, et le changement suivant hors transaction — un glisser
    (sketch_move) — s'y enregistrerait sous son nom."""
    try:
        import FreeCAD
        FreeCAD.closeActiveTransaction(abort)
    except Exception:  # noqa: BLE001 - hors FreeCAD (CI), ou API absente
        pass


def _active_body_name(kernel):
    """Le corps actif, que la transaction retient pour Ctrl+Z ; None sans
    corps, ou s'il a été retiré."""
    try:
        return getattr(getattr(kernel, "_body", None), "Name", None) or None
    except Exception:  # noqa: BLE001 - objet FreeCAD supprimé
        return None


def _transactional(kernel, op):
    extra = getattr(getattr(kernel, "_plugins", None), "transactional", ())
    return op in _TRANSACTIONAL or op in extra


def dispatch(kernel: Kernel, op: str, params: dict, confirmed=False):
    """Route one validated request to the kernel, normalizing errors.

    Mutating ops run inside a document transaction: one UI action = one
    Ctrl+Z, and a failed op leaves the document as it was.

    Méthode du noyau si elle existe, sinon opération du registre — dans
    cet ordre. Un plugin ne détourne pas une opération existante.
    ``confirmed`` : la requête répond « Oui » à la question d'un
    ``NeedsConfirm`` ; le refus renvoie la question dans ``confirm``.
    """
    kernel._confirmed = bool(confirmed)
    try:
        return _dispatch(kernel, op, params)
    finally:
        kernel._confirmed = False


def _dispatch(kernel, op, params):
    from . import protocol
    from .docprops import transaction_name
    if (not _keeps_rank_view(op, params)
            and getattr(kernel, "_rank_view", None) is not None):
        # La pièce revient d'abord à aujourd'hui : rien ne s'applique,
        # ne s'enregistre ni ne s'annule sur la vue au rang d'une fonction.
        kernel._end_rank_view()
    doc = kernel._doc if _transactional(kernel, op) else None
    # Une op refusée, ou un aperçu, rend la pièce : les erreurs relevées en
    # route partent avec elle.
    failures = dict(getattr(kernel, "_frozen_failures", None) or {})
    if doc is not None or op == "preview":
        # Ce que prend chaque habillage, avant que l'opération ne change
        # la pièce (un noyau de test peut ne pas le savoir).
        getattr(kernel, "_note_picks", lambda: None)()
    if doc is not None:
        # Pendant une esquisse, la transaction porte le numéro de sa
        # session : Ctrl+Z dans l'esquisse ne défait que ses pas.
        session = getattr(kernel, "_sketch_session", None)
        doc.openTransaction(transaction_name(
            op, session.get("id") if session else None,
            _active_body_name(kernel)))
    try:
        method = getattr(kernel, op, None)
        if op in protocol.EQUATION_OPS and has_equations(params):
            result = kernel._create_driven(op, params)
        elif callable(method):
            result = method(**params)
        else:
            result = kernel._plugins.call_op(op, kernel, **params)
    except (KernelError, PluginError) as exc:
        _abort(doc)
        _settle(doc)
        kernel._frozen_failures = failures
        return protocol.err(str(exc),
                            confirm=getattr(exc, "question", "") or "")
    except Exception as exc:  # noqa: BLE001 - the envelope is the handler
        _abort(doc)
        _settle(doc)
        kernel._frozen_failures = failures
        return protocol.err(_explain(exc),
                            hint="erreur moteur non traduite — à signaler")
    if op == "preview":
        kernel._frozen_failures = failures
    if doc is not None:
        try:
            doc.commitTransaction()
        except Exception:
            pass
        _close_booking()
    _track_modified(kernel, op)
    return protocol.ok(result)
