from django.shortcuts import get_object_or_404
from rest_framework import permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CategoryBudget, MonthlyBudget, SavingsGoal
from .serializers import (
    BudgetPeriodQuerySerializer,
    CategoryBudgetSerializer,
    MonthlyBudgetSerializer,
    SavingsGoalSerializer,
)
from .services import get_budget_alerts, get_spending_by_period


class MonthlyBudgetViewSet(viewsets.ModelViewSet):
    serializer_class = MonthlyBudgetSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = MonthlyBudget.objects.filter(user=self.request.user).prefetch_related(
            "category_budgets"
        )
        filters = BudgetPeriodQuerySerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        if "year" in values:
            queryset = queryset.filter(year=values["year"])
        if "month" in values:
            queryset = queryset.filter(month=values["month"])
        return queryset

    def summary_context(self, budgets):
        context = self.get_serializer_context()
        context["spending"] = get_spending_by_period(budgets)
        return context

    def list(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        budgets = list(page if page is not None else queryset)
        serializer = self.get_serializer(
            budgets,
            many=True,
            context=self.summary_context(budgets),
        )
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    def retrieve(self, request, *args, **kwargs):
        budget = self.get_object()
        serializer = self.get_serializer(
            budget,
            context=self.summary_context([budget]),
        )
        return Response(serializer.data)

    def create(self, request, *args, **kwargs):
        input_serializer = self.get_serializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        budget = input_serializer.save(user=request.user)
        output_serializer = self.get_serializer(
            budget,
            context=self.summary_context([budget]),
        )
        headers = self.get_success_headers(output_serializer.data)
        return Response(
            output_serializer.data,
            status=status.HTTP_201_CREATED,
            headers=headers,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        budget = self.get_object()
        input_serializer = self.get_serializer(
            budget,
            data=request.data,
            partial=partial,
        )
        input_serializer.is_valid(raise_exception=True)
        budget = input_serializer.save()
        output_serializer = self.get_serializer(
            budget,
            context=self.summary_context([budget]),
        )
        return Response(output_serializer.data)


class CategoryBudgetListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_monthly_budget(self, request, monthly_budget_id):
        return get_object_or_404(
            MonthlyBudget,
            pk=monthly_budget_id,
            user=request.user,
        )

    def get(self, request, monthly_budget_id):
        monthly_budget = self.get_monthly_budget(request, monthly_budget_id)
        category_budgets = monthly_budget.category_budgets.all()
        serializer = CategoryBudgetSerializer(
            category_budgets,
            many=True,
            context={
                "monthly_budget": monthly_budget,
                "spending": get_spending_by_period([monthly_budget]),
            },
        )
        return Response(serializer.data)

    def post(self, request, monthly_budget_id):
        monthly_budget = self.get_monthly_budget(request, monthly_budget_id)
        serializer = CategoryBudgetSerializer(
            data=request.data,
            context={"monthly_budget": monthly_budget},
        )
        serializer.is_valid(raise_exception=True)
        category_budget = serializer.save(monthly_budget=monthly_budget)
        output_serializer = CategoryBudgetSerializer(
            category_budget,
            context={
                "monthly_budget": monthly_budget,
                "spending": get_spending_by_period([monthly_budget]),
            },
        )
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)


class CategoryBudgetDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_objects(self, request, monthly_budget_id, category_budget_id):
        monthly_budget = get_object_or_404(
            MonthlyBudget,
            pk=monthly_budget_id,
            user=request.user,
        )
        category_budget = get_object_or_404(
            CategoryBudget,
            pk=category_budget_id,
            monthly_budget=monthly_budget,
        )
        return monthly_budget, category_budget

    def get_serializer_context(self, monthly_budget):
        return {
            "monthly_budget": monthly_budget,
            "spending": get_spending_by_period([monthly_budget]),
        }

    def get(self, request, monthly_budget_id, category_budget_id):
        monthly_budget, category_budget = self.get_objects(
            request, monthly_budget_id, category_budget_id
        )
        serializer = CategoryBudgetSerializer(
            category_budget,
            context=self.get_serializer_context(monthly_budget),
        )
        return Response(serializer.data)

    def patch(self, request, monthly_budget_id, category_budget_id):
        return self.update(
            request,
            monthly_budget_id,
            category_budget_id,
            partial=True,
        )

    def put(self, request, monthly_budget_id, category_budget_id):
        return self.update(
            request,
            monthly_budget_id,
            category_budget_id,
            partial=False,
        )

    def update(self, request, monthly_budget_id, category_budget_id, partial):
        monthly_budget, category_budget = self.get_objects(
            request, monthly_budget_id, category_budget_id
        )
        serializer = CategoryBudgetSerializer(
            category_budget,
            data=request.data,
            partial=partial,
            context={"monthly_budget": monthly_budget},
        )
        serializer.is_valid(raise_exception=True)
        category_budget = serializer.save()
        output_serializer = CategoryBudgetSerializer(
            category_budget,
            context=self.get_serializer_context(monthly_budget),
        )
        return Response(output_serializer.data)

    def delete(self, request, monthly_budget_id, category_budget_id):
        _, category_budget = self.get_objects(
            request, monthly_budget_id, category_budget_id
        )
        category_budget.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BudgetAlertsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        query = BudgetPeriodQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return Response(get_budget_alerts(request.user, **query.validated_data))


class SavingsGoalViewSet(viewsets.ModelViewSet):
    serializer_class = SavingsGoalSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return SavingsGoal.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
