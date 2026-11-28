from typing import Any, Dict, List, Optional, Tuple

from graph_explorer.api.model import Graph
from graph_explorer.api.services import DataSourcePlugin

from .graph_query import GraphQuery, QueryError, induced_subgraph


class Workspace(object):
    """
    One data source together with the searches and filters active on it (spec 2.1.4).

    A workspace keeps two things: the graph the data source produced, and the ordered
    chain of queries applied to it, G1 -> G2 -> G3 (spec 2.1.2). The graph it shows is the
    result of running the chain over the loaded graph. It keeps the chain and not only the
    last result because removing a query from the middle needs the graph as it was before
    that query, which the last result no longer is. Every such request is answered the same
    way: run what is left, from the beginning.

    Nothing here is shared between workspaces: each one has its own graph and chain, so a
    filter in one does not touch another. Queries never change the graph they are applied
    to, so the loaded graph stays as the data source built it, however long the chain is.

    A workspace that holds no graph (a new one, or after `clear`) has `graph` of `None`,
    which is not the same as an empty graph: that is what `start_graph` makes.

    :param workspace_id: The identifier by which the `WorkspaceService` finds the workspace.
    :type workspace_id: int
    """

    def __init__(self, workspace_id: int):
        self.__id = workspace_id
        self.__source: Optional[DataSourcePlugin] = None
        self.__parameters: Dict[str, Any] = {}
        self.__loaded: Optional[Graph] = None
        self.__queries: List[GraphQuery] = []
        # The result of the chain. While the chain is empty it is the loaded graph itself.
        self.__current: Optional[Graph] = None

    @property
    def id(self) -> int:
        """
        Retrieves the identifier of the workspace.

        :return: The identifier.
        :rtype: int
        """
        return self.__id

    @property
    def source(self) -> Optional[DataSourcePlugin]:
        """
        Retrieves the data source plugin the graph was loaded with.

        :return: The plugin, or None if the workspace is empty or its graph was started by hand.
        :rtype: Optional[DataSourcePlugin]
        """
        return self.__source

    @property
    def parameters(self) -> Dict[str, Any]:
        """
        Retrieves the parameters the graph was loaded with, as the user entered them.

        :return: A copy of the parameters, empty if there is no data source.
        :rtype: Dict[str, Any]
        """
        return dict(self.__parameters)

    @property
    def loaded_graph(self) -> Optional[Graph]:
        """
        Retrieves the graph as the data source produced it, before any query.

        :return: The loaded graph, or None if the workspace holds no graph.
        :rtype: Optional[Graph]
        """
        return self.__loaded

    @property
    def queries(self) -> Tuple[GraphQuery, ...]:
        """
        Retrieves the chain of queries, in the order they were applied.

        :return: The queries, oldest first. Changing the chain goes through the methods of
            the workspace, so this is a tuple.
        :rtype: Tuple[GraphQuery, ...]
        """
        return tuple(self.__queries)

    @property
    def graph(self) -> Optional[Graph]:
        """
        Retrieves the graph the workspace shows: the loaded graph after every query of the
        chain. With an empty chain it is the loaded graph itself.

        :return: The current graph, or None if the workspace holds no graph.
        :rtype: Optional[Graph]
        """
        return self.__current

    def load(self, plugin: DataSourcePlugin, **parameters: Any) -> Graph:
        """
        Builds a graph with a data source plugin and makes it the graph of the workspace,
        remembering the plugin and its parameters. A graph loaded before, and the chain
        applied to it, are dropped: the queries were about another source.

        If the plugin fails, the workspace stays as it was.

        :param plugin: The data source plugin to load the graph with.
        :type plugin: DataSourcePlugin
        :param parameters: The input parameters the plugin declares, by name.
        :type parameters: Any
        :return: The loaded graph.
        :rtype: Graph
        :raises TypeError: If `plugin` is not a data source plugin, or it did not return a graph.
        """
        if not isinstance(plugin, DataSourcePlugin):
            raise TypeError('Value must be type of DataSourcePlugin')
        graph = plugin.load(**parameters)
        if not isinstance(graph, Graph):
            raise TypeError(f"Plugin '{plugin.identifier()}' must return a Graph, "
                            f"but returned {type(graph).__name__}.")
        self.__start(graph, plugin, dict(parameters))
        return graph

    def start_graph(self, directed: bool = True) -> Graph:
        """
        Starts an empty graph without a data source, so that a graph can be built by hand
        (the tests, and the command line). It replaces the graph the workspace held and
        drops the chain.

        :param directed: Whether the graph is directed.
        :type directed: bool
        :return: The new graph, to which nodes and edges can be added.
        :rtype: Graph
        """
        graph = Graph(directed=directed)
        self.__start(graph, None, {})
        return graph

    def apply(self, query: GraphQuery) -> Graph:
        """
        Adds a query to the end of the chain and returns the new current graph. A query that
        fails leaves the workspace as it was.

        Whether the query can be applied is asked of the **loaded** graph, not of the
        current one. After `type == City` no node carries `age`, so over the current graph
        `age > abc` would give an empty graph, while the document holds `age` as an int and
        the user should be told that `abc` is not one (spec 2.1.2).

        :param query: The query to apply to the current graph.
        :type query: GraphQuery
        :return: The result of the query, which is the new current graph.
        :rtype: Graph
        :raises TypeError: If `query` is not a query.
        :raises QueryError: If the workspace holds no graph, or the query cannot be applied
            to the loaded graph.
        """
        if not isinstance(query, GraphQuery):
            raise TypeError('Value must be type of GraphQuery')
        if self.__current is None:
            raise QueryError('There is no graph to apply the query to. Load a data source first.')
        # Before anything is changed, so that a failure leaves nothing half done.
        query.apply(self.__loaded)
        result = self.__narrow(self.__current, query)
        self.__queries.append(query)
        self.__current = result
        return result

    def remove_query(self, index: int) -> Graph:
        """
        Takes a query out of the chain, wherever it is, and runs the queries after it again,
        from the loaded graph.

        Every query of the chain was applied to the loaded graph when it was added, so what
        is left always applies again: a query does not become an error because the one
        before it is gone.

        :param index: The position of the query in `queries`, counted from 0.
        :type index: int
        :return: The new current graph.
        :rtype: Graph
        :raises IndexError: If there is no query at that position.
        """
        if not 0 <= index < len(self.__queries):
            raise IndexError(f'There is no query at position {index}, the chain has '
                             f'{len(self.__queries)}.')
        remaining = self.__queries[:index] + self.__queries[index + 1:]
        # Before anything is changed, so that a failure leaves the chain as it was.
        current = self.__replay(remaining)
        self.__queries = remaining
        self.__current = current
        return current

    def reset(self) -> Optional[Graph]:
        """
        Drops the chain and gives the loaded graph back, as the data source built it.

        :return: The loaded graph, or None if the workspace holds no graph.
        :rtype: Optional[Graph]
        """
        self.__queries = []
        self.__current = self.__loaded
        return self.__current

    def clear(self):
        """
        Drops the graph as well: the workspace is left as a new one, with no data source,
        no graph and no queries.
        """
        self.__start(None, None, {})

    def __start(self, graph: Optional[Graph], source: Optional[DataSourcePlugin],
                parameters: Dict[str, Any]):
        self.__source = source
        self.__parameters = parameters
        self.__loaded = graph
        self.__queries = []
        self.__current = graph

    def __replay(self, queries: List[GraphQuery]) -> Graph:
        graph = self.__loaded
        for query in queries:
            graph = self.__narrow(graph, query)
        return graph

    @staticmethod
    def __narrow(graph: Graph, query: GraphQuery) -> Graph:
        # A query the loaded graph accepts can still fail on a part of it. With `x` a number
        # on one node and a date on another, `x > 0` fails where only the dates are left,
        # but none of them could pass it, so the answer there is an empty graph.
        try:
            return query.apply(graph)
        except QueryError:
            return induced_subgraph(graph, [])
