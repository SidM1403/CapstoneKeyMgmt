"""Pure-Python deterministic bipartite allocation and supervisor load-balancing solver.

This module intentionally avoids Django ORM or HTTP imports so it can be unit-tested
directly as a pure optimization kernel.
"""

from collections import deque
from dataclasses import dataclass, field


@dataclass(frozen=True)
class TeamInput:
    id: str
    name: str
    size: int
    departments: tuple[str, ...]
    skills: tuple[str, ...]
    preferences: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ProblemInput:
    id: str
    title: str
    department: str
    required_skills: tuple[str, ...]
    tags: tuple[str, ...]
    min_team_size: int
    max_team_size: int


@dataclass(frozen=True)
class SupervisorInput:
    id: str
    full_name: str
    department: str
    expertise_areas: tuple[str, ...]
    max_slots: int
    current_load: int = 0


@dataclass(frozen=True)
class MatchedAssignment:
    team_id: str
    problem_id: str
    supervisor_id: str | None
    preference_rank: int | None
    score: float


@dataclass(frozen=True)
class UnassignedReason:
    team_id: str
    team_name: str
    reason: str


@dataclass(frozen=True)
class SolverResult:
    assignments: tuple[MatchedAssignment, ...]
    unassigned: tuple[UnassignedReason, ...]
    unmatched_problem_ids: tuple[str, ...]


_CARDINALITY_OFFSET = 10_000.0
_EPS = 1e-9


def _normalized_set(values: tuple[str, ...]) -> set[str]:
    return {v.strip().lower() for v in values if v and v.strip()}


def compute_pair_score(team: TeamInput, problem: ProblemInput) -> float:
    """Computes a deterministic compatibility score prioritizing preference rank then skills."""
    rank = team.preferences.get(problem.id)
    rank_score = max(100.0, 1000.0 - float(rank - 1) * 150.0) if rank is not None else 20.0

    problem_skills = _normalized_set(problem.required_skills) | _normalized_set(problem.tags)
    team_skills = _normalized_set(team.skills)
    if problem_skills:
        skill_overlap = len(problem_skills & team_skills) / float(len(problem_skills))
        skill_score = 80.0 * skill_overlap
    else:
        skill_score = 40.0

    team_depts = _normalized_set(team.departments)
    dept_bonus = 10.0 if problem.department.strip().lower() in team_depts else 0.0
    return round(rank_score + skill_score + dept_bonus, 4)


class _Edge:
    __slots__ = ("to", "rev", "cap", "cost")

    def __init__(self, to: int, rev: int, cap: int, cost: float) -> None:
        self.to = to
        self.rev = rev
        self.cap = cap
        self.cost = cost


def _min_cost_max_flow_matching(
    teams: list[TeamInput],
    problems: list[ProblemInput],
    feasible_edges: list[list[tuple[int, float]]],
) -> dict[int, tuple[int, float]]:
    """Finds maximum-cardinality, maximum-weight matching via successive shortest paths."""
    num_teams = len(teams)
    num_problems = len(problems)
    if num_teams == 0 or num_problems == 0:
        return {}

    src = 0
    team_offset = 1
    problem_offset = 1 + num_teams
    snk = problem_offset + num_problems
    node_count = snk + 1

    adj: list[list[_Edge]] = [[] for _ in range(node_count)]

    def add_edge(u: int, v: int, cap: int, cost: float) -> _Edge:
        fwd = _Edge(v, len(adj[v]), cap, cost)
        bwd = _Edge(u, len(adj[u]), 0, -cost)
        adj[u].append(fwd)
        adj[v].append(bwd)
        return fwd

    for ti in range(num_teams):
        add_edge(src, team_offset + ti, 1, 0.0)

    tracked_edges: dict[tuple[int, int], tuple[_Edge, float]] = {}
    for ti, choices in enumerate(feasible_edges):
        for pj, score in choices:
            edge = add_edge(
                team_offset + ti,
                problem_offset + pj,
                1,
                -(_CARDINALITY_OFFSET + score),
            )
            tracked_edges[(ti, pj)] = (edge, score)

    for pj in range(num_problems):
        add_edge(problem_offset + pj, snk, 1, 0.0)

    # Augment up to min(num_teams, num_problems) units along negative-cost paths.
    inf = float("inf")
    while True:
        dist = [inf] * node_count
        parent_node = [-1] * node_count
        parent_edge: list[_Edge | None] = [None] * node_count
        in_queue = [False] * node_count

        dist[src] = 0.0
        queue: deque[int] = deque([src])
        in_queue[src] = True

        while queue:
            u = queue.popleft()
            in_queue[u] = False
            du = dist[u]
            for edge in adj[u]:
                if edge.cap > 0 and du + edge.cost < dist[edge.to] - _EPS:
                    dist[edge.to] = du + edge.cost
                    parent_node[edge.to] = u
                    parent_edge[edge.to] = edge
                    if not in_queue[edge.to]:
                        queue.append(edge.to)
                        in_queue[edge.to] = True

        if dist[snk] >= -_EPS:
            break

        cur = snk
        while cur != src:
            edge = parent_edge[cur]
            prev = parent_node[cur]
            assert edge is not None and prev != -1
            edge.cap -= 1
            adj[cur][edge.rev].cap += 1
            cur = prev

    matches: dict[int, tuple[int, float]] = {}
    for (ti, pj), (edge, score) in tracked_edges.items():
        if edge.cap == 0:
            matches[ti] = (pj, score)
    return matches


def _select_supervisor(
    team: TeamInput,
    problem: ProblemInput,
    supervisors: list[SupervisorInput],
    loads: dict[str, int],
) -> str | None:
    """Assigns the most suitable supervisor with available slot capacity and balanced load."""
    candidates = [s for s in supervisors if loads[s.id] < s.max_slots]
    if not candidates:
        return None

    problem_skills = _normalized_set(problem.required_skills) | _normalized_set(problem.tags)
    team_depts = _normalized_set(team.departments)
    problem_dept = problem.department.strip().lower()

    def supervisor_rank_key(sup: SupervisorInput) -> tuple[float, float, str]:
        current = loads[sup.id]
        load_ratio = current / float(max(sup.max_slots, 1))
        load_penalty = float(current) * 50.0 + load_ratio * 20.0

        sup_skills = _normalized_set(sup.expertise_areas)
        skill_fit = (
            len(problem_skills & sup_skills) / float(len(problem_skills)) if problem_skills else 0.0
        )
        sup_dept = sup.department.strip().lower()
        dept_fit = (
            1.0 if (sup_dept and (sup_dept == problem_dept or sup_dept in team_depts)) else 0.0
        )

        # Higher total_fit wins; ties broken deterministically by smallest id.
        total_fit = skill_fit * 15.0 + dept_fit * 10.0 - load_penalty
        return (-total_fit, float(current), sup.id)

    chosen = min(candidates, key=supervisor_rank_key)
    loads[chosen.id] += 1
    return chosen.id


def solve_allocations(
    teams: list[TeamInput],
    problems: list[ProblemInput],
    supervisors: list[SupervisorInput],
    *,
    allow_unranked_fallback: bool = True,
) -> SolverResult:
    """Solves optimal team->problem matching and load-balanced supervisor assignment."""
    ordered_teams = sorted(teams, key=lambda t: t.id)
    ordered_problems = sorted(problems, key=lambda p: p.id)
    ordered_supervisors = sorted(supervisors, key=lambda s: s.id)

    feasible_edges: list[list[tuple[int, float]]] = []
    size_compatible_counts: list[int] = []

    for team in ordered_teams:
        edges: list[tuple[int, float]] = []
        size_ok = 0
        for pj, problem in enumerate(ordered_problems):
            if not (problem.min_team_size <= team.size <= problem.max_team_size):
                continue
            size_ok += 1
            if not allow_unranked_fallback and problem.id not in team.preferences:
                continue
            edges.append((pj, compute_pair_score(team, problem)))
        feasible_edges.append(edges)
        size_compatible_counts.append(size_ok)

    matched_indices = _min_cost_max_flow_matching(ordered_teams, ordered_problems, feasible_edges)

    loads = {sup.id: sup.current_load for sup in ordered_supervisors}
    raw_matches: list[tuple[TeamInput, ProblemInput, float, int | None]] = []
    matched_problem_indices: set[int] = set()

    for ti, (pj, score) in matched_indices.items():
        team = ordered_teams[ti]
        problem = ordered_problems[pj]
        matched_problem_indices.add(pj)
        raw_matches.append((team, problem, score, team.preferences.get(problem.id)))

    # Process highest-scoring matches first when picking supervisors for deterministic fairness.
    raw_matches.sort(key=lambda item: (-item[2], item[0].id))

    assignments: list[MatchedAssignment] = []
    for team, problem, score, rank in raw_matches:
        sup_id = _select_supervisor(team, problem, ordered_supervisors, loads)
        assignments.append(
            MatchedAssignment(
                team_id=team.id,
                problem_id=problem.id,
                supervisor_id=sup_id,
                preference_rank=rank,
                score=score,
            )
        )

    unassigned: list[UnassignedReason] = []
    for ti, team in enumerate(ordered_teams):
        if ti in matched_indices:
            continue
        if not ordered_problems:
            reason = "No published problems available for this academic year."
        elif size_compatible_counts[ti] == 0:
            reason = (
                f"Team size ({team.size}) does not satisfy any published problem's "
                f"min/max size constraints."
            )
        elif not allow_unranked_fallback and not team.preferences:
            reason = "No preferences submitted and unranked fallback is disabled."
        else:
            reason = "All compatible problems were assigned to higher-scoring teams."
        unassigned.append(UnassignedReason(team_id=team.id, team_name=team.name, reason=reason))

    unmatched_problem_ids = tuple(
        problem.id
        for pj, problem in enumerate(ordered_problems)
        if pj not in matched_problem_indices
    )
    assignments.sort(key=lambda a: a.team_id)
    return SolverResult(
        assignments=tuple(assignments),
        unassigned=tuple(unassigned),
        unmatched_problem_ids=unmatched_problem_ids,
    )
