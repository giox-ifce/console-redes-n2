from django.apps import AppConfig


class ServicosConfig(AppConfig):
    name = 'servicos'

    def ready(self):
        from . import seguranca  # noqa: F401  (registra os sinais de login e logout)
