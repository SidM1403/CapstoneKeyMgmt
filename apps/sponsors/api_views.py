"""DRF ViewSets for sponsors, agreements, and payment milestones."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.common.permissions import IsSameInstitution
from apps.common.services import get_client_ip
from apps.sponsors.permissions import CanAccessSponsorModule, CanManageSponsors
from apps.sponsors.selectors import (
    get_visible_agreements_for_user,
    get_visible_payment_milestones_for_user,
    get_visible_sponsors_for_user,
)
from apps.sponsors.serializers import (
    PaymentMilestoneSerializer,
    SponsorSerializer,
    SponsorshipAgreementSerializer,
)
from apps.sponsors.services import (
    add_payment_milestone,
    create_sponsorship_agreement,
    mark_payment_milestone_paid,
    onboard_sponsor,
    verify_sponsor,
)


class SponsorViewSet(viewsets.ModelViewSet):
    serializer_class = SponsorSerializer
    permission_classes = [IsAuthenticated, CanAccessSponsorModule, IsSameInstitution]

    def get_queryset(self):
        return get_visible_sponsors_for_user(self.request.user)

    def perform_create(self, serializer):
        sponsor = onboard_sponsor(
            user=self.request.user,
            institution=self.request.user.institution,
            ip_address=get_client_ip(self.request),
            **serializer.validated_data,
        )
        serializer.instance = sponsor

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated, CanManageSponsors, IsSameInstitution],
    )
    def verify(self, request, pk=None):
        sponsor = self.get_object()
        approve = bool(request.data.get("approve", True))
        updated = verify_sponsor(
            sponsor_id=sponsor.id,
            actor=request.user,
            approve=approve,
            ip_address=get_client_ip(request),
        )
        return Response(self.get_serializer(updated).data, status=status.HTTP_200_OK)


class SponsorshipAgreementViewSet(viewsets.ModelViewSet):
    serializer_class = SponsorshipAgreementSerializer
    permission_classes = [IsAuthenticated, CanAccessSponsorModule, IsSameInstitution]

    def get_queryset(self):
        return get_visible_agreements_for_user(self.request.user)

    def perform_create(self, serializer):
        sponsor = get_visible_sponsors_for_user(self.request.user).first()
        if sponsor is None:
            raise ValidationError("Sponsor profile is required before creating an agreement.")
        try:
            agreement = create_sponsorship_agreement(
                sponsor=sponsor,
                problem_statement_id=serializer.validated_data["problem_statement"].id,
                ip_terms=serializer.validated_data["ip_terms"],
                total_amount=serializer.validated_data["total_amount"],
                agreement_document=serializer.validated_data.get("agreement_document"),
                status=serializer.validated_data.get("status", "draft"),
                actor=self.request.user,
                ip_address=get_client_ip(self.request),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc)) from exc
        serializer.instance = agreement


class PaymentMilestoneViewSet(viewsets.ModelViewSet):
    serializer_class = PaymentMilestoneSerializer
    permission_classes = [IsAuthenticated, CanAccessSponsorModule, IsSameInstitution]

    def get_queryset(self):
        return get_visible_payment_milestones_for_user(self.request.user)

    def perform_create(self, serializer):
        try:
            milestone = add_payment_milestone(
                agreement_id=serializer.validated_data["agreement"].id,
                title=serializer.validated_data["title"],
                amount=serializer.validated_data["amount"],
                due_date=serializer.validated_data["due_date"],
                reference_note=serializer.validated_data.get("reference_note", ""),
                actor=self.request.user,
                ip_address=get_client_ip(self.request),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc)) from exc
        serializer.instance = milestone

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated, CanManageSponsors, IsSameInstitution],
    )
    def mark_paid(self, request, pk=None):
        milestone = self.get_object()
        try:
            updated = mark_payment_milestone_paid(
                milestone_id=milestone.id,
                actor=request.user,
                reference_note=request.data.get("reference_note", ""),
                ip_address=get_client_ip(request),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response(self.get_serializer(updated).data, status=status.HTTP_200_OK)
