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
    

def reconstruct_path(previous, end):
    """
    Восстанавливает путь от начальной вершины до конечной.

    :param previous: Словарь предыдущих вершин и рёбер.
    :param end: ID конечной вершины.
    :return: Список ID вершин и список рёбер.
    :rtype: tuple
    """
    node_ids = [end]
    edges = []
    current = end

    while current in previous:
        previous_node, edge = previous[current]
        edges.append(edge)
        node_ids.append(previous_node)
        current = previous_node

    node_ids.reverse()
    edges.reverse()

    return node_ids, edges
    

def dijkstra(graph, start_nodes, end_nodes):
    """
    Находит кратчайший путь между множествами стартовых
    и конечных вершин.

    start_nodes и end_nodes — итерируемые объекты с ID вершин.
    Это позволяет учитывать несколько входов в аудиторию.

    Возвращает словарь:
        {
            "node_ids": [...],
            "edges": [...],
            "cost": число
        }

    Если пути нет, возвращает None.

    :param graph: Список смежности графа.
    :param start_nodes: ID начальных вершин.
    :param end_nodes: ID конечных вершин.
    :return: Информация о кратчайшем пути или None.
    :rtype: dict or None
    """
    starts = set(start_nodes)
    ends = set(end_nodes)

    if not starts or not ends:
        return None

    distances = {}
    previous = {}
    queue = []
    order = count()

    for start in sorted(starts):
        distances[start] = 0.0
        heappush(queue, (0.0, next(order), start))

    while queue:
        distance, _, current = heappop(queue)

        # Пропускаем устаревшую запись в очереди.
        if distance != distances.get(current):
            continue

        # Проверяем, достигнута ли конечная вершина.
        if current in ends:
            node_ids, edges = reconstruct_path(previous, current)

            return {
                "node_ids": node_ids,
                "edges": edges,
                "cost": distance,
            }

        for neighbour, weight, edge in graph.get(current, []):
            candidate = distance + weight

            if candidate < distances.get(neighbour, float("inf")):
                distances[neighbour] = candidate
                previous[neighbour] = (current, edge)

                heappush(
                    queue,
                    (candidate, next(order), neighbour)
                )

    return None
    

def calculate_route_cost(edges):
    """
    Считает суммарный вес последовательности рёбер.

    :param edges: Последовательность рёбер маршрута.
    :type edges: iterable
    :return: Общая стоимость маршрута.
    :rtype: float
    """
    return sum(float(edge.weight) for edge in edges)



def _get_endpoint_nodes(endpoint):
    """
    Получает вершины и входы для начала или конца маршрута.

    Можно передать Room, Entrance, Node или ID вершины.

    :param endpoint: Аудитория, вход, вершина или ID вершины.
    :return: Кортеж из списка вершин и списка входов.
    :rtype: tuple
    """
    if isinstance(endpoint, Room):
        entrances = list(
            Entrance.objects.filter(room=endpoint)
            .select_related("node__floor")
            .order_by("pk")
        )

        nodes = [entrance.node for entrance in entrances]

        return nodes, entrances

    if isinstance(endpoint, Entrance):
        return [endpoint.node], [endpoint]

    if isinstance(endpoint, Node):
        return [endpoint], []
        
    if isinstance(endpoint, int):
        node = Node.objects.select_related("floor").get(pk=endpoint)
        return [node], []
    raise TypeError(
        "Ожидается Room, Entrance, Node или ID вершины. "
        "Измените входные данные."
    )
    

def find_route(start_room, end_room, mode="any"):
    """
    Находит маршрут между аудиториями или конкретными входами.

    Если переданы Room, учитываются все входы обеих аудиторий.

    :param start_room: Начальная аудитория, вход, вершина или ID вершины.
    :param end_room: Конечная аудитория, вход, вершина или ID вершины.
    :param mode: Режим маршрутизации: any, stairs или elevator.
    :return: Словарь с вершинами, рёбрами, стоимостью и входами.
    :rtype: dict or None
    :raises RouteError: Если у аудитории отсутствуют входы.
    """
    _normalise_mode(mode)

    start_nodes, start_entrances = _get_endpoint_nodes(start_room)
    end_nodes, end_entrances = _get_endpoint_nodes(end_room)

    if not start_nodes:
        raise RouteError(
            "У начальной аудитории не найдено ни одного входа."
        )

    if not end_nodes:
        raise RouteError(
            "У конечной аудитории не найдено ни одного входа."
        )

    graph = build_graph(mode)

    result = dijkstra(
        graph,
        [node.pk for node in start_nodes],
        [node.pk for node in end_nodes],
    )

    if result is None:
        return None

    node_lookup = Node.objects.select_related("floor").in_bulk(
        result["node_ids"]
    )

    ordered_nodes = [
        node_lookup[node_id]
        for node_id in result["node_ids"]
    ]

    start_node_id = result["node_ids"][0]
    end_node_id = result["node_ids"][-1]

    start_entrance = next(
        (
            entry for entry in start_entrances
            if entry.node_id == start_node_id
        ),
        None,
    )

    end_entrance = next(
        (
            entry for entry in end_entrances
            if entry.node_id == end_node_id
        ),
        None,
    )

    return {
        "nodes": ordered_nodes,
        "edges": result["edges"],
        "cost": calculate_route_cost(result["edges"]),
        "start_entrance": start_entrance,
        "end_entrance": end_entrance,
    }