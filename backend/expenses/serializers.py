from rest_framework import serializers

from .models import Expense, ExpenseCategory, Income, IncomeSource, PaymentMethod


class ExpenseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Expense
        fields = (
            "id",
            "title",
            "amount",
            "category",
            "expense_date",
            "payment_method",
            "description",
            "merchant_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class ExpenseQuerySerializer(serializers.Serializer):
    search = serializers.CharField(required=False, max_length=100)
    category = serializers.ChoiceField(
        required=False,
        choices=ExpenseCategory.choices,
    )
    payment_method = serializers.ChoiceField(
        required=False,
        choices=PaymentMethod.choices,
    )
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    ordering = serializers.ChoiceField(
        required=False,
        choices=(
            ("date", "date"),
            ("-date", "-date"),
            ("amount", "amount"),
            ("-amount", "-amount"),
        ),
    )

    def validate(self, attrs):
        date_from = attrs.get("date_from")
        date_to = attrs.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError(
                {"date_to": "Must be on or after date_from."}
            )
        return attrs


class SuggestCategorySerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    merchant_name = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    description = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ReceiptOCRSerializer(serializers.Serializer):
    receipt_text = serializers.CharField(max_length=4000, required=False, allow_blank=True, default="")
    file = serializers.FileField(required=False)

    def validate(self, attrs):
        if not attrs.get("receipt_text", "").strip() and not attrs.get("file"):
            raise serializers.ValidationError(
                "Provide a receipt image/text file or paste receipt/UPI text."
            )
        return attrs


class IncomeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Income
        fields = (
            "id",
            "title",
            "amount",
            "source",
            "income_date",
            "description",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class IncomeQuerySerializer(serializers.Serializer):
    search = serializers.CharField(required=False, max_length=100)
    source = serializers.ChoiceField(required=False, choices=IncomeSource.choices)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    ordering = serializers.ChoiceField(
        required=False,
        choices=(
            ("date", "date"),
            ("-date", "-date"),
            ("amount", "amount"),
            ("-amount", "-amount"),
        ),
    )

    def validate(self, attrs):
        date_from = attrs.get("date_from")
        date_to = attrs.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError(
                {"date_to": "Must be on or after date_from."}
            )
        return attrs


class SuggestCategorySerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    merchant_name = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    description = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ReceiptOCRSerializer(serializers.Serializer):
    receipt_text = serializers.CharField(max_length=4000, required=False, allow_blank=True, default="")
    file = serializers.FileField(required=False)

    def validate(self, attrs):
        if not attrs.get("receipt_text", "").strip() and not attrs.get("file"):
            raise serializers.ValidationError(
                "Provide a receipt image/text file or paste receipt/UPI text."
            )
        return attrs
