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
from graph_explorer.visualizer.block import BlockVisualizer
from graph_explorer.visualizer.block.visualizer import (
    ATTRIBUTE_SIZE, CHARACTER_WIDTH, LINE_HEIGHT, MAX_LINE_LENGTH, MAX_LINES, PADDING,
    TEMPLATE_PATH, TITLE_HEIGHT, TITLE_SIZE)

IDENTIFIER = "block_visualizer"


class Block(object):
    """
    One node of a drawing: its attributes, the elements in it, each a tag and its attributes,
    and the lines of text on it.
    """

    def __init__(self, attributes: dict):
        self.attributes = attributes
        self.elements = []
        self.texts = []

    def of(self, name: str) -> list:
        """
        :return: The attributes of every element of the class, in the order they are written.
        :rtype: list
        """
        return [attributes for _, attributes in self.elements
                if name in attributes.get("class", "").split()]

    @property
    def types(self) -> list:
        return [value["data-type"] for value in self.of("node-value")]

    @property
    def width(self) -> float:
        return float(self.attributes["data-width"])

    @property
    def height(self) -> float:
        return float(self.attributes["data-height"])


class Drawing(HTMLParser):
    """
    The markup of a graph, read as a browser reads it, block by block.

    What every visualizer has to emit is tested in `platform/tests/test_markup_contract.py`.
    This is for what is particular to this one.
    """

    def __init__(self, graph: Graph):
        super().__init__()
        self.blocks = []
        self.links = []
        self.__line = None
        self.feed(BlockVisualizer().visualize(graph))

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if attributes.get("class") == "node":
            self.blocks.append(Block(attributes))
        elif attributes.get("class") == "link":
            self.links.append(attributes)
        elif self.blocks:
            self.blocks[-1].elements.append((tag, attributes))
            if tag == "div":
                self.__line = ""

    def handle_data(self, data):
        if self.__line is not None:
            self.__line += data

    def handle_endtag(self, tag):
        if tag == "div":
            self.blocks[-1].texts.append(self.__line)
            self.__line = None


def block_of(attributes: dict = None, node_id: str = "p1") -> Block:
    """
    :return: The block of a node that is alone in its graph.
    :rtype: Block
    """
    graph = Graph()
    graph.add_node(Node(node_id, attributes))
    [block] = Drawing(graph).blocks
    return block


class TestDiscovery(unittest.TestCase):
    """The plugin as the platform meets it: installed, found and used by its identifier."""

    def setUp(self):
        self.explorer = Injector([PlatformModule()]).get(GraphExplorer)
        self.explorer.start()

    def test_the_plugin_is_registered_under_the_visualizer_group(self):
        registered = {point.name: point.load() for point in entry_points(group=VISUALIZER_GROUP)}
        self.assertIs(registered.get(IDENTIFIER), BlockVisualizer)

    def test_it_is_a_visualizer_plugin(self):
        plugin = BlockVisualizer()
        self.assertIsInstance(plugin, VisualizerPlugin)
        self.assertEqual(plugin.identifier(), IDENTIFIER)
        self.assertEqual(plugin.name(), "Block visualizer")

    def test_the_platform_draws_the_current_graph_with_it(self):
        graph = self.explorer.active.start_graph()
        for node_id, age in (("ana", 34), ("marko", 28)):
            graph.add_node(Node(node_id, {"age": age}))

        self.explorer.apply(Filter.parse("age > 30"))

        html = self.explorer.render(IDENTIFIER)
        self.assertIn('data-id="ana"', html)
        self.assertNotIn('data-id="marko"', html)


class TestText(unittest.TestCase):
    """What is written on a block."""

    def test_a_node_is_a_rectangle_with_its_name_and_its_attributes_under_it(self):
        # The example of the specification (2.3.2).
        block = block_of({"first": "John", "last": "Doe", "years": 53}, "id1")

        self.assertEqual([tag for tag, _ in block.elements],
                         ["rect", "foreignobject", "div"] + 3 * ["div", "span"])
        self.assertEqual(block.texts, ["John", "first: John", "last: Doe", "years: 53"])
        self.assertEqual([len(block.of(name)) for name in ("node-title", "node-attribute")], [1, 3])

    def test_the_name_is_the_one_the_labeller_gives(self):
        graph = Graph()
        for node in (Node("p1", {"type": "Person", "name": "Ana"}),
                     Node("a1", {"type": "Address", "street": "1 Main"}),
                     Node("x1", {"size": 3})):
            graph.add_node(node)
        labeller = NodeLabeller(graph)
        blocks = Drawing(graph).blocks

        self.assertEqual([block.texts[0] for block in blocks], ["Ana", "1 Main", "x1"])
        for block, node in zip(blocks, graph.nodes):
            self.assertEqual(block.texts[0], labeller.label(node))
            self.assertEqual(block.attributes["data-label"], block.texts[0])

    def test_a_value_is_written_and_marked_by_its_type(self):
        block = block_of({"name": "Ana", "age": 34, "height": 1.68, "born": date(1990, 3, 14),
                          "active": True, "retired": False})

        self.assertEqual(block.texts[1:], ["name: Ana", "age: 34", "height: 1.68",
                                           "born: 1990-03-14", "active: true", "retired: false"])
        self.assertEqual(block.types, ["text", "number", "number", "date", "boolean", "boolean"])

    def test_a_date_does_not_look_like_the_text_that_says_the_same(self):
        block = block_of({"born": date(1990, 3, 14), "note": "1990-03-14", "code": "42", "size": 42})

        self.assertEqual(block.types, ["date", "text", "text", "number"])

    def test_a_node_without_attributes_is_only_its_name(self):
        block = block_of()

        self.assertEqual(block.texts, ["p1"])
        self.assertEqual([tag for tag, _ in block.elements], ["rect", "foreignobject", "div"])
        self.assertLess(block.height, block_of({"age": 34}).height)

    def test_what_does_not_fit_is_counted_and_is_in_the_details(self):
        attributes = {f"attribute_{index}": index for index in range(MAX_LINES + 5)}
        block = block_of(attributes)

        self.assertEqual(len(block.texts[1:]), MAX_LINES)
        self.assertEqual(block.texts[1:-1],
                         [f"attribute_{index}: {index}" for index in range(MAX_LINES - 1)])
        self.assertEqual(block.texts[-1], "+6 more")
        self.assertEqual(block.attributes["data-details"].split("\n"),
                         ["id: p1"] + [f"{name}: {value}" for name, value in attributes.items()])

    def test_as_many_attributes_as_there_are_lines_are_all_written(self):
        block = block_of({f"attribute_{index}": index for index in range(MAX_LINES)})

        self.assertEqual(block.texts[-1], f"attribute_{MAX_LINES - 1}: {MAX_LINES - 1}")
        self.assertEqual(len(block.texts[1:]), MAX_LINES)

    def test_a_long_attribute_keeps_a_part_of_its_name_and_of_its_value(self):
        long = "x" * 100
        for name, value, written in (
                ("note", long, "note: " + "x" * (MAX_LINE_LENGTH - 7) + "…"),
                (long, 42, "x" * (MAX_LINE_LENGTH - 5) + "…: 42"),
                (long, long, "x" * 14 + "…: " + "x" * 14 + "…"),
                # Exactly as long as a line is, and one more.
                ("note", "x" * (MAX_LINE_LENGTH - 6), "note: " + "x" * (MAX_LINE_LENGTH - 6)),
                ("note", "x" * (MAX_LINE_LENGTH - 5), "note: " + "x" * (MAX_LINE_LENGTH - 7) + "…")):
            with self.subTest(name=name[:5], value=value):
                block = block_of({name: value})
                self.assertEqual(block.texts[1], written)
                self.assertLessEqual(len(block.texts[1]), MAX_LINE_LENGTH)
                self.assertIn(f"{name}: {value}", block.attributes["data-details"])

    def test_a_value_of_more_lines_is_written_on_one(self):
        block = block_of({"text": "first line\n   second\tline"})

        self.assertEqual(block.texts[1], "text: first line second line")
        self.assertIn("text: first line\n   second\tline", block.attributes["data-details"])


class TestSize(unittest.TestCase):
    """The rectangle, and the box the layout is told to keep free. They are the same."""

    def test_the_layout_is_given_the_size_of_the_rectangle_around_the_origin(self):
        for attributes in (None, {"age": 34}, {"name": "Ana Petrović", "born": date(1990, 3, 14)}):
            with self.subTest(attributes=attributes):
                block = block_of(attributes)
                # The text gets exactly the place the rectangle takes.
                for name in ("node-shape", "node-content"):
                    [element] = block.of(name)
                    x, y, width, height = (float(element[side])
                                           for side in ("x", "y", "width", "height"))
                    self.assertEqual((width, height), (block.width, block.height))
                    self.assertEqual((x, y), (-width / 2, -height / 2))

    def test_a_block_is_as_wide_as_its_longest_line(self):
        for node_id, attributes, characters, size in (
                ("n", {"a": 1}, len("a: 1"), ATTRIBUTE_SIZE),
                ("n", {"a": 1, "note": "x" * 10}, len("note: ") + 10, ATTRIBUTE_SIZE),
                ("n", {"note": "x" * 10, "a": 1}, len("note: ") + 10, ATTRIBUTE_SIZE),
                # No attribute is a text, so the node is named by its id.
                ("n" * 20, {"a": 1}, 20, TITLE_SIZE)):
            with self.subTest(node_id=node_id, attributes=attributes):
                needed = characters * CHARACTER_WIDTH * size + 2 * PADDING
                width = block_of(attributes, node_id).width
                self.assertGreaterEqual(width, needed)
                self.assertLess(width, needed + 1)

    def test_a_block_is_as_high_as_its_lines(self):
        for count in (0, 1, 3, MAX_LINES, MAX_LINES + 1, 100):
            with self.subTest(attributes=count):
                block = block_of({f"attribute_{index}": index for index in range(count)})
                rows = len(block.texts) - 1
                self.assertEqual(rows, min(count, MAX_LINES))
                self.assertEqual(block.height,
                                 TITLE_HEIGHT + (rows * LINE_HEIGHT + PADDING if rows else 0))

    def test_a_character_that_takes_two_places_or_none_is_counted_so(self):
        width = block_of({"note": "xxxx"}).width

        self.assertEqual(block_of({"note": "北京"}).width, width)
        self.assertEqual(block_of({"note": "x\u0301x\u0301x\u0301x\u0301"}).width, width)
        self.assertEqual(block_of({"note": "жжжж"}).width, width)


class TestEdge(unittest.TestCase):

    def details_of(self, directed: bool, attributes: dict = None) -> str:
        graph = Graph(directed=directed)
        graph.add_edge(Edge(Node("p1", {"name": "Ana"}), Node("c1"), directed, attributes))
        [link] = Drawing(graph).links
        return link["data-details"]

    def test_the_details_name_the_ends_and_the_direction_and_list_the_attributes(self):
        self.assertEqual(self.details_of(True, {"label": "lives in", "since": date(2001, 5, 20),
                                                "main": True}),
                         "Ana (p1) -> c1\nlabel: lives in\nsince: 2001-05-20\nmain: true")
        self.assertEqual(self.details_of(False), "Ana (p1) -- c1")


class TestTemplate(unittest.TestCase):

    def test_it_is_installed_under_a_name_that_carries_the_plugin(self):
        self.assertEqual(TEMPLATE_PATH,
                         os.path.join(sys.prefix, "templates", "block-visualizer.html"))
        self.assertTrue(os.path.isfile(TEMPLATE_PATH))

    def test_a_missing_template_is_an_error_that_names_the_file(self):
        with patch("graph_explorer.visualizer.block.visualizer.TEMPLATE_PATH", "/no/such.html"):
            with self.assertRaises(FileNotFoundError) as raised:
                BlockVisualizer().visualize(Graph())
        self.assertIn("/no/such.html", str(raised.exception))

    def test_anything_but_a_graph_is_refused(self):
        for value in (None, [], "graph"):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    BlockVisualizer().visualize(value)


if __name__ == "__main__":
    unittest.main()
