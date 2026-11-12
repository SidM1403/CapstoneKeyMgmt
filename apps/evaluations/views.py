"""Thin CBVs & HTMX endpoints for Examiner Scoring, Rubric Builder, Viva Scheduler & Moderation."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from apps.accounts.roles import ROLE_EXAMINER, ROLE_STUDENT, ROLE_SUPERVISOR
from apps.common.permissions import RoleRequiredMixin, user_has_any_role
from apps.common.services import get_client_ip
from apps.evaluations.forms import ModerationResolveForm, RubricCreateForm, VivaScheduleForm
from apps.evaluations.models import Rubric
from apps.evaluations.permissions import (
    COORDINATOR_ADMIN_ROLES,
    EVALUATION_STAFF_ROLES,
    MODERATION_STAFF_ROLES,
    DenySponsorsMixin,
)
from apps.evaluations.selectors import (
    get_examiner_scoring_queue,
    get_visible_moderations_for_user,
    get_visible_rubrics_for_user,
    get_visible_vivas_for_user,
)
from apps.evaluations.services import (
    create_rubric,
    generate_viva_ics,
    resolve_moderation,
    schedule_viva,
    submit_evaluation,
)


def _format_exc(exc: Exception) -> str:
    return "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)


def _build_scoring_card_context(viva, rubrics: list[Rubric], user, *, is_examiner: bool) -> dict:
    my_evals = getattr(viva.allocation, "my_evaluations", None)
    if my_evals is None:
        my_evals = list(viva.allocation.evaluations.filter(examiner=user).select_related("rubric"))
    eval_by_rubric = {ev.rubric_id: ev for ev in my_evals}
    default_rubric = rubrics[0] if rubrics else None
    existing_eval = eval_by_rubric.get(default_rubric.id) if default_rubric else None
    return {
        "viva": viva,
        "allocation": viva.allocation,
        "rubrics": rubrics,
        "default_rubric": default_rubric,
        "existing_eval": existing_eval,
        "can_score": is_examiner and user in viva.examiners.all(),
    }


class ExaminerScoringQueueView(DenySponsorsMixin, RoleRequiredMixin, View):
    """High-speed batch examiner scoring interface (prefetch-optimized for 20+ projects/day)."""

    required_roles = EVALUATION_STAFF_ROLES

    def get(self, request):
        vivas = list(get_examiner_scoring_queue(request.user))
        rubrics = list(get_visible_rubrics_for_user(request.user).filter(is_active=True))
        is_examiner = request.user.has_role(ROLE_EXAMINER)
        cards = [
            _build_scoring_card_context(v, rubrics, request.user, is_examiner=is_examiner)
            for v in vivas
        ]
        return render(
            request,
            "evaluations/examiner_queue.html",
            {
                "cards": cards,
                "rubrics": rubrics,
                "is_coordinator": user_has_any_role(request.user, COORDINATOR_ADMIN_ROLES),
            },
        )


class SubmitEvaluationView(DenySponsorsMixin, RoleRequiredMixin, View):
    """HTMX-enabled rubric score submission (supports inline Save and Save & Next)."""

    required_roles = (ROLE_EXAMINER,)

    def post(self, request, allocation_id):
        rubric_id = request.POST.get("rubric_id")
        if not rubric_id:
            if request.headers.get("HX-Request") == "true":
                return HttpResponse("Rubric selection is required.", status=400)
            messages.error(request, _("Rubric selection is required."))
            return redirect("evaluations:examiner_queue")

        rubric = get_visible_rubrics_for_user(request.user).filter(id=rubric_id).first()
        if rubric is None:
            if request.headers.get("HX-Request") == "true":
                return HttpResponse("Rubric not found.", status=404)
            messages.error(request, _("Rubric not found."))
            return redirect("evaluations:examiner_queue")

        scores_dict = {}
        for crit in rubric.criteria:
            key = crit["key"]
            if f"score_{key}" in request.POST:
                scores_dict[key] = request.POST.get(f"score_{key}", "")

        is_final = request.POST.get("is_final", "true").lower() in ("true", "1", "on", "yes")
        comments = request.POST.get("comments", "")

        try:
            evaluation = submit_evaluation(
                allocation_id=allocation_id,
                examiner=request.user,
                rubric_id=rubric.id,
                scores_dict=scores_dict,
                comments=comments,
                is_final=is_final,
                ip_address=get_client_ip(request),
            )
            save_msg = (
                _("Final evaluation submitted and locked.")
                if evaluation.is_final
                else _("Evaluation draft saved.")
            )
        except ValidationError as exc:
            if request.headers.get("HX-Request") == "true":
                return HttpResponse(_format_exc(exc), status=400)
            messages.error(request, _format_exc(exc))
            return redirect("evaluations:examiner_queue")
        except PermissionDenied as exc:
            if request.headers.get("HX-Request") == "true":
                return HttpResponse(str(exc), status=403)
            raise

        if request.headers.get("HX-Request") == "true":
            viva = (
                get_examiner_scoring_queue(request.user).filter(allocation_id=allocation_id).first()
            )
            rubrics = list(get_visible_rubrics_for_user(request.user).filter(is_active=True))
            if viva is not None:
                ctx = _build_scoring_card_context(viva, rubrics, request.user, is_examiner=True)
                ctx["just_saved"] = save_msg
                ctx["advance_next"] = request.POST.get("advance_next") == "1"
                return render(request, "evaluations/partials/_project_score_card.html", ctx)
            return HttpResponse(save_msg, status=200)

        messages.success(request, save_msg)
        return redirect("evaluations:examiner_queue")


class RubricListCreateView(DenySponsorsMixin, RoleRequiredMixin, View):
    required_roles = EVALUATION_STAFF_ROLES

    def get(self, request):
        return render(
            request,
            "evaluations/rubrics.html",
            {
                "rubrics": get_visible_rubrics_for_user(request.user),
                "form": RubricCreateForm(),
                "can_manage": user_has_any_role(request.user, COORDINATOR_ADMIN_ROLES),
            },
        )

    def post(self, request):
        if not user_has_any_role(request.user, COORDINATOR_ADMIN_ROLES):
            raise PermissionDenied("Only coordinators or administrators may create rubrics.")
        form = RubricCreateForm(request.POST)
        if form.is_valid():
            try:
                create_rubric(
                    actor=request.user,
                    name=form.cleaned_data["name"],
                    programme=form.cleaned_data["programme"],
                    criteria=form.cleaned_data["criteria_json"],
                    divergence_threshold_pct=form.cleaned_data["divergence_threshold_pct"],
                    ip_address=get_client_ip(request),
                )
                messages.success(request, _("Rubric created successfully."))
                return redirect("evaluations:rubrics")
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, _format_exc(exc))
        else:
            messages.error(request, _("Please correct the rubric form errors."))
        return render(
            request,
            "evaluations/rubrics.html",
            {
                "rubrics": get_visible_rubrics_for_user(request.user),
                "form": form,
                "can_manage": True,
            },
        )


class VivaScheduleListCreateView(DenySponsorsMixin, RoleRequiredMixin, View):
    required_roles = (*EVALUATION_STAFF_ROLES, ROLE_SUPERVISOR, ROLE_STUDENT)

    def get(self, request):
        can_manage = user_has_any_role(request.user, COORDINATOR_ADMIN_ROLES)
        form = VivaScheduleForm(institution_id=request.user.institution_id) if can_manage else None
        return render(
            request,
            "evaluations/vivas.html",
            {
                "vivas": get_visible_vivas_for_user(request.user),
                "form": form,
                "can_manage": can_manage,
            },
        )

    def post(self, request):
        if not user_has_any_role(request.user, COORDINATOR_ADMIN_ROLES):
            raise PermissionDenied("Only coordinators or administrators may schedule vivas.")
        form = VivaScheduleForm(request.POST, institution_id=request.user.institution_id)
        if form.is_valid():
            try:
                schedule_viva(
                    actor=request.user,
                    allocation_id=form.cleaned_data["allocation_id"],
                    scheduled_at=form.cleaned_data["scheduled_at"],
                    venue=form.cleaned_data["venue"],
                    examiner_ids=form.cleaned_data["examiner_ids"],
                    notes=form.cleaned_data["notes"],
                    ip_address=get_client_ip(request),
                )
                messages.success(request, _("Viva session scheduled and notifications dispatched."))
                return redirect("evaluations:vivas")
            except (ValidationError, PermissionDenied) as exc:
                messages.error(request, _format_exc(exc))
        else:
            messages.error(request, _("Please verify the viva scheduling inputs."))
        return render(
            request,
            "evaluations/vivas.html",
            {
                "vivas": get_visible_vivas_for_user(request.user),
                "form": form,
                "can_manage": True,
            },
        )


class VivaScheduleIcsDownloadView(DenySponsorsMixin, RoleRequiredMixin, View):
    required_roles = (*EVALUATION_STAFF_ROLES, ROLE_SUPERVISOR, ROLE_STUDENT)

    def get(self, request, pk):
        try:
            filename, payload = generate_viva_ics(viva_id=pk, user=request.user)
        except ValidationError as exc:
            messages.error(request, _format_exc(exc))
            return redirect("evaluations:vivas")
        resp = HttpResponse(payload, content_type="text/calendar; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp


class ModerationQueueView(DenySponsorsMixin, RoleRequiredMixin, View):
    required_roles = MODERATION_STAFF_ROLES

    def get(self, request):
        status_filter = request.GET.get("status", "")
        return render(
            request,
            "evaluations/moderation_queue.html",
            {
                "moderations": get_visible_moderations_for_user(
                    request.user, status_filter=status_filter
                ),
                "status_filter": status_filter,
                "resolve_form": ModerationResolveForm(),
                "can_resolve": user_has_any_role(request.user, COORDINATOR_ADMIN_ROLES),
            },
        )


class ResolveModerationView(DenySponsorsMixin, RoleRequiredMixin, View):
    required_roles = COORDINATOR_ADMIN_ROLES

    def post(self, request, pk):
        form = ModerationResolveForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Invalid moderation resolution input."))
            return redirect("evaluations:moderation_queue")
        try:
            resolve_moderation(
                moderation_id=pk,
                moderator=request.user,
                moderated_score=form.cleaned_data["moderated_score"],
                resolution=form.cleaned_data["resolution"],
                ip_address=get_client_ip(request),
            )
            messages.success(request, _("Moderation ticket resolved."))
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, _format_exc(exc))
        return redirect("evaluations:moderation_queue")
