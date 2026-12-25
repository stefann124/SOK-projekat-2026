"""
Reads the markup a visualizer returns the way a browser does, so that the tests ask about
elements and their attributes and not about the text of the template.
"""
from html.parser import HTMLParser
from typing import List, Tuple


class Element(object):
    """
    One element of the markup: its tag, its attributes with the escaping undone, and the
    elements it is inside of, from the outermost.
    """

    def __init__(self, tag: str, attributes: dict, inside: Tuple["Element", ...]):
        self.tag = tag
        self.attributes = attributes
        self.inside = inside

    @property
    def classes(self) -> List[str]:
        return (self.attributes.get("class") or "").split()

    def __repr__(self) -> str:
        return f"<{self.tag} {self.attributes}>"


class _Reader(HTMLParser):

    def __init__(self):
        super().__init__()
        self.elements: List[Element] = []
        self.open: List[Element] = []

    def handle_starttag(self, tag, attrs):
        element = Element(tag, dict(attrs), tuple(self.open))
        self.elements.append(element)
        self.open.append(element)

    def handle_startendtag(self, tag, attrs):
        self.elements.append(Element(tag, dict(attrs), tuple(self.open)))

    def handle_endtag(self, tag):
        if not self.open or self.open[-1].tag != tag:
            raise ValueError(f"</{tag}> closes nothing, open: {self.open}")
        self.open.pop()


def read(markup: str) -> List[Element]:
    """
    :param markup: The markup.
    :type markup: str
    :return: Its elements, in the order they are written.
    :rtype: List[Element]
    :raises ValueError: If an element is not closed, or closed out of order.
    """
    reader = _Reader()
    reader.feed(markup)
    reader.close()
    if reader.open:
        raise ValueError(f"Never closed: {reader.open}")
    return reader.elements


def of_class(elements: List[Element], name: str) -> List[Element]:
    """
    :return: The elements that carry the class, in the order they are written.
    :rtype: List[Element]
    """
    return [element for element in elements if name in element.classes]
