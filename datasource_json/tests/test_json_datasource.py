import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from importlib.metadata import entry_points

from injector import Injector

from graph_explorer.api.model import Graph
from graph_explorer.api.services import DataSourcePlugin, NodeLabeller
from graph_explorer.datasource.json import JsonDataSource
from graph_explorer.platform.composition import GraphExplorer, PlatformModule
from graph_explorer.platform.use_cases import Filter
from graph_explorer.platform.use_cases.const import DATASOURCE_GROUP

from graph_checks import has_cycle, links

COMPONENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(COMPONENT, "data")
ACYCLIC = os.path.join(DATA, "registry_acyclic.json")
CYCLIC = os.path.join(DATA, "registry_cyclic.json")
IDENTIFIER = "datasource_json"


class TestDiscovery(unittest.TestCase):
    """
    The plugin closes the chain api -> platform -> plugin: the platform finds it among the
    installed packages and loads a graph through it, without importing it.
    """

    def test_the_plugin_is_registered_under_the_data_source_group(self):
        found = [point.load() for point in entry_points(group=DATASOURCE_GROUP)]

        self.assertIn(JsonDataSource, found)

    def test_it_is_a_data_source_plugin(self):
        plugin = JsonDataSource()

        self.assertIsInstance(plugin, DataSourcePlugin)
        self.assertEqual(plugin.identifier(), IDENTIFIER)
        self.assertEqual(plugin.get_parameters(), ["file_path"])

    def test_the_platform_finds_it_and_loads_a_graph_through_it(self):
        explorer = Injector([PlatformModule()]).get(GraphExplorer)
        explorer.start()

        self.assertIn(IDENTIFIER, [plugin.identifier() for plugin in explorer.data_sources])
        self.assertEqual(explorer.parameters_of(IDENTIFIER), ["file_path"])
        graph = explorer.load(IDENTIFIER, {"file_path": CYCLIC})
        self.assertIsInstance(graph, Graph)
        self.assertIs(explorer.active.graph, graph)

    def test_a_filter_compares_the_values_by_the_type_the_plugin_gave_them(self):
        # Numbers and dates arrive typed, so the platform does not compare them as text.
        for query, check in (
            ("age >= 70", lambda node: node.get_attribute("age") >= 70),
            ("born < 1950-01-01", lambda node: node.get_attribute("born").year < 1950),
        ):
            with self.subTest(query=query):
                explorer = Injector([PlatformModule()]).get(GraphExplorer)
                explorer.start()
                explorer.load(IDENTIFIER, {"file_path": ACYCLIC})

                kept = explorer.apply(Filter.parse(query)).nodes
                self.assertTrue(kept)
                self.assertTrue(all(check(node) for node in kept))


class FileTest(unittest.TestCase):
    """
    A test that writes the files it loads into a temporary directory of its own.
    """

    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.plugin = JsonDataSource()

    def tearDown(self):
        shutil.rmtree(self.directory)

    def write(self, content) -> str:
        """
        Writes a file into the temporary directory of the test.

        :param content: Text, written as UTF-8, or bytes, written as they are.
        :return: The path of the file.
        :rtype: str
        """
        path = os.path.join(self.directory, "document.json")
        with open(path, "wb") as target:
            target.write(content.encode("utf-8") if isinstance(content, str) else content)
        return path


class TestLoad(FileTest):
    """
    `load` reads the file the user names and hands the document to the parser.
    """

    def test_returns_the_graph_of_the_document(self):
        path = self.write(json.dumps({"@id": "a", "next": {"@id": "b", "back": "a"}}))

        graph = self.plugin.load(file_path=path)

        self.assertEqual(links(graph), [("a", "b"), ("b", "a")])

    def test_reads_text_beyond_ascii(self):
        path = self.write(json.dumps({"@id": "a", "city": "Novi Sad – Čačak"}, ensure_ascii=False))

        self.assertEqual(self.plugin.load(file_path=path).get_node("a").get_attribute("city"),
                         "Novi Sad – Čačak")

    def test_reads_a_file_that_starts_with_a_byte_order_mark(self):
        path = self.write(b"\xef\xbb\xbf" + json.dumps({"@id": "a"}).encode("utf-8"))

        self.assertEqual([node.id for node in self.plugin.load(file_path=path).nodes], ["a"])

    def test_passes_the_optional_keys_to_the_parser(self):
        path = self.write(json.dumps([{"id": "a", "boss": {"ref": "b"}}, {"id": "b"}]))

        graph = self.plugin.load(file_path=path, id_key="id", ref_key="ref")

        self.assertEqual(links(graph), [("a", "b")])

    def test_a_blank_optional_key_means_the_default(self):
        path = self.write(json.dumps([{"@id": "a", "boss": "b"}, {"@id": "b"}]))

        graph = self.plugin.load(file_path=path, id_key="", ref_key=None)

        self.assertEqual(links(graph), [("a", "b")])


class TestErrors(FileTest):
    """
    Each way a load can fail says what went wrong, so the user can fix it.
    """

    def test_a_missing_parameter_names_it(self):
        for parameters in ({}, {"file_path": ""}, {"file_path": None}):
            with self.subTest(parameters=parameters):
                with self.assertRaises(ValueError) as raised:
                    self.plugin.load(**parameters)
                self.assertIn("file_path", str(raised.exception))

    def test_a_missing_file_names_the_path(self):
        path = os.path.join(self.directory, "nowhere.json")

        with self.assertRaises(FileNotFoundError) as raised:
            self.plugin.load(file_path=path)
        self.assertIn(path, str(raised.exception))

    def test_a_directory_is_not_a_file(self):
        with self.assertRaises(FileNotFoundError):
            self.plugin.load(file_path=self.directory)

    def test_invalid_json_names_the_file_and_the_place(self):
        path = self.write('{"name": "Ana",\n "age": }')

        with self.assertRaises(ValueError) as raised:
            self.plugin.load(file_path=path)
        message = str(raised.exception)
        self.assertIn(path, message)
        self.assertIn("not a valid JSON document", message)
        self.assertIn("line 2", message)

    def test_an_empty_file_is_not_a_json_document(self):
        with self.assertRaises(ValueError) as raised:
            self.plugin.load(file_path=self.write(""))
        self.assertIn("not a valid JSON document", str(raised.exception))

    def test_text_that_is_not_utf8_is_not_a_json_document(self):
        path = self.write('{"city": "Čačak"}'.encode("cp1250"))

        with self.assertRaises(ValueError) as raised:
            self.plugin.load(file_path=path)
        self.assertIn("not a valid JSON document", str(raised.exception))

    def test_a_reference_that_names_no_object_names_the_id(self):
        path = self.write(json.dumps({"@id": "a", "boss": {"@ref": "ghost"}}))

        with self.assertRaises(ValueError) as raised:
            self.plugin.load(file_path=path)
        self.assertIn("ghost", str(raised.exception))


class TestDemoData(unittest.TestCase):
    """
    The documents in `data/` the application is shown with: more than 200 nodes each, one
    acyclic and one cyclic (spec 2.2).
    """

    @classmethod
    def setUpClass(cls):
        plugin = JsonDataSource()
        cls.acyclic = plugin.load(file_path=ACYCLIC)
        cls.cyclic = plugin.load(file_path=CYCLIC)

    def test_both_have_more_than_200_nodes(self):
        self.assertGreater(len(self.acyclic.nodes), 200)
        self.assertGreater(len(self.cyclic.nodes), 200)

    def test_the_acyclic_one_is_a_tree(self):
        # One root, and every other node is reached by exactly one edge.
        targets = [edge.target.id for edge in self.acyclic.edges]
        self.assertFalse(has_cycle(self.acyclic))
        self.assertEqual(len(targets), len(set(targets)))
        self.assertEqual(len(self.acyclic.edges), len(self.acyclic.nodes) - 1)

    def test_the_cyclic_one_has_cycles(self):
        self.assertTrue(has_cycle(self.cyclic))
        self.assertIn(("person_0", "person_0"), links(self.cyclic, "mentor"))

    def test_the_cyclic_one_holds_the_same_objects(self):
        self.assertEqual(sorted(node.id for node in self.cyclic.nodes),
                         sorted(node.id for node in self.acyclic.nodes))
        self.assertGreater(len(self.cyclic.edges), len(self.acyclic.edges))

    def test_the_nodes_are_named_by_what_tells_them_apart(self):
        # Addresses have no `name`, so the labeller has to find their `street`. The registry
        # has only its `type`, which every node carries, and falls back to its id.
        named_by = {"City": "name", "Company": "name", "Person": "name", "Address": "street"}
        for document, graph in (("acyclic", self.acyclic), ("cyclic", self.cyclic)):
            labeller = NodeLabeller(graph, max_length=100)
            for node in graph.nodes:
                with self.subTest(document=document, node=node.id):
                    attribute = named_by.get(node.get_attribute("type"))
                    expected = node.get_attribute(attribute) if attribute else node.id
                    self.assertEqual(labeller.label(node), expected)

    def test_an_address_that_a_filter_leaves_alone_keeps_its_name(self):
        [address] = [node for node in self.cyclic.nodes if node.id == "address_0"]
        street = address.get_attribute("street")

        left = Filter.parse(f"street == {street}").apply(self.cyclic)

        self.assertEqual([node.id for node in left.nodes], ["address_0"])
        self.assertEqual(NodeLabeller(left).label(left.nodes[0]), street)

    def test_the_generator_writes_these_same_documents(self):
        # The seed is fixed, so the files in the repository are what the script produces.
        script = os.path.join(COMPONENT, "tools", "generate_data.py")
        spec = importlib.util.spec_from_file_location("generate_data", script)
        generator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(generator)

        acyclic, cyclic = generator.build_documents()
        for path, document in ((ACYCLIC, acyclic), (CYCLIC, cyclic)):
            with open(path, encoding="utf-8") as source:
                self.assertEqual(json.load(source), document, path)


if __name__ == "__main__":
    unittest.main()
