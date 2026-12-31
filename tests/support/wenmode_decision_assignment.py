"""Solve minimum-cost assignments for matched HTML decision evidence.

The solver is a pure Hungarian assignment over a square non-negative cost
matrix. Example: ``minimum_cost_assignment([[0, 2], [1, 0]])`` returns
``(0, 1)``.
"""

from __future__ import annotations

import dataclasses


@dataclasses.dataclass(slots=True)
class _AssignmentState:
    """Mutable Hungarian assignment state for one square cost matrix."""

    costs: list[list[int]]
    size: int
    row_potential: list[int]
    column_potential: list[int]
    owner: list[int]
    way: list[int]
    best: list[int]
    used: list[bool]

    @classmethod
    def for_costs(cls, costs: list[list[int]]) -> _AssignmentState:
        """Return zeroed state for ``costs``."""
        size = len(costs)
        width = size + 1
        return cls(
            costs,
            size,
            [0] * width,
            [0] * width,
            [0] * width,
            [0] * width,
            [0] * width,
            [False] * width,
        )

    def relax(self, current_row: int, column: int) -> tuple[int, int]:
        """Update column slacks and return ``(next_column, delta)``."""
        delta = 10**18
        next_column = 0
        for candidate in range(1, self.size + 1):
            if self.used[candidate]:
                continue
            reduced = (
                self.costs[current_row - 1][candidate - 1]
                - self.row_potential[current_row]
                - self.column_potential[candidate]
            )
            if reduced < self.best[candidate]:
                self.best[candidate] = reduced
                self.way[candidate] = column
            if self.best[candidate] < delta:
                delta = self.best[candidate]
                next_column = candidate
        return next_column, delta

    def augment(self, row: int) -> None:
        """Augment one row's shortest path through the column owners."""
        self.owner[0] = row
        column = 0
        self.best = [10**18] * (self.size + 1)
        self.used = [False] * (self.size + 1)
        while True:
            self.used[column] = True
            current_row = self.owner[column]
            next_column, delta = self.relax(current_row, column)
            for candidate in range(self.size + 1):
                if self.used[candidate]:
                    self.row_potential[self.owner[candidate]] += delta
                    self.column_potential[candidate] -= delta
                else:
                    self.best[candidate] -= delta
            column = next_column
            if self.owner[column] == 0:
                break
        while column:
            previous = self.way[column]
            self.owner[column] = self.owner[previous]
            column = previous


def minimum_cost_assignment(costs: list[list[int]]) -> tuple[int, ...]:
    """Return a column for each row minimizing the total assignment cost.

    Parameters
    ----------
    costs
        Square matrix of non-negative assignment costs.

    Returns
    -------
    tuple[int, ...]
        Column index assigned to each row.

    Examples
    --------
    ``minimum_cost_assignment([[0, 2], [1, 0]])`` returns ``(0, 1)``.
    """
    state = _AssignmentState.for_costs(costs)
    for row in range(1, state.size + 1):
        state.augment(row)
    result = [0] * state.size
    for column in range(1, state.size + 1):
        result[state.owner[column] - 1] = column - 1
    return tuple(result)
