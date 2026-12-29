import unittest
from collections import Counter

from graph_explorer.api.model import Edge, Graph, Node
from graph_explorer.platform.use_cases import VISUALIZER_GROUP, PluginService

from graphs import ALL_KINDS, ids
from markup import of_class, read

# What a document can put in a value to break out of the markup it is written into.
HOSTILE = '"><script>alert(1)</script><g class=\'node\'> & </g>'


def hostile() -> Graph:
    """A graph whose every text, ids included, tries to be markup."""
    graph = Graph()
    first = Node(f"first {HOSTILE}", {"name": HOSTILE, HOSTILE: "value"})
    second = Node(f"second {HOSTILE}", {"note": HOSTILE})
    graph.add_node(first)
    graph.add_node(second)
    graph.add_edge(Edge(first, second, attributes={"label": HOSTILE}))
    return graph


def large() -> Graph:
    """
    A cyclic graph of 250 nodes: a ring, with a chord from every node to the one seven
    places on, and a loop on the first.
    """
    graph = Graph()
    nodes = [Node(f"n{index}", {"name": f"Node {index}"}) for index in range(250)]
    for node in nodes:
        graph.add_node(node)
    for index, node in enumerate(nodes):
        graph.add_edge(Edge(node, nodes[(index + 1) % 250]))
        graph.add_edge(Edge(node, nodes[(index + 7) % 250]))
    graph.add_edge(Edge(nodes[0], nodes[0]))
    return graph


def sharing(directed: bool) -> Graph:
    """
    Edges that share both of their ends: `a` to `b` twice and back once, and two loops on `b`.
    Only the label tells those that run the same way apart.
    """
    graph = Graph(directed=directed)
    nodes = {name: Node(name, {"name": name}) for name in "ab"}
    for node in nodes.values():
        graph.add_node(node)
    for label, (source, target) in {"first": "ab", "back": "ba", "second": "ab",
                                    "loop": "bb", "other loop": "bb"}.items():
        graph.add_edge(Edge(nodes[source], nodes[target], directed=directed,
                            attributes={"label": f"<{label}>"}))
    return graph


GRAPHS = {**ALL_KINDS, "empty": Graph, "hostile values": hostile, "large, cyclic": large,
          "edges that share their ends, directed": lambda: sharing(True),
          "edges that share their ends, undirected": lambda: sharing(False)}


class TestMarkupContract(unittest.TestCase):
    """
    The Main View reads the graph back out of the markup a visualizer returns, so that
    markup is a contract, the same for every visualizer. These tests hold every
    **installed** visualizer to it, found the way the platform finds them. A stub would
    only test itself, since what matters is what the real templates write.
    """

    @classmethod
    def setUpClass(cls):
        cls.visualizers = PluginService().load_plugins(VISUALIZER_GROUP)
        # Every graph drawn by every visualizer: what names the subtest, the graph, and the
        # elements of its markup.
        cls.drawings = []
        for visualizer in cls.visualizers:
            for kind, build in GRAPHS.items():
                graph = build()
                cls.drawings.append(({"visualizer": visualizer.identifier(), "graph": kind},
                                     graph, read(visualizer.visualize(graph))))

    def test_a_visualizer_is_installed(self):
        # Without one, every other test here would pass by checking nothing.
        self.assertTrue(self.visualizers)

    def test_the_links_come_first_and_the_nodes_after_them(self):
        for drawing, _, elements in self.drawings:
            with self.subTest(**drawing):
                outermost = [(element.tag, element.classes) for element in elements
                             if not element.inside]
                self.assertEqual(outermost, [("g", ["links"]), ("g", ["nodes"])])

    def test_there_is_no_static_content_and_no_canvas(self):
        for drawing, _, elements in self.drawings:
            with self.subTest(**drawing):
                tags = {element.tag for element in elements}
                self.assertEqual(tags & {"svg", "style", "script", "link"}, set())

    def test_every_edge_is_a_path_of_its_own_under_its_own_ends(self):
        # people() holds p1 -> p2, p2 -> p1 and p1 -> p1, and none may be merged or lost.
        for drawing, graph, elements in self.drawings:
            with self.subTest(**drawing):
                links = of_class(elements, "link")
                self.assertEqual({link.tag for link in links} - {"path"}, set())
                self.assertEqual(
                    Counter((link.attributes["data-source"], link.attributes["data-target"])
                            for link in links),
                    Counter((edge.source.id, edge.target.id) for edge in graph.edges))
                for link in links:
                    self.assertEqual([outer.classes for outer in link.inside], [["links"]])

    def test_edges_that_share_their_ends_keep_their_own_details(self):
        # The platform bows them apart, so that each can be pointed at, and shows what its own
        # path says. In an undirected graph it draws one line and shows the details of them all,
        # which it can only do if the visualizer has not merged them itself.
        for drawing, graph, elements in self.drawings:
            if not drawing["graph"].startswith("edges that share their ends"):
                continue
            with self.subTest(**drawing):
                links = of_class(elements, "link")
                self.assertEqual(len(links), len(graph.edges))
                for edge in graph.edges:
                    label = edge.attributes["label"]
                    told = [(link.attributes["data-source"], link.attributes["data-target"])
                            for link in links if label in link.attributes["data-details"]]
                    self.assertEqual(told, [(edge.source.id, edge.target.id)])

    def test_every_edge_states_its_direction(self):
        for drawing, graph, elements in self.drawings:
            with self.subTest(**drawing):
                for link in of_class(elements, "link"):
                    self.assertEqual(link.attributes["data-directed"],
                                     "true" if graph.directed else "false")

    def test_every_node_is_a_group_under_its_id(self):
        for drawing, graph, elements in self.drawings:
            with self.subTest(**drawing):
                nodes = of_class(elements, "node")
                self.assertEqual({node.tag for node in nodes} - {"g"}, set())
                self.assertEqual(len(nodes), len(graph.nodes))
                self.assertEqual({node.attributes["data-id"] for node in nodes}, ids(graph))
                for node in nodes:
                    self.assertEqual([outer.classes for outer in node.inside], [["nodes"]])

    def test_every_node_has_a_label_and_a_box(self):
        for drawing, _, elements in self.drawings:
            with self.subTest(**drawing):
                for node in of_class(elements, "node"):
                    self.assertTrue(node.attributes["data-label"].strip())
                    self.assertGreater(float(node.attributes["data-width"]), 0)
                    self.assertGreater(float(node.attributes["data-height"]), 0)

    def test_every_node_marks_one_element_as_its_shape(self):
        # Drawn small, a node is only its shape: the platform hides whatever else is directly in
        # it. A node without a shape would vanish, and so would a shape inside of another element.
        for drawing, graph, elements in self.drawings:
            with self.subTest(**drawing):
                shapes = Counter(shape.inside[-1].attributes.get("data-id")
                                 for shape in of_class(elements, "node-shape"))
                self.assertEqual(shapes, Counter(ids(graph)))

    def test_the_shape_of_a_node_is_around_its_origin(self):
        # The platform moves a node by its origin, and measures the shape from there to end an
        # arrowhead at its border.
        for drawing, _, elements in self.drawings:
            with self.subTest(**drawing):
                for shape in of_class(elements, "node-shape"):
                    x, y, width, height = (float(shape.attributes.get(name, 0))
                                           for name in ("x", "y", "width", "height"))
                    self.assertEqual((x, y), (-width / 2, -height / 2))
                    self.assertEqual([name for name in ("cx", "cy", "transform")
                                      if name in shape.attributes], [])

    def test_the_details_hold_every_attribute(self):
        for drawing, graph, elements in self.drawings:
            with self.subTest(**drawing):
                for node in of_class(elements, "node"):
                    for name in graph.get_node(node.attributes["data-id"]).attributes:
                        self.assertIn(name, node.attributes["data-details"])
                for link in of_class(elements, "link"):
                    self.assertTrue(link.attributes["data-details"].strip())

    def test_nothing_is_placed(self):
        # Where a node is and how an edge runs is up to the platform.
        for drawing, _, elements in self.drawings:
            with self.subTest(**drawing):
                for link in of_class(elements, "link"):
                    self.assertNotIn("d", link.attributes)
                for node in of_class(elements, "node"):
                    self.assertNotIn("transform", node.attributes)


if __name__ == "__main__":
    unittest.main()
