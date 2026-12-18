
"""Проверки страниц Django и передачи данных между модулями."""

from base64 import b64decode
from unittest.mock import patch
from xml.etree import ElementTree as ET

from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse

from . import views
from .models import Edge, Entrance, Floor, Node, Room


class ViewTests(TestCase):
    """Проверить маршруты на отдельной тестовой базе Django."""

    def setUp(self):
        self.url = reverse("navigation")
        self.query = {"start": "101", "end": "201", "mode": "lift"}
        self.first = self.door(1, "101")
        self.last = self.door(2, "201")
        a = self.first.node
        b = self.last.node
        lift1 = self.lift(a.floor)
        lift2 = self.lift(b.floor)
        for start, end, kind in [
            (a, lift1, "walk"),
            (lift1, lift2, "elevator"),
            (lift2, b, "walk"),
        ]:
            Edge.objects.create(start=start, end=end, kind=kind, cost=10)

    def door(self, number, room_number, building="admin"):
        """Создать вход на отдельной карте."""
        plan = Floor.objects.create(
            building=building, number=number,
            image=f"main/plans/{building}-{number}.svg",
        )
        room = Room.objects.create(number=room_number, building=building)
        door = Node.objects.create(
            floor=plan, code=room_number, x=100, y=100, kind="door",
        )
        return Entrance.objects.create(node=door, room=room)

    def lift(self, floor):
        """Создать остановку лифта на указанном этаже."""
        return Node.objects.create(
            floor=floor, code="lift", x=200, y=100, kind="elevator",
        )

    def test_pages(self):
        for name in ("home", "description", "navigation"):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)

    def test_form_defaults(self):
        self.assertEqual(views.read_form({})["mode"], "any")
        result = views.read_form({"start": " 101 ", "end": ""})
        self.assertEqual(result["start"], "101")
        self.assertEqual(result["end"], "")

    def test_suggestions(self):
        with self.assertNumQueries(1):
            labels = [e.display_label for e in views.get_entrances()]
        self.assertContains(self.client.get(self.url), labels[0])
        self.assertEqual(len(labels), 2)

    def test_empty_list(self):
        Entrance.objects.all().delete()
        self.assertEqual(views.get_entrances(), [])
        response = self.client.get(self.url, self.query)
        self.assertEqual(response.status_code, 400)

    def test_duplicate_rooms(self):
        other = self.door(1, "101", "study")
        entries = views.get_entrances()
        with self.assertRaises(ValueError):
            views.find_entrance("101", entries)
        found = views.find_entrance(other.display_label, entries)
        self.assertEqual(found, other)

    def test_two_doors(self):
        Entrance.objects.create(
            room=self.first.room, label="сверху",
            node=Node.objects.create(
                floor=self.last.node.floor, kind="door", code="top", x=1, y=2,
            ),
        )
        entries = views.get_entrances()
        with self.assertRaises(ValueError):
            views.find_entrance("101", entries)
        found = views.find_entrance(self.first.display_label, entries)
        self.assertEqual(found, self.first)

    def test_invalid_queries(self):
        for change in [
            {"start": ""}, {"end": "999"}, {"start": "201"},
            {"mode": "stairs"}, {"mode": "invalid"},
        ]:
            with self.subTest(change=change):
                response = self.client.get(self.url, {**self.query, **change})
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.context["error"])

    def test_real_route_and_svg(self):
        with patch.object(views, "find_route", wraps=views.find_route) as find:
            response = self.client.get(self.url, self.query)
            find.assert_called_once()
        self.assertContains(response, "Поднимитесь на лифте на этаж 2.")
        self.assertEqual(response.context["cost"], 30)
        data = response.context["map_url"].split(",", 1)[1]
        svg = ET.fromstring(b64decode(data))
        self.assertEqual(len(svg), 2)
        self.assertEqual(len(svg.get("viewBox").split()), 4)
        self.assertContains(response, "data:image/svg+xml;base64,", count=1)

    def test_plan_size(self):
        self.assertEqual(views.plan_size("main/plans/admin-1.svg"), (775, 420))
        for image in ("", "../outside.svg"):
            with self.assertRaises(ValueError):
                views.plan_size(image)

    def test_renderer_failure(self):
        with patch.object(views, "map_as_str", return_value="<svg/>"):
            response = self.client.get(self.url, self.query)
        self.assertContains(response, "Карта недоступна")
        self.assertContains(response, "Вы у входа в аудиторию 201.")

    def test_missing_plan(self):
        Floor.objects.update(image="missing.svg")
        response = self.client.get(self.url, self.query)
        self.assertContains(response, "Карта недоступна")
        self.assertTrue(response.context["instructions"])

    def test_database_failure(self):
        with patch.object(views, "get_entrances", side_effect=DatabaseError):
            self.assertEqual(self.client.get(self.url).status_code, 503)

    def test_participants_failure(self):
        target = "main.views.Participant.objects.all"
        with patch(target, side_effect=DatabaseError):
            response = self.client.get(reverse("description"))
        self.assertEqual(response.status_code, 503)
