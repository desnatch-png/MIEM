"""
Страницы приложения MIEM и построение одного маршрута между входами.

Модуль отвечает за:
- отображение главной и информационной страниц;
- приём формы выбора входов и способа передвижения;
- вызов алгоритма поиска маршрута (routing.find_route);
- подготовку SVG-карты маршрута для показа в шаблоне.
"""

import logging
from base64 import b64encode
from math import isfinite
from pathlib import Path
from xml.etree import ElementTree as ET

from django.db import DatabaseError
from django.shortcuts import render

from .instructions import generate_instructions
from .interface import map_as_str
from .models import Entrance, Participant
from .routing import RouteError, find_route

logger = logging.getLogger(__name__)

MODES = {
    "any": "Любой маршрут",
    "lift": "Только лифты",
    "stairs": "Только лестницы",
}


def index(request):
    """
    Главная страница приложения.

    :param request: HTTP-запрос
    :type request: HttpRequest
    :returns: Страница main/index.html
    :rtype: HttpResponse
    """
    return render(request, "main/index.html")


def description(request):
    """
    Страница с информацией о проекте и списком участников.

    :param request: HTTP-запрос
    :type request: HttpRequest
    :returns: Страница main/description.html
    :rtype: HttpResponse
    :raises DatabaseError: Если не удалось получить участников (возвращает 503)
    """
    try:
        participants = list(Participant.objects.all())
    except DatabaseError:
        logger.exception("Не удалось получить участников")
        return render(request, "main/description.html", {
            "error": "Список участников временно недоступен.",
        }, status=503)
    return render(request, "main/description.html", {
        "participants": participants,
    })


def get_entrances():
    """
    Возвращает все входы с предзагрузкой комнат и этажей.

    :returns: Список объектов Entrance, упорядоченный по аудитории и этажу
    :rtype: list[Entrance]
    """
    entries = Entrance.objects.select_related("room", "node__floor")
    ordered = entries.order_by(
        "room__number", "room__building", "node__floor__number", "pk"
    )
    return list(ordered)


def find_entrance(value, entries):
    """
    Находит вход по подписи или номеру аудитории.

    :param value: Текст из поля формы
    :type value: str
    :param entries: Список загруженных входов
    :type entries: list[Entrance]
    :returns: Подходящий объект Entrance
    :rtype: Entrance
    :raises ValueError: Если значение пустое, не найдено или неоднозначно
    """
    key = value.strip().casefold()
    if not key:
        raise ValueError("Укажите обе аудитории.")
    matches = []
    for entry in entries:
        label = entry.display_label.casefold()
        number = entry.room.number.casefold()
        if key == number or key == label:
            matches.append(entry)
    if not matches:
        raise ValueError(f"Вход «{value}» не найден.")
    if len(matches) > 1:
        raise ValueError(f"Уточните корпус и вход для «{value}» в списке.")
    return matches[0]


def read_form(query):
    """
    Читает GET-параметры формы и сохраняет их для повторного показа.

    :param query: Параметры запроса (request.GET)
    :type query: QueryDict
    :returns: Начальный контекст страницы (modes, start, end, mode)
    :rtype: dict
    """
    context = {"modes": MODES}
    for key in ("start", "end"):
        context[key] = query.get(key, "").strip()
    context["mode"] = query.get("mode", "any")
    return context


def build_route(context):
    """
    Разрешает входы из формы и выполняет поиск маршрута.

    :param context: Контекст с полями формы и списком entrances
    :type context: dict
    :returns: Словарь с результатом find_route
    :rtype: dict
    :raises ValueError: Если выбор пользователя некорректен или пути нет
    :raises RouteError: При ошибке в графе
    """
    mode = context["mode"]
    if mode not in MODES:
        raise ValueError("Выберите способ перемещения из списка.")
    entries = context["entrances"]
    origin = find_entrance(context["start"], entries)
    target = find_entrance(context["end"], entries)
    if origin.node_id == target.node_id:
        raise ValueError("Вы уже у выбранного входа.")
    route = find_route(origin, target, mode)
    if route is None:
        raise ValueError("Пути нет. Попробуйте другой способ перемещения.")
    return route


def plan_size(image):
    """
    Читает размеры SVG-плана из его viewBox.

    :param image: Путь к плану относительно main/static
    :type image: str
    :returns: Ширина и высота плана в единицах SVG
    :rtype: tuple[float, float]
    :raises ValueError: Если путь или размеры плана некорректны
    """
    base = Path("main/static").resolve()
    path = (base / image).resolve()
    if not image or not path.is_relative_to(base):
        raise ValueError("Проверьте путь к карте.")
    with path.open("rb") as stream:
        _, root = next(ET.iterparse(stream, events=("start",)))
    values = root.get("viewBox", "").split()
    if len(values) != 4:
        raise ValueError("В плане отсутствует корректный viewBox.")
    width, height = map(float, values[2:])
    if not all(isfinite(x) and x > 0 for x in (width, height)):
        raise ValueError("Некорректные размеры плана.")
    return width, height


def combined_map(route):
    """
    Собирает SVG-карту маршрута и возвращает её как data URI.

    :param route: Проверенный маршрут с вершинами и рёбрами
    :type route: dict
    :returns: Адрес изображения SVG в формате data URI
    :rtype: str
    :raises ValueError: При несовпадении числа планов или неверном пути
    """
    sizes = {}
    previous = None
    width = height = count = 0
    for node in route["nodes"]:
        if node.floor_id == previous:
            continue
        previous = node.floor_id
        image = node.floor.image
        if image not in sizes:
            sizes[image] = plan_size(image)
        w, h = sizes[image]
        width = max(width, w)
        height += h
        count += 1

    svg = map_as_str(route["edges"])
    root = ET.fromstring(svg)
    if len(root) != count:
        raise ValueError("Число карт не совпало с маршрутом.")
    root.attrib.pop("transform", None)
    root.set("viewBox", f"0 0 {width:g} {height:g}")
    root.set("width", str(width))
    root.set("height", str(height))
    data = ET.tostring(root, encoding="utf-8")
    encoded = b64encode(data).decode("ascii")
    return "data:image/svg+xml;base64," + encoded


def route_context(route):
    """
    Формирует контекст шаблона для готового маршрута.

    :param route: Результат find_route
    :type route: dict
    :returns: Словарь с инструкциями, стоимостью и map_url или map_notice
    :rtype: dict
    """
    texts = generate_instructions(route)
    result = {"instructions": texts, "cost": route["cost"]}
    try:
        result["map_url"] = combined_map(route)
    except (OSError, ET.ParseError, ValueError, KeyError, IndexError):
        logger.exception("Ошибка подготовки карты")
        result["map_notice"] = "Карта недоступна. Следуйте подсказкам."
    return result


def navigation(request):
    """
    Страница построения маршрута между выбранными входами.

    Если параметры start и end не переданы, показывает только форму.
    Если переданы — строит маршрут и передаёт в шаблон карту и инструкции.

    :param request: HTTP-запрос с параметрами start, end, mode
    :type request: HttpRequest
    :returns: Страница main/navigation.html с кодом 200, 400 или 503
    :rtype: HttpResponse
    """
    context = read_form(request.GET)
    status = 200
    try:
        context["entrances"] = get_entrances()
        if "start" in request.GET or "end" in request.GET:
            route = build_route(context)
            context.update(route_context(route))
    except (ValueError, RouteError) as error:
        context["error"] = str(error)
        status = 400
    except DatabaseError:
        logger.exception("Ошибка получения маршрута")
        context["error"] = "База данных временно недоступна."
        status = 503
    return render(request, "main/navigation.html", context, status=status)
