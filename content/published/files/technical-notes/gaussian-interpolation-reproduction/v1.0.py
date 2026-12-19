"""Reproduce the f2 comparison in Section 10 of Floater (2026).

Python 3, standard library only. The Gaussian is exp(-lambda*(x-t)**2/2).
The two grids include both endpoints. Printed maxima are sampled maxima.
"""
from decimal import Decimal, localcontext


def target(x):
    return 2 * x * (1 - x).sqrt()


def solve(matrix, values):
    """Solve a dense system by elimination with partial pivoting."""
    rows = [row + [value] for row, value in zip(matrix, values, strict=True)]
    size = len(rows)
    for column in range(size):
        pivot = max(range(column, size), key=lambda i: abs(rows[i][column]))
        rows[column], rows[pivot] = rows[pivot], rows[column]
        pivot_row = rows[column]
        for row in rows[column + 1:]:
            factor = row[column] / pivot_row[column]
            for j in range(column + 1, size + 1):
                row[j] -= factor * pivot_row[j]

    coefficients = [Decimal(0)] * size
    for i in reversed(range(size)):
        remainder = sum(rows[i][j] * coefficients[j] for j in range(i + 1, size))
        coefficients[i] = (rows[i][-1] - remainder) / rows[i][i]
    return coefficients


def check_grid(coefficients, lam, intervals):
    """Use symmetry and reuse kernel values at the grid's distinct distances."""
    step = intervals // 100
    kernel = [(-lam * (Decimal(i) / intervals) ** 2 / 2).exp()
              for i in range(intervals + 1)]
    errors = []
    for i in range(intervals + 1):
        interpolant = sum(c * kernel[abs(i - j * step)]
                          for j, c in enumerate(coefficients))
        errors.append(abs(target(Decimal(i) / intervals) - interpolant))
    peak = max(range(len(errors)), key=errors.__getitem__)
    print(f"  {intervals + 1} grid points: max {errors[peak]:.12g} at x={Decimal(peak) / intervals}")
    print(f"  Largest error at an interpolation node: {max(errors[::step]):.3g}")
    if intervals == 1000:
        print(f"  Error at x=0.999: {errors[999]:.12g}")
    return errors[peak]


def reproduce(precision, scale):
    with localcontext() as context:
        context.prec = precision
        lam = Decimal(10000) / 17 * scale
        nodes = [Decimal(j) / 100 for j in range(101)]
        diagonal = [(-lam * t**2 / 2).exp() for t in nodes]
        matrix = [[diagonal[abs(i - j)] for j in range(101)] for i in range(101)]
        coefficients = solve(matrix, [target(t) for t in nodes])
        print(f"{precision} decimal digits, lambda/lambda* = {scale}")
        print(f"  Largest absolute coefficient: {max(map(abs, coefficients)):.6g}")
        return [check_grid(coefficients, lam, steps) for steps in (400, 1000)]


if __name__ == "__main__":
    for scale in (Decimal("0.01"), Decimal(1), Decimal(100)):
        first = reproduce(280, scale)
        second = reproduce(340, scale)
        assert all(abs(a - b) < Decimal("1e-12") for a, b in zip(first, second, strict=True))
