from typing import Dict, List

from .edge import Edge
from .node import Node


class Graph(object):
    """
    Model grafa. Čuva čvorove (po id-u) i grane. Podržava usmerene i
    neusmerene, kao i aciklične i ciklične grafove (grane referišu čvorove
    pa ciklusi nisu problem).

    Za svaki id graf drži tačno jedan objekat čvora, i svaka grana vodi baš
    do tog objekta. Čvor je jednak svakom drugom čvoru sa istim id-em, pa bi
    drugi objekat pod zauzetim id-em prošao svako poređenje, a nosio druge
    atribute. Zato ga graf odbija umesto da ga tiho prihvati.

    Graf je usmeren ili neusmeren (spec 2.1), i sve njegove grane se slažu sa
    njim. Svaka grana nosi sopstvenu zastavicu `directed`, po kojoj prikazi
    odlučuju da li crtaju strelicu. Da može da se razlikuje od grafa,
    neusmeren graf bi mogao da ima strelice.
    """

    def __init__(self, directed: bool = True):
        self.__nodes: Dict[str, Node] = {}
        self.__edges: List[Edge] = []
        # Kroz setter, da bi i konstruktor proverio tip.
        self.directed = directed

    @property
    def directed(self) -> bool:
        return self.__directed

    @directed.setter
    def directed(self, value: bool):
        if not isinstance(value, bool):
            raise TypeError('Value must be type of bool')
        # Promena smera posle dodavanja grana bi ostavila grane koje se ne
        # slažu sa grafom. Dok grana nema, čvorovi o smeru ne govore ništa.
        if self.__edges and value != self.__directed:
            raise ValueError('Cannot change the direction of a graph that already has edges')
        self.__directed = value

    @property
    def nodes(self) -> List[Node]:
        return list(self.__nodes.values())

    @property
    def edges(self) -> List[Edge]:
        return list(self.__edges)

    def get_node(self, node_id: str) -> Node:
        return self.__nodes.get(str(node_id))

    def add_node(self, node: Node):
        if not isinstance(node, Node):
            raise TypeError('Value must be type of Node')
        self.__check_id_free(node)
        self.__nodes[node.id] = node

    def add_edge(self, edge: Edge):
        if not isinstance(edge, Edge):
            raise TypeError('Value must be type of Edge')
        if edge.directed != self.__directed:
            graph_kind = 'A directed' if self.__directed else 'An undirected'
            edge_kind = 'a directed' if edge.directed else 'an undirected'
            raise ValueError(f'{graph_kind} graph cannot hold {edge_kind} edge: {edge}')
        # Krajevi grane su uvek deo grafa. Oba se proveravaju pre bilo kakve
        # izmene, da odbijena grana ne bi ostavila graf napola izmenjen.
        self.__check_id_free(edge.source)
        self.__check_id_free(edge.target)
        self.__nodes[edge.source.id] = edge.source
        self.__nodes[edge.target.id] = edge.target
        self.__edges.append(edge)

    def __check_id_free(self, node: Node):
        # Isti objekat sme ponovo, jer to add_edge radi za svaki kraj koji je
        # već u grafu. Drugi objekat pod zauzetim id-em ne sme: zamena bi tiho
        # obrisala atribute postojećeg čvora, a grane dodate ranije bi i dalje
        # vodile do starog objekta, pa bi graf imao dve verzije istog čvora.
        existing = self.__nodes.get(node.id)
        if existing is not None and existing is not node:
            raise ValueError(
                f"The graph already holds a different node with id '{node.id}'. "
                f"Use graph.get_node('{node.id}') to connect to it."
            )

    def remove_edge(self, edge: Edge):
        self.__edges.remove(edge)

    def remove_node(self, node: Node):
        # Spec (CLI): čvor se briše samo ako nije uvezan ni sa jednom granom.
        if any(node in (e.source, e.target) for e in self.__edges):
            raise ValueError('Cannot remove a node that is connected to an edge')
        self.__nodes.pop(node.id, None)

    def neighbors(self, node: Node) -> List[Node]:
        result: List[Node] = []
        for edge in self.__edges:
            if edge.source == node:
                result.append(edge.target)
            elif not edge.directed and edge.target == node:
                result.append(edge.source)
        return result

    def __contains__(self, node: Node) -> bool:
        return isinstance(node, Node) and node.id in self.__nodes

    def __str__(self) -> str:
        kind = 'directed' if self.__directed else 'undirected'
        return f'Graph({kind}, nodes={len(self.__nodes)}, edges={len(self.__edges)})'
