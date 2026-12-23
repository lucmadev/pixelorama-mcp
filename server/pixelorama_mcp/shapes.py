"""Pixel-exact shapes. Each function returns the set of points it covers."""

Point = tuple[int, int]
Rect = tuple[int, int, int, int]


def line(start: Point, end: Point, thickness: int = 1) -> set[Point]:
    # Sorted so a line is the same in both directions.
    (x0, y0), (x1, y1) = sorted((tuple(start), tuple(end)))
    step_y = 1 if y1 >= y0 else -1
    dx, dy = x1 - x0, -abs(y1 - y0)
    error = dx + dy
    points = set()
    while True:
        points.add((x0, y0))
        if (x0, y0) == (x1, y1):
            break
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x0 += 1
        if doubled <= dx:
            error += dx
            y0 += step_y
    offsets = range(-((thickness - 1) // 2), thickness // 2 + 1)
    return {(x + i, y + j) for x, y in points for i in offsets for j in offsets}


def rectangle(rect: Rect, filled: bool, radius: int = 0) -> set[Point]:
    x, y, width, height = rect
    radius = min(radius, width // 2, height // 2)
    insets = [0] * height
    if radius:
        corner = _spans(ellipse((0, 0, 2 * radius, 2 * radius), filled=False))
        for row in range(radius):
            insets[row] = insets[height - 1 - row] = corner[row][0]
    area = {
        (x + column, y + row)
        for row, inset in enumerate(insets)
        for column in range(inset, width - inset)
    }
    return area if filled else _border(area)


def ellipse(rect: Rect, filled: bool) -> set[Point]:
    """Alois Zingl's ellipse inside a rectangle, which also handles even sizes."""
    left, top, width, height = rect
    if width <= 2 or height <= 2:
        return rectangle(rect, filled=True)
    x0, y0, x1, y1 = left, top, left + width - 1, top + height - 1
    a, b = width - 1, height - 1
    odd = b & 1
    dx, dy = 4 * (1 - a) * b * b, 4 * (odd + 1) * a * a
    error = dx + dy + odd * a * a
    y0 += (b + 1) // 2
    y1 = y0 - odd
    step_x, step_y = 8 * b * b, 8 * a * a
    points = set()
    while x0 <= x1:
        points |= {(x1, y0), (x0, y0), (x0, y1), (x1, y1)}
        doubled = 2 * error
        if doubled <= dy:
            y0 += 1
            y1 -= 1
            dy += step_y
            error += dy
        if doubled >= dx or 2 * error > dy:
            x0 += 1
            x1 -= 1
            dx += step_x
            error += dx
    # Very flat ellipses end before reaching the top and bottom.
    while y0 - y1 <= b:
        points |= {(x0 - 1, y0), (x1 + 1, y0), (x0 - 1, y1), (x1 + 1, y1)}
        y0 += 1
        y1 -= 1
    points = {(x, y) for x, y in points if left <= x < left + width and top <= y < top + height}
    if not filled:
        return points
    return {(x, y) for y, (low, high) in _spans(points).items() for x in range(low, high + 1)}


def _spans(points: set[Point]) -> dict[int, tuple[int, int]]:
    spans: dict[int, tuple[int, int]] = {}
    for x, y in points:
        low, high = spans.get(y, (x, x))
        spans[y] = (min(low, x), max(high, x))
    return spans


def _border(area: set[Point]) -> set[Point]:
    return {
        (x, y)
        for x, y in area
        if not {(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)} <= area
    }
