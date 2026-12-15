from datetime import date
from typing import Any, Dict, List, Tuple

from graph_explorer.api.model import Node, Edge, Graph

# Semantics that turns a plain JSON document into a cyclic graph. JSON has no notion
# of a reference, so a document declares node identity with `@id` and points back to
# an already identified object either with a bare string equal to that `@id`, or with
# an explicit `{"@ref": "<id>"}` object. Both key names are configurable (spec 2.2).
DEFAULT_ID_KEY = "@id"
DEFAULT_REF_KEY = "@ref"

# JSON has no date type, so ISO dates arrive as strings and would otherwise be stored
# as text, which would make `born < 2000-01-01` compare lexicographically (spec 2.1).
ISO_DATE_LENGTH = len("YYYY-MM-DD")

# What a key of an object turns into, recorded in the first pass and settled in the second.
VALUE = "value"        # a number or a boolean: an attribute as it is
TEXT = "text"          # a string: an edge if it names a declared id, an attribute otherwise
VALUES = "values"      # the plain values of an array: edges to the ids, one attribute for the rest
CHILD = "child"        # a nested object: an edge to the node built for it
REFERENCE = "ref"      # `{"@ref": ...}`: an edge to the node that declares the id


class JsonGraphParser(object):
    """
    Builds a `Graph` out of an arbitrary JSON document.

    Every JSON object becomes a node, its scalar entries become the node's typed
    attributes, and every nested object or reference becomes an edge labelled with
    the key it appeared under. Objects that declare an id can be referenced from
    anywhere in the document, which is what makes cyclic graphs possible.

    Parsing runs in two passes because a reference may point forward, to an object
    that appears later in the document: the first pass creates the nodes and records
    what every key turns into, the second resolves the references into edges.

    The second pass adds every attribute and every edge, not only the references, in the
    order the first one recorded them. A node therefore keeps the order of its keys in the
    document, whether a key turned out to be a reference or not. Adding the rest right
    away would put every string, which has to wait for the second pass, after every number.
    """

    def __init__(self, id_key: str = DEFAULT_ID_KEY, ref_key: str = DEFAULT_REF_KEY):
        if not isinstance(id_key, str) or not isinstance(ref_key, str):
            raise TypeError("id_key and ref_key must be strings")
        if id_key == ref_key:
            # An object holding that key would be both a node with an id and a pointer
            # to another node, and nothing in the document could say which one it is.
            raise ValueError(f"id_key and ref_key must differ, both are '{id_key}'")
        self.__id_key = id_key
        self.__ref_key = ref_key

    def parse(self, document: Any) -> Graph:
        """
        Builds a graph out of an already decoded JSON document.

        :param document: The decoded document, an object or an array of them. A
            document with no object in it gives an empty graph.
        :type document: Any
        :return: The graph built from the document.
        :rtype: Graph
        """
        graph = Graph(directed=True)

        self.__counter = 0
        self.__ids = set()
        self.__declared: Dict[str, Node] = {}
        # Ids the document declares more than once. Both objects are kept, as separate
        # nodes; what cannot be kept is the meaning of a reference to such an id.
        self.__ambiguous = set()
        # (kind, owner, key, payload) for every key of every object, in document order.
        # The kinds are the constants at the top of this module.
        self.__entries: List[Tuple[str, Node, str, Any]] = []

        self.__roots(document, graph)

        self.__resolve(graph)
        return graph

    def __roots(self, value: Any, graph: Graph):
        """
        Builds the objects at the top of the document, which have no parent to hang from.

        A document is an object, or an array of them, nested as deep as it likes: an
        array inside an array is walked like the one around it, just as it is inside an
        object. A scalar at the top belongs to no object, so there is nothing to attach
        it to and it is left out.

        :param value: The document, or an array found at its top.
        :type value: Any
        :param graph: The graph being built.
        :type graph: Graph
        """
        if isinstance(value, list):
            for item in value:
                self.__roots(item, graph)
        else:
            self.__build(value, graph, parent=None, label=None)

    def __build(self, value: Any, graph: Graph, parent: Node, label: str) -> Node:
        if not isinstance(value, dict):
            return None

        # An explicit reference marker is a pointer, not an object of its own.
        if self.__ref_key in value:
            if parent is not None:
                self.__entries.append((REFERENCE, parent, label, str(value[self.__ref_key])))
            return None

        node = Node(self.__node_id(value))
        graph.add_node(node)

        declared = value.get(self.__id_key)
        if declared is not None:
            identifier = str(declared)
            if identifier in self.__declared:
                self.__ambiguous.add(identifier)
            else:
                self.__declared[identifier] = node

        if parent is not None:
            self.__entries.append((CHILD, parent, label, node))

        for key, item in value.items():
            if key == self.__id_key:
                continue
            self.__consume(node, key, item, graph)

        return node

    def __consume(self, node: Node, key: str, item: Any, graph: Graph):
        if isinstance(item, dict):
            self.__build(item, graph, parent=node, label=key)
        elif isinstance(item, list):
            values = self.__flatten(item, node, key, graph)
            if values:
                # Like a single string: an array of ids is how JSON says that something
                # relates to several things, so every string in it is a reference until
                # the whole document says otherwise.
                self.__entries.append((VALUES, node, key, values))
        elif isinstance(item, str):
            # An edge if it names a declared id, an attribute otherwise.
            self.__entries.append((TEXT, node, key, item))
        elif item is None:
            # The model has no null, and an absent attribute says the same thing.
            pass
        else:
            self.__entries.append((VALUE, node, key, item))

    def __flatten(self, items: List[Any], node: Node, key: str, graph: Graph) -> List[Any]:
        """
        Walks an array, building a node for every object in it, and returns the plain
        values it holds.

        A nested array is walked as if it were flat. The model stores a single value
        per attribute, so the nesting cannot be preserved either way — but dropping the
        array would drop whatever it holds with it, objects included, and say nothing.

        :param items: The array to walk.
        :type items: List[Any]
        :param node: The node the array belongs to.
        :type node: Node
        :param key: The key the array appeared under, which labels its edges.
        :type key: str
        :param graph: The graph being built.
        :type graph: Graph
        :return: The plain values of the array, in the order they appear.
        :rtype: List[Any]
        """
        values: List[Any] = []
        for element in items:
            if isinstance(element, dict):
                self.__build(element, graph, parent=node, label=key)
            elif isinstance(element, list):
                values.extend(self.__flatten(element, node, key, graph))
            elif element is not None:
                # `null` says nothing inside an array either, and without this it would
                # join the others as the text `None`, which is Python and not the
                # document talking.
                values.append(element)
        return values

    def __resolve(self, graph: Graph):
        """
        Adds the attributes and edges recorded in the first pass, in the order they were
        recorded, now that every declared id is known.

        :param graph: The graph being built.
        :type graph: Graph
        :raises ValueError: If a `{"@ref": ...}` names no declared id, or a reference names
            an id declared more than once.
        """
        for kind, owner, key, payload in self.__entries:
            if kind == VALUE:
                owner.set_attribute(key, payload)
            elif kind == CHILD:
                self.__connect(graph, owner, payload, key)
            elif kind == REFERENCE:
                target = self.__target(payload)
                if target is None:
                    raise ValueError(
                        f"Reference '{self.__ref_key}: {payload}' does not match any "
                        f"'{self.__id_key}' declared in the document."
                    )
                self.__connect(graph, owner, target, key)
            elif kind == TEXT:
                target = self.__target(payload)
                if target is not None:
                    self.__connect(graph, owner, target, key)
                else:
                    owner.set_attribute(key, self.__typed(payload))
            else:
                remaining: List[Any] = []
                for value in payload:
                    target = self.__target(value) if isinstance(value, str) else None
                    if target is not None:
                        self.__connect(graph, owner, target, key)
                    else:
                        remaining.append(value)
                if remaining:
                    owner.set_attribute(key, self.__joined(remaining))

    @staticmethod
    def __connect(graph: Graph, source: Node, target: Node, label: str):
        graph.add_edge(Edge(source, target, directed=True, attributes={"label": label}))

    def __target(self, identifier: str) -> Node:
        """
        Retrieves the node an identifier names, or None if nothing declares it.

        :param identifier: The id being referred to.
        :type identifier: str
        :return: The node that declared it, or None.
        :rtype: Node
        :raises ValueError: If more than one object declared that id, which leaves the
            reference naming no single node.
        """
        if identifier in self.__ambiguous:
            raise ValueError(
                f"'{self.__id_key}: {identifier}' is declared by more than one object, "
                f"so a reference to it names no single node. Both objects are kept as "
                f"separate nodes; give one of them another id to refer to it."
            )
        return self.__declared.get(identifier)

    def __joined(self, values: List[Any]) -> Any:
        """
        Reads what an array leaves behind as one attribute value.

        A single value is read exactly as it would be outside an array, types included:
        the model stores one value per attribute, so an array of one is not an array at
        all. Several are joined, and the joining is where their types go — text is all
        that is left of them.

        :param values: The values that stayed values.
        :type values: List[Any]
        :return: The attribute value.
        :rtype: Any
        """
        if len(values) == 1:
            value = values[0]
            return self.__typed(value) if isinstance(value, str) else value
        return ", ".join(self.__text(value) for value in values)

    @staticmethod
    def __text(value: Any) -> str:
        # `str(True)` is `True`, which is how Python spells it and not how the document
        # does; the value came out of a document and goes back into one to be read.
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value)

    def __node_id(self, value: dict) -> str:
        declared = value.get(self.__id_key)
        candidate = str(declared) if declared is not None else self.__generated()

        if candidate in self.__ids:
            # Two objects may declare the same id, and a generated id may collide with
            # a declared one. The graph keys its nodes by id, so keeping the duplicate
            # would quietly merge two objects into one node and lose one of them.
            candidate = f"{candidate}_{self.__next()}"
        self.__ids.add(candidate)
        return candidate

    def __generated(self) -> str:
        return f"node_{self.__next()}"

    def __next(self) -> int:
        self.__counter += 1
        return self.__counter

    @staticmethod
    def __typed(text: str) -> Any:
        """
        Converts a value the JSON format cannot express on its own. Numbers and
        booleans already arrive typed, dates do not.
        """
        if len(text) == ISO_DATE_LENGTH:
            try:
                return date.fromisoformat(text)
            except ValueError:
                pass
        return text
