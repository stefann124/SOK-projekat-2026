import unittest
from datetime import date

from graph_explorer.api.model import Graph, Node
from graph_explorer.api.services import NodeLabeller

from graphs import ALL_KINDS, people


def graph_of(*attributes: dict) -> Graph:
    """
    Builds a graph without edges, which the rule does not look at.

    :param attributes: The attributes of each node. The nodes get the ids `n0`, `n1`, ...
    :type attributes: dict
    :return: The graph.
    :rtype: Graph
    """
    graph = Graph()
    for index, of_node in enumerate(attributes):
        graph.add_node(Node(f"n{index}", of_node))
    return graph


def labels(graph: Graph, **kwargs) -> list:
    """
    :return: The label of every node, in the order of the graph.
    :rtype: list
    """
    labeller = NodeLabeller(graph, **kwargs)
    return [labeller.label(node) for node in graph.nodes]


class TestConventionalNames(unittest.TestCase):
    """The first step of the rule: `name`, `label`, `title`."""

    def test_each_of_the_keys_names_a_node(self):
        for key in ("name", "label", "title"):
            with self.subTest(key=key):
                self.assertEqual(labels(graph_of({key: "Ana"})), ["Ana"])

    def test_name_goes_before_label_and_label_before_title(self):
        # Written in the opposite order, so the order of the document is not what decides.
        self.assertEqual(
            labels(graph_of({"title": "T", "label": "L", "name": "N"}, {"title": "T", "label": "L"})),
            ["N", "L"],
        )

    def test_a_name_wins_over_an_attribute_that_varies_more(self):
        graph = graph_of({"code": "a1", "name": "Ana"},
                         {"code": "b2", "name": "Ana"},
                         {"code": "c3", "name": "Ana"})
        self.assertEqual(labels(graph), ["Ana", "Ana", "Ana"])

    def test_a_blank_name_is_not_a_name(self):
        self.assertEqual(labels(graph_of({"name": "", "label": "  ", "title": "Ana"})), ["Ana"])

    def test_a_name_that_is_not_text_is_not_a_name(self):
        self.assertEqual(labels(graph_of({"name": 7, "title": "Seven"})), ["Seven"])

    def test_a_name_is_one_line_without_extra_spaces(self):
        # The way an indented XML document writes a longer text.
        self.assertEqual(labels(graph_of({"name": "\n    Novi\n    Sad\n  "})), ["Novi Sad"])


class TestMostDistinctAttribute(unittest.TestCase):
    """The second step: the string attribute whose values vary most across the graph."""

    def test_the_attribute_that_varies_names_the_nodes(self):
        graph = graph_of({"type": "Address", "street": "1 Main"},
                         {"type": "Address", "street": "2 Main"},
                         {"type": "Address", "street": "3 Main"})
        self.assertEqual(labels(graph), ["1 Main", "2 Main", "3 Main"])

    def test_the_most_distinct_one_wins_wherever_it_is_written(self):
        # `district` has 3 values on 4 nodes, enough to name them, but `street` has 4.
        first = [{"district": d, "street": s} for d, s in zip("aabc", "wxyz")]
        last = [{"street": s, "district": d} for d, s in zip("aabc", "wxyz")]
        for order, nodes in (("written last", first), ("written first", last)):
            with self.subTest(street=order):
                self.assertEqual(labels(graph_of(*nodes)), ["w", "x", "y", "z"])

    def test_of_two_equally_distinct_the_first_written_wins(self):
        graph = graph_of({"code": "a1", "street": "x"}, {"code": "b2", "street": "y"})
        self.assertEqual(labels(graph), ["a1", "b2"])

    def test_a_node_left_alone_keeps_the_name_it_had_among_the_others(self):
        # What a filter leaves. On one node every attribute is as distinct as it can be.
        address = {"type": "Address", "street": "1 Main"}
        self.assertEqual(labels(graph_of(address)), ["1 Main"])
        self.assertEqual(labels(graph_of(address, {"type": "City", "name": "Novi Sad"})),
                         ["1 Main", "Novi Sad"])

    def test_only_the_nodes_that_carry_an_attribute_count(self):
        # Two streets on two addresses, among many nodes that have none.
        addresses = [{"type": "Address", "street": "1 Main"}, {"type": "Address", "street": "2 Main"}]
        others = [{"type": "Reading"} for _ in range(20)]
        self.assertEqual(labels(graph_of(*addresses, *others))[:2], ["1 Main", "2 Main"])

    def test_half_of_the_values_distinct_is_enough_and_less_is_not(self):
        self.assertEqual(labels(graph_of(*({"group": g} for g in "aabb"))), ["a", "a", "b", "b"])
        self.assertEqual(labels(graph_of(*({"group": g} for g in "aaabb"))),
                         ["n0", "n1", "n2", "n3", "n4"])

    def test_values_that_differ_only_in_the_spaces_around_them_are_one_value(self):
        self.assertEqual(labels(graph_of({"kind": "a"}, {"kind": " a"}, {"kind": "a "})),
                         ["n0", "n1", "n2"])

    def test_a_node_without_the_attribute_is_named_by_what_it_has(self):
        graph = graph_of({"street": "1 Main"}, {"street": "2 Main"}, {"hostname": "alpha"})
        self.assertEqual(labels(graph), ["1 Main", "2 Main", "alpha"])


class TestId(unittest.TestCase):
    """The last step: the id, when nothing else tells the node from the others."""

    def test_a_node_without_attributes(self):
        self.assertEqual(labels(graph_of({})), ["n0"])

    def test_an_attribute_shared_by_every_node_names_none_of_them(self):
        self.assertEqual(labels(graph_of(*({"country": "Serbia"} for _ in range(3)))),
                         ["n0", "n1", "n2"])

    def test_the_kind_of_a_node_is_never_its_name(self):
        for key in ("type", "kind", "category"):
            with self.subTest(key=key):
                self.assertEqual(labels(graph_of({key: "City"}, {key: "Person"})), ["n0", "n1"])

    def test_numbers_dates_and_booleans_are_never_labels(self):
        # Every value is distinct, so only their type keeps them out.
        for kind, values in {
            "int": (21000, 11000), "float": (1.68, 1.82),
            "date": (date(1990, 3, 14), date(1996, 7, 1)), "bool": (True, False),
        }.items():
            with self.subTest(kind=kind):
                self.assertEqual(labels(graph_of(*({"value": v} for v in values))), ["n0", "n1"])

    def test_a_blank_value_is_not_a_label(self):
        self.assertEqual(labels(graph_of({"note": "  "}, {"note": ""})), ["n0", "n1"])


class TestLength(unittest.TestCase):
    """Labels are shortened to what the visualizer has room for."""

    def test_a_longer_label_is_cut_and_ends_in_an_ellipsis(self):
        self.assertEqual(labels(graph_of({"name": "Kragujevac"}), max_length=6), ["Kragu…"])

    def test_a_label_of_exactly_that_length_is_whole(self):
        self.assertEqual(labels(graph_of({"name": "Kragujevac"}), max_length=10), ["Kragujevac"])

    def test_it_holds_for_every_step_of_the_rule(self):
        graph = graph_of({"name": "a long name"}, {"street": "a long street"})
        graph.add_node(Node("a-long-id"))
        self.assertEqual(labels(graph, max_length=5), ["a lo…", "a lo…", "a-lo…"])

    def test_the_shortest_length_leaves_only_the_ellipsis(self):
        self.assertEqual(labels(graph_of({"name": "Ana"}), max_length=1), ["…"])

    def test_there_is_a_limit_when_none_is_given(self):
        [label] = labels(graph_of({"name": "x" * 200}))
        self.assertLess(len(label), 200)
        self.assertTrue(label.endswith("…"))

    def test_values_are_compared_whole_and_not_as_shortened(self):
        # The same after shortening, but three different streets of three nodes.
        graph = graph_of(*({"street": f"Bulevar oslobodjenja {n}"} for n in range(3)))
        self.assertEqual(labels(graph, max_length=8), ["Bulevar…"] * 3)

    def test_a_length_that_makes_no_sense_is_refused(self):
        for length, error in ((0, ValueError), (-3, ValueError), ("24", TypeError),
                              (2.5, TypeError), (True, TypeError), (None, TypeError)):
            with self.subTest(max_length=length):
                with self.assertRaises(error):
                    NodeLabeller(graph_of({"name": "Ana"}), max_length=length)


class TestGraph(unittest.TestCase):
    """The labeller over whole graphs."""

    def test_it_names_a_graph_of_mixed_nodes(self):
        # Everyone has a `name` except the note, whose text no other node carries.
        self.assertEqual(labels(people()), ["Ana", "Marko", "Jovana", "Novi Sad", "Beograd",
                                            "Kragujevac", "Acme", "remember the milk"])

    def test_every_node_of_every_kind_of_graph_gets_a_label(self):
        for kind, build in ALL_KINDS.items():
            with self.subTest(kind=kind):
                self.assertTrue(all(labels(build())))

    def test_it_does_not_change_the_graph(self):
        graph = graph_of({"name": "  Ana  ", "age": 34})
        labels(graph, max_length=2)
        self.assertEqual(graph.nodes[0].attributes, {"name": "  Ana  ", "age": 34})

    def test_an_empty_graph_is_a_graph(self):
        self.assertEqual(labels(Graph()), [])

    def test_anything_but_a_graph_is_refused(self):
        for value in (None, [], "graph", Node("n0")):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    NodeLabeller(value)


if __name__ == "__main__":
    unittest.main()
