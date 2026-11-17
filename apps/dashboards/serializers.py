"""OpenAPI-typed DRF Serializers for Dashboard Analytics."""

from rest_framework import serializers


class DepartmentProgressItemSerializer(serializers.Serializer):
    department = serializers.CharField()
    project_count = serializers.IntegerField()
    total_milestones = serializers.IntegerField()
    completed_milestones = serializers.IntegerField()
    overdue_milestones = serializers.IntegerField()
    completion_rate_pct = serializers.FloatField()


class DepartmentProgressMetricsSerializer(serializers.Serializer):
    total_projects = serializers.IntegerField()
    total_milestones = serializers.IntegerField()
    completed_milestones = serializers.IntegerField()
    overdue_milestones = serializers.IntegerField()
    completion_rate_pct = serializers.FloatField()
    departments = DepartmentProgressItemSerializer(many=True)


class ExaminerVarianceItemSerializer(serializers.Serializer):
    examiner_id = serializers.CharField()
    examiner_name = serializers.CharField()
    evaluation_count = serializers.IntegerField()
    mean_score = serializers.CharField()
    min_score = serializers.CharField()
    max_score = serializers.CharField()
    stddev = serializers.CharField()
    deviation_from_overall_mean = serializers.CharField()


class ExaminerVarianceMetricsSerializer(serializers.Serializer):
    total_final_evaluations = serializers.IntegerField()
    overall_mean_score = serializers.CharField()
    overall_stddev = serializers.CharField()
    examiners = ExaminerVarianceItemSerializer(many=True)


class DashboardOverviewResponseSerializer(serializers.Serializer):
    department_progress = DepartmentProgressMetricsSerializer()
    similarity = serializers.DictField()
    outcomes = serializers.DictField()
    supervisors = serializers.ListField(child=serializers.DictField())
