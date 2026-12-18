"""Проверки моделей навигации без сохранения объектов в базу."""

import pytest
from django.core.exceptions import ValidationError

from .models import (
    Building, Edge, EdgeKind, Entrance, Floor, Node, NodeKind, Participant, Room,
)


def make_points():
    """Вернуть дверь и точку коридора на одном этаже."""
    floor = Floor(
        id=1, building=Building.STUDY, number=1, width=100, height=80, scale=2
    )
    a = Node(id=1, floor=floor, kind=NodeKind.DOOR, x=0, y=0, code="door")
    b = Node(id=2, floor=floor, kind=NodeKind.CORRIDOR, x=3, y=4)
    return a, b


def test_floor_clean():
    floor = Floor(width=100, height=80, scale=2)
    floor.clean()

    floor.scale = 0
    with pytest.raises(ValidationError):
        floor.clean()


def test_contains():
    floor = Floor(width=100, height=80)
    assert floor.contains(50, 40)
    assert floor.contains(0, 0)
    assert floor.contains(100, 80)
    assert not floor.contains(-1, 0)
    assert not floor.contains(101, 80)
    assert not floor.contains(50, 81)


def test_node_clean():
    a, b = make_points()
    b.clean()

    b.x = 101
    with pytest.raises(ValidationError):
        b.clean()


def test_entrance_clean():
    door, corridor = make_points()
    room = Room(id=1, building=Building.STUDY, number="504")
    entrance = Entrance(room=room, node=door)
    entrance.clean()

    entrance.node = corridor
    with pytest.raises(ValidationError):
        entrance.clean()

    entrance.node = door
    room.building = Building.ADMIN
    with pytest.raises(ValidationError):
        entrance.clean()


def test_display_label():
    room = Room(number="506")
    entrance = Entrance(room=room, label="вход сверху")
    assert entrance.display_label == "506, вход сверху"

    entrance.label = ""
    assert entrance.display_label == "506"
    assert str(entrance) == "506"


def test_edge_weight():
    a, b = make_points()
    edge = Edge(start=a, end=b, kind=EdgeKind.WALK, cost=7)
    assert edge.weight == 7

    edge.cost = None
    assert edge.weight == 10  # Расстояние 5 умножается на масштаб 2.


def test_edge_clean():
    a, b = make_points()
    edge = Edge(start=a, end=b, kind=EdgeKind.WALK)
    edge.clean()

    edge.cost = -1
    with pytest.raises(ValidationError):
        edge.clean()

    edge.cost = None
    edge.end = a
    with pytest.raises(ValidationError):
        edge.clean()


def test_corridor_between_floors():
    a, b = make_points()
    edge = Edge(start=a, end=b, kind=EdgeKind.WALK)
    edge.clean()

    b.floor = Floor(id=2, building=Building.STUDY, number=2)
    with pytest.raises(ValidationError):
        edge.clean()


def test_validate_non_corridor_transition():
    a, b = make_points()
    a.kind = NodeKind.STAIRS
    b.kind = NodeKind.STAIRS
    b.floor = Floor(id=2, building=Building.STUDY, number=2)
    edge = Edge(start=a, end=b, kind=EdgeKind.STAIRS, cost=66)
    edge.validate_non_corridor_transition(a, b)

    edge.cost = None
    with pytest.raises(ValidationError):
        edge.validate_non_corridor_transition(a, b)

    edge.cost = 66
    b.kind = NodeKind.ELEVATOR
    with pytest.raises(ValidationError):
        edge.validate_non_corridor_transition(a, b)


def test_elevator():
    a, b = make_points()
    a.kind = NodeKind.ELEVATOR
    b.kind = NodeKind.ELEVATOR
    b.floor = Floor(id=2, building=Building.STUDY, number=2)
    edge = Edge(start=a, end=b, kind=EdgeKind.ELEVATOR, cost=52)
    edge.clean()

    b.floor.building = Building.ADMIN
    with pytest.raises(ValidationError):
        edge.clean()

    b.floor = a.floor
    with pytest.raises(ValidationError):
        edge.clean()


def test_passage():
    a, b = make_points()
    a.kind = NodeKind.PASSAGE
    b.kind = NodeKind.PASSAGE
    b.floor = Floor(id=2, building=Building.ADMIN, number=1)
    edge = Edge(start=a, end=b, kind=EdgeKind.PASSAGE, cost=32)
    edge.clean()

    b.floor.number = 2
    with pytest.raises(ValidationError):
        edge.clean()

    b.floor = a.floor
    with pytest.raises(ValidationError):
        edge.clean()


def test_names():
    door, _ = make_points()
    room = Room(building=Building.STUDY, number="101")
    assert str(door.floor) == "Лабораторно-учебный корпус, этаж 1"
    assert str(door) == "Лабораторно-учебный корпус, этаж 1, door"
    assert str(room) == "101, Лабораторно-учебный корпус"
    assert str(Participant(name="Иван")) == "Иван"
