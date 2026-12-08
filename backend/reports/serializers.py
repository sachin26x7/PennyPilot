from rest_framework import serializers

from expenses.models import ExpenseCategory, PaymentMethod


class ReportPeriodQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1900, max_value=9998, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    as_of = serializers.DateField(required=False)


class CsvExportQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=1900, max_value=9998, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    search = serializers.CharField(required=False, max_length=100, allow_blank=True)
    category = serializers.ChoiceField(
        required=False, choices=ExpenseCategory.choices, allow_blank=True
    )
    payment_method = serializers.ChoiceField(
        required=False, choices=PaymentMethod.choices, allow_blank=True
    )
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        date_from = attrs.get("date_from")
        date_to = attrs.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError({"date_to": "Must be on or after date_from."})
        return attrs
