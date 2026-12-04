from django.contrib import admin
from django.urls import path, include
from servicos.seguranca import LoginLimitado

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/login/', LoginLimitado.as_view(), name='login'),
    path('accounts/', include('django.contrib.auth.urls')),
    path('', include('servicos.urls')),
]
