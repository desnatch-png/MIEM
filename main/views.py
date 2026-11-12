from django.http import HttpResponse
from django.shortcuts import render

def index(request):
    return render(request, 'main/index.html')


def description(request):
    return render(request, 'main/description.html')


def navigation(request):
    return render(request, 'main/navigation.html')