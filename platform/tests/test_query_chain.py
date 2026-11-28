import unittest

from graph_explorer.api.model import Graph
from graph_explorer.platform.use_cases import Filter, QueryError, Search, Workspace

from graphs import ids, people


def loaded(graph: Graph) -> Workspace:
    """
    Opens a workspace holding the given graph as if it had just been loaded.

    The graph is built through `start_graph`, the way the command line builds one by
    hand, so no data source plugin is involved: these tests are about the queries.

    :param graph: The graph to load.
    :type graph: Graph
    :return: A workspace with the graph loaded and no queries applied.
    :rtype: Workspace
    """
    workspace = Workspace(1)
    target = workspace.start_graph(directed=graph.directed)
    for node in graph.nodes:
        target.add_node(node)
    for edge in graph.edges:
        target.add_edge(edge)
    return workspace


class TestQueryChain(unittest.TestCase):
    """
    Search and filter applied one after another, each over the result of the last (G1 to
    G2 to G3, spec 2.1.2). What the workspace does with the chain (removing a query from
    the middle, reset, a failed query that leaves the state as it was) is tested in
    `test_workspace.py`. These are about how the queries behave along it.
    """

    def setUp(self):
        self.workspace = loaded(people())

    def test_a_filter_a_filter_and_a_search_narrow_in_turn(self):
        g2 = self.workspace.apply(Filter.parse("type == Person"))
        self.assertEqual(ids(g2), {"p1", "p2", "p3"})

        g3 = self.workspace.apply(Filter.parse("age > 30"))
        self.assertEqual(ids(g3), {"p1", "p3"})

        g4 = self.workspace.apply(Search("Jov"))
        self.assertEqual(ids(g4), {"p3"})

    def test_a_search_and_a_filter_can_come_in_either_order(self):
        self.workspace.apply(Search("a"))
        self.workspace.apply(Filter.parse("age >= 34"))
        self.assertEqual(ids(self.workspace.graph), {"p1", "p3"})

    def test_an_attribute_that_left_with_its_nodes_gives_an_empty_result(self):
        # No city carries `age`, so after the first query the second has nothing to
        # compare, which is an empty answer and not a mistake of the user.
        self.workspace.apply(Filter.parse("type == City"))
        self.assertEqual(ids(self.workspace.apply(Filter.parse("age > 30"))), set())

    def test_removing_the_query_that_took_an_attribute_away_brings_it_back(self):
        self.workspace.apply(Filter.parse("type == City"))
        self.workspace.apply(Filter.parse("age > 30"))

        self.workspace.remove_query(0)

        self.assertEqual(ids(self.workspace.graph), {"p1", "p3"})

    @unittest.expectedFailure
    def test_a_type_error_is_reported_even_after_the_attribute_was_filtered_away(self):
        # Known bug in #6: the query is checked only against the current graph. No city
        # carries `age`, so `age > abc` gives an empty graph, while the document holds
        # `age` as an int and the user should be told `abc` is not one (spec 2.1.2). The
        # same query on the loaded graph is an error, so the answer depends on what an
        # earlier query happened to leave.
        self.workspace.apply(Filter.parse("type == City"))
        with self.assertRaises(QueryError):
            self.workspace.apply(Filter.parse("age > abc"))


if __name__ == "__main__":
    unittest.main()
