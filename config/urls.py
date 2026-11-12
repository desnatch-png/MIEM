from django.contrib import admin
from django.urls import path
from main import views


urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.index, name='home'),
    path('description/', views.description, name='description'),
    path('navigation/', views.navigation, name='navigation'),
]