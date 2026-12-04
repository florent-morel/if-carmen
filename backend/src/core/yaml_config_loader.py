"""
Configuration loader for the Carbon Engine.

This module handles loading and validating YAML configuration files with support
for environment variable substitution using the ${VAR_NAME} syntax.
"""

from __future__ import annotations

import logging
import os
import sys
import re
from functools import lru_cache
from pathlib import Path

import yaml

from backend.src.common.errors import ErrorCode
from backend.src.common.carmen_exception import (
    ConfigFileError,
    ConfigValidationError,
    MissingParametersError,
)

from backend.src.core.app_context import (
    AppConfig,
    ApiConfig,
    DaemonConfig,
    ImpactFrameworkConfig,
)

from pydantic import ValidationError

from backend.src.core.settings import settings

from backend.src.core.settings.providers.abstract_provider_config import (
    AbstractProviderConfig,
)
from backend.src.core.settings.config_carbon_values import (
    CarbonValuesConfig,
)

logger = logging.getLogger(__name__)


def env_constructor(loader: yaml.SafeLoader, node: yaml.ScalarNode) -> str:
    """
    YAML constructor for environment variable substitution.

    Supports ${VAR_NAME} syntax in YAML files.

    Args:
        loader: The YAML loader instance.
        node: The YAML node being processed.

    Returns:
        The processed string with environment variables substituted.
    """
    pattern = re.compile(r".*?\${(\w+)}.*?")
    value: str = loader.construct_scalar(node)
    matches: list[str] = pattern.findall(value)

    if matches:
        full_value = value
        for var in matches:
            env_value: str = os.environ.get(var, var)
            full_value = full_value.replace(f"${{{var}}}", env_value)
        return full_value

    return value


def load_yaml(path: Path) -> dict:
    """
    Load a YAML configuration file with environment variable substitution.

    Args:
        path (Path): The path to the YAML configuration file.

    Returns:
        The loaded configuration as a dictionary.

    Raises:
        ConfigFileError: If the configuration file is not found or invalid.
        ConfigValidationError: If configuration validation fails.
        MissingParametersError: If required parameters are missing.
    """
    if not path.exists():
        logger.error("Configuration file not found: %s", path)
        raise ConfigFileError(ErrorCode.CONFIG_FILE_MISSING, file_path=path)

    loader = yaml.SafeLoader
    loader.add_constructor("!env", env_constructor)

    try:
        with path.open("r", encoding="utf-8") as file:
            raw_config = yaml.load(file, Loader=loader)

        if not raw_config or not isinstance(raw_config, dict):
            logger.error("Configuration file is empty or invalid: %s", path)
            raise ConfigFileError(ErrorCode.CONFIG_INVALID_FILE, file_path=path)

    except yaml.YAMLError as e:
        logger.error("YAML parsing error in %s: %s", path, str(e))
        raise ConfigFileError(ErrorCode.CONFIG_INVALID_YAML, file_path=path) from e
    except ValidationError as e:
        logger.error("Configuration validation failed: %s", str(e))
        validation_errors = [f"{err['loc']}: {err['msg']}" for err in e.errors()]
        raise ConfigValidationError(
            ErrorCode.CONFIG_VALIDATION_FAILED, validation_errors=validation_errors
        ) from e
    except (ConfigFileError, MissingParametersError):
        raise
    except Exception as e:
        logger.error("Unexpected error loading configuration: %s", str(e))
        raise ConfigFileError(ErrorCode.CONFIG_INVALID_FILE, file_path=path) from e

    return raw_config


def load_main_config() -> tuple[ApiConfig | None, DaemonConfig | None, ImpactFrameworkConfig]:
    """
    Load the main configuration file and validate required sections.

    Returns:
        Tuple containing the API configuration, Daemon configuration, and Impact Framework configuration objects.

    Raises:
        ConfigFileError: If the configuration file is not found or invalid.
        ConfigValidationError: If configuration validation fails.
        MissingParametersError: If required parameters are missing in the configuration.
    """
    main_config_file = settings.CARMEN_MAIN_CONFIG_FILEPATH
    logger.debug(f"main_config_file: {main_config_file}")
    main_config_file_path = Path(main_config_file)

    main_config_raw = load_yaml(main_config_file_path)

    if "carmen_api" not in main_config_raw and "carmen_daemon" not in main_config_raw:
        logger.error(
            "Required configuration sections missing in: %s", main_config_file_path
        )
        raise MissingParametersError(
            ErrorCode.CONFIG_MISSING_PARAMETERS, ["carmen_api", "carmen_daemon"]
        )

    # Fill in APIConfig, DaemonConfig, and ImpactFrameworkConfig based on data retrieved from config.yaml
    carmen_api = (
        ApiConfig.model_validate(main_config_raw["carmen_api"])
        if "carmen_api" in main_config_raw
        else None
    )
    carmen_daemon = (
        DaemonConfig.model_validate(main_config_raw["carmen_daemon"])
        if "carmen_daemon" in main_config_raw
        else None
    )
    impact_framework_raw = main_config_raw.get("impact_framework")
    impact_framework = (
        ImpactFrameworkConfig.model_validate(impact_framework_raw)
        if impact_framework_raw is not None
        else ImpactFrameworkConfig()
    )
    return carmen_api, carmen_daemon, impact_framework


def load_carbon_values_config() -> CarbonValuesConfig:
    """
    Load the carbon values configuration from its YAML file.

    Returns:
        CarbonValuesConfig: The loaded carbon values configuration.
    Raises:
        ConfigFileError: If the configuration file is not found or invalid.
    """
    path = Path(settings.CARMEN_CARBON_VALUES_FILEPATH)
    raw = load_yaml(path)
    return CarbonValuesConfig.model_validate(raw)


def load_provider_configs() -> dict[str, AbstractProviderConfig]:
    """
    Load provider YAML files from CARMEN_PROVIDER_CONFIG_FILEPATH.

    Each subdirectory `<name>/<name>.yaml` is validated with AbstractProviderConfig.
    Providers with invalid YAML schemas are logged and skipped.

    Returns:
        dict[str, AbstractProviderConfig]: Validated provider configurations keyed by provider name.

    Raises:
        ConfigFileError: If a provider YAML file is missing or cannot be parsed.
    """
    provider_configs: dict[str, AbstractProviderConfig] = {}
    provider_config_dir = Path(settings.CARMEN_PROVIDER_CONFIG_FILEPATH)
    for provider_dir in provider_config_dir.iterdir():
        if not provider_dir.is_dir():
            continue
        provider_name = provider_dir.name
        yaml_file = provider_dir / f"{provider_name}.yaml"
        raw = load_yaml(yaml_file)
        try:
            provider_configs[provider_name] = AbstractProviderConfig.model_validate(raw)
        except ValidationError as e:
            logger.warning("Provider '%s' config invalid, skipping: %s", provider_name, e)

    return provider_configs


@lru_cache()
def load_and_validate_config() -> AppConfig:
    """
    Load and validate the configuration files.

    Returns:
        The validated configuration object.

    """
    carmen_api, carmen_daemon, impact_framework = load_main_config()
    provider_configs = load_provider_configs()
    carbon_values_config = load_carbon_values_config()

    return AppConfig(
        carmen_api=carmen_api,
        carmen_daemon=carmen_daemon,
        impact_framework=impact_framework,
        provider_configs=provider_configs,
        carbon_values_config=carbon_values_config,
    )


try:
    app_config = load_and_validate_config()
    logger.debug(
        "configuration loaded successfully from: %s",
        settings.CARMEN_MAIN_CONFIG_FILEPATH,
    )
except (ConfigFileError, ConfigValidationError, MissingParametersError) as e:
    logger.error("Failed to load configuration: %s", e.formatted_string)
    sys.exit(1)
except Exception as e:
    logger.error("Unexpected error during configuration loading: %s", str(e))
    sys.exit(1)
