"""Проверки команд по маршруту без обращения к базе данных."""

from types import SimpleNamespace as Record
from unittest import TestCase

import instructions as ins


def node(pk, floor, x=0, y=0, building="study"):
    """Создать точку с минимальными полями модели Node."""
    plan = Record(number=floor, building=building)
    plan.get_building_display = lambda: {
        "study": "Учебный корпус",
        "admin": "Административный корпус",
    }[building]
    return Record(
        pk=pk, floor=plan, floor_id=(building, floor), x=x, y=y, kind="door",
    )


def path(nodes, *kinds):
    """Сформировать словарь с обратным порядком концов рёбер."""
    edges = [
        Record(start_id=b.pk, end_id=a.pk, kind=kind)
        for a, b, kind in zip(nodes, nodes[1:], kinds)
    ]
    return {"nodes": nodes, "edges": edges}


class InstructionTests(TestCase):
    """Проверить отдельные функции и полный набор команд."""

    def setUp(self):
        self.a = node(1, 3)
        self.b = node(2, 3, 10)
        self.c = node(3, 2)
        self.d = node(4, 1)
        self.e = node(5, 1, building="admin")

    def test_reverse_edge(self):
        route = path([self.a, self.b], "walk")
        nodes, edges = ins.validate_route(route)
        self.assertEqual(nodes, [self.a, self.b])
        self.assertEqual(edges, route["edges"])

    def test_missing_route(self):
        for route in [None, {}, path([self.a, self.b])]:
            with self.subTest(route=route), self.assertRaises(ValueError):
                ins.generate_instructions(route)

    def test_disconnected_nodes(self):
        route = path([self.a, self.b], "walk")
        route["edges"][0].start_id = 99
        with self.assertRaises(ValueError):
            ins.validate_route(route)

    def test_invalid_edges(self):
        cases = [
            (self.a, self.c, "walk"),
            (self.a, self.b, "stairs"),
            (self.a, self.e, "elevator"),
            (self.a, self.e, "passage"),
            (self.a, self.b, "passage"),
            (self.a, self.b, "unknown"),
        ]
        for a, b, kind in cases:
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                ins.validate_route(path([a, b], kind))

    def test_nonfinite_point(self):
        self.a.x = float("nan")
        with self.assertRaises(ValueError):
            ins.validate_route(path([self.a]))

    def test_turns_on_svg(self):
        for point, expected in [
            ((2, 0), ""),
            ((1, 2), "Поверните направо."),
            ((1, -2), "Поверните налево."),
            ((0, 0), "Развернитесь."),
        ]:
            with self.subTest(point=point):
                actual = ins.turn_text((0, 0), (1, 0), point)
                self.assertEqual(actual, expected)

    def test_duplicate_points(self):
        self.assertEqual(ins.describe_walk([self.a, self.a]), [])
        points = [self.a, self.b, self.b, node(6, 3, 10, 4)]
        self.assertEqual(ins.describe_walk(points), [
            "Следуйте по линии на карте.", "Поверните направо.",
        ])

    def test_direction_change(self):
        route = path([self.a, self.c, self.b], "stairs", "stairs")
        parts = list(ins.sections(route["nodes"], route["edges"]))
        self.assertEqual(len(parts), 2)
        self.assertEqual(list(ins.sections([self.a], [])), [])

    def test_transition(self):
        self.assertEqual(
            ins.transition_text("stairs", self.c.floor, self.a.floor),
            "Поднимитесь по лестнице на этаж 3.",
        )
        with self.assertRaises(ValueError):
            ins.transition_text("walk", self.c.floor, self.a.floor)

    def test_entrance(self):
        entry = Record(room=Record(number="506"), label="сверху")
        self.assertEqual(ins.entrance_name(entry), "506 (сверху)")
        entry.label = ""
        self.assertEqual(ins.entrance_name(entry), "506")
        self.assertEqual(ins.entrance_name(None), "")

    def test_invalid_entrance(self):
        entry = Record(node_id=7, room=Record(number="301", building="study"))
        with self.assertRaises(ValueError):
            ins.validate_entrance(entry, self.a)
        entry.node_id = self.a.pk
        entry.room.building = "admin"
        with self.assertRaises(ValueError):
            ins.validate_entrance(entry, self.a)

    def test_same_point(self):
        texts = ins.generate_instructions(path([self.a]))
        self.assertEqual(texts, ["Вы уже на месте."])

    def test_across_buildings(self):
        route = path(
            [self.a, self.b, self.c, self.d, self.e],
            "walk", "elevator", "elevator", "passage",
        )
        route["start_entrance"] = Record(
            node_id=1, room=Record(number="301", building="study"), label="",
        )
        route["end_entrance"] = Record(
            node_id=5, room=Record(number="126", building="admin"), label="",
        )
        self.assertEqual(ins.generate_instructions(route), [
            "Учебный корпус, этаж 3.",
            "Выйдите из аудитории 301.",
            "Следуйте по линии на карте.",
            "Спуститесь на лифте на этаж 1.",
            "Перейдите в Административный корпус.",
            "Вы у входа в аудиторию 126.",
        ])
