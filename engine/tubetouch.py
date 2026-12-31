"""Un tube rond qui se touche : un ressort dont le diamètre atteint le pas.

Le modeleur ne le voit pas : il rend un solide « valide » dont les spires
se confondent, puis des fonctions fausses. Son contrôle complet le verrait,
mais prend des minutes sur un long ressort. On mesure donc la trajectoire :
le tube se touche quand elle repasse à moins d'un diamètre d'elle-même.

Module pur : testé en CI sans FreeCAD.
"""

import math

#: Points par diamètre, et points en tout au plus.
PER_DIAMETER, MOST = 4, 20000
#: Rapprochements examinés finement, du plus serré au moins serré.
LOOKED = 40


def step_for(length, diameter):
    """Le pas entre deux points d'une trajectoire de ``length``."""
    return max(diameter / PER_DIAMETER, length / MOST)


def _at(points, place):
    """Le point au rang ``place``, fractionnaire : la courbe entre deux
    points passe par leurs voisins."""
    last = len(points) - 1
    first = min(max(int(place) - 1, 0), max(last - 3, 0))
    near = range(first, min(first + 4, last + 1))
    out = [0.0, 0.0, 0.0]
    for i in near:
        share = 1.0
        for j in near:
            if j != i:
                share *= (place - j) / (i - j)
        for axis in range(3):
            out[axis] += share * points[i][axis]
    return out


def _closest(points, i, j):
    """``(distance, à l'équerre ?)`` au plus près des rangs ``i`` et
    ``j``. À l'équerre des deux côtés, ce sont deux flancs qui se font
    face ; sinon un bout, ou les deux branches d'un coin."""
    last, reach = len(points) - 1, 1.0
    a, b = float(i), float(j)
    best = math.dist(points[i], points[j])
    while reach > 1e-4:
        spots = [(math.dist(_at(points, x), _at(points, y)), x, y)
                 for x in (a - reach, a, a + reach) if 0 <= x <= last
                 for y in (b - reach, b, b + reach) if 0 <= y <= last]
        found = min(spots)
        if found[0] < best - 1e-12:
            best, a, b = found
        else:
            reach /= 2
        if abs(a - i) > 3 or abs(b - j) > 3:
            return best, False
    p, q = _at(points, a), _at(points, b)
    for place in (a, b):
        before = _at(points, max(place - 0.01, 0))
        after = _at(points, min(place + 0.01, last))
        way = [y - x for x, y in zip(before, after)]
        size = math.hypot(*way) * best
        if size and abs(sum(w * (y - x) for w, x, y in zip(
                way, p, q))) > 0.02 * size:
            return best, False
    return best, True


def touches(points, diameter):
    """Un tube de ce diamètre le long de ``points`` (à pas à peu près
    égal, ``step_for``) se touche-t-il ?"""
    count = len(points)
    if count < 4:
        return False
    closed = math.dist(points[0], points[-1]) < 1e-6 * diameter
    gap = max(math.dist(a, b) for a, b in zip(points, points[1:]))
    cell = diameter + gap
    boxes = {}
    for i, p in enumerate(points):
        boxes.setdefault(tuple(math.floor(c / cell) for c in p),
                         []).append(i)

    def leaves(i, way):
        """Combien de points avant d'être à un diamètre de ``i``."""
        for done in range(1, count):
            j = i + way * done
            if closed:
                j %= count - 1
            elif not 0 <= j < count:
                return count
            if math.dist(points[i], points[j]) >= diameter:
                return done
        return count

    def distance(i, j):
        return (math.dist(points[i], points[j])
                if 0 <= i < count and 0 <= j < count else math.inf)

    found = []
    for i, p in enumerate(points):
        home = [math.floor(c / cell) for c in p]
        near = [j for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)
                for j in boxes.get((home[0] + x, home[1] + y, home[2] + z),
                                   ()) if j > i]
        ahead = leaves(i, 1) if near else 0
        for j in near:
            if j - i <= ahead:
                continue
            away = distance(i, j)
            if away >= cell or away > min(
                    distance(i - 1, j), distance(i + 1, j),
                    distance(i, j - 1), distance(i, j + 1)) + 1e-9:
                continue
            if closed and count - 1 - (j - i) <= leaves(i, -1):
                continue
            found.append((away, i, j))
    return any(square and away <= diameter * (1 + 1e-6) for away, square in (
        _closest(points, i, j) for _, i, j in sorted(found)[:LOOKED]))
