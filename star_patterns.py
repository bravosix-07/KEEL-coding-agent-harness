"""
Star Patterns — 10 classic ASCII star patterns printed from Python.

Run:  python star_patterns.py
"""


def pattern_1_right_triangle(n: int = 5) -> None:
    """1. Right-angled triangle (left-aligned)."""
    for i in range(1, n + 1):
        print("* " * i)


def pattern_2_right_triangle_reversed(n: int = 5) -> None:
    """2. Right-angled triangle (right-aligned)."""
    for i in range(1, n + 1):
        print("  " * (n - i) + "* " * i)


def pattern_3_pyramid(n: int = 5) -> None:
    """3. Pyramid / equilateral triangle."""
    for i in range(1, n + 1):
        print(" " * (n - i) + "* " * i)


def pattern_4_inverted_pyramid(n: int = 5) -> None:
    """4. Inverted pyramid."""
    for i in range(n, 0, -1):
        print(" " * (n - i) + "* " * i)


def pattern_5_diamond(n: int = 5) -> None:
    """5. Diamond (upper + lower pyramid)."""
    # Upper half (including middle row)
    for i in range(1, n + 1):
        print(" " * (n - i) + "* " * i)
    # Lower half
    for i in range(n - 1, 0, -1):
        print(" " * (n - i) + "* " * i)


def pattern_6_hollow_square(n: int = 5) -> None:
    """6. Hollow square."""
    for i in range(n):
        for j in range(n):
            if i == 0 or i == n - 1 or j == 0 or j == n - 1:
                print("*", end=" ")
            else:
                print(" ", end=" ")
        print()


def pattern_7_hollow_pyramid(n: int = 5) -> None:
    """7. Hollow pyramid."""
    for i in range(1, n + 1):
        # Leading spaces
        for _ in range(n - i):
            print(" ", end="")
        # Stars and spaces
        for j in range(2 * i - 1):
            if j == 0 or j == 2 * i - 2 or i == n:
                print("*", end="")
            else:
                print(" ", end="")
        print()


def pattern_8_hourglass(n: int = 5) -> None:
    """8. Hourglass (inverted pyramid + pyramid)."""
    # Upper half (inverted)
    for i in range(n, 0, -1):
        print(" " * (n - i) + "* " * i)
    # Lower half (excluding middle row to avoid duplicate)
    for i in range(2, n + 1):
        print(" " * (n - i) + "* " * i)


def pattern_9_right_pascal(n: int = 5) -> None:
    """9. Right Pascal triangle."""
    # Increasing
    for i in range(1, n + 1):
        print("* " * i)
    # Decreasing
    for i in range(n - 1, 0, -1):
        print("* " * i)


def pattern_10_butterfly(n: int = 5) -> None:
    """10. Butterfly / bow-tie pattern."""
    # Upper half
    for i in range(1, n + 1):
        stars = "* " * i
        spaces = "  " * (2 * (n - i))
        print(stars + spaces + stars)
    # Lower half
    for i in range(n - 1, 0, -1):
        stars = "* " * i
        spaces = "  " * (2 * (n - i))
        print(stars + spaces + stars)


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
def main() -> None:
    patterns = [
        ("1. Right-angled triangle (left-aligned)", pattern_1_right_triangle),
        ("2. Right-angled triangle (right-aligned)", pattern_2_right_triangle_reversed),
        ("3. Pyramid (equilateral triangle)", pattern_3_pyramid),
        ("4. Inverted pyramid", pattern_4_inverted_pyramid),
        ("5. Diamond", pattern_5_diamond),
        ("6. Hollow square", pattern_6_hollow_square),
        ("7. Hollow pyramid", pattern_7_hollow_pyramid),
        ("8. Hourglass", pattern_8_hourglass),
        ("9. Right Pascal triangle", pattern_9_right_pascal),
        ("10. Butterfly / bow-tie", pattern_10_butterfly),
    ]

    for title, func in patterns:
        print("=" * 30)
        print(title)
        print("=" * 30)
        func()
        print()


if __name__ == "__main__":
    main()
