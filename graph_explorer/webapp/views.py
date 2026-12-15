from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

from django.apps import apps
from django.shortcuts import redirect, render
from django.urls import reverse

from graph_explorer.api.services import DataSourcePlugin
from graph_explorer.platform.composition import GraphExplorer
from graph_explorer.platform.use_cases import GraphTextView, Workspace


def explorer() -> GraphExplorer:
    """
    Retrieves the assembled platform.

    This is the only place in the application that goes looking for a dependency instead
    of being handed one, and it is here because Django constructs the views itself: a
    function view has no constructor to inject into, so it has to ask. What it asks is the
    composition root, `WebAppConfig`, which built the platform once at start.

    :return: The platform the whole application works through.
    :rtype: GraphExplorer
    """
    return apps.get_app_config("webapp").explorer


def index(request):
    """
    Lists the discovered plugins, offers the parameters the selected data source declares,
    and shows the graph of the active workspace as indented text.
    """
    graph_explorer = explorer()
    workspace = graph_explorer.active
    selected = selected_data_source(request, graph_explorer)
    # Both are read once: a message is shown on the page that follows the action, and
    # on no page after it.
    error = request.session.pop("error", None)
    attempt = request.session.pop("attempt", None)

    graph = workspace.graph
    return render(request, "index.html", {
        "title": "Graph Explorer",
        "data_sources": graph_explorer.data_sources,
        "visualizers": graph_explorer.visualizers,
        "selected": selected,
        "parameters": parameter_fields(selected, workspace, attempt),
        "graph": graph,
        "source": workspace.source,
        "loaded_with": workspace.parameters,
        "text_view": GraphTextView().render(graph) if graph is not None else None,
        "error": error,
    })


def selected_data_source(request, graph_explorer: GraphExplorer) -> Optional[DataSourcePlugin]:
    """
    Resolves which data source the form is for: the one just picked from the list, else
    the one the graph on the page was loaded with, else the first one installed.

    The choice travels in the address, not in the session. Picking a data source is only
    looking at its form, and changes nothing until the form is sent.

    :param request: The current request.
    :type request: HttpRequest
    :param graph_explorer: The platform the plugin is looked up in.
    :type graph_explorer: GraphExplorer
    :return: The selected data source, or None if none is installed.
    :rtype: Optional[DataSourcePlugin]
    """
    identifier = request.GET.get("datasource")
    if identifier:
        try:
            return graph_explorer.plugins.get_data_source(identifier)
        except KeyError:
            # An old link to a plugin that is no longer installed. The page still has
            # something to offer, so it offers that instead of failing.
            pass

    if graph_explorer.active.source is not None:
        return graph_explorer.active.source
    data_sources = graph_explorer.data_sources
    return data_sources[0] if data_sources else None


def parameter_fields(plugin: Optional[DataSourcePlugin], workspace: Workspace,
                     attempt: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Pairs every parameter the selected plugin declares with the value its field starts
    from.

    After a load that failed, that is what the user typed, so that a wrong path can be
    corrected instead of typed again. Otherwise it is what the graph on the page was
    loaded with, if it was loaded with this plugin, so that the form says where the graph
    came from. A plugin that has not been used yet starts from empty fields.

    :param plugin: The selected data source, or None if none is installed.
    :type plugin: Optional[DataSourcePlugin]
    :param workspace: The workspace whose graph is on the page.
    :type workspace: Workspace
    :param attempt: What the last, failed load was sent with, or None.
    :type attempt: Optional[Dict[str, Any]]
    :return: The fields of the form, each a name and a value.
    :rtype: List[Dict[str, Any]]
    """
    if plugin is None:
        return []

    if attempt and attempt.get("datasource") == plugin.identifier():
        values = attempt.get("parameters", {})
    elif workspace.source is plugin:
        values = workspace.parameters
    else:
        values = {}
    return [{"name": name, "value": values.get(name, "")} for name in plugin.get_parameters()]


def load(request):
    """
    Loads a graph into the active workspace through the selected data source plugin, with
    the values the user entered for the parameters it declares.
    """
    if request.method != "POST":
        return redirect("index")

    graph_explorer = explorer()
    identifier = request.POST.get("datasource", "")
    parameters: Dict[str, str] = {}
    try:
        parameters = {name: request.POST.get(name, "")
                      for name in graph_explorer.parameters_of(identifier)}
        graph_explorer.load(identifier, parameters)
    except Exception as error:
        # A data source fails on what the user typed: a wrong path, a malformed document.
        # That is expected input, not a server error, so it is shown on the page instead
        # of as a 500. The workspace is left as it was, with the graph it had.
        request.session["error"] = describe(error)
        request.session["attempt"] = {"datasource": identifier, "parameters": parameters}
        return redirect(f"{reverse('index')}?{urlencode({'datasource': identifier})}")

    return redirect("index")


def clear(request):
    """
    Drops the graph of the active workspace, leaving the workspace itself open.
    """
    if request.method == "POST":
        explorer().active.clear()
    return redirect("index")


def describe(error: Exception) -> str:
    """
    Words an error for the page: its kind, which says what went wrong (`FileNotFoundError`,
    `ValueError`), and its message, which says where.

    :param error: The error a plugin or the platform raised.
    :type error: Exception
    :return: The text to show.
    :rtype: str
    """
    # A KeyError's text is the repr of its key, the message in quotes.
    message = error.args[0] if isinstance(error, KeyError) and error.args else error
    return f"{type(error).__name__}: {message}"
