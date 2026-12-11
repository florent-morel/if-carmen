"""
Config module including all the settings of the Carbon Engine
"""

from __future__ import annotations

import logging
import os
import sys
from functools import lru_cache
from pathlib import Path
from datetime import datetime
from typing import Any
import colorlog
import urllib3
from pydantic_settings import BaseSettings
from backend.src.core.app_context import OutputConfig
from pydantic import Field, field_validator
from backend.src.common.enums import LogLevel
from backend.src.common.errors import ErrorCode
from backend.src.common.carmen_exception import ConfigValidationError
from backend.src.utils.helpers import read_file
from backend.src.core.yaml_config_loader import app_config

logger = logging.getLogger(__name__)


def _get_cli_arg_value(flag_name: str) -> str | None:
    """Return CLI value for a '--flag value' or '--flag=value' argument."""
    prefix = f"{flag_name}="
    for index, arg in enumerate(sys.argv):
        if arg == flag_name and index + 1 < len(sys.argv):
            return sys.argv[index + 1]
        if arg.startswith(prefix):
            return arg.split("=", 1)[1]
    return None


def _get_env_or_cli(env_var_name: str, default: str, cli_flag_name: str) -> str:
    """Resolve configuration from CLI first, then environment, then default."""
    cli_value = _get_cli_arg_value(cli_flag_name)
    if cli_value:
        return cli_value
    return os.getenv(env_var_name, default)


class FastAPIConfig(BaseSettings):
    """
    Configuration class for FastAPI settings.
    """

    API_STR: str = "/api"
    TITLE: str = "Carbon Engine API"
    DESCRIPTION: str = "The Green Software Foundation's if-carmen"
    DOCS_URL: str = f"{API_STR}/docs"
    REDOCS_URL: str = f"{API_STR}/redocs"
    OPENAPI_URL: str = f"{API_STR}/openapi"


class UvicornConfig(BaseSettings):
    """
    Configuration class for Uvicorn settings.
    """

    HOST: str
    PORT: int
    RELOAD: bool
    TIME_OUT: int


class ThanosConfig(BaseSettings):
    """
    Configuration class for Thanos settings.
    """

    CLUSTER_GROUPING_LEVEL: int

    # pylint: disable=no-self-argument
    @field_validator("CLUSTER_GROUPING_LEVEL")
    def check_cluster_group_level(cls, level: int) -> int:
        """Ensure CLUSTER_GROUPING_LEVEL is positive."""
        if level <= 0:
            raise ValueError("CLUSTER_GROUPING_LEVEL must be greater than 0")
        return level


class ReportConfig:
    """
    Fixed CSV column names for CO2 report generation.
    """

    # Common columns
    COMMON_DATE = "Date"
    COMMON_RESOURCE_TYPE = "ResourceType"
    COMMON_RESOURCE_ID = "ResourceId"
    COMMON_RESOURCE_NAME = "ResourceName"
    COMMON_PROVIDER = "Provider"
    COMMON_REGION = "Region"
    COMMON_ENERGY = "EnergyKWH"
    COMMON_OPERATIONAL_CARBON = "OperationalCarbonGramsCO2eq"
    COMMON_EMBODIED_CARBON = "EmbodiedCarbonGramsCO2eq"
    COMMON_TOTAL_CARBON = "TotalCarbonGramsCO2eq"
    COMMON_CARBON_INTENSITY = "CarbonIntensity"
    COMMON_COST = "Cost"

    # VM columns
    COMPUTE_VM_SIZE = "VmSize"

    # Storage columns
    STORAGE_TYPE = "StorageType"
    STORAGE_REPLICATION_TYPE = "StorageReplicationType"
    STORAGE_SIZE_GB = "StorageSizeGB"

    # No Misc services columns

    # Flat ordered fieldname list used to initialise csv.DictWriter.
    REPORT_HEADERS: list[str] = [
        # Common columns
        "Date",
        "ResourceType",
        "ResourceId",
        "ResourceName",
        "Provider",
        "Region",
        "EnergyKWH",
        "OperationalCarbonGramsCO2eq",
        "EmbodiedCarbonGramsCO2eq",
        "TotalCarbonGramsCO2eq",
        "CarbonIntensity",
        "Cost",
        # VM columns
        "VmSize",
        # Storage columns
        "StorageType",
        "StorageReplicationType",
        "StorageSizeGB",
        # No Misc services columns
    ]

class Settings(BaseSettings):
    """
    Main settings class for the Carbon Engine.
    """

    FASTAPI: FastAPIConfig = FastAPIConfig()
    THANOS: ThanosConfig
    UVICORN: UvicornConfig
    TEST_ENV: bool = os.getenv("TEST_ENV", "False").lower() in ("true", "1", "t")
    LOG_LEVEL: LogLevel = LogLevel.INFO

    IF_CLOUD_METADATA_FILEPATH: str = (
        "https://raw.githubusercontent.com/Green-Software-Foundation/if-data/main/cloud"
        "-metdata-azure-instances.csv"
    )
    CARMEN_MAIN_CONFIG_FILEPATH: str = Field(
        default_factory=lambda: _get_env_or_cli(
            "CARMEN_CONFIG_FILEPATH",
            "etc/config/config.yaml",
            "--carmen-config-filepath",
        )
    )
    CARMEN_PROVIDER_CONFIG_FILEPATH: str = Field(
        default_factory=lambda: _get_env_or_cli(
            "CARMEN_PROVIDER_CONFIG_FILEPATH",
            "etc/config/modelling_constants/providers/cloud_providers",
            "--carmen-provider-config-filepath",
        )
    )
    CARMEN_CARBON_VALUES_FILEPATH: str = Field(
        default_factory=lambda: _get_env_or_cli(
            "CARMEN_CARBON_VALUES_FILEPATH",
            "etc/config/modelling_constants/carbon_values.yaml",
            "--carmen-carbon-values-filepath",
        )
    )

def configure_logger(validated_settings: Settings, outputConfig: OutputConfig) -> None:
    """
    Configures the logger based on the provided settings.

    Args:
        validated_settings: The settings object containing logger configuration.
    """
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("msal").setLevel(logging.WARNING)
    logging.getLogger("azure").setLevel(logging.WARNING)

    # Set log level according to configuration
    log_level: int = getattr(logging, validated_settings.LOG_LEVEL.value)

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Basic log format
    log_format = "[%(asctime)s] %(levelname)s:%(name)s:%(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    # Add console handler with colors
    console_handler = colorlog.StreamHandler()
    console_format = "%(log_color)s" + log_format
    console_formatter = colorlog.ColoredFormatter(
        console_format,
        datefmt=date_format,
        log_colors={
            "DEBUG": "cyan",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "red,bg_white",
        },
    )
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    file_handler = logging.FileHandler(outputConfig.run_logs_file, mode="w")
    file_formatter = logging.Formatter(log_format, datefmt=date_format)
    file_handler.setFormatter(file_formatter)
    root_logger.addHandler(file_handler)

    logger.debug("Log file created at: %s", outputConfig.run_logs_file)

    logger.debug("Logger configured with level %s.", validated_settings.LOG_LEVEL.value)
    logger.debug(
        "Application starting with environment: %s",
        "TEST" if validated_settings.TEST_ENV else "PRODUCTION",
    )


def generate_run_output_dir(validated_settings: Settings, outputConfig: OutputConfig):
    """
    Creates ouput dir with current date for this particular run.
    """
    run_dir_name = datetime.now().strftime(outputConfig.run_dir_name_template)
    root_output_path = outputConfig.root_output_dir

    if validated_settings.TEST_ENV:
        # For tests only: Put the output of current run in test
        # related directory instead of standard one
        # Should be handled by the test framework
        # instead of putting it in the code.
        root_output_path = os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    # Create run directory
    run_dir = os.path.join(root_output_path, run_dir_name)
    os.makedirs(run_dir, exist_ok=True)

    log_file = os.path.join(
        outputConfig.root_output_dir, run_dir_name, outputConfig.run_logs_file_name
    )

    outputConfig.run_logs_file = log_file


@lru_cache
def get_settings() -> Settings:
    """
    Returns settings using LRU cache.

    Returns:
        Settings: An instance of Settings class containing the app settings.

    Raises:
        ConfigValidationError: If the settings cannot be validated.
    """

    json_dict: dict[str, Any] = read_file(
        os.path.join(Path(__file__).parent, "settings.json")
    )
    try:
        validated_settings = Settings.model_validate(json_dict)
        # TODO: how should we access the app config here?
        generate_run_output_dir(validated_settings, app_config.carmen_daemon.output)
        configure_logger(validated_settings, app_config.carmen_daemon.output)
        logger.info("Settings validated.")
    except ValueError as e:
        logger.exception("Settings validation failed")
        validation_errors = [str(e)]
        raise ConfigValidationError(
            ErrorCode.CONFIG_VALIDATION_FAILED,
            validation_errors=validation_errors,
        ) from e
    return validated_settings


try:
    settings = get_settings()
except ConfigValidationError as e:
    logger.error("Failed to validate settings: %s", e.formatted_string)
    os._exit(1)
except Exception as e:
    logger.exception("Failed to get settings: %s", str(e))
    os._exit(1)
