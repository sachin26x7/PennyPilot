from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .context_builder import build_financial_context
from .llm_client import (
    AIAuthError,
    AINotConfiguredError,
    AIProviderError,
    AIRateLimitError,
    generate_grounded_reply,
    get_ai_status,
)
from .models import ChatMessage, ChatSession
from .serializers import (
    AIChatInputSerializer,
    ChatMessageSerializer,
    ChatSessionDetailSerializer,
    ChatSessionListSerializer,
)
from .throttles import AIChatRateThrottle


def _snapshot_from_context(context):
    cur = context["current_month_summary"]
    ml = context["ml_forecast"]
    return {
        "period": cur["period"],
        "monthly_expenses": cur["monthly_expenses"],
        "monthly_budget": cur["monthly_budget"],
        "remaining_budget": cur["remaining_budget"],
        "monthly_income": cur["monthly_income"],
        "estimated_eom": ml["end_of_month_estimate"]["expected"]
        if ml.get("end_of_month_estimate")
        else None,
        "next_month_forecast": ml["next_month_forecast"]["expected"]
        if ml.get("next_month_forecast")
        else None,
    }


class AIStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        context = build_financial_context(request.user)
        return Response(
            {
                **get_ai_status(),
                "context_snapshot": _snapshot_from_context(context),
            }
        )


class ChatSessionListCreateView(generics.ListCreateAPIView):
    serializer_class = ChatSessionListSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return ChatSession.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ChatSessionDetailView(generics.RetrieveDestroyAPIView):
    serializer_class = ChatSessionDetailSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return ChatSession.objects.filter(user=self.request.user).prefetch_related(
            "messages"
        )


class AIChatView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIChatRateThrottle]

    def post(self, request):
        input_serializer = AIChatInputSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        message_text = input_serializer.validated_data["message"]
        session_id = input_serializer.validated_data.get("session_id")

        session = None
        history = []
        if session_id is not None:
            session = get_object_or_404(ChatSession, pk=session_id, user=request.user)
            history = list(
                session.messages.order_by("created_at", "id").values("role", "content")
            )

        context = build_financial_context(request.user, message_text=message_text)

        try:
            reply_text = generate_grounded_reply(
                user_message=message_text,
                financial_context=context,
                history=history,
            )
        except AINotConfiguredError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except AIRateLimitError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        except (AIAuthError, AIProviderError) as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        with transaction.atomic():
            if session is None:
                title = message_text[:80] + ("…" if len(message_text) > 80 else "")
                session = ChatSession.objects.create(user=request.user, title=title)
            elif session.title == "Financial conversation" and not history:
                session.title = message_text[:80] + ("…" if len(message_text) > 80 else "")
                session.save(update_fields=["title", "updated_at"])

            user_msg = ChatMessage.objects.create(
                session=session,
                role=ChatMessage.ROLE_USER,
                content=message_text,
            )
            assistant_msg = ChatMessage.objects.create(
                session=session,
                role=ChatMessage.ROLE_ASSISTANT,
                content=reply_text,
                metadata={
                    "provider": get_ai_status()["provider"],
                    "model": get_ai_status()["model"],
                    "as_of_date": context["as_of_date"],
                },
            )
            session.save(update_fields=["updated_at"])

        return Response(
            {
                "session_id": session.id,
                "title": session.title,
                "user_message": ChatMessageSerializer(user_msg).data,
                "assistant_message": ChatMessageSerializer(assistant_msg).data,
                "context_snapshot": _snapshot_from_context(context),
            },
            status=status.HTTP_200_OK,
        )
