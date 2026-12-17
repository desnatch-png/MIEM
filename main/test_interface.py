import unittest
from django.shortcuts import get_object_or_404
from .models import Node, Edge
from xml.etree.ElementTree import tostring
from .interface import seq_to_path, draw_floor, map_as_str


class TestSeqToPath(unittest.TestCase):

	def test_path_1(self):
		route_node_ids = [516, 515, 512, 517, 519, 529, 521, 533, 534]
		route_nodes = [get_object_or_404(Node, pk=c_id) for c_id in route_node_ids]
		expected_path = "M 193.0 57.5 L 205.0 57.5 L 205.0 95.0 L 205.0 112.5 L 205.0 167.5 L 205.0 185.0 L 205.0 222.5 L 205.0 241.0 L 217.0 241.0"
		self.assertEqual(seq_to_path(route_nodes), expected_path)


	def test_path_2(self):
		route_node_ids = [298, 296, 294, 291, 283, 332, 304, 300, 302]
		route_nodes = [get_object_or_404(Node, pk=c_id) for c_id in route_node_ids]
		expected_path = "M 422.0 175.0 L 410.0 175.0 L 410.0 222.0 L 380.0 222.0 L 305.0 166.0 L 268.0 166.0 L 126.0 166.0 L 93.5 166.0 L 93.5 154.0"
		self.assertEqual(seq_to_path(route_nodes), expected_path)


	def test_path_bad(self):
		route_node_ids = [18, 40, 19]
		route_nodes = [get_object_or_404(Node, pk=c_id) for c_id in route_node_ids]
		with self.assertRaises(ValueError):
			error_path = seq_to_path(route_nodes)


class TestMapAsStr(unittest.TestCase):

	def test_map_1(self):
		route_node_ids = [298, 296, 294, 291, 283, 332, 304, 300, 302]
		route_nodes = [get_object_or_404(Node, pk=c_id) for c_id in route_node_ids]
		floor_svg = tostring(draw_floor(route_nodes)).decode('utf8')
		self.assertIn("svg", floor_svg)
		self.assertIn("path", floor_svg)
		self.assertIn("circle", floor_svg)

	def test_map_bad(self):
		with self.assertRaises(ValueError):
			error_svg = draw_floor([])


class TestDrawFloor(unittest.TestCase):

	def test_map_1(self):
		route_edge_ids = [555, 551, 532, 46, 43, 40, 37, 34, 412, 392, 369, 365, 357,\
			345, 349, 372, 57, 118, 114, 113, 60, 10, 15, 184, 248, 252, 208]
		route_edges = [get_object_or_404(Edge, pk=c_id) for c_id in route_edge_ids]
		plan_svg = map_as_str(route_edges)
		self.assertIn("svg", plan_svg)
		self.assertIn("path", plan_svg)
		self.assertIn("circle", plan_svg)
		self.assertIn("transform", plan_svg)

	def test_map_bad(self):
		route_edge_ids = [18, 25, 7]
		route_edges = [get_object_or_404(Edge, pk=c_id) for c_id in route_edge_ids]
		with self.assertRaises(ValueError):
			error_svg = map_as_str(route_edges)
