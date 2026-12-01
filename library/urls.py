from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('login/', views.mendeley_login, name='mendeley_login'),
    path('oauth/callback/', views.mendeley_callback, name='mendeley_callback'),
    path('sync/', views.trigger_sync, name='trigger_sync'),
]
