from django.test import TestCase

from .models import Building, Floor, Node, NodeKind, Edge, EdgeKind
from .routing import (
    is_edge_allowed,
    build_graph,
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

        self.assertIn(self.node_b.id, graph[self.node_a.id])
        self.assertIn(self.node_c.id, graph[self.node_b.id])

    def test_elevator_mode_filters_stairs(self):
        """В режиме elevator исключаются лестницы."""
        graph = build_graph("elevator")

        self.assertIn(self.node_a.id, graph)
        self.assertNotIn(self.node_c.id, graph)

    def test_invalid_mode_raises_error(self):
        """Неизвестный режим вызывает RouteError."""
        with self.assertRaises(RouteError):
            build_graph("unknown")



