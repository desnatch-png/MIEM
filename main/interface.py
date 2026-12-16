from main.models import Edge, Node, Floor
import xml.etree.ElementTree as ET


def seq_to_path(n_seq: list[Node]):
	'''
	Converts a sequence of edges to SVG path on one floor map

	:param n_seq: Sequence of nodes on the path
	:type n_seq: list[Node]

	:returns: SVG path of the route
	:rtype: str
	
	:raises ValueError: If sequence goes through more than one floor
	'''

	if n_seq:
		floor = n_seq[0].floor

	path = ["M"]
	for node in n_seq:
		if node.floor != floor:
			raise ValueError("Path goes through more than one floor")
		path.extend([str(node.x), str(node.y), "L"])
	path.pop()

	return ' '.join(path)


def draw_marker(node: Node):
	'''
	Returns a marker element to add to the plan

	:param node: Node to place the marker atop
	:type node: Node

	:returns: A marker element to draw
	:rtype: xml.etree.ElementTree.Element
	'''

	marker_circle = ET.Element("circle")

	attribs = {"r" : "10", "cx" : str(node.x), "cy" : str(node.y), "fill": "red"}
	for key, val in attribs.items():
		marker_circle.attrib[key] = val

	return marker_circle



def draw_floor(n_seq: list[Node]):
	'''
	Returns the floor plan with the corresponding path

	:param n_seq: Sequence of nodes on the path
	:type n_seq: list[Node]

	:returns: Tree with a floor and a path
	:rtype: xml.etree.ElementTree.Element

	:raises ValueError: If empty sequence passed
	'''

	if not n_seq:
		raise ValueError("Empty sequence passed; cannot determine floor")
	else:
		floor = n_seq[0].floor

	directory = "main/static/" + floor.image
	floor_plan = ET.parse(directory)
	root = floor_plan.getroot()

	if len(n_seq) > 1:
		svg_path = ET.Element("path")
		svg_path.attrib["d"] = seq_to_path(n_seq)
		svg_path.attrib["style"] = "fill:none;stroke:red;stroke-width:5"
		root.append(svg_path)

		marker_start = draw_marker(n_seq[0])
		marker_end = draw_marker(n_seq[-1])
		root.append(marker_start)
		root.append(marker_end)

	else:
		marker = draw_marker(n_seq[0])
		root.append(marker)

	return root


def draw_all_floors(seq: list[Edge]):
	'''
	Returns all floor plans of the route with corresponding paths, and height of the map

	:param seq: Sequence of edges
	:type seq: list[Edge]

	:returns: Tree of floors and paths, plus height of the map
	:rtype: tuple(xml.etree.ElementTree.Element. int)

	:raises ValueError: If edges are not consecutive
	'''

	floors_root = ET.Element("svg")
	floors_root.attrib["xmlns"] = "http://www.w3.org/2000/svg"

	prev_end = None
	seq_nodes = []

	for edge in seq:
		n_start, n_end = edge.start, edge.end

		if prev_end is not None:
			if prev_end != n_start:
				n_start, n_end = n_end, n_start
				if prev_end != n_start:
					raise ValueError("Edges in the sequence are not consecutive")
		else:
			if len(seq) > 1 and n_end != seq[1].start and n_end != seq[1].end:
				n_start, n_end = n_end, n_start
			seq_nodes.append(n_start)

		seq_nodes.append(n_end)
		prev_end = n_end

	c_seq_nodes = []
	offset_y = 0

	for i, node in enumerate(seq_nodes):
		c_seq_nodes.append(node)
		next_node = None
		if i < len(seq_nodes) - 1:
			next_node = seq_nodes[i + 1]
		
		if next_node == None or node.floor != next_node.floor:
			if len(c_seq_nodes) > 1 or node == seq_nodes[1] or node == seq_nodes[-1]:
				cur_floor_plan = draw_floor(c_seq_nodes)
				add_y = int(cur_floor_plan.attrib["viewBox"].split(' ')[3])

				cur_floor_plan.tag = "g"
				cur_floor_plan.attrib = {}
				cur_floor_plan.attrib["transform"] = f"translate({0} {offset_y})"
				offset_y += add_y

				floors_root.append(cur_floor_plan)
			c_seq_nodes = []

	return (floors_root, offset_y)


def map_as_str(seq: list[Edge]):
	'''
	Returns SVG of the map as a string

	:param seq: Sequence of edges
	:type seq: list[Edge]

	:returns: Map SVG
	:rtype: str
	'''

	plan, plan_height = draw_all_floors(seq)
	plan_height += 100

	plan.attrib["width"] = "2000"
	plan.attrib["height"] = str(plan_height)
	plan.attrib["viewBox"] = f"2000 {plan_height}"
	plan.attrib["transform"] = "translate(-70 0)"
	return ET.tostring(plan, encoding='utf8').decode('utf8')
