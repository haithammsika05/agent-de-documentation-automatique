from django.db import models


class Order(models.Model):
    """A customer order."""

    reference = models.CharField(max_length=32)
    total = models.DecimalField(max_digits=10, decimal_places=2)
