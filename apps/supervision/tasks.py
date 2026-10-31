"""Celery tasks for asynchronous Git repository activity synchronization."""

import logging

from celery import shared_task
from django.utils import timezone

from apps.supervision.models import ProjectRepositoryLink
from apps.supervision.services import extract_github_repo_slug

logger = logging.getLogger(__name__)


@shared_task(name="apps.supervision.tasks.sync_repository_activity")
def sync_repository_activity(repo_link_id: str) -> dict:
    """Fetches repository commit metrics via PyGithub strictly inside a Celery worker."""
    from github import Auth, Github, GithubException, RateLimitExceededException

    link = ProjectRepositoryLink.objects.filter(id=repo_link_id).first()
    if link is None:
        return {"status": "missing"}

    if link.provider != ProjectRepositoryLink.Provider.GITHUB:
        link.sync_status = ProjectRepositoryLink.SyncStatus.ERROR
        link.sync_error = f"Unsupported provider for async sync: {link.provider}"
        link.save(update_fields=["sync_status", "sync_error", "updated_at"])
        return {"status": "error", "reason": link.sync_error}

    try:
        slug = extract_github_repo_slug(link.repo_url)
        auth = Auth.Token(link.access_token) if link.access_token else None
        client = Github(auth=auth, timeout=10, per_page=30)
        repo = client.get_repo(slug)
        commits = list(repo.get_commits()[:30])

        contributors = sorted(
            {
                commit.commit.author.name
                for commit in commits
                if commit.commit and commit.commit.author and commit.commit.author.name
            }
        )
        latest = commits[0] if commits else None
        latest_date = (
            latest.commit.author.date.isoformat()
            if latest and latest.commit and latest.commit.author and latest.commit.author.date
            else None
        )
        link.commit_summary = {
            "repo_full_name": repo.full_name,
            "recent_commit_count": len(commits),
            "contributors": contributors,
            "latest_commit_sha": latest.sha[:12] if latest else None,
            "latest_commit_date": latest_date,
        }
        link.last_synced_at = timezone.now()
        link.sync_status = ProjectRepositoryLink.SyncStatus.SYNCED
        link.sync_error = ""
        link.save(
            update_fields=[
                "commit_summary",
                "last_synced_at",
                "sync_status",
                "sync_error",
                "updated_at",
            ]
        )
        return {"status": "synced", "recent_commit_count": len(commits)}

    except RateLimitExceededException as exc:
        logger.warning("GitHub API rate limit reached for %s: %s", link.id, exc)
        link.sync_status = ProjectRepositoryLink.SyncStatus.ERROR
        link.sync_error = "GitHub API rate limit exceeded; retry later."
        link.save(update_fields=["sync_status", "sync_error", "updated_at"])
        return {"status": "rate_limited"}

    except GithubException as exc:
        logger.warning("GitHub API error for %s: %s", link.id, exc)
        link.sync_status = ProjectRepositoryLink.SyncStatus.ERROR
        status_code = getattr(exc, "status", "unknown")
        link.sync_error = f"GitHub API error ({status_code}): unable to sync repository."
        link.save(update_fields=["sync_status", "sync_error", "updated_at"])
        return {"status": "error"}

    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected repository sync failure for %s: %s", link.id, exc)
        link.sync_status = ProjectRepositoryLink.SyncStatus.ERROR
        link.sync_error = "Temporary network or repository sync error."
        link.save(update_fields=["sync_status", "sync_error", "updated_at"])
        return {"status": "error"}
