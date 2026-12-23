import pytest

from pixelorama_mcp.shapes import ellipse, line, rectangle


def draw(points):
    points = set(points)
    width, height = max(x for x, _ in points) + 1, max(y for _, y in points) + 1
    return ["".join("#" if (x, y) in points else "." for x in range(width)) for y in range(height)]


def test_line_joins_both_ends_without_gaps():
    points = line((1, 2), (9, 5))
    assert {(1, 2), (9, 5)} <= points
    assert sorted(x for x, _ in points) == list(range(1, 10))
    assert points == line((9, 5), (1, 2))


def test_line_thickness():
    assert draw(line((1, 1), (4, 1), 3)) == ["######"] * 3
    assert line((3, 3), (3, 3), 2) == {(3, 3), (4, 3), (3, 4), (4, 4)}


def test_rectangle_outline_and_fill():
    assert draw(rectangle((0, 0, 4, 3), filled=False)) == ["####", "#..#", "####"]
    assert draw(rectangle((0, 0, 4, 3), filled=True)) == ["####"] * 3


def test_rounded_rectangle():
    assert draw(rectangle((0, 0, 6, 5), filled=False, radius=2)) == [
        ".####.", "#....#", "#....#", "#....#", ".####.",
    ]
    # A radius that is too big is reduced instead of breaking the shape.
    big = rectangle((0, 0, 6, 5), filled=True, radius=99)
    assert {x for x, _ in big} == set(range(6)) and {y for _, y in big} == set(range(5))


@pytest.mark.parametrize("width", [1, 2, 3, 4, 7, 16, 31])
@pytest.mark.parametrize("height", [1, 2, 3, 5, 8, 32])
@pytest.mark.parametrize("filled", [False, True])
def test_ellipse_touches_its_rectangle_and_is_symmetric(width, height, filled):
    points = ellipse((5, 6, width, height), filled)
    assert {x for x, _ in points} == set(range(5, 5 + width))
    assert {y for _, y in points} == set(range(6, 6 + height))
    assert points == {(2 * 5 + width - 1 - x, y) for x, y in points}
    assert points == {(x, 2 * 6 + height - 1 - y) for x, y in points}


def test_small_circle():
    assert draw(ellipse((0, 0, 5, 5), filled=False)) == [
        ".###.", "#...#", "#...#", "#...#", ".###.",
    ]
