import math
import operator
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable, Dict, Tuple

from graph_explorer.api.model import Graph

from .graph_query import GraphQuery, QueryError, induced_subgraph

#: The comparators of a filter (spec 2.1.2), by the text the user writes.
COMPARATORS: Dict[str, Callable[[Any, Any], bool]] = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}

# `<attribute> <comparator> <value>`. The attribute is everything up to the first
# comparator character, so it may hold spaces but not `<`, `>` or `=`. The longer
# comparators come first, so that `>=` is not read as `>` followed by a value `=`.
_LINE = re.compile(r"(?P<attribute>[^<>=]+?)\s*(?P<comparator>==|!=|>=|<=|>|<)(?P<value>.*)")

# The type of an attribute value, and with it how the text of the filter is read for it.
# The key is the exact type and not a base class: a `bool` is an `int` for Python, but
# `true` is not a number, and a `datetime` is a `date` that cannot be compared with one.
# The label is what the user is told to enter.
_READERS: Dict[type, Tuple[str, Callable[[str], Any]]] = {}


def _read_bool(text: str) -> bool:
    if text.casefold() in ("true", "false"):
        return text.casefold() == "true"
    raise ValueError(text)


def _read_float(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError(text)
    return number


_READERS.update({
    str: ("str", str),
    int: ("int", int),
    float: ("float", _read_float),
    bool: ("bool (true or false)", _read_bool),
    date: ("date (YYYY-MM-DD)", date.fromisoformat),
})


@dataclass(frozen=True)
class Filter(GraphQuery):
    """
    Keeps the nodes whose attribute satisfies a comparison (spec 2.1.2), e.g.
    `age > 30` or `born < 1990-01-01`.

    The comparison follows the type of the attribute, not the text of the value: against
    an `int` attribute `9000` is the number nine thousand, against a `date` attribute
    `2001-05-20` is a date, against a `str` attribute everything is text, compared by
    alphabetical order and with the case kept. A value that cannot be read as the type of
    the attribute is a `QueryError` naming that type, and not a silent empty result.

    The type is that of the attribute of each node, so a graph in which one attribute has
    values of two types is compared per node. A node without the attribute is not kept, and
    a graph in which no node has it gives an empty graph and no error, so that a chain of
    queries that was valid stays valid when it is replayed. The name of the attribute is
    matched exactly, with the case, unlike the text of a search.

    :param attribute: The name of the attribute.
    :type attribute: str
    :param comparator: One of `==`, `!=`, `>`, `>=`, `<`, `<=`.
    :type comparator: str
    :param value: The value to compare with, as the user wrote it. It may not be empty and
        may not start with `<`, `>` or `=`, so that `age >=` is refused and not read as
        `age > "="`.
    :type value: str
    :raises QueryError: If the attribute is empty, the comparator is unknown or the value
        is not allowed.
    """

    attribute: str
    comparator: str
    value: str

    def __post_init__(self):
        for name in ('attribute', 'comparator', 'value'):
            if not isinstance(getattr(self, name), str):
                raise TypeError(f'Filter {name} must be type of str')
        # The only way to set a field of a frozen dataclass.
        object.__setattr__(self, 'attribute', self.attribute.strip())
        object.__setattr__(self, 'comparator', self.comparator.strip())
        object.__setattr__(self, 'value', self.value.strip())

        usage = "Use '<attribute> <comparator> <value>', e.g. 'age > 30'."
        if not self.attribute:
            raise QueryError(f'The filter has no attribute name. {usage}')
        if self.comparator not in COMPARATORS:
            raise QueryError(f"Unknown comparator '{self.comparator}'. "
                             f"Use one of: {', '.join(COMPARATORS)}.")
        if not self.value:
            raise QueryError(f"The filter has no value to compare '{self.attribute}' with. {usage}")
        if self.value[0] in '<>=':
            raise QueryError(f"The value '{self.value}' may not start with '<', '>' or '='. {usage}")

    @classmethod
    def parse(cls, line: str) -> 'Filter':
        """
        Reads a filter off one line of the form `<attribute> <comparator> <value>`. The
        spaces around the comparator are optional, so `age>30` is read as well, and the
        value is everything after the comparator, so `name == Novi Sad` needs no quotes.

        :param line: The line the user entered.
        :type line: str
        :return: The filter.
        :rtype: Filter
        :raises QueryError: If the line is not of that form, or the filter it describes is
            not allowed.
        """
        match = _LINE.fullmatch(line.strip())
        if match is None:
            raise QueryError(f"'{line.strip()}' is not a filter. Use '<attribute> <comparator> <value>' "
                             f"with one of the comparators {', '.join(COMPARATORS)}, e.g. 'age > 30'.")
        return cls(match['attribute'], match['comparator'], match['value'])

    def apply(self, graph: Graph) -> Graph:
        """
        Applies the filter to a graph.

        :param graph: The graph to filter. It is not changed.
        :type graph: Graph
        :return: The subgraph induced by the nodes whose attribute satisfies the filter.
        :rtype: Graph
        :raises QueryError: If the value cannot be read as the type of the attribute of a node
            that has it.
        """
        compare = COMPARATORS[self.comparator]
        kept = []
        for node in graph.nodes:
            if self.attribute not in node.attributes:
                continue
            actual = node.attributes[self.attribute]
            if compare(actual, self.__read_as(actual)):
                kept.append(node.id)
        return induced_subgraph(graph, kept)

    def __read_as(self, actual: Any) -> Any:
        """
        Reads the value of the filter as the type of an attribute value.

        :param actual: The value of the attribute of a node.
        :type actual: Any
        :return: The value of the filter, of the type of `actual`.
        :rtype: Any
        :raises QueryError: If it cannot be read as that type.
        """
        reader = _READERS.get(type(actual))
        if reader is None:
            raise QueryError(f"The values of the attribute '{self.attribute}' are of type "
                             f"{type(actual).__name__}, which a filter cannot compare.")
        label, read = reader
        try:
            return read(self.value)
        except ValueError:
            raise QueryError(f"Cannot compare the attribute '{self.attribute}' with '{self.value}': "
                             f"its values are of type {label}, and '{self.value}' is not.") from None
