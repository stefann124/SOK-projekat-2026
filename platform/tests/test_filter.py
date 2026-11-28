import unittest
from datetime import date

from graph_explorer.api.model import Graph, Node
from graph_explorer.platform.use_cases import COMPARATORS, Filter, QueryError

from graphs import edge_pairs, ids, people


def keep(query: str, graph: Graph) -> set:
    """
    Applies a filter written as the user would type it, and names what is left.

    :param query: The filter, as `<attribute> <comparator> <value>`.
    :type query: str
    :param graph: The graph to filter.
    :type graph: Graph
    :return: The ids of the nodes that pass.
    :rtype: set
    """
    return ids(Filter.parse(query).apply(graph))


def graph_of(**values) -> Graph:
    """
    Builds a graph with one node per keyword, each holding its value as `code`.

    :return: The graph, with no edges.
    :rtype: Graph
    """
    graph = Graph()
    for node_id, value in values.items():
        graph.add_node(Node(node_id, {"code": value}))
    return graph


class TestFilterParse(unittest.TestCase):
    """
    A filter arrives as one line, `<attribute> <comparator> <value>` (spec 2.1.2).
    """

    def assert_parsed(self, text, attribute, comparator, value):
        query = Filter.parse(text)
        self.assertEqual(
            (query.attribute, query.comparator, query.value), (attribute, comparator, value)
        )

    def test_reads_the_three_parts(self):
        self.assert_parsed("age >= 30", "age", ">=", "30")

    def test_spaces_are_optional(self):
        self.assert_parsed("age>=30", "age", ">=", "30")

    def test_surrounding_whitespace_is_ignored(self):
        self.assert_parsed("   age   <=   30   ", "age", "<=", "30")

    def test_a_two_character_comparator_is_not_cut_short(self):
        # `>` is a prefix of `>=`, and reading it first would leave `= 30` as the value.
        for comparator in [">=", "<=", "==", "!="]:
            with self.subTest(comparator=comparator):
                self.assert_parsed(f"age {comparator} 30", "age", comparator, "30")

    def test_a_one_character_comparator(self):
        for comparator in [">", "<"]:
            with self.subTest(comparator=comparator):
                self.assert_parsed(f"age {comparator} 30", "age", comparator, "30")

    def test_the_value_keeps_its_spaces(self):
        self.assert_parsed("name == Novi Sad", "name", "==", "Novi Sad")

    def test_the_attribute_may_hold_spaces(self):
        self.assert_parsed("postal code == 21000", "postal code", "==", "21000")

    def test_the_value_may_contain_a_comparator_after_its_first_character(self):
        self.assert_parsed("formula == a<b", "formula", "==", "a<b")
        self.assert_parsed("formula == x>=y", "formula", "==", "x>=y")
        self.assert_parsed("tag != a=b", "tag", "!=", "a=b")

    def test_a_line_that_is_not_a_filter_is_refused(self):
        for text in ["", "age", "age 30", "== 30", "age = 30", "age => 30", "age ==",
                     "age !="]:
            with self.subTest(text=text):
                with self.assertRaises(QueryError):
                    Filter.parse(text)

    def test_a_comparator_cut_short_or_doubled_is_refused(self):
        # Without this, `age >=` settles for `>` and reads `=` as the value, and on a
        # string attribute `name >=` would quietly filter `name > "="`.
        for text in ["age >=", "age <=", "name >=", "age >> 5", "age <> 5", "age >< 5",
                     "age === 5", "age !== 5", "age >= = 5"]:
            with self.subTest(text=text):
                with self.assertRaises(QueryError):
                    Filter.parse(text)

    def test_the_six_comparators_of_the_specification(self):
        self.assertEqual(set(COMPARATORS), {"==", "!=", ">", ">=", "<", "<="})

    def test_an_unknown_comparator_is_refused(self):
        for comparator in ["~", "=", "=>", "<>"]:
            with self.subTest(comparator=comparator):
                with self.assertRaises(QueryError):
                    Filter("age", comparator, "30")

    def test_an_attribute_and_a_value_are_required(self):
        with self.assertRaises(QueryError):
            Filter("  ", "==", "30")
        with self.assertRaises(QueryError):
            Filter("age", "==", "  ")

    def test_the_parts_must_be_text(self):
        with self.assertRaises(TypeError):
            Filter("age", ">", 30)

    @unittest.expectedFailure
    def test_describes_itself(self):
        # Known bug in #5: a filter has no `kind`, and `str` gives the dataclass repr,
        # so the chain of queries cannot be listed back to the user (spec 2.1.2).
        query = Filter.parse("age>=30")
        self.assertEqual(query.kind, "filter")
        self.assertEqual(str(query), "age >= 30")


class TestFilterComparators(unittest.TestCase):
    """
    Each of the six comparators the specification lists, over `age`: Ana 34, Marko 28,
    Jovana 41. Nodes that do not carry `age` (the cities, the company and the note) never
    pass, whatever the comparator, `!=` included.
    """

    def test_every_comparator(self):
        expected = {
            "age == 34": {"p1"},
            "age != 34": {"p2", "p3"},
            "age > 34": {"p3"},
            "age >= 34": {"p1", "p3"},
            "age < 34": {"p2"},
            "age <= 34": {"p1", "p2"},
        }
        graph = people()
        for query, nodes in expected.items():
            with self.subTest(query=query):
                self.assertEqual(keep(query, graph), nodes)


class TestFilterTypes(unittest.TestCase):
    """
    The order a comparison applies is the one the **type of the attribute** brings, not
    the text of the query (spec 2.1.2). The data source parsed the values into types, so
    the filter reads the query value as that type.
    """

    def setUp(self):
        self.graph = people()

    def test_numbers_compare_as_numbers(self):
        # Read as text, every one of these postal codes is smaller than "9000", because
        # "1", "2" and "3" all sort before "9". As numbers they are all larger.
        self.assertTrue("21000" < "9000")
        self.assertEqual(keep("postal_code > 9000", self.graph), {"c1", "c2", "c3"})
        self.assertEqual(keep("postal_code < 20000", self.graph), {"c2"})

    def test_floats_compare_as_floats(self):
        self.assertEqual(keep("height > 1.8", self.graph), {"p2"})
        self.assertEqual(keep("height <= 1.75", self.graph), {"p1", "p3"})

    def test_a_float_attribute_accepts_a_whole_number(self):
        self.assertEqual(keep("height > 1", self.graph), {"p1", "p2", "p3"})

    @unittest.expectedFailure
    def test_a_whole_number_attribute_accepts_a_fractional_value(self):
        # Known bug in #5: `30.5` is read with `int()` because `age` is an int, and that
        # fails, so the user gets a type error for a value that is a number.
        self.assertEqual(keep("age > 30.5", self.graph), {"p1", "p3"})

    @unittest.expectedFailure
    def test_whole_and_fractional_numbers_in_one_attribute(self):
        # Known bug in #5: JSON writes `2` and `1.68` alike, and the parser keeps `2` an
        # int, so one attribute holds both. `1.7` cannot be read as the int, and the whole
        # filter fails instead of keeping the node that is taller.
        graph = Graph()
        graph.add_node(Node("a", {"height": 1.68}))
        graph.add_node(Node("b", {"height": 2}))
        self.assertEqual(keep("height > 1.7", graph), {"b"})
        self.assertEqual(keep("height < 1.7", graph), {"a"})

    def test_dates_compare_as_dates(self):
        self.assertEqual(keep("born > 1990-01-01", self.graph), {"p1", "p2"})
        self.assertEqual(keep("born <= 1990-03-14", self.graph), {"p1", "p3"})
        self.assertEqual(keep("founded == 2001-05-20", self.graph), {"f1"})

    def test_strings_compare_lexicographically(self):
        self.assertEqual(keep("name == Beograd", self.graph), {"c2"})
        self.assertEqual(keep("name < B", self.graph), {"p1", "f1"})
        self.assertEqual(keep("type != Person", self.graph), {"c1", "c2", "c3", "f1", "n1"})

    def test_strings_keep_their_case(self):
        self.assertEqual(keep("name == beograd", self.graph), set())

    def test_booleans_compare_as_true_or_false(self):
        graph = graph_of(a=True, b=False)
        self.assertEqual(keep("code == true", graph), {"a"})
        self.assertEqual(keep("code != TRUE", graph), {"b"})
        with self.assertRaises(QueryError):
            keep("code == yes", graph)

    def test_a_value_of_the_wrong_type_is_an_error(self):
        for query in ["age > abc", "postal_code == Novi Sad", "born > yesterday",
                      "born > 1990-13-01", "height > tall"]:
            with self.subTest(query=query):
                with self.assertRaises(QueryError):
                    Filter.parse(query).apply(self.graph)

    def test_the_type_error_names_the_attribute_and_its_type(self):
        with self.assertRaises(QueryError) as raised:
            Filter.parse("age > abc").apply(self.graph)
        self.assertIn("age", str(raised.exception))
        self.assertIn("int", str(raised.exception))

    def test_an_attribute_no_node_carries_gives_an_empty_graph(self):
        # Nothing was said wrongly, the question just has no answer here.
        result = Filter.parse("salary > 100").apply(self.graph)
        self.assertEqual(result.nodes, [])
        self.assertEqual(result.edges, [])

    def test_the_attribute_name_keeps_its_case(self):
        self.assertEqual(keep("Age > 30", self.graph), set())

    @unittest.expectedFailure
    def test_an_attribute_with_mixed_types_compares_each_node_by_its_own_type(self):
        # Known bug in #5: a document is not obliged to keep one type per attribute name,
        # but a value that one of the types cannot read fails the whole filter, even when
        # another type reads it. Here `7` is not a date, so `code == 7` is an error.
        graph = graph_of(a=7, b=12, c="A7", d=date(2020, 1, 1))

        self.assertEqual(keep("code == 7", graph), {"a"})
        self.assertEqual(keep("code == 12", graph), {"b"})
        # 7 < 10 as numbers. "A7" is compared as text with "10" and is not smaller,
        # since a letter sorts after a digit.
        self.assertEqual(keep("code < 10", graph), {"a"})
        self.assertEqual(keep("code == A7", graph), {"c"})
        self.assertEqual(keep("code < 2021-01-01", graph), {"d"})

    def test_a_value_that_fits_none_of_the_mixed_types_is_an_error(self):
        graph = graph_of(a=7, b=1.5)
        with self.assertRaises(QueryError):
            keep("code > abc", graph)


class TestFilterResult(unittest.TestCase):
    """
    What comes out of a filter is a subgraph formed in the core, not the matching nodes
    marked in another colour (spec 2.1.2).
    """

    def test_keeps_the_edges_between_the_nodes_that_pass(self):
        result = Filter.parse("type == Person").apply(people())
        self.assertEqual(
            edge_pairs(result),
            {("p1", "p2"), ("p2", "p1"), ("p2", "p3"), ("p3", "p1"), ("p1", "p1")},
        )

    def test_an_edge_with_one_end_filtered_out_is_dropped(self):
        result = Filter.parse("age > 30").apply(people())
        self.assertEqual(ids(result), {"p1", "p3"})
        self.assertEqual(edge_pairs(result), {("p3", "p1"), ("p1", "p1")})


if __name__ == "__main__":
    unittest.main()
