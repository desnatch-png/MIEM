import unittest
from django.shortcuts import get_object_or_404
from .models import Node
from .interface import seq_to_path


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
