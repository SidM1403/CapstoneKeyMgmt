"""Locust load-test suite modeling realistic P16 traffic (p95 targets: <400ms read, <800ms write).

Usage:
    locust -f tests/load/locustfile.py --host=http://localhost:8000 --users=100 -t 2m
"""

import os

from locust import HttpUser, between, task


class PublicShowcaseVisitor(HttpUser):
    """Unauthenticated traffic browsing public showcase and health endpoints."""

    wait_time = between(1, 3)
    weight = 3

    @task(3)
    def view_public_showcase(self):
        self.client.get("/showcase/")

    @task(2)
    def view_showcase_api(self):
        self.client.get("/api/v1/showcase/")

    @task(1)
    def health_check(self):
        self.client.get("/health/")


class AuthenticatedCapstoneUser(HttpUser):
    """Authenticated student/staff workflow navigating marketplace, milestones, and evaluations."""

    wait_time = between(1, 4)
    weight = 5

    def on_start(self):
        username = os.environ.get("LOCUST_USERNAME", "student1")
        password = os.environ.get("LOCUST_PASSWORD", "CapstoneDev#2026")
        login_page = self.client.get("/accounts/login/")
        csrf_token = login_page.cookies.get("csrftoken", "")
        self.client.post(
            "/accounts/login/",
            data={"username": username, "password": password, "csrfmiddlewaretoken": csrf_token},
            headers={"Referer": f"{self.host}/accounts/login/"},
        )

    @task(4)
    def browse_problem_marketplace(self):
        self.client.get("/problems/?q=ai")

    @task(3)
    def view_milestone_board(self):
        self.client.get("/milestones/")

    @task(2)
    def view_team_dashboard(self):
        self.client.get("/teams/")

    @task(2)
    def fetch_dashboards_api(self):
        self.client.get("/api/v1/dashboards/")
