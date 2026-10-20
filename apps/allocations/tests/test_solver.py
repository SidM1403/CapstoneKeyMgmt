"""Pure-Python unit tests for the deterministic bipartite allocation solver."""

from apps.allocations.solver import (
    ProblemInput,
    SupervisorInput,
    TeamInput,
    solve_allocations,
)


def test_solver_maximizes_global_preference_utility():
    problems = [
        ProblemInput("p1", "Vision AI", "CSE", ("Python", "PyTorch"), (), 2, 4),
        ProblemInput("p2", "Cloud Mesh", "CSE", ("Go", "Docker"), (), 2, 4),
    ]
    teams = [
        TeamInput("t1", "Alpha", 3, ("CSE",), ("Python", "PyTorch"), {"p1": 1, "p2": 2}),
        TeamInput("t2", "Beta", 3, ("CSE",), ("Go",), {"p1": 1}),
    ]
    supervisors = [SupervisorInput("s1", "Dr. Rao", "CSE", ("Python", "Go"), max_slots=5)]

    result = solve_allocations(teams, problems, supervisors)
    by_team = {a.team_id: a for a in result.assignments}
    # Assigning t2 -> p1 (rank 1 = 1000) and t1 -> p2 (rank 2 = 850 + skills) beats t1->p1 + t2->p2.
    # Actually: t1->p1 (1000+90=1090) + t2->p2 (20+50=70) = 1160
    # vs t2->p1 (1000+10=1010) + t1->p2 (850+10=860) = 1870!
    assert len(result.assignments) == 2
    assert by_team["t2"].problem_id == "p1"
    assert by_team["t1"].problem_id == "p2"


def test_solver_breaks_rank_ties_by_skill_overlap():
    problems = [
        ProblemInput("p1", "ML Engine", "CSE", ("Python", "TensorFlow"), (), 2, 4),
        ProblemInput("p2", "Fallback Web", "CSE", ("HTML",), (), 2, 4),
    ]
    teams = [
        TeamInput("t1", "WeakFit", 2, ("CSE",), ("Java",), {"p1": 1, "p2": 2}),
        TeamInput("t2", "StrongFit", 2, ("CSE",), ("Python", "TensorFlow"), {"p1": 1, "p2": 2}),
    ]
    supervisors = [SupervisorInput("s1", "Prof A", "CSE", ("Python",), max_slots=3)]

    result = solve_allocations(teams, problems, supervisors)
    by_team = {a.team_id: a for a in result.assignments}
    assert by_team["t2"].problem_id == "p1"
    assert by_team["t1"].problem_id == "p2"


def test_solver_enforces_team_size_bounds_and_explains_unassigned():
    problems = [
        ProblemInput("p1", "Large Project", "CSE", ("Python",), (), 3, 5),
    ]
    teams = [
        TeamInput("t_solo", "Solo Team", 1, ("CSE",), ("Python",), {"p1": 1}),
        TeamInput("t_fit", "Valid Team", 3, ("CSE",), ("Python",), {"p1": 1}),
    ]
    supervisors = [SupervisorInput("s1", "Prof A", "CSE", ("Python",), max_slots=2)]

    result = solve_allocations(teams, problems, supervisors)
    assert len(result.assignments) == 1
    assert result.assignments[0].team_id == "t_fit"
    assert len(result.unassigned) == 1
    assert result.unassigned[0].team_id == "t_solo"
    assert "min/max size constraints" in result.unassigned[0].reason


def test_solver_respects_supervisor_capacity_and_balances_load():
    problems = [
        ProblemInput("p1", "P1", "CSE", ("Python",), (), 2, 4),
        ProblemInput("p2", "P2", "CSE", ("Python",), (), 2, 4),
        ProblemInput("p3", "P3", "CSE", ("Python",), (), 2, 4),
    ]
    teams = [
        TeamInput("t1", "T1", 2, ("CSE",), ("Python",), {"p1": 1}),
        TeamInput("t2", "T2", 2, ("CSE",), ("Python",), {"p2": 1}),
        TeamInput("t3", "T3", 2, ("CSE",), ("Python",), {"p3": 1}),
    ]
    supervisors = [
        SupervisorInput("s1", "Sup 1", "CSE", ("Python",), max_slots=1, current_load=0),
        SupervisorInput("s2", "Sup 2", "CSE", ("Python",), max_slots=2, current_load=0),
    ]

    result = solve_allocations(teams, problems, supervisors)
    assert len(result.assignments) == 3
    counts = {"s1": 0, "s2": 0}
    for assignment in result.assignments:
        assert assignment.supervisor_id in counts
        counts[assignment.supervisor_id] += 1
    assert counts["s1"] <= 1
    assert counts["s2"] <= 2
    assert counts["s1"] + counts["s2"] == 3


def test_solver_returns_none_supervisor_when_all_capacities_exhausted():
    problems = [ProblemInput("p1", "P1", "CSE", (), (), 2, 4)]
    teams = [TeamInput("t1", "T1", 2, ("CSE",), (), {"p1": 1})]
    supervisors = [SupervisorInput("s1", "Full Sup", "CSE", (), max_slots=2, current_load=2)]

    result = solve_allocations(teams, problems, supervisors)
    assert len(result.assignments) == 1
    assert result.assignments[0].supervisor_id is None


def test_solver_disables_unranked_fallback_when_requested():
    problems = [ProblemInput("p1", "P1", "CSE", (), (), 2, 4)]
    teams = [TeamInput("t1", "T1", 2, ("CSE",), (), {})]
    supervisors = []

    result = solve_allocations(teams, problems, supervisors, allow_unranked_fallback=False)
    assert len(result.assignments) == 0
    assert len(result.unassigned) == 1
    assert "No preferences submitted" in result.unassigned[0].reason
