from types import SimpleNamespace
from django.test import TestCase

from .models import (
    Building, Floor,
    Node, NodeKind,
    Edge, EdgeKind,
    Room, Entrance,
)
from .routing import (
    RouteError,
    _normalise_mode,
    is_edge_allowed,
    build_graph,
    get_room_nodes,
    _get_endpoint_nodes,
    dijkstra,
    reconstruct_path,
    calculate_route_cost,
    find_route,
)


class NormaliseModeTests(TestCase):
    """Тесты проверки и нормализации режима маршрутизации."""

    def test_known_modes_pass_through(self):
        """Известные режимы возвращаются без изменений."""
        for mode in ("any", "stairs", "elevator"):
            self.assertEqual(_normalise_mode(mode), mode)

    def test_lift_alias_becomes_elevator(self):
        """Псевдоним lift заменяется на elevator."""
        self.assertEqual(_normalise_mode("lift"), "elevator")

    def test_unknown_mode_raises_error(self):
        """Неизвестный режим вызывает RouteError."""
        with self.assertRaises(RouteError):
            _normalise_mode("unknown")


class EdgeAllowedTests(TestCase):
    """Тесты проверки допустимости рёбер."""

    def test_any_mode_allows_all_edges(self):
        """Режим any разрешает все виды рёбер."""
        for kind in EdgeKind:
            edge = Edge(kind=kind)
            self.assertTrue(is_edge_allowed(edge, "any"))

    def test_stairs_mode_blocks_elevator(self):
        """Режим stairs разрешает лестницы и блокирует лифты."""
        self.assertTrue(
            is_edge_allowed(Edge(kind=EdgeKind.STAIRS), "stairs")
        )
        self.assertFalse(
            is_edge_allowed(Edge(kind=EdgeKind.ELEVATOR), "stairs")
        )

    def test_elevator_mode_blocks_stairs(self):
        """Режим elevator разрешает лифты и блокирует лестницы."""
        self.assertTrue(
            is_edge_allowed(Edge(kind=EdgeKind.ELEVATOR), "elevator")
        )
        self.assertFalse(
            is_edge_allowed(Edge(kind=EdgeKind.STAIRS), "elevator")
        )

    def test_lift_alias_works(self):
        """Псевдоним lift работает как elevator."""
        self.assertTrue(
            is_edge_allowed(Edge(kind=EdgeKind.ELEVATOR), "lift")
        )

    def test_invalid_mode_raises_error(self):
        """Неизвестный режим вызывает RouteError."""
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

        self.assertEqual(graph[self.node_a.id][0][0], self.node_b.id)
        self.assertEqual(graph[self.node_b.id][0][0], self.node_a.id)

    def test_graph_uses_correct_weights(self):
        """В граф записываются правильные веса рёбер."""
        graph = build_graph("any")
        self.assertEqual(graph[self.node_a.id][0][1], 5.0)

    def test_stairs_mode_filters_elevator_edges(self):
        """В режиме stairs рёбра лифтов исключаются из графа."""
        Edge.objects.create(
            start=self.node_a,
            end=self.node_c,
            kind=EdgeKind.ELEVATOR,
            cost=1,
        )

        graph = build_graph("stairs")

        neighbours_a = [nid for nid, _, _ in graph[self.node_a.id]]
        self.assertIn(self.node_b.id, neighbours_a)
        self.assertNotIn(self.node_c.id, neighbours_a)

    def test_elevator_mode_filters_stairs_edges(self):
        """В режиме elevator лестницы исключаются из графа."""
        graph = build_graph("elevator")

        self.assertIn(self.node_a.id, graph)
        self.assertNotIn(self.node_c.id, graph)

    def test_negative_weight_raises_error(self):
        """Отрицательный вес ребра вызывает RouteError."""
        Edge.objects.create(
            start=self.node_a,
            end=self.node_c,
            kind=EdgeKind.WALK,
            cost=-5,
        )

        with self.assertRaises(RouteError):
            build_graph("any")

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
        self.assertEqual(get_room_nodes(self.room), [node])

    def test_room_with_multiple_entrances(self):
        """Аудитория с несколькими входами возвращает все вершины."""
        node1 = self.create_entrance("door1", 10, 10)
        node2 = self.create_entrance("door2", 20, 20)
        self.assertEqual(get_room_nodes(self.room), [node1, node2])

    def test_room_without_entrances(self):
        """Аудитория без входов возвращает пустой список."""
        self.assertEqual(get_room_nodes(self.room), [])

    def test_room_can_be_passed_by_id(self):
        """Функция принимает ID аудитории вместо объекта Room."""
        node = self.create_entrance("door1", 10, 10)
        self.assertEqual(get_room_nodes(self.room.pk), [node])

    def test_room_does_not_exist(self):
        """Несуществующий ID аудитории вызывает Room.DoesNotExist."""
        with self.assertRaises(Room.DoesNotExist):
            get_room_nodes(999999)


class GetEndpointNodesTests(TestCase):
    """Тесты получения вершин по переданному endpoint."""

    def setUp(self):
        self.floor = Floor.objects.create(
            building=Building.STUDY,
            number=1,
            scale=1,
        )
        self.room = Room.objects.create(
            building=Building.STUDY,
            number="101",
            name="Аудитория 101",
        )
        self.node = Node.objects.create(
            floor=self.floor,
            code="d",
            kind=NodeKind.DOOR,
            x=1,
            y=1,
        )
        self.entrance = Entrance.objects.create(
            room=self.room,
            node=self.node,
            label="d",
        )

    def test_room_returns_all_entrances(self):
        """Room -> все связанные входы и их вершины."""
        nodes, entrances = _get_endpoint_nodes(self.room)
        self.assertEqual(nodes, [self.node])
        self.assertEqual(entrances, [self.entrance])

    def test_entrance_returns_single_node(self):
        """Entrance -> одна вершина и один вход."""
        nodes, entrances = _get_endpoint_nodes(self.entrance)
        self.assertEqual(nodes, [self.node])
        self.assertEqual(entrances, [self.entrance])

    def test_node_returns_empty_entrances(self):
        """Node -> одна вершина без списка входов."""
        nodes, entrances = _get_endpoint_nodes(self.node)
        self.assertEqual(nodes, [self.node])
        self.assertEqual(entrances, [])

    def test_pk_returns_node(self):
        """ID вершины -> одна вершина."""
        nodes, entrances = _get_endpoint_nodes(self.node.pk)
        self.assertEqual(nodes, [self.node])
        self.assertEqual(entrances, [])

    def test_invalid_type_raises_error(self):
        """Строка вместо точки маршрута -> TypeError."""
        with self.assertRaises(TypeError):
            _get_endpoint_nodes("строка")

    def test_nonexistent_pk_raises_error(self):
        """Несуществующий ID вершины -> Node.DoesNotExist."""
        with self.assertRaises(Node.DoesNotExist):
            _get_endpoint_nodes(999999)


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
            2: [
                (1, 10.0, edge_ab),
                (3, 2.0, edge_cb),
                (4, 1.0, edge_bd),
            ],
            3: [
                (1, 2.0, edge_ac),
                (2, 2.0, edge_cb),
                (4, 10.0, edge_cd),
            ],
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

        self.assertIsNone(dijkstra(graph, [1], [3]))

    def test_empty_start_nodes(self):
        """Пустой список стартовых вершин -> None."""
        self.assertIsNone(dijkstra({}, [], [1]))

    def test_empty_end_nodes(self):
        """Пустой список конечных вершин -> None."""
        self.assertIsNone(dijkstra({}, [1], []))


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
            [self.edge_ab, self.edge_bc, self.edge_cd],
        )

    def test_reconstruct_path_single_node(self):
        """Старт совпадает с концом: одна вершина и пустой список рёбер."""
        nodes, edges = reconstruct_path({}, 1)
        self.assertEqual(nodes, [1])
        self.assertEqual(edges, [])

    def test_calculate_route_cost(self):
        """Сумма весов рёбер рассчитывается правильно."""
        edges = [self.edge_ab, self.edge_bc, self.edge_cd]
        self.assertEqual(calculate_route_cost(edges), 18.0)

    def test_calculate_route_cost_empty(self):
        """Пустой список рёбер даёт стоимость 0.0."""
        self.assertEqual(calculate_route_cost([]), 0.0)


class FindRouteTests(TestCase):
    """Тесты поиска маршрутов между аудиториями."""

    def setUp(self):
        self.study_floor_1 = Floor.objects.create(
            building=Building.STUDY,
            number=1,
            scale=1,
            width=100,
            height=100,
        )

        self.study_floor_2 = Floor.objects.create(
            building=Building.STUDY,
            number=2,
            scale=1,
            width=100,
            height=100,
        )

        self.admin_floor_1 = Floor.objects.create(
            building=Building.ADMIN,
            number=1,
            scale=1,
            width=100,
            height=100,
        )

        self.start_room = Room.objects.create(
            building=Building.STUDY,
            number="101",
            name="Начальная аудитория",
        )

        self.end_room = Room.objects.create(
            building=Building.STUDY,
            number="201",
            name="Конечная аудитория",
        )

    def create_node(self, floor, code, kind=NodeKind.CORRIDOR):
        """Создаёт вершину графа."""
        return Node.objects.create(
            floor=floor,
            code=code,
            kind=kind,
            x=10,
            y=10,
        )

    def create_entrance(self, room, floor, code):
        """Создаёт вход в аудиторию."""
        node = self.create_node(floor, code, NodeKind.DOOR)
        entrance = Entrance.objects.create(
            room=room,
            node=node,
            label=code,
        )
        return entrance

    def create_edge(self, start, end, kind, cost):
        """Создаёт ребро графа."""
        return Edge.objects.create(
            start=start,
            end=end,
            kind=kind,
            cost=cost,
        )

    def test_find_route_between_rooms(self):
        """Находит маршрут между двумя аудиториями."""
        start = self.create_entrance(
            self.start_room, self.study_floor_1, "start"
        )
        end = self.create_entrance(
            self.end_room, self.study_floor_1, "end"
        )
        corridor = self.create_node(self.study_floor_1, "corridor")

        self.create_edge(start.node, corridor, EdgeKind.WALK, 5)
        self.create_edge(corridor, end.node, EdgeKind.WALK, 7)

        result = find_route(self.start_room, self.end_room)

        self.assertIsNotNone(result)
        self.assertEqual(
            [node.pk for node in result["nodes"]],
            [start.node.pk, corridor.pk, end.node.pk],
        )
        self.assertEqual(result["cost"], 12.0)
        self.assertEqual(result["start_entrance"], start)
        self.assertEqual(result["end_entrance"], end)

    def test_find_route_selects_best_entrances(self):
        """Выбирает наиболее выгодную комбинацию входов."""
        start1 = self.create_entrance(
            self.start_room, self.study_floor_1, "start1"
        )
        start2 = self.create_entrance(
            self.start_room, self.study_floor_1, "start2"
        )
        end1 = self.create_entrance(
            self.end_room, self.study_floor_1, "end1"
        )
        end2 = self.create_entrance(
            self.end_room, self.study_floor_1, "end2"
        )
        corridor = self.create_node(self.study_floor_1, "best_corridor")

        # Первый вход соединён с первым выходом дорогим путём.
        self.create_edge(start1.node, end1.node, EdgeKind.WALK, 20)

        # Второй вход имеет более короткий путь.
        self.create_edge(start2.node, corridor, EdgeKind.WALK, 2)
        self.create_edge(corridor, end2.node, EdgeKind.WALK, 3)

        result = find_route(self.start_room, self.end_room)

        self.assertEqual(result["start_entrance"], start2)
        self.assertEqual(result["end_entrance"], end2)
        self.assertEqual(result["cost"], 5.0)

    def test_three_routing_modes(self):
        """Проверяет режимы any, stairs и elevator."""
        start = self.create_entrance(
            self.start_room, self.study_floor_1, "start"
        )
        end = self.create_entrance(
            self.end_room, self.study_floor_2, "end"
        )

        corridor1 = self.create_node(self.study_floor_1, "corridor1")
        corridor2 = self.create_node(self.study_floor_2, "corridor2")

        stairs1 = self.create_node(
            self.study_floor_1, "stairs1", NodeKind.STAIRS
        )
        stairs2 = self.create_node(
            self.study_floor_2, "stairs2", NodeKind.STAIRS
        )

        elevator1 = self.create_node(
            self.study_floor_1, "elevator1", NodeKind.ELEVATOR
        )
        elevator2 = self.create_node(
            self.study_floor_2, "elevator2", NodeKind.ELEVATOR
        )

        # Общие участки коридора.
        self.create_edge(start.node, corridor1, EdgeKind.WALK, 1)
        self.create_edge(corridor2, end.node, EdgeKind.WALK, 1)

        # Лестничный маршрут: 7.
        self.create_edge(corridor1, stairs1, EdgeKind.WALK, 1)
        self.create_edge(stairs1, stairs2, EdgeKind.STAIRS, 3)
        self.create_edge(stairs2, corridor2, EdgeKind.WALK, 1)

        # Маршрут на лифте: 6.
        self.create_edge(corridor1, elevator1, EdgeKind.WALK, 1)
        self.create_edge(elevator1, elevator2, EdgeKind.ELEVATOR, 2)
        self.create_edge(elevator2, corridor2, EdgeKind.WALK, 1)

        any_result = find_route(self.start_room, self.end_room, "any")
        stairs_result = find_route(self.start_room, self.end_room, "stairs")
        elevator_result = find_route(
            self.start_room, self.end_room, "elevator"
        )

        self.assertIsNotNone(any_result)
        self.assertIsNotNone(stairs_result)
        self.assertIsNotNone(elevator_result)

        # any должен выбрать лифт, потому что 6 < 7.
        self.assertEqual(any_result["cost"], 6.0)
        self.assertEqual(stairs_result["cost"], 7.0)
        self.assertEqual(elevator_result["cost"], 6.0)

        any_kinds = [edge.kind for edge in any_result["edges"]]
        stairs_kinds = [edge.kind for edge in stairs_result["edges"]]
        elevator_kinds = [edge.kind for edge in elevator_result["edges"]]

        self.assertIn(EdgeKind.ELEVATOR, any_kinds)
        self.assertNotIn(EdgeKind.STAIRS, any_kinds)

        self.assertIn(EdgeKind.STAIRS, stairs_kinds)
        self.assertNotIn(EdgeKind.ELEVATOR, stairs_kinds)

        self.assertIn(EdgeKind.ELEVATOR, elevator_kinds)
        self.assertNotIn(EdgeKind.STAIRS, elevator_kinds)

    def test_route_between_buildings(self):
        """Находит маршрут через переход между корпусами."""
        start = self.create_entrance(
            self.start_room, self.study_floor_1, "start"
        )
        admin_room = Room.objects.create(
            building=Building.ADMIN,
            number="A101",
            name="Административная аудитория",
        )
        end = self.create_entrance(
            admin_room, self.admin_floor_1, "admin_end"
        )

        study_corridor = self.create_node(
            self.study_floor_1, "study_corridor"
        )
        study_passage = self.create_node(
            self.study_floor_1, "study_passage", NodeKind.PASSAGE
        )
        admin_passage = self.create_node(
            self.admin_floor_1, "admin_passage", NodeKind.PASSAGE
        )
        admin_corridor = self.create_node(
            self.admin_floor_1, "admin_corridor"
        )

        self.create_edge(start.node, study_corridor, EdgeKind.WALK, 2)
        self.create_edge(study_corridor, study_passage, EdgeKind.WALK, 2)
        self.create_edge(study_passage, admin_passage, EdgeKind.PASSAGE, 5)
        self.create_edge(admin_passage, admin_corridor, EdgeKind.WALK, 2)
        self.create_edge(admin_corridor, end.node, EdgeKind.WALK, 2)

        result = find_route(self.start_room, admin_room)

        self.assertIsNotNone(result)
        self.assertEqual(result["cost"], 13.0)

        edge_kinds = [edge.kind for edge in result["edges"]]
        self.assertIn(EdgeKind.PASSAGE, edge_kinds)

    def test_no_entrances_raises_error(self):
        """Аудитория без входов вызывает RouteError."""
        # У start_room нет ни одного Entrance.
        self.create_entrance(self.end_room, self.study_floor_1, "end")

        with self.assertRaises(RouteError):
            find_route(self.start_room, self.end_room)

    def test_no_path_returns_none(self):
        """Если между входами нет пути, возвращается None."""
        self.create_entrance(
            self.start_room, self.study_floor_1, "start"
        )
        self.create_entrance(
            self.end_room, self.study_floor_1, "end"
        )
        # Рёбер нет — граф пуст.

        self.assertIsNone(find_route(self.start_room, self.end_room))

    def test_lift_alias_works(self):
        """Режим lift работает как псевдоним elevator."""
        start = self.create_entrance(
            self.start_room, self.study_floor_1, "start"
        )
        end = self.create_entrance(
            self.end_room, self.study_floor_1, "end"
        )
        corridor = self.create_node(self.study_floor_1, "corridor")

        self.create_edge(start.node, corridor, EdgeKind.WALK, 1)
        self.create_edge(corridor, end.node, EdgeKind.WALK, 1)

        result = find_route(self.start_room, self.end_room, "lift")

        self.assertIsNotNone(result)
        self.assertEqual(result["cost"], 2.0)