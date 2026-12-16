"""
Поиск маршрутов по графу здания.

Модуль использует модели из main.models:
    Room, Entrance, Node, Edge, EdgeKind, Floor.

Режимы маршрутизации:
    "any"      — все виды связей;
    "stairs"   — коридоры, переходы и лестницы (без лифтов);
    "elevator" — коридоры, переходы и лифты (без лестниц);
    "lift"     — псевдоним режима "elevator".

Основная функция:
    find_route(start_room, end_room, mode)

Если переданы Room, учитываются все входы обеих аудиторий.
Если переданы Entrance, Node или ID вершины,
используется конкретная дверь или вершина.
"""

from collections import defaultdict
from heapq import heappop, heappush
from itertools import count
from math import isfinite

from .models import (
    Edge,
    EdgeKind,
    Entrance,
    Floor,
    Node,
    Room,
)

MODES = {"any", "stairs", "elevator", "lift"}

class RouteError(Exception):
    """Ошибка выбора или построения маршрута."""

class Step:
    """
    Участок маршрута, который рисуется на одной карте одного этажа.

    :ivar nodes: Вершины участка в порядке движения.
    :ivar floor: Этаж, к плану которого относятся координаты.
    :ivar exit_kind: Тип перехода к следующему участку.
    :ivar next_floor: Этаж следующего участка.
    :ivar line: Координаты для SVG polyline.
    """

    def __init__(self, nodes):
        """
        Создаёт участок маршрута.

        :param nodes: Вершины участка в порядке движения.
        :type nodes: list[Node]
        :raises ValueError: Если список вершин пуст.
        """
        self.nodes = list(nodes)

        if not self.nodes:
            raise ValueError(
                "Участок маршрута должен содержать хотя бы одну вершину."
            )

        self.floor = self.nodes[0].floor
        self.exit_kind = ""
        self.next_floor = None

    @property
    def line(self):
        """
        Возвращает координаты точек в формате SVG points.

        :return: Строка координат вида ``10,20 30,40``.
        :rtype: str
        """
        return " ".join(
            f"{_format_number(node.x)},{_format_number(node.y)}"
            for node in self.nodes
        )

def _format_number(value):
    """
    Преобразует число в строку без лишнего нуля после запятой.

    :param value: Числовое значение координаты.
    :type value: float
    :return: Строковое представление числа.
    :rtype: str
    """
    value = float(value)

    if value.is_integer():
        return str(int(value))

    return str(value)

def _normalise_mode(mode):
    """
    Проверяет режим маршрутизации и обрабатывает его псевдоним.

    :param mode: Название режима маршрутизации.
    :type mode: str
    :return: Нормализованное название режима.
    :rtype: str
    :raises RouteError: Если передан неизвестный режим.
    """
    if mode not in MODES:
        raise RouteError(
            "Неизвестный режим маршрутизации. "
            "Используйте 'any', 'stairs' или 'elevator'."
        )

    if mode == "lift":
        return "elevator"

    return mode
    

def is_edge_allowed(edge, mode):
    """
    Проверяет, разрешено ли использовать ребро
    в выбранном режиме маршрутизации.

    :param edge: Проверяемое ребро графа.
    :type edge: Edge
    :param mode: Режим маршрутизации: any, stairs, elevator или lift.
    :type mode: str
    :return: True, если ребро разрешено, иначе False.
    :rtype: bool
    :raises RouteError: Если передан неизвестный режим.
    """
    mode = _normalise_mode(mode)

    if mode == "any":
        return True

    if mode == "stairs":
        return edge.kind != EdgeKind.ELEVATOR

    if mode == "elevator":
        return edge.kind != EdgeKind.STAIRS

    return False
    

def build_graph(mode="any"):
    """
    Загружает рёбра из базы данных и строит список смежности.
    Каждое разрешённое ребро добавляется в обоих направлениях.

    :param mode: Режим маршрутизации: any, stairs,
                 elevator или lift.
    :type mode: str
    :return: Список смежности, где ключом является ID вершины,
             а значением — список соседних вершин, весов
             и соответствующих объектов Edge.
    :rtype: dict
    :raises RouteError: Если передан неизвестный режим
                        или обнаружен некорректный вес ребра.
    """
    mode = _normalise_mode(mode)
    graph = defaultdict(list)

    edges = Edge.objects.select_related(
        "start__floor",
        "end__floor",
    ).all()

    for edge in edges:
        if not is_edge_allowed(edge, mode):
            continue

        weight = float(edge.weight)

        if not isfinite(weight) or weight < 0:
            raise RouteError(
                f"У ребра {edge.pk} некорректный вес: {weight}."
            )

        graph[edge.start_id].append(
            (edge.end_id, weight, edge)
        )
        graph[edge.end_id].append(
            (edge.start_id, weight, edge)
        )

    return graph
    

def get_room_nodes(room):
    """
    Возвращает все вершины-двери, через которые можно войти в аудиторию.

    room может быть объектом Room или его первичным ключом.
    """
    if not isinstance(room, Room):
        room = Room.objects.get(pk=room)

    entrances = Entrance.objects.filter(room=room).select_related(
        "node__floor"
    ).order_by("pk")

    return [entrance.node for entrance in entrances]