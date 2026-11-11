from django.db import models

# Create your models here.


class AlteracaoHostname(models.Model):
    usuario = models.CharField(max_length=150)
    original = models.CharField(max_length=64)
    novo = models.CharField(max_length=64)
    criado = models.DateTimeField(auto_now_add=True)
    restaurado = models.BooleanField(default=False)
