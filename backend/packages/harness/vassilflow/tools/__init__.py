__all__ = ["get_available_tools", "skill_manage_tool"]


def __getattr__(name: str):
    if name == "get_available_tools":
        from .tools import get_available_tools

        globals()[name] = get_available_tools
        return get_available_tools
    if name == "skill_manage_tool":
        # Not cached: the import binds the submodule to this name, and callers
        # that already loaded the submodule expect to keep reading it here.
        from .skill_manage_tool import skill_manage_tool

        return skill_manage_tool
    raise AttributeError(name)
