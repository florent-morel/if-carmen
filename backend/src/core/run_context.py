
from backend.src.core.app_context import AppContext


class RunConfig():
    """
    Main Run Configuration class.
    """


class RunContext():
    """
    Main Run Context class.
    """
    app_context: AppContext | None = None
    run_config: RunConfig | None = None


