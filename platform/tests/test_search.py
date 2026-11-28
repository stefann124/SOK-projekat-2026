import unittest
from dataclasses import FrozenInstanceError

from graph_explorer.api.model import Edge, Graph, Node
from graph_explorer.platform.use_cases import QueryError, Search

from graphs import edge_pairs, ids, people


class TestSearch(unittest.TestCase):
    """
    The search keeps the nodes that contain a piece of text in the name or the value of
    one of their attributes (spec 2.1.2), and returns them as a subgraph.
    """

    def setUp(self):
        self.graph = people()

    def test_matches_an_attribute_value(self):
        self.assertEqual(ids(Search("Beograd").apply(self.graph)), {"c2"})

    def test_ignores_case(self):
        self.assertEqual(ids(Search("novi SAD").apply(self.graph)), {"p1", "c1"})

    def test_matches_part_of_a_value(self):
        self.assertEqual(ids(Search("ova").apply(self.graph)), {"p3"})

    def test_matches_an_attribute_name(self):
        # Only the cities carry `postal_code`, and none of them says "postal" in a value.
        self.assertEqual(ids(Search("postal").apply(self.graph)), {"c1", "c2", "c3"})

    def test_does_not_match_the_node_id(self):
        # `p1` is the handle the data source gave the node, not something the document
        # says about it.
        self.assertEqual(ids(Search("p1").apply(self.graph)), set())

    def test_does_not_match_an_attribute_of_an_edge(self):
        graph = Graph()
        a, b = Node("a", {"name": "Ana"}), Node("b", {"name": "Marko"})
        graph.add_edge(Edge(a, b, True, {"via": "highway"}))
        self.assertEqual(ids(Search("highway").apply(graph)), set())

    def test_matches_a_number_as_its_text(self):
        self.assertEqual(ids(Search("2100").apply(self.graph)), {"c1"})

    def test_matches_a_float_as_its_text(self):
        self.assertEqual(ids(Search("1.8").apply(self.graph)), {"p2"})

    def test_matches_a_date_as_its_text(self):
        self.assertEqual(ids(Search("1990-03").apply(self.graph)), {"p1"})

    def test_no_match_gives_an_empty_graph_and_no_error(self):
        result = Search("Zrenjanin").apply(self.graph)
        self.assertEqual(result.nodes, [])
        self.assertEqual(result.edges, [])

    def test_keeps_the_edges_between_matched_nodes(self):
        result = Search("Person").apply(self.graph)
        self.assertEqual(ids(result), {"p1", "p2", "p3"})
        # Both cycles and the self-loop survive, every edge to a city is gone.
        self.assertEqual(
            edge_pairs(result),
            {("p1", "p2"), ("p2", "p1"), ("p2", "p3"), ("p3", "p1"), ("p1", "p1")},
        )

    def test_finds_an_isolated_node(self):
        result = Search("milk").apply(self.graph)
        self.assertEqual(ids(result), {"n1"})
        self.assertEqual(result.edges, [])

    def test_surrounding_whitespace_is_ignored(self):
        search = Search("  Beograd  ")
        self.assertEqual(search.text, "Beograd")
        self.assertEqual(ids(search.apply(self.graph)), {"c2"})

    def test_an_empty_query_is_refused(self):
        for text in ["", "   "]:
            with self.subTest(text=text):
                with self.assertRaises(QueryError):
                    Search(text)

    def test_only_text_can_be_searched_for(self):
        with self.assertRaises(TypeError):
            Search(21000)

    def test_a_search_cannot_be_changed(self):
        # A query is a value, so that a workspace can replay it on the loaded graph.
        search = Search("Ana")
        with self.assertRaises(FrozenInstanceError):
            search.text = "Marko"
        self.assertEqual(search, Search("Ana"))

    @unittest.expectedFailure
    def test_describes_itself(self):
        # Known bug in #5: a search has no `kind`, and `str` gives the dataclass repr,
        # `Search(text='Novi Sad')`, so the chain of queries cannot be listed back to the
        # user as it was written (spec 2.1.2).
        search = Search("Novi Sad")
        self.assertEqual(search.kind, "search")
        self.assertEqual(str(search), "Novi Sad")


if __name__ == "__main__":
    unittest.main()
