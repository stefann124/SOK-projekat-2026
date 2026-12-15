import unittest
from datetime import date

from graph_explorer.api.model import Graph
from graph_explorer.datasource.json import JsonGraphParser

from graph_checks import has_cycle, labels, links, node_with


def parse(document, **keys) -> Graph:
    """
    Builds a graph out of a document that is already decoded, the way `json.load` leaves it.

    :param document: The decoded document.
    :param keys: `id_key` and `ref_key`, if not the defaults.
    :return: The graph.
    :rtype: Graph
    """
    return JsonGraphParser(**keys).parse(document)


class TestMapping(unittest.TestCase):
    """
    How the parts of a JSON document become nodes, attributes and edges (spec 2.2).
    """

    def test_an_object_is_a_node_and_its_scalars_are_its_attributes(self):
        graph = parse({"@id": "a", "name": "Ana", "age": 34})

        self.assertEqual([node.id for node in graph.nodes], ["a"])
        self.assertEqual(graph.get_node("a").attributes, {"name": "Ana", "age": 34})
        self.assertEqual(graph.edges, [])

    def test_attributes_keep_the_type_the_document_gives_them(self):
        node = parse({"age": 34, "height": 1.68, "active": True, "name": "Ana"}).nodes[0]

        self.assertIs(type(node.get_attribute("age")), int)
        self.assertIs(type(node.get_attribute("height")), float)
        self.assertIs(node.get_attribute("active"), True)
        self.assertIs(type(node.get_attribute("name")), str)

    def test_an_iso_date_becomes_a_date(self):
        # JSON has no date, and a date kept as text would compare as text (spec 2.1).
        node = parse({"born": "1990-03-14"}).nodes[0]

        self.assertEqual(node.get_attribute("born"), date(1990, 3, 14))

    def test_text_that_only_looks_like_a_date_stays_text(self):
        node = parse({"a": "2024-13-45", "b": "1990-03-14 noon", "c": "14.03.1990."}).nodes[0]

        self.assertEqual(node.attributes, {"a": "2024-13-45", "b": "1990-03-14 noon",
                                           "c": "14.03.1990."})

    def test_a_nested_object_is_a_node_and_an_edge_labelled_with_its_key(self):
        graph = parse({"@id": "p", "address": {"street": "Main St"}})

        address = node_with(graph, "street", "Main St")
        self.assertEqual(len(graph.nodes), 2)
        self.assertEqual(links(graph, "address"), [("p", address)])

    def test_every_object_of_an_array_is_a_node_and_an_edge(self):
        graph = parse({"@id": "p", "children": [{"name": "Mike"}, {"name": "Lucy"}]})

        mike, lucy = node_with(graph, "name", "Mike"), node_with(graph, "name", "Lucy")
        self.assertEqual(links(graph, "children"), sorted([("p", mike), ("p", lucy)]))

    def test_an_object_without_an_id_gets_one_of_its_own(self):
        graph = parse([{"n": 1}, {"n": 1}, {"n": 1}])

        self.assertEqual(len({node.id for node in graph.nodes}), 3)

    def test_the_id_is_not_an_attribute(self):
        node = parse({"@id": "a", "name": "Ana"}).get_node("a")

        self.assertNotIn("@id", node.attributes)

    def test_an_array_of_scalars_is_one_joined_attribute(self):
        node = parse({"languages": ["sr", "en", 2, 1.5, True]}).nodes[0]

        self.assertEqual(node.get_attribute("languages"), "sr, en, 2, 1.5, true")

    def test_an_array_of_one_keeps_the_type_of_its_value(self):
        node = parse({"age": [34], "born": ["1990-03-14"], "name": ["Ana"]}).nodes[0]

        self.assertEqual(node.attributes, {"age": 34, "born": date(1990, 3, 14), "name": "Ana"})

    def test_null_is_left_out(self):
        node = parse({"a": None, "b": [None, 7], "c": [None]}).nodes[0]

        self.assertEqual(node.attributes, {"b": 7})

    def test_an_empty_array_adds_nothing(self):
        graph = parse({"@id": "p", "children": []})

        self.assertEqual(graph.get_node("p").attributes, {})
        self.assertEqual(graph.edges, [])

    def test_a_nested_array_is_read_as_if_it_were_flat(self):
        graph = parse({"@id": "p", "grid": [[1, 2], [{"name": "inner"}, [3]]]})

        inner = node_with(graph, "name", "inner")
        self.assertEqual(graph.get_node("p").get_attribute("grid"), "1, 2, 3")
        self.assertEqual(links(graph, "grid"), [("p", inner)])

    def test_attributes_keep_the_order_of_the_document(self):
        # A string waits for the second pass, since it may name an id. It still keeps its
        # place among the numbers instead of following all of them.
        for keys in (["type", "name", "population", "founded", "tags", "active"],
                     ["population", "active", "tags", "founded", "name", "type"]):
            with self.subTest(keys=keys):
                values = {"type": "City", "name": "Novi Sad", "population": 368967,
                          "founded": "1694-02-01", "tags": ["a", "b"], "active": True}
                node = parse({key: values[key] for key in keys}).nodes[0]

                self.assertEqual(list(node.attributes), keys)

    def test_edges_keep_the_order_of_the_document(self):
        graph = parse([{"@id": "a", "friend": "b", "child": {"x": 1}, "boss": {"@ref": "b"},
                        "team": ["b"], "address": {"y": 2}}, {"@id": "b"}])

        self.assertEqual([edge.get_attribute("label") for edge in graph.edges],
                         ["friend", "child", "boss", "team", "address"])

    def test_the_graph_and_every_edge_are_directed(self):
        graph = parse({"@id": "a", "child": {"x": 1}, "self": "a"})

        self.assertTrue(graph.directed)
        self.assertTrue(all(edge.directed for edge in graph.edges))


class TestReferences(unittest.TestCase):
    """
    JSON has no reference, so the plugin adds one: `@id` names an object, and a string
    equal to it or `{"@ref": ...}` points at it. That is what makes a graph cyclic (spec 2.2).
    """

    def test_a_string_equal_to_a_declared_id_is_an_edge(self):
        graph = parse([{"@id": "a", "friend": "b"}, {"@id": "b"}])

        self.assertEqual(links(graph, "friend"), [("a", "b")])
        self.assertNotIn("friend", graph.get_node("a").attributes)

    def test_a_string_that_names_no_id_stays_an_attribute(self):
        graph = parse([{"@id": "a", "friend": "c"}, {"@id": "b"}])

        self.assertEqual(graph.edges, [])
        self.assertEqual(graph.get_node("a").get_attribute("friend"), "c")

    def test_a_reference_may_point_forward_to_an_object_further_down(self):
        graph = parse({"@id": "a", "boss": {"@ref": "z"}, "staff": [{"@id": "z"}]})

        self.assertIn(("a", "z"), links(graph, "boss"))

    def test_a_ref_object_is_an_edge_and_not_a_node(self):
        graph = parse([{"@id": "a", "boss": {"@ref": "b"}}, {"@id": "b"}])

        self.assertEqual(sorted(node.id for node in graph.nodes), ["a", "b"])
        self.assertEqual(links(graph), [("a", "b")])
        self.assertEqual(labels(graph), {"boss"})

    def test_ids_in_an_array_are_edges_and_what_is_left_is_one_attribute(self):
        graph = parse([{"@id": "a", "links": ["b", "x", "c", 5]}, {"@id": "b"}, {"@id": "c"}])

        self.assertEqual(links(graph, "links"), [("a", "b"), ("a", "c")])
        self.assertEqual(graph.get_node("a").get_attribute("links"), "x, 5")

    def test_ref_objects_in_an_array_are_edges(self):
        graph = parse([{"@id": "a", "team": [{"@ref": "b"}, {"@ref": "c"}]},
                       {"@id": "b"}, {"@id": "c"}])

        self.assertEqual(links(graph, "team"), [("a", "b"), ("a", "c")])
        self.assertEqual(len(graph.nodes), 3)

    def test_an_object_may_point_at_itself(self):
        graph = parse({"@id": "a", "mentor": "a"})

        self.assertEqual(links(graph), [("a", "a")])
        self.assertTrue(has_cycle(graph))

    def test_a_reference_back_up_the_tree_closes_a_cycle(self):
        graph = parse({"@id": "p", "child": {"@id": "c", "parent": "p"}})

        self.assertEqual(links(graph), [("c", "p"), ("p", "c")])
        self.assertTrue(has_cycle(graph))

    def test_a_number_id_is_matched_by_a_ref_to_the_same_number(self):
        graph = parse([{"@id": 7}, {"@id": "a", "boss": {"@ref": 7}}])

        self.assertEqual(links(graph, "boss"), [("a", "7")])

    def test_the_keys_of_identity_and_reference_can_be_changed(self):
        graph = parse([{"id": "a", "@id": "kept", "boss": {"ref": "b"}}, {"id": "b"}],
                      id_key="id", ref_key="ref")

        self.assertEqual(links(graph, "boss"), [("a", "b")])
        # The default key is no longer special, so it is an ordinary attribute.
        self.assertEqual(graph.get_node("a").get_attribute("@id"), "kept")

    def test_one_key_for_identity_and_reference_is_refused(self):
        with self.assertRaises(ValueError) as raised:
            JsonGraphParser(id_key="@id", ref_key="@id")
        self.assertIn("@id", str(raised.exception))

    def test_a_ref_that_names_no_id_is_an_error_naming_it(self):
        with self.assertRaises(ValueError) as raised:
            parse({"@id": "a", "boss": {"@ref": "ghost"}})
        self.assertIn("ghost", str(raised.exception))

    def test_two_objects_with_one_id_stay_two_nodes(self):
        graph = parse([{"@id": "x", "n": 1}, {"@id": "x", "n": 2}])

        self.assertEqual(len(graph.nodes), 2)
        self.assertEqual(sorted(node.get_attribute("n") for node in graph.nodes), [1, 2])

    def test_a_reference_to_an_id_declared_twice_is_an_error_naming_it(self):
        with self.assertRaises(ValueError) as raised:
            parse([{"@id": "x"}, {"@id": "x"}, {"@id": "a", "pick": "x"}])
        self.assertIn("x", str(raised.exception))

    def test_a_made_up_id_never_takes_the_place_of_a_declared_one(self):
        # The first object gets a made-up id, and the second declares that same id itself.
        # A reference to it has to reach the object that declared it.
        first = JsonGraphParser().parse([{"n": 1}]).nodes[0].id
        graph = parse([{"n": 1}, {"@id": first, "n": 2}, {"@id": "a", "pick": first}])

        self.assertEqual(len(graph.nodes), 3)
        target = graph.get_node(links(graph, "pick")[0][1])
        self.assertEqual(target.get_attribute("n"), 2)


class TestSpecDocuments(unittest.TestCase):
    """
    The JSON documents the specification shows, read exactly as written there.
    """

    # Spec 2.2, the example of a cyclic JSON document.
    CYCLIC = {
        "@id": "28dddab1-4aa7-6e2b-b0b2-7ed9096aa9bc",
        "name": "I'm parent",
        "children": [
            {
                "@id": "6616c598-0a0a-8263-7a56-fb0c0e16225a",
                "name": "I'm first child",
                "parent": "28dddab1-4aa7-6e2b-b0b2-7ed9096aa9bc"
            },
            {
                "@id": "940e60e4-9497-7c0d-3467-297ff8bb9ef2",
                "name": "I'm second child",
                "parent": "28dddab1-4aa7-6e2b-b0b2-7ed9096aa9bc"
            }
        ]
    }

    # Spec 2.3.1, the example the simple visualizer draws.
    FAMILY = {
        "id": "id1",
        "first": "John",
        "last": "Doe",
        "years": 53,
        "children": [
            {"id": "id2", "first": "Mike", "last": "Doe", "years": 25, "children": []},
            {"id": "id3", "first": "Lucy", "last": "Doe", "years": 15, "children": []}
        ]
    }

    PARENT = "28dddab1-4aa7-6e2b-b0b2-7ed9096aa9bc"
    FIRST = "6616c598-0a0a-8263-7a56-fb0c0e16225a"
    SECOND = "940e60e4-9497-7c0d-3467-297ff8bb9ef2"

    def test_the_cyclic_example_has_a_node_per_object_under_its_own_id(self):
        graph = parse(self.CYCLIC)

        self.assertEqual(sorted(node.id for node in graph.nodes),
                         sorted([self.PARENT, self.FIRST, self.SECOND]))
        self.assertEqual(graph.get_node(self.FIRST).attributes, {"name": "I'm first child"})

    def test_the_cyclic_example_points_both_ways(self):
        graph = parse(self.CYCLIC)

        self.assertEqual(links(graph, "children"),
                         sorted([(self.PARENT, self.FIRST), (self.PARENT, self.SECOND)]))
        self.assertEqual(links(graph, "parent"),
                         sorted([(self.FIRST, self.PARENT), (self.SECOND, self.PARENT)]))
        self.assertTrue(has_cycle(graph))

    def test_the_family_example_is_a_tree_of_three(self):
        graph = parse(self.FAMILY)

        john = node_with(graph, "first", "John")
        children = sorted([(john, node_with(graph, "first", "Mike")),
                           (john, node_with(graph, "first", "Lucy"))])
        self.assertEqual(len(graph.nodes), 3)
        self.assertEqual(links(graph), children)
        self.assertEqual(labels(graph), {"children"})
        self.assertFalse(has_cycle(graph))

    def test_the_family_example_keeps_its_years_as_numbers(self):
        graph = parse(self.FAMILY)

        john = graph.get_node(node_with(graph, "first", "John"))
        self.assertEqual(john.attributes,
                         {"id": "id1", "first": "John", "last": "Doe", "years": 53})

    def test_the_family_example_can_use_its_own_id_key(self):
        graph = parse(self.FAMILY, id_key="id")

        self.assertEqual(sorted(node.id for node in graph.nodes), ["id1", "id2", "id3"])
        self.assertEqual(links(graph), [("id1", "id2"), ("id1", "id3")])


class TestUnusualDocuments(unittest.TestCase):
    """
    A data source reads an arbitrary document (spec 2.2), so a valid JSON document of any
    shape gives a graph, possibly an empty one, and never an exception.
    """

    def test_an_array_at_the_root_gives_a_node_per_object(self):
        graph = parse([{"a": 1}, {"b": 2}])

        self.assertEqual(len(graph.nodes), 2)
        self.assertEqual(graph.edges, [])

    def test_arrays_nested_at_the_root_lose_none_of_their_objects(self):
        graph = parse([[{"name": "a"}], [[{"name": "b"}], 7], {"name": "c"}])

        self.assertEqual(sorted(node.get_attribute("name") for node in graph.nodes),
                         ["a", "b", "c"])

    def test_scalars_at_the_root_are_left_out(self):
        graph = parse([1, "text", None, True, {"name": "a"}])

        self.assertEqual([node.get_attribute("name") for node in graph.nodes], ["a"])

    def test_an_empty_object_is_one_node_with_nothing_in_it(self):
        graph = parse({})

        self.assertEqual(len(graph.nodes), 1)
        self.assertEqual(graph.nodes[0].attributes, {})

    def test_a_document_without_objects_gives_an_empty_graph(self):
        for document in ([], [1, 2, 3], 42, 1.5, "text", True, None):
            with self.subTest(document=document):
                graph = parse(document)
                self.assertEqual((graph.nodes, graph.edges), ([], []))

    def test_an_array_that_mixes_everything(self):
        graph = parse({"@id": "a", "mixed": [1, "two", None, {"name": "inner"}, [3.5, False]]})

        inner = node_with(graph, "name", "inner")
        self.assertEqual(graph.get_node("a").get_attribute("mixed"), "1, two, 3.5, false")
        self.assertEqual(links(graph, "mixed"), [("a", inner)])

    def test_a_ref_object_at_the_root_points_from_nothing_and_is_left_out(self):
        graph = parse([{"@id": "a"}, {"@ref": "a"}])

        self.assertEqual([node.id for node in graph.nodes], ["a"])
        self.assertEqual(graph.edges, [])

    def test_a_parser_can_be_used_again(self):
        parser = JsonGraphParser()
        first = parser.parse([{"@id": "a"}, {"@id": "b", "x": "a"}])
        second = parser.parse({"@id": "c", "x": "a"})

        self.assertEqual(len(first.edges), 1)
        # Ids from the first document mean nothing in the second.
        self.assertEqual(second.edges, [])
        self.assertEqual(second.get_node("c").get_attribute("x"), "a")


if __name__ == "__main__":
    unittest.main()
