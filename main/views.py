from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from .models import Node, Edge

from .interface import map_as_str
from .routing import find_route


def index(request):
    return render(request, 'main/index.html')


def description(request):
    return render(request, 'main/description.html')


def navigation(request):
    id1, id2 = 516, 141     # EXAMPLE VALUES
    n1, n2 = get_object_or_404(Node, pk=516), get_object_or_404(Node, pk=141)
    edges = find_route(n1, n2)["edges"]
    map_svg = map_as_str(edges)
    map_svg_fix = map_svg.replace("ns0:", "")
    return render(request, 'main/navigation.html', {"map_svg": map_svg_fix})