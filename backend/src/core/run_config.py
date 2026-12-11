
import logging

from backend.src.core.app_config import AppConfig

logger = logging.getLogger(__name__)


class RunConfig(AppConfig):
    """
    Main Run Configuration class.
    """

    def __init__(
        self,
    ):
        """
        Initialize the configuration for a given run
        (Carmen computation call).

        Args:
            daemon_config: Configuration for daemon operations
        """
        self.configure_run_logger()

    def configure_run_logger(self) -> None:
        """
        Configures the logger based on the provided settings.

        Args:
            validated_settings: The settings object containing logger configuration.
        """
        # Configure root logger
        root_logger = logging.getLogger()

        run_file_handler = logging.FileHandler(self.run_logs_file, mode="w")
        root_logger.addHandler(run_file_handler)

        logger.debug("Run Log file created at: %s", self.run_logs_file)

        logger.debug("Run Logger configured.")

    getLogger(name: str, )
