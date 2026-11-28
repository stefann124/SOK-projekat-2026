import unittest

from graph_explorer.api.model import Edge, Graph, Node
from graph_explorer.platform.use_cases import Filter, Search, induced_subgraph

from graphs import ALL_KINDS, edge_pairs, ids, people, roads


def snapshot(graph: Graph):
    """What a graph holds, attributes included, so that two states of it can be compared."""
    return (
        {node.id: dict(node.attributes) for node in graph.nodes},
        [(e.source.id, e.target.id, e.directed, dict(e.attributes)) for e in graph.edges],
        graph.directed,
    )


class TestInducedSubgraph(unittest.TestCase):
    """
    Search and filter both return the subgraph **induced** by the nodes they keep: an
    edge survives only when both of its ends did.
    """

    def test_an_edge_survives_only_with_both_ends(self):
        result = induced_subgraph(people(), ["p1", "p2", "c1"])
        self.assertEqual(ids(result), {"p1", "p2", "c1"})
        self.assertEqual(edge_pairs(result), {("p1", "p2"), ("p2", "p1"), ("p1", "p1"),
                                              ("p1", "c1")})

    def test_an_id_the_graph_does_not_hold_is_ignored(self):
        self.assertEqual(ids(induced_subgraph(people(), ["p1", "nobody"])), {"p1"})

    def test_the_subgraph_holds_copies(self):
        # An edit made on what is drawn must not reach the graph it came from, which is
        # the loaded graph a workspace goes back to.
        graph = people()
        result = Search("Ana").apply(graph)
        copy = result.get_node("p1")

        self.assertIsNot(copy, graph.get_node("p1"))
        self.assertEqual(copy.attributes, graph.get_node("p1").attributes)
        copy.set_attribute("age", 99)
        self.assertEqual(graph.get_node("p1").get_attribute("age"), 34)

    def test_the_edges_keep_their_attributes(self):
        graph = Graph()
        a, b = Node("a", {"name": "Novi Sad"}), Node("b", {"name": "Beograd"})
        graph.add_edge(Edge(a, b, True, {"km": 94}))

        edge = Search("e").apply(graph).edges[0]

        self.assertEqual(edge.attributes, {"km": 94})
        self.assertIsNot(edge, graph.edges[0])

    def test_the_queried_graph_is_left_unchanged(self):
        graph = people()
        before = snapshot(graph)

        Filter.parse("type == City").apply(graph)
        Search("Ana").apply(graph)

        self.assertEqual(snapshot(graph), before)

    def test_a_cycle_survives_when_all_its_nodes_do(self):
        result = Filter.parse("type == Person").apply(people())
        self.assertTrue({("p1", "p2"), ("p2", "p3"), ("p3", "p1")} <= edge_pairs(result))

    def test_a_cycle_is_broken_when_one_of_its_nodes_goes(self):
        result = Filter.parse("age > 30").apply(people())
        self.assertNotIn(("p1", "p2"), edge_pairs(result))
        self.assertNotIn(("p2", "p3"), edge_pairs(result))

    def test_a_self_loop_survives_with_its_node(self):
        # Only Ana was born in 1990.
        result = Search("1990").apply(people())
        self.assertEqual(ids(result), {"p1"})
        self.assertEqual(edge_pairs(result), {("p1", "p1")})

    def test_an_undirected_graph_stays_undirected(self):
        result = Filter.parse("population > 150000").apply(roads())
        self.assertFalse(result.directed)
        self.assertTrue(all(not edge.directed for edge in result.edges))
        # Subotica is gone, and so is its road. The cycle of the other three is whole.
        self.assertEqual(ids(result), {"ns", "bg", "kg"})
        self.assertEqual(len(result.edges), 3)

    def test_a_directed_graph_stays_directed(self):
        self.assertTrue(Search("Ana").apply(people()).directed)

    def test_an_empty_result_keeps_the_direction(self):
        # So that the next query of a chain can be applied to it.
        self.assertTrue(Search("Zrenjanin").apply(people()).directed)
        self.assertFalse(Search("Zrenjanin").apply(roads()).directed)

    def test_holds_on_every_kind_of_graph(self):
        queries = [Search("a"), Filter.parse("name >= K"), Filter.parse("name != Beograd")]
        for kind, build in ALL_KINDS.items():
            for query in queries:
                with self.subTest(graph=kind, query=repr(query)):
                    graph = build()
                    result = query.apply(graph)

                    self.assertEqual(result.directed, graph.directed)
                    self.assertTrue(ids(result) <= ids(graph))
                    for edge in result.edges:
                        self.assertIn(edge, graph.edges)
                        self.assertIn(edge.source.id, ids(result))
                        self.assertIn(edge.target.id, ids(result))
                    # Induced: no edge between two kept nodes was lost.
                    for edge in graph.edges:
                        if edge.source.id in ids(result) and edge.target.id in ids(result):
                            self.assertIn(edge, result.edges)


if __name__ == "__main__":
    unittest.main()
