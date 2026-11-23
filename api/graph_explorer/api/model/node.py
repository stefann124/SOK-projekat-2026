from datetime import date
from typing import Any, Dict

# Dozvoljeni tipovi vrednosti atributa (spec 2.1: int, str, float, date).
# NIJE dozvoljeno sve vrednosti čuvati kao string.
ALLOWED_VALUE_TYPES = (int, float, str, date)


class Node(object):
    """
    Čvor grafa. Poseduje jedinstveni identifikator i proizvoljan skup
    atributa (naziv -> vrednost). Vrednosti su tipizovane (int, float, str,
    date) i ne smeju sve biti string.
    """

    def __init__(self, node_id: str, attributes: Dict[str, Any] = None):
        self.__id = str(node_id)
        self.__attributes: Dict[str, Any] = {}
        if attributes:
            for name, value in attributes.items():
                self.set_attribute(name, value)

    @property
    def id(self) -> str:
        return self.__id

    @id.setter
    def id(self, value: str):
        if isinstance(value, str):
            self.__id = value
        else:
            raise TypeError('Value must be type of str')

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
        return isinstance(other, Node) and self.__id == other.id

    def __hash__(self) -> int:
        return hash(self.__id)

    def __str__(self) -> str:
        return self.__id
