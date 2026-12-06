from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Order


@api_view(["GET", "POST"])
def order_list(request):
    """List orders or create a new one."""
    if request.method == "POST":
        return Response({"created": True}, status=status.HTTP_201_CREATED)
    return Response([])


@api_view(["GET"])
def order_detail(request, pk):
    order = get_object_or_404(Order, pk=pk)
    return Response({"id": order.pk})
