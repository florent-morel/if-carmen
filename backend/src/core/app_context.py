
from backend.src.core.yaml_config_loaded import AppConfig


class AppContext():
    """
    Main Application Context class.
    """
    app_config: AppConfig | None = None
