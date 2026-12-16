from django.test import TestCase
from types import SimpleNamespace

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
    dijkstra,
    reconstruct_path,
    calculate_route_cost,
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
        
       
class DijkstraTests(TestCase):
    """Тесты алгоритма поиска кратчайшего пути."""

    def test_simple_graph(self):
        """Алгоритм находит путь в простом графе."""
        edge_ab = object()
        edge_bc = object()

        graph = {
            1: [(2, 3.0, edge_ab)],
            2: [(1, 3.0, edge_ab), (3, 4.0, edge_bc)],
            3: [(2, 4.0, edge_bc)],
        }

        result = dijkstra(graph, [1], [3])

        self.assertIsNotNone(result)
        self.assertEqual(result["node_ids"], [1, 2, 3])
        self.assertEqual(result["edges"], [edge_ab, edge_bc])
        self.assertEqual(result["cost"], 7.0)

    def test_shortest_path_is_selected(self):
        """Алгоритм выбирает более короткий путь."""
        edge_ab = object()
        edge_ac = object()
        edge_cb = object()
        edge_bd = object()
        edge_cd = object()

        graph = {
            1: [(2, 10.0, edge_ab), (3, 2.0, edge_ac)],
            2: [(1, 10.0, edge_ab), (3, 2.0, edge_cb),
                (4, 1.0, edge_bd)],
            3: [(1, 2.0, edge_ac), (2, 2.0, edge_cb),
                (4, 10.0, edge_cd)],
            4: [(2, 1.0, edge_bd), (3, 10.0, edge_cd)],
        }

        result = dijkstra(graph, [1], [4])

        self.assertEqual(result["node_ids"], [1, 3, 2, 4])
        self.assertEqual(result["cost"], 5.0)

    def test_multiple_start_and_end_nodes(self):
        """Алгоритм учитывает несколько начальных и конечных вершин."""
        edge_13 = object()
        edge_23 = object()
        edge_34 = object()
        edge_35 = object()

        graph = {
            1: [(3, 5.0, edge_13)],
            2: [(3, 1.0, edge_23)],
            3: [
                (1, 5.0, edge_13),
                (2, 1.0, edge_23),
                (4, 2.0, edge_34),
                (5, 8.0, edge_35),
            ],
            4: [(3, 2.0, edge_34)],
            5: [(3, 8.0, edge_35)],
        }

        result = dijkstra(graph, [1, 2], [4, 5])

        self.assertEqual(result["node_ids"], [2, 3, 4])
        self.assertEqual(result["cost"], 3.0)

    def test_no_path_exists(self):
        """Если между вершинами нет пути, возвращается None."""
        edge_ab = object()

        graph = {
            1: [(2, 5.0, edge_ab)],
            2: [(1, 5.0, edge_ab)],
            3: [],
        }

        result = dijkstra(graph, [1], [3])

        self.assertIsNone(result)


class RouteReconstructionTests(TestCase):
    """Тесты восстановления пути и подсчёта его стоимости."""

    def setUp(self):
        self.edge_ab = SimpleNamespace(weight=5.0)
        self.edge_bc = SimpleNamespace(weight=10.0)
        self.edge_cd = SimpleNamespace(weight=3.0)

        self.previous = {
            2: (1, self.edge_ab),
            3: (2, self.edge_bc),
            4: (3, self.edge_cd),
        }

    def test_reconstruct_path_returns_nodes_in_order(self):
        """Вершины возвращаются в порядке движения."""
        nodes, edges = reconstruct_path(self.previous, 4)

        self.assertEqual(nodes, [1, 2, 3, 4])

    def test_reconstruct_path_returns_edges_in_order(self):
        """Рёбра возвращаются в порядке движения."""
        nodes, edges = reconstruct_path(self.previous, 4)

        self.assertEqual(
            edges,
            [self.edge_ab, self.edge_bc, self.edge_cd]
        )

    def test_calculate_route_cost(self):
        """Сумма весов рёбер рассчитывается правильно."""
        edges = [
            self.edge_ab,
            self.edge_bc,
            self.edge_cd,
        ]

        result = calculate_route_cost(edges)

        self.assertEqual(result, 18.0)
