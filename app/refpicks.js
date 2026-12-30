// Axes et points de référence choisis par un panneau : leur choix
// (`refaxis`, `refpoint`), sa traduction pour le moteur, et celui que vise
// le pointeur dans la vue.

/** Un axe de référence, dans les mots du moteur : `datum:<nom>`. */
const AXIS_PREFIX = "datum:";

const PICK_KINDS = { datum_axis: "refaxis", datum_point: "refpoint" };

/** Le choix que donne une ligne de l'arbre, null si ce n'est ni un axe ni
 *  un point de référence. */
export function referencePick(feature) {
  const kind = PICK_KINDS[feature?.type_key];
  return kind ? { kind, name: feature.name, label: feature.label } : null;
}

/** Le jeton moteur d'un axe choisi, null pour un autre choix. */
export const axisOfPick = (pick) => (pick?.kind === "refaxis"
  ? AXIS_PREFIX + pick.name : null);

/** Un axe de référence ? (« X » ou « vertical » n'en sont pas.) */
export const isDatumAxis = (axis) => String(axis ?? "")
  .startsWith(AXIS_PREFIX);

/** Le choix d'un jeton moteur, sous son nom affiché ; null si ce n'est
 *  pas un axe de référence. */
export function pickOfAxis(axis, label = null) {
  if (!isDatumAxis(axis)) return null;
  const name = String(axis).slice(AXIS_PREFIX.length);
  return { kind: "refaxis", name, label: label ?? name };
}

function segmentDistance(p, a, b) {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const along = dx * dx + dy * dy;
  const at = along > 0 ? Math.min(1, Math.max(0,
    ((p.x - a.x) * dx + (p.y - a.y) * dy) / along)) : 0;
  return Math.hypot(p.x - a.x - at * dx, p.y - a.y - at * dy);
}

/** Celui des axes et points à l'écran (`ends` : un ou deux points, en
 *  pixels) que touche `at` ; un point l'emporte sur l'axe qui y passe. */
export function nearestReference(items, at, { axis = 6, point = 10 } = {}) {
  let best = null;
  for (const item of items) {
    const [a, b = a] = item.ends;
    const single = item.ends.length === 1;
    const distance = segmentDistance(at, a, b);
    if (distance > (single ? point : axis)) continue;
    if (!best || (single && !best.single)
        || (single === best.single && distance < best.distance)) {
      best = { item, distance, single };
    }
  }
  return best?.item ?? null;
}
