from django.test import TestCase

from .models import (
    Building, Floor,
    Node, NodeKind, 
    Edge, EdgeKind,
    Room, Entrance,
)
from .routing import (
    is_edge_allowed,
    build_graph,
    get_room_nodes,
    RouteError,
)

class EdgeAllowedTests(TestCase):
    """Тесты проверки допустимости рёбер."""

    def test_any_mode_allows_all_edges(self):
        """Режим any разрешает все виды рёбер."""
        for kind in EdgeKind:
            edge = Edge(kind=kind)
            self.assertTrue(is_edge_allowed(edge, "any"))

    def test_stairs_and_elevator_modes(self):
        """Режимы лестниц и лифтов исключают противоположный способ."""
        self.assertTrue(
            is_edge_allowed(Edge(kind=EdgeKind.STAIRS), "stairs")
        )
        self.assertFalse(
            is_edge_allowed(Edge(kind=EdgeKind.ELEVATOR), "stairs")
        )

        self.assertTrue(
            is_edge_allowed(Edge(kind=EdgeKind.ELEVATOR), "elevator")
        )
        self.assertFalse(
            is_edge_allowed(Edge(kind=EdgeKind.STAIRS), "elevator")
        )

    def test_lift_alias_and_invalid_mode(self):
        """Псевдоним lift работает, неизвестный режим вызывает ошибку."""
        self.assertTrue(
            is_edge_allowed(Edge(kind=EdgeKind.ELEVATOR), "lift")
        )

        with self.assertRaises(RouteError):
            is_edge_allowed(Edge(kind=EdgeKind.WALK), "unknown")

class BuildGraphTests(TestCase):
    """Тесты построения списка смежности."""

    def setUp(self):
        self.floor = Floor.objects.create(
            building=Building.STUDY,
            number=1,
            scale=1,
        )

        self.node_a = Node.objects.create(
            floor=self.floor,
            code="a",
            kind=NodeKind.CORRIDOR,
            x=10,
            y=10,
        )

        self.node_b = Node.objects.create(
            floor=self.floor,
            code="b",
            kind=NodeKind.CORRIDOR,
            x=20,
            y=10,
        )

        self.node_c = Node.objects.create(
            floor=self.floor,
            code="c",
            kind=NodeKind.STAIRS,
            x=30,
            y=10,
        )

        self.walk_edge = Edge.objects.create(
            start=self.node_a,
            end=self.node_b,
            kind=EdgeKind.WALK,
            cost=5,
        )

        self.stairs_edge = Edge.objects.create(
            start=self.node_b,
            end=self.node_c,
            kind=EdgeKind.STAIRS,
            cost=10,
        )

    def test_graph_contains_edges_in_both_directions(self):
        """Ребро присутствует в списках обеих вершин."""
        graph = build_graph("any")

        self.assertEqual(len(graph[self.node_a.id]), 1)
        self.assertEqual(len(graph[self.node_b.id]), 2)

        self.assertEqual(
            graph[self.node_a.id][0][0],
            self.node_b.id,
        )

        self.assertEqual(
            graph[self.node_b.id][0][0],
            self.node_a.id,
        )

    def test_graph_uses_correct_weights(self):
        """В граф записываются правильные веса рёбер."""
        graph = build_graph("any")

        self.assertEqual(
            graph[self.node_a.id][0][1],
            5.0,
        )

    def test_stairs_mode_filters_edges(self):
        """В режиме stairs исключаются рёбра лифтов."""
        graph = build_graph("stairs")

        self.assertIn(self.node_b.id, 
                [neighbour_id for neighbour_id, weight, edge in graph[self.node_a.id]])
        self.assertIn(self.node_c.id, 
                [neighbour_id for neighbour_id, weight, edge in graph[self.node_b.id]])

    def test_elevator_mode_filters_stairs(self):
        """В режиме elevator исключаются лестницы."""
        graph = build_graph("elevator")

        self.assertIn(self.node_a.id, graph)
        self.assertNotIn(self.node_c.id, graph)

    def test_invalid_mode_raises_error(self):
        """Неизвестный режим вызывает RouteError."""
        with self.assertRaises(RouteError):
            build_graph("unknown")


class GetRoomNodesTests(TestCase):
    """Тесты получения входов аудитории."""

    def setUp(self):
        self.floor = Floor.objects.create(
            building=Building.STUDY,
            number=1,
            scale=1,
            width=100,
            height=100,
        )

        self.room = Room.objects.create(
            building=Building.STUDY,
            number="101",
            name="Аудитория 101",
        )

    def create_entrance(self, code, x, y):
        """Создаёт вход в тестовую аудиторию."""
        node = Node.objects.create(
            floor=self.floor,
            code=code,
            kind=NodeKind.DOOR,
            x=x,
            y=y,
        )

        Entrance.objects.create(
            room=self.room,
            node=node,
            label=code,
        )

        return node

    def test_room_with_one_entrance(self):
        """Аудитория с одним входом возвращает одну вершину."""
        node = self.create_entrance("door1", 10, 10)

        result = get_room_nodes(self.room)

        self.assertEqual(result, [node])

    def test_room_with_multiple_entrances(self):
        """Аудитория с несколькими входами возвращает все вершины."""
        node1 = self.create_entrance("door1", 10, 10)
        node2 = self.create_entrance("door2", 20, 20)

        result = get_room_nodes(self.room)

        self.assertEqual(result, [node1, node2])

    def test_room_without_entrances(self):
        """Аудитория без входов возвращает пустой список."""
        result = get_room_nodes(self.room)

        self.assertEqual(result, [])

    def test_room_can_be_passed_by_id(self):
        """Функция принимает ID аудитории вместо объекта Room."""
        node = self.create_entrance("door1", 10, 10)

        result = get_room_nodes(self.room.pk)

        self.assertEqual(result, [node])

