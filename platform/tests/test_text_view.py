import sys
import unittest
from datetime import date

from graph_explorer.api.model import Edge, Graph, Node
from graph_explorer.platform.use_cases import GraphTextView

from graphs import ALL_KINDS, company


def graph_of(*edges, directed=True, nodes=()) -> Graph:
    """
    Builds a graph out of its edges.

    :param edges: `(source, target)` or `(source, target, label)`, by node id.
    :param directed: Whether the graph and its edges are directed.
    :param nodes: Ids of nodes to add first, in this order, edges or not.
    :return: The graph. Nodes are added in the order they first appear.
    :rtype: Graph
    """
    graph = Graph(directed=directed)

    def node(node_id):
        found = graph.get_node(node_id)
        if found is None:
            found = Node(node_id)
            graph.add_node(found)
        return found

    for node_id in nodes:
        node(node_id)
    for source, target, *label in edges:
        attributes = {"label": label[0]} if label else None
        graph.add_edge(Edge(node(source), node(target), directed, attributes))
    return graph


def render(graph, root_id=None) -> list:
    """
    :return: The lines of the text view of the graph.
    """
    return GraphTextView().render(graph, root_id).split("\n")


def expanded_ids(lines) -> list:
    """
    :return: The id of every node printed in full, in order: a line that ends a heading
        with `:`, and not with `(already shown)`. The heading over the nodes left over
        starts with `#`.
    """
    return [line.rsplit(" ", 1)[-1][:-1] for line in lines
            if line.endswith(":") and not line.startswith("#")]


class TestNode(unittest.TestCase):
    """
    A node is its id, and under it its attributes and the edges that leave it.
    """

    def test_an_empty_graph_says_so(self):
        self.assertEqual(GraphTextView().render(Graph()), "(empty graph)")
        self.assertEqual(GraphTextView().render(None), "(empty graph)")

    def test_a_node_lists_its_attributes_with_their_values(self):
        graph = Graph()
        graph.add_node(Node("a", {"name": "Ana", "age": 34, "height": 1.68,
                                  "born": date(1990, 3, 14), "active": True}))

        self.assertEqual(render(graph), ["a:", "  name: Ana", "  age: 34", "  height: 1.68",
                                         "  born: 1990-03-14", "  active: true"])

    def test_an_edge_names_its_label_and_leads_to_the_next_level(self):
        self.assertEqual(render(graph_of(("a", "b", "children"))), ["a:", "  children -> b:"])

    def test_an_edge_without_a_label_is_an_arrow(self):
        self.assertEqual(render(graph_of(("a", "b"))), ["a:", "  -> b:"])

    def test_attributes_come_before_the_edges(self):
        graph = graph_of(("a", "b", "next"))
        graph.get_node("a").set_attribute("name", "Ana")
        graph.get_node("b").set_attribute("name", "Bojan")

        self.assertEqual(render(graph), ["a:", "  name: Ana", "  next -> b:", "    name: Bojan"])


class TestRoot(unittest.TestCase):
    """
    Where the text starts, and what happens to the nodes it does not reach from there.
    """

    def test_the_most_connected_node_is_the_root(self):
        graph = graph_of(("c", "d"), ("b", "a"), ("b", "c"))

        self.assertEqual(render(graph), ["b:", "  -> a:", "  -> c:", "    -> d:"])

    def test_a_tie_breaks_on_the_id(self):
        self.assertEqual(render(graph_of(("a", "x"), ("b", "y")))[0], "b:")

    def test_a_root_can_be_chosen(self):
        self.assertEqual(render(company(), "cto"),
                         ["cto:", "  name: Petar", "  level: 2", "  salary: 7000.0",
                          "  -> dev1:", "    name: Luka", "    level: 3", "    salary: 4200.0",
                          "  -> dev2:", "    name: Sara", "    level: 3", "    salary: 4500.0",
                          "", "# 2 node(s) not reachable from 'cto':",
                          "ceo:", "  name: Mila", "  level: 1", "  salary: 9000.0",
                          "  -> cto: (already shown)",
                          "  -> cfo:", "    name: Ivana", "    level: 2", "    salary: 6800.0"])

    def test_an_unknown_root_is_a_key_error(self):
        with self.assertRaises(KeyError):
            GraphTextView().render(company(), "nobody")

    def test_nodes_the_root_does_not_reach_follow_under_a_heading(self):
        graph = graph_of(("a", "b"), nodes=["z"])

        self.assertEqual(render(graph),
                         ["a:", "  -> b:", "", "# 1 node(s) not reachable from 'a':", "z:"])

    def test_every_part_left_over_starts_from_its_most_connected_node(self):
        # `d` comes before `c` in the graph, but `c` leads to `d`, so `c` is where its part
        # starts. Taken in the order of the graph, `d` would stand alone, and `c` would
        # point at it as already shown.
        graph = graph_of(("r", "s"), ("r", "t"), ("c", "d"), nodes=["r", "d", "c"])

        self.assertEqual(render(graph)[-3:], ["# 2 node(s) not reachable from 'r':",
                                              "c:", "  -> d:"])

    def test_a_node_that_only_points_at_the_root_is_left_over(self):
        graph = graph_of(("r", "s"), ("r", "t"), ("x", "r"))

        self.assertEqual(render(graph)[-3:], ["# 1 node(s) not reachable from 'r':",
                                              "x:", "  -> r: (already shown)"])


class TestCycles(unittest.TestCase):
    """
    A graph is not a tree. Every node is printed in full once, and every later arrival
    at it is a back reference, so a cycle shows and the text still ends.
    """

    def test_a_cycle_ends_in_a_back_reference(self):
        self.assertEqual(render(graph_of(("a", "b"), ("b", "a"))),
                         ["b:", "  -> a:", "    -> b: (already shown)"])

    def test_a_self_loop_is_a_back_reference_to_the_node_itself(self):
        self.assertEqual(render(graph_of(("a", "a", "mentor"))),
                         ["a:", "  mentor -> a: (already shown)"])

    def test_a_node_reached_along_two_paths_is_printed_in_full_once(self):
        graph = graph_of(("a", "b"), ("a", "c"), ("b", "d"), ("c", "d"))
        graph.get_node("d").set_attribute("name", "Dejan")

        lines = render(graph)
        self.assertEqual(lines.count("      name: Dejan"), 1)
        self.assertEqual(lines[-1], "    -> d: (already shown)")

    def test_every_node_is_printed_in_full_exactly_once_on_every_kind_of_graph(self):
        for kind, build in ALL_KINDS.items():
            with self.subTest(kind=kind):
                graph = build()
                self.assertEqual(sorted(expanded_ids(render(graph))),
                                 sorted(node.id for node in graph.nodes))

    def test_the_same_graph_renders_the_same_way(self):
        for kind, build in ALL_KINDS.items():
            with self.subTest(kind=kind):
                self.assertEqual(GraphTextView().render(build()), GraphTextView().render(build()))

    def test_a_long_chain_does_not_run_into_the_recursion_limit(self):
        length = sys.getrecursionlimit() + 500
        ids = [f"n{i:05d}" for i in range(length)]
        graph = graph_of(*zip(ids, ids[1:]))

        lines = render(graph, ids[0])
        self.assertEqual(len(lines), length)
        self.assertEqual(lines[-1], "  " * (length - 1) + f"-> {ids[-1]}:")


class TestUndirected(unittest.TestCase):
    """
    An undirected edge leads out of both its ends, but never back the way the text came.
    """

    def test_an_edge_is_followed_from_either_end(self):
        graph = graph_of(("a", "b"), ("b", "c"), directed=False)

        self.assertEqual(render(graph), ["b:", "  -- a:", "  -- c:"])
        self.assertEqual(render(graph, "a"), ["a:", "  -- b:", "    -- c:"])

    def test_a_cycle_closes_once_in_each_direction_it_is_met(self):
        graph = graph_of(("a", "b"), ("b", "c"), ("c", "a"), directed=False)

        self.assertEqual(render(graph), ["c:", "  -- b:", "    -- a:",
                                         "      -- c: (already shown)",
                                         "  -- a: (already shown)"])

    def test_a_self_loop_is_shown_once(self):
        self.assertEqual(render(graph_of(("a", "a"), directed=False)),
                         ["a:", "  -- a: (already shown)"])


if __name__ == "__main__":
    unittest.main()
