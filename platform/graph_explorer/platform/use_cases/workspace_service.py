from typing import Dict, List

from .workspace import Workspace


class WorkspaceService(object):
    """
    Holds the open workspaces (spec 2.1.4): creates them, switches between them, closes
    them, and knows which one is active. The user works with one at a time, the way a
    browser works with its tabs.

    There is always at least one. Closing the last one leaves a new, empty one, so the
    application never has to ask whether there is a workspace to work with.

    Like `PluginService`, it is a plain class: there is one for the whole application, but
    the place where the platform is assembled binds it as a singleton, and the class does
    not decide that itself, so a test can be given a second, fresh one.
    """

    def __init__(self):
        self.__workspaces: Dict[int, Workspace] = {}
        # An identifier is never used twice, not even after its workspace was closed, so a
        # request for a workspace that is gone cannot end up in a newer one.
        self.__next_id = 1
        self.__active_id = 0
        self.create()

    @property
    def workspaces(self) -> List[Workspace]:
        """
        Retrieves the open workspaces.

        :return: The workspaces, in the order they were created.
        :rtype: List[Workspace]
        """
        return list(self.__workspaces.values())

    @property
    def active(self) -> Workspace:
        """
        Retrieves the workspace the user is working with.

        :return: The active workspace.
        :rtype: Workspace
        """
        return self.__workspaces[self.__active_id]

    def create(self) -> Workspace:
        """
        Opens a new, empty workspace and makes it the active one, as a new tab is.

        :return: The new workspace.
        :rtype: Workspace
        """
        workspace = Workspace(self.__next_id)
        self.__next_id += 1
        self.__workspaces[workspace.id] = workspace
        self.__active_id = workspace.id
        return workspace

    def get(self, workspace_id: int) -> Workspace:
        """
        Retrieves an open workspace by its identifier, without making it active.

        :param workspace_id: The identifier of the workspace.
        :type workspace_id: int
        :return: The workspace.
        :rtype: Workspace
        :raises KeyError: If no open workspace has that identifier.
        """
        if workspace_id not in self.__workspaces:
            open_ids = ", ".join(str(i) for i in self.__workspaces)
            raise KeyError(f"No open workspace with identifier {workspace_id}. Open: {open_ids}.")
        return self.__workspaces[workspace_id]

    def switch(self, workspace_id: int) -> Workspace:
        """
        Makes an open workspace the active one.

        :param workspace_id: The identifier of the workspace.
        :type workspace_id: int
        :return: The workspace, now active.
        :rtype: Workspace
        :raises KeyError: If no open workspace has that identifier.
        """
        workspace = self.get(workspace_id)
        self.__active_id = workspace.id
        return workspace

    def close(self, workspace_id: int) -> Workspace:
        """
        Closes a workspace. If it was the active one, the one that took its place becomes
        active (the next, or the previous if it was the last), the way a browser does. If
        it was the only one, a new empty workspace is opened.

        :param workspace_id: The identifier of the workspace.
        :type workspace_id: int
        :return: The active workspace after closing.
        :rtype: Workspace
        :raises KeyError: If no open workspace has that identifier.
        """
        self.get(workspace_id)
        position = list(self.__workspaces).index(workspace_id)
        del self.__workspaces[workspace_id]

        if not self.__workspaces:
            return self.create()
        if workspace_id == self.__active_id:
            remaining = list(self.__workspaces)
            self.__active_id = remaining[min(position, len(remaining) - 1)]
        return self.active
