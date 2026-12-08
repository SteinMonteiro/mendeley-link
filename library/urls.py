from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('login/', views.mendeley_login, name='mendeley_login'),
    path('logout/', views.logout_mendeley, name='logout_mendeley'),
    path('oauth/callback/', views.mendeley_callback, name='mendeley_callback'),
    path('sync/', views.trigger_sync, name='trigger_sync'),
    path('sync/document/<int:document_id>/', views.sync_document, name='sync_document'),
    path('sync/folder/', views.sync_folder_all, name='sync_folder_all'),
    path('download/', views.download_zip, name='download_zip'),
]
