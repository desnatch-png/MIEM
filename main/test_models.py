from .models import Building, Edge, EdgeKind, Entrance, Floor, Node, NodeKind, Participant, Room
import pytest
from django.core.exceptions import ValidationError


def make_points():
    floor = Floor(id=1, building=Building.STUDY, number=1, width=100, height=80, scale=2)
    door = Node(id=1, floor=floor, kind=NodeKind.DOOR, x=0, y=0)
    corridor = Node(id=2, floor=floor, kind=NodeKind.CORRIDOR, x=3, y=4)
    return door, corridor


def test_node_clean():
    node, _ = make_points()
    node.x, node.y = 100, 80
    node.clean()
    node.x = 101
    with pytest.raises(ValidationError, match="Координаты точки должны быть внутри плана"):
        node.clean()


def test_entrance_clean():
    door, corridor = make_points()
    room = Room(id=1, building=Building.STUDY, number="504")
    entrance = Entrance(room=room, node=door)
    entrance.clean()

    entrance.node = corridor
    with pytest.raises(ValidationError, match="Вход аудитории должен указывать на дверь"):
        entrance.clean()

    entrance.node = door
    room.building = Building.ADMIN
    with pytest.raises(ValidationError, match="Аудитория и вход должны находиться в одном корпусе"):
        entrance.clean()


def test_entrance_display_label():
    door, _ = make_points()
    room = Room(id=1, building=Building.STUDY, number="504")
    entrance = Entrance(room=room, node=door, label="Боковой вход")

    assert entrance.display_label == ("504 · Лабораторно-учебный корпус · Боковой вход · 1-й этаж")

    entrance.label = ""
    assert entrance.display_label == "504 · Лабораторно-учебный корпус · 1-й этаж"


def test_edge_weight():
    start, end = make_points()
    edge = Edge(start=start, end=end, kind=EdgeKind.WALK, cost=7)

    assert edge.weight == 7

    edge.cost = None
    assert edge.weight == 10  # Расстояние 5 умножается на масштаб 2.


def test_edge_clean():
    start, end = make_points()
    edge = Edge(start=start, end=end, kind=EdgeKind.WALK)

    edge.clean()

    end.floor = Floor(pk=2, building=Building.STUDY, number=2)
    with pytest.raises(ValidationError, match="Коридор соединяет разные точки одного плана"):
        edge.clean()

    edge.kind = EdgeKind.STAIRS
    start.kind = NodeKind.STAIRS
    end.kind = NodeKind.STAIRS
    edge.cost = 5
    edge.clean()

    edge.cost = None
    with pytest.raises(ValidationError, match="Задайте условный вес перехода"):
        edge.clean()

    edge.cost = 5
    end.floor = start.floor
    with pytest.raises(ValidationError, match="Вертикальный переход соединяет этажи одного корпуса"):
        edge.clean()
    
