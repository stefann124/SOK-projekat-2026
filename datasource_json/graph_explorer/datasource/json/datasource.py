import json
import os
from typing import List

from graph_explorer.api.model import Graph
from graph_explorer.api.services import DataSourcePlugin

from .parser import JsonGraphParser, DEFAULT_ID_KEY, DEFAULT_REF_KEY


class JsonDataSource(DataSourcePlugin):
    """
    Loads an arbitrary JSON document from the file system and turns it into a graph.
    """

    def name(self) -> str:
        return "JSON data source"

    def identifier(self) -> str:
        return "datasource_json"

    def get_parameters(self) -> List[str]:
        """
        Retrieves the mandatory input parameters. `id_key` and `ref_key` are
        optional and only needed by documents that express references with key
        names other than the defaults.

        :return: The list of required parameter names.
        :rtype: List[str]
        """
        return ["file_path"]

    def load(self, **kwargs) -> Graph:
        """
        Reads the JSON document at `file_path` and builds a graph out of it.

        :param kwargs: `file_path`, and optionally `id_key` and `ref_key`.
        :type kwargs: dict
        :return: The graph built from the document.
        :rtype: Graph
        :raises ValueError: If `file_path` is missing, the file is not valid JSON, or a
            reference does not name a single declared object.
        :raises FileNotFoundError: If `file_path` does not point to a file.
        """
        file_path = kwargs.get("file_path")
        if not file_path:
            raise ValueError(
                f"Plugin '{self.identifier()}' requires the parameter 'file_path'."
            )
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"No such JSON file: {file_path}")

        # `utf-8-sig` reads a file with or without the byte order mark that some Windows
        # editors put in front of UTF-8. Plain `utf-8` would keep it as text, and the
        # decoder would refuse a document that is otherwise valid.
        with open(file_path, "r", encoding="utf-8-sig") as source:
            try:
                document = json.load(source)
            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                # The decoder reports the position; without the file name the message
                # is useless once several documents are loaded in one session.
                raise ValueError(f"{file_path} is not a valid JSON document: {error}") from error

        # An optional parameter left blank means the default, not a key named "".
        parser = JsonGraphParser(
            id_key=kwargs.get("id_key") or DEFAULT_ID_KEY,
            ref_key=kwargs.get("ref_key") or DEFAULT_REF_KEY,
        )
        return parser.parse(document)
