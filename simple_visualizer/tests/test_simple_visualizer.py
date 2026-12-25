import os
import sys
import unittest
from datetime import date
from html.parser import HTMLParser
from importlib.metadata import entry_points
from unittest.mock import patch

from injector import Injector

from graph_explorer.api.model import Edge, Graph, Node
from graph_explorer.api.services import NodeLabeller, VisualizerPlugin
from graph_explorer.platform.composition import GraphExplorer, PlatformModule
from graph_explorer.platform.use_cases import VISUALIZER_GROUP, Filter
from graph_explorer.visualizer.simple import SimpleVisualizer
from graph_explorer.visualizer.simple.visualizer import TEMPLATE_PATH

IDENTIFIER = "simple_visualizer"


class Drawing(HTMLParser):
    """
    The markup of a graph, read as a browser reads it: the attributes of the elements of
    each tag, and the text written on the nodes.

    What every visualizer has to emit is tested in `platform/tests/test_markup_contract.py`.
    This is for what is particular to this one.
    """

    def __init__(self, graph: Graph):
        super().__init__()
        self.tags = []
        self.texts = []
        self.feed(SimpleVisualizer().visualize(graph))

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        if data.strip():
            self.texts.append(data)

    def of(self, name: str) -> list:
        """
        :return: The attributes of every element of the class, in the order they are written.
        :rtype: list
        """
        return [attributes for _, attributes in self.tags if attributes.get("class") == name]


def graph_of(*nodes: Node) -> Graph:
    graph = Graph()
    for node in nodes:
        graph.add_node(node)
    return graph


class TestDiscovery(unittest.TestCase):
    """The plugin as the platform meets it: installed, found and used by its identifier."""

    def setUp(self):
        self.explorer = Injector([PlatformModule()]).get(GraphExplorer)
        self.explorer.start()

    def test_the_plugin_is_registered_under_the_visualizer_group(self):
        registered = {point.name: point.load() for point in entry_points(group=VISUALIZER_GROUP)}
        self.assertIs(registered.get(IDENTIFIER), SimpleVisualizer)

    def test_it_is_a_visualizer_plugin(self):
        plugin = SimpleVisualizer()
        self.assertIsInstance(plugin, VisualizerPlugin)
        self.assertEqual(plugin.identifier(), IDENTIFIER)
        self.assertEqual(plugin.name(), "Simple visualizer")

    def test_the_platform_draws_the_current_graph_with_it(self):
        graph = self.explorer.active.start_graph()
        for node_id, age in (("ana", 34), ("marko", 28)):
            graph.add_node(Node(node_id, {"age": age}))

        self.explorer.apply(Filter.parse("age > 30"))

        html = self.explorer.render(IDENTIFIER)
        self.assertIn('data-id="ana"', html)
        self.assertNotIn('data-id="marko"', html)


class TestNode(unittest.TestCase):

    def test_a_node_is_a_circle_with_one_label_under_it(self):
        drawing = Drawing(graph_of(Node("p1", {"name": "Ana", "age": 34})))

        self.assertEqual([tag for tag, _ in drawing.tags], ["g", "g", "g", "circle", "text"])
        self.assertEqual(drawing.texts, ["Ana"])
        [circle], [text] = drawing.of("node-shape"), drawing.of("node-label")
        self.assertGreater(float(text["y"]), float(circle["r"]))

    def test_the_label_is_the_one_the_labeller_gives(self):
        # One node for each step of the rule: a name, the attribute that varies, the id.
        graph = graph_of(Node("p1", {"type": "Person", "name": "Ana"}),
                         Node("a1", {"type": "Address", "street": "1 Main"}),
                         Node("a2", {"type": "Address", "street": "2 Main"}),
                         Node("x1", {"size": 3}))
        labeller = NodeLabeller(graph)
        drawing = Drawing(graph)

        self.assertEqual(drawing.texts, ["Ana", "1 Main", "2 Main", "x1"])
        self.assertEqual(drawing.texts, [labeller.label(node) for node in graph.nodes])
        self.assertEqual([node["data-label"] for node in drawing.of("node")], drawing.texts)

    def test_a_long_name_is_shortened_on_the_node_and_whole_in_its_details(self):
        name = "The Association of Very Long Names"
        drawing = Drawing(graph_of(Node("a1", {"name": name})))

        self.assertTrue(drawing.texts[0].endswith("…"))
        self.assertIn(name, drawing.of("node")[0]["data-details"])

    def test_the_details_list_the_id_and_every_attribute_in_order(self):
        [node] = Drawing(graph_of(Node("p1", {
            "name": "Ana", "age": 34, "height": 1.68, "born": date(1990, 3, 14), "active": True,
        }))).of("node")
        self.assertEqual(node["data-details"].split("\n"), [
            "id: p1", "name: Ana", "age: 34", "height: 1.68", "born: 1990-03-14", "active: true"])

    def test_the_box_is_as_wide_as_the_label_and_never_narrower_than_the_circle(self):
        drawing = Drawing(graph_of(Node("n1", {"name": "A"}), Node("n2", {"name": "A" * 10}),
                                   Node("n3", {"name": "A" * 20})))
        short, medium, long = (float(node["data-width"]) for node in drawing.of("node"))
        diameter = 2 * float(drawing.of("node-shape")[0]["r"])

        self.assertEqual(short, diameter)
        self.assertGreater(medium, diameter)
        self.assertEqual(long, 2 * medium)

    def test_the_box_is_tall_enough_for_the_circle_and_the_label(self):
        drawing = Drawing(graph_of(Node("n1")))
        [node], [circle] = drawing.of("node"), drawing.of("node-shape")
        [text] = drawing.of("node-label")
        self.assertGreaterEqual(float(node["data-height"]), float(circle["r"]) + float(text["y"]))


class TestEdge(unittest.TestCase):

    def details_of(self, directed: bool, attributes: dict = None, source: Node = None) -> str:
        graph = Graph(directed=directed)
        graph.add_edge(Edge(source or Node("p1"), Node("c1"), directed, attributes))
        [link] = Drawing(graph).of("link")
        return link["data-details"]

    def test_the_details_name_the_ends_and_the_direction(self):
        self.assertEqual(self.details_of(directed=True), "p1 -> c1")
        self.assertEqual(self.details_of(directed=False), "p1 -- c1")

    def test_an_end_with_a_label_is_named_by_it_and_by_its_id(self):
        self.assertEqual(self.details_of(directed=True, source=Node("p1", {"name": "Ana"})),
                         "Ana (p1) -> c1")

    def test_the_details_list_the_attributes(self):
        self.assertEqual(self.details_of(True, {"label": "lives in", "since": date(2001, 5, 20)}),
                         "p1 -> c1\nlabel: lives in\nsince: 2001-05-20")


class TestTemplate(unittest.TestCase):

    def test_it_is_installed_under_a_name_that_carries_the_plugin(self):
        self.assertEqual(TEMPLATE_PATH,
                         os.path.join(sys.prefix, "templates", "simple-visualizer.html"))
        self.assertTrue(os.path.isfile(TEMPLATE_PATH))

    def test_a_missing_template_is_an_error_that_names_the_file(self):
        with patch("graph_explorer.visualizer.simple.visualizer.TEMPLATE_PATH", "/no/such.html"):
            with self.assertRaises(FileNotFoundError) as raised:
                SimpleVisualizer().visualize(Graph())
        self.assertIn("/no/such.html", str(raised.exception))

    def test_anything_but_a_graph_is_refused(self):
        for value in (None, [], "graph"):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    SimpleVisualizer().visualize(value)


if __name__ == "__main__":
    unittest.main()
