from engine.meshcache import MeshCache


class Shape:
    def __init__(self, key):
        self.key = key

    def isEqual(self, other):  # noqa: N802 — nom du noyau
        return self.key == other.key


def _reader(cache, built):
    def read(key, settings=(0.1, 0.35)):
        def build():
            built.append((key, settings))
            return len(built)
        return cache.get(Shape(key), settings, build)
    return read


def test_same_shape_and_settings_are_built_once():
    cache, built = MeshCache(), []
    read = _reader(cache, built)
    assert read("a") == read("a") == 1
    for _ in range(3):
        cache.next_pass()
        assert read("a") == 1
    assert read("b") == 2
    assert read("a", (0.05, 0.07)) == 3
    assert built == [("a", (0.1, 0.35)), ("b", (0.1, 0.35)), ("a", (0.05, 0.07))]


def test_a_dropped_preview_gives_back_the_part_then_old_shapes_go():
    cache, built = MeshCache(), []
    read = _reader(cache, built)
    for key in ("piece", "apercu", "piece"):
        cache.next_pass()
        read(key)
    assert len(built) == 2
    for _ in range(3):
        cache.next_pass()
    read("piece")
    assert len(built) == 3
