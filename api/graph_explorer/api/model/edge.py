from datetime import date
from typing import Any, Dict

from .node import Node

# Atributi grane koriste iste tipove vrednosti kao i čvorovi (spec 2.1).
ALLOWED_VALUE_TYPES = (int, float, str, date)


class Edge(object):
    """
    Grana grafa. Povezuje dva čvora referencama (što omogućava ciklične
    grafove) i može biti usmerena ili neusmerena. Može nositi sopstvene
    tipizovane atribute.

    Smer se zadaje pri pravljenju i posle se ne menja, kao ni krajevi. Grana
    je možda već u grafu, a graf prima samo grane svog smera.
    """

    def __init__(self, source: Node, target: Node, directed: bool = True,
                 attributes: Dict[str, Any] = None):
        if not isinstance(source, Node) or not isinstance(target, Node):
            raise TypeError('Edge source and target must be Node instances')
        if not isinstance(directed, bool):
            raise TypeError('Value must be type of bool')
        self.__source = source
        self.__target = target
        self.__directed = directed
        self.__attributes: Dict[str, Any] = {}
        if attributes:
            for name, value in attributes.items():
                self.set_attribute(name, value)

    @property
    def source(self) -> Node:
        return self.__source

    @property
    def target(self) -> Node:
        return self.__target

    @property
    def directed(self) -> bool:
        return self.__directed

    @property
    def attributes(self) -> Dict[str, Any]:
        return self.__attributes

    def set_attribute(self, name: str, value: Any):
        if not isinstance(name, str):
            raise TypeError('Attribute name must be type of str')
        if not isinstance(value, ALLOWED_VALUE_TYPES):
            raise TypeError('Attribute value must be one of: int, float, str, date')
        self.__attributes[name] = value

    def get_attribute(self, name: str) -> Any:
        return self.__attributes.get(name)

    def __eq__(self, other) -> bool:
        if not isinstance(other, Edge) or self.__directed != other.directed:
            return False
        if self.__directed:
            return self.__source == other.source and self.__target == other.target
        return {self.__source, self.__target} == {other.source, other.target}

    def __hash__(self) -> int:
        if self.__directed:
            return hash((self.__source, self.__target, True))
        return hash((frozenset((self.__source, self.__target)), False))

    def __str__(self) -> str:
        arrow = '->' if self.__directed else '--'
        return f'{self.__source} {arrow} {self.__target}'
