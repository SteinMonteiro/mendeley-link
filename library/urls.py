from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('login/', views.mendeley_login, name='mendeley_login'),
    path('logout/', views.logout_mendeley, name='logout_mendeley'),
    path('oauth/callback/', views.mendeley_callback, name='mendeley_callback'),
    path('sync/', views.trigger_sync, name='trigger_sync'),
]
