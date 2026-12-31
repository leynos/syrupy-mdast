"""Prove the minimum-cost assignment solver used for HTML node matching.

Example: ``test_assignment_matches_brute_force`` compares the solver with an
exhaustive permutation search over generated small cost matrices.
"""

from __future__ import annotations

import itertools

from hypothesis import given, settings
from hypothesis import strategies as st

from tests.support.wenmode_decision_assignment import minimum_cost_assignment

type Matrix = list[list[int]]


def _brute_force_cost(matrix: Matrix) -> int:
    """Return the least total cost over every permutation."""
    size = len(matrix)
    return min(
        sum(matrix[row][column] for row, column in enumerate(permutation))
        for permutation in itertools.permutations(range(size))
    )


def _matrix_cost(matrix: Matrix, assignment: tuple[int, ...]) -> int:
    """Return the total cost of one row-to-column assignment."""
    return sum(matrix[row][column] for row, column in enumerate(assignment))


@st.composite
def _cost_matrices(draw: st.DrawFn) -> Matrix:
    """Draw a square matrix of non-negative integer costs."""
    size = draw(st.integers(min_value=1, max_value=4))
    entries = st.integers(min_value=0, max_value=20)
    return [[draw(entries) for _ in range(size)] for _ in range(size)]


@given(matrix=_cost_matrices())
@settings(max_examples=100, deadline=None)
def test_assignment_matches_brute_force(matrix: Matrix) -> None:
    """The solver returns a permutation with the least total cost."""
    assignment = minimum_cost_assignment(matrix)

    assert sorted(assignment) == list(range(len(matrix))), (
        f"assignment must be a permutation: {assignment}"
    )
    assert _matrix_cost(matrix, assignment) == _brute_force_cost(matrix), (
        f"assignment {assignment} is not optimal for {matrix}"
    )


def test_assignment_is_query_only_and_handles_empty() -> None:
    """The solver leaves its input unchanged and accepts an empty matrix."""
    matrix = [[0, 2], [1, 0]]
    snapshot = [list(row) for row in matrix]

    assignment = minimum_cost_assignment(matrix)
    assert assignment == (0, 1), f"unexpected optimal assignment: {assignment}"
    assert matrix == snapshot, "solver must not mutate its input"
    empty = minimum_cost_assignment([])
    assert not empty, f"empty matrix must return an empty assignment: {empty}"
