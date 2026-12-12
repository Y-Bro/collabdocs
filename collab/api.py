"""Shared API behaviour: response envelope, errors and query parameters."""

import uuid
from datetime import date

from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.views import exception_handler


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This record already exists."
    default_code = "conflict"


class SimulatedFailure(APIException):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = (
        "Simulated failure: the transaction was rolled back, nothing was saved."
    )
    default_code = "simulated_failure"


class EnvelopeMixin:
    """Wrap successful responses as {"message": ..., "data": ...}."""

    def finalize_response(self, request, response, *args, **kwargs):
        if response.status_code < 400 and request.method != "OPTIONS":
            created = response.status_code == status.HTTP_201_CREATED
            response.data = {
                "message": "created" if created else "ok",
                "data": response.data,
            }
        return super().finalize_response(request, response, *args, **kwargs)


def _flatten_errors(detail, field=""):
    """Turn DRF's nested error structure into a list of readable strings."""
    if isinstance(detail, dict):
        messages = []
        for key, value in detail.items():
            if key in ("detail", "non_field_errors"):
                name = field
            else:
                name = f"{field}.{key}" if field else str(key)
            messages.extend(_flatten_errors(value, name))
        return messages
    if isinstance(detail, list):
        return [msg for item in detail for msg in _flatten_errors(item, field)]
    return [f"{field}: {detail}" if field else str(detail)]


def api_exception_handler(exc, context):
    """Every error response has the shape {"error": "..."}."""
    response = exception_handler(exc, context)
    if response is not None:
        response.data = {"error": "; ".join(_flatten_errors(response.data))}
    return response


def insert_unique(save, message):
    """Run an insert in its own atomic block and report duplicates as 409."""
    try:
        with transaction.atomic():
            return save()
    except IntegrityError as exc:
        raise Conflict(message) from exc


def uuid_param(request, name):
    value = request.query_params.get(name)
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise ValidationError({name: f"'{value}' is not a valid UUID."}) from exc


def date_param(request, name):
    value = request.query_params.get(name)
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError({name: f"'{value}' is not a YYYY-MM-DD date."}) from exc


def simulate_failure(request):
    """Demo hook to show a rollback.

    With DEBUG on, the header `X-Simulate-Failure: true` raises inside the
    surrounding transaction, after the writes have been made.
    """
    if settings.DEBUG and request.headers.get("X-Simulate-Failure") == "true":
        raise SimulatedFailure()
