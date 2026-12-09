from __future__ import annotations

import logging
from typing import Literal
from pathlib import Path
from backend.src.common.constants import (
    OUTPUT_ROOT_DIR,
    OUTPUT_RUN_DIR_NAME_TEMPLATE,
    OUTPUT_RUN_LOG_FILENAME,
    OUTPUT_CONFIG_FILES_DIR,
    OUTPUT_IF_FILES_DIR,
    OUTPUT_REPORT_DIR,
)
from pydantic import model_validator, ValidationError
from pydantic_settings import BaseSettings
from pydantic import model_validator, ValidationError
from backend.src.common.errors import ErrorCode
from backend.src.common.carmen_exception import (
    ConfigFileError,
    ConfigValidationError,
    MissingParametersError,
)

from backend.src.core.settings.providers.abstract_provider_config import (
    AbstractProviderConfig,
)
from backend.src.core.settings.config_carbon_values import (
    CarbonValuesConfig,
)

from backend.src.core.settings.credentials.credentials_config_azure import (
    AzureCredentialsConfig,
)

logger = logging.getLogger(__name__)


class OrchestratorConfig(BaseSettings):
    """Carbon Daemon Orchestrator configuration."""

    list_supported_processors: list[str] = (
        "Processor_Compute",
        "Processor_Storage",
        "Processor_Misc_Services",
    )
    list_processors: list[str] | None = None


class SourceConfig(BaseSettings):
    input_path: str | None = None


class OutputConfig(BaseSettings):
    """
    output/
    └── 2026-11-30T23-59-59/            # <YYYY-MM-DDTHH-MM-SS>, sorted by start time
        ├── run_stats.json              # status, start/end time, version, config and input files, totals, errors
        ├── carmen_2026-11-30T23-59-59.log # complete log of the run, format: %Y-%m-%dT%Hh-%M-%S
        ├── config/                     # copy of the configuration used, secrets redacted
        ├── impact_framework/
        │   └── VirtualMachine/         # one folder per resource type
        │       ├── if_input0.yaml      # IF manifest, one per chunk
        │       ├── if_output0.yaml     # IF output
        │       └── if_run0.log         # if-run console output
        └── report/
            └── CO2_YYYY-MM-DD.csv
    Configuration for the Carbon Engine daemon output.

    """
    root_output_dir: str | None = None
    run_dir_name_template: str | None = None
    run_stats_file: str | None = None # TODO vNext: implement.
    run_logs_file_name: str | None = None
    # TODO: we should probably move this in the Run context
    run_logs_file: str | None = None
    run_config_dir: str | None = None
    if_config_dir: str | None = None
    output_file_name: str | None = None

    @model_validator(mode="after")
    def validate_output_configuration(self) -> OutputConfig:
        """
        Validate daemon configuration parameters.

        Returns:
            The validated model.

        Raises:
            MissingParametersError: If required parameters are missing.
        """

        # Output configuration validation
        if self.root_output_dir is None:
            logger.debug(
                "No directory provided for Carmen output."
                " Defaulting to %s.", Path(OUTPUT_ROOT_DIR)
            )
            self.root_output_dir = Path(OUTPUT_ROOT_DIR)

        # Run dir template
        if self.run_dir_name_template is None:
            self.run_dir_name_template = OUTPUT_RUN_DIR_NAME_TEMPLATE

        # Log file name
        if self.run_logs_file_name is None:
            self.run_logs_file_name = OUTPUT_RUN_LOG_FILENAME

        # Impact Framework dir validation
        if not self.if_config_dir:
            logger.debug(
                "No directory provided for Impact Framework generated files."
                " Defaulting to %s.", Path(OUTPUT_IF_FILES_DIR)
            )
            self.if_config_dir = Path(OUTPUT_IF_FILES_DIR)

        return self


class DaemonConfig(BaseSettings):
    """
    Configuration for the Carbon Engine daemon.

    Organized into logical sub-configurations:
    - source: Where to read data from (azure blob storage or local files)
    - orchestrator: What kind of resources need to be processed for this daemon
      instance.
    """

    orchestrator: OrchestratorConfig = OrchestratorConfig()
    source: SourceConfig = SourceConfig()
    output: OutputConfig = OutputConfig()

    @model_validator(mode="after")
    def validate_source_configuration(self) -> DaemonConfig:
        """
        Validate daemon configuration parameters.

        Returns:
            The validated model.

        Raises:
            MissingParametersError: If required parameters are missing.
        """

        # Source configuration validation
        if self.source.input_path is None:
            raise MissingParametersError(
                ErrorCode.CONFIG_MISSING_PARAMETERS,
                ["input_path"],
            )
        return self

    @model_validator(mode="after")
    def validate_orchestrator_configuration(self) -> DaemonConfig:
        """
        Validate orchestrator configuration parameters.

        Returns:
            The validated model.

        Raises:
            ValueError: If required parameters are missing or invalid.
        """
        if not self.orchestrator.list_processors:
            logger.error(
                "No processor found in configuration."
                " Defaulting to Processor_Compute."
            )
            self.orchestrator.list_processors = ["Processor_Compute"]
        else:
            # Check that provided processors are supported.
            self.orchestrator.list_processors = [
                processor
                for processor in self.orchestrator.list_processors
                if processor in self.orchestrator.list_supported_processors
            ]
        return self

    @property
    def input_path(self) -> str | None:
        """Backward compatibility for input_path."""
        return self.source.input_path

    @property
    def output_path(self) -> str | None:
        """Backward compatibility for output_path."""
        return self.output.output_path


class ImpactFrameworkConfig(BaseSettings):
    """Configuration for Impact Framework generated artifact files."""

    chunk_size_vm: int | None = None
    chunk_size_storage: int | None = None
    chunk_size_misc_services: int | None = None

    @model_validator(mode="after")
    def validate_impact_framework_configuration(self) -> ImpactFrameworkConfig:
        """
        Validate impact framework configuration parameters.

        Returns:
            The validated model.

        Raises:
            ValueError: If required parameters are missing or invalid.
        """
        if not self.chunk_size_vm:
            logger.info(
                "No chunk size provided for VMs Impact Framework call."
                " Defaulting to 430."
            )
            self.chunk_size_vm = 430

        if not self.chunk_size_storage:
            logger.info(
                "No chunk size provided for storage Impact Framework call."
                " Defaulting to 10000."
            )
            self.chunk_size_storage = 10000

        if not self.chunk_size_misc_services:
            logger.info(
                "No chunk size provided for misc_services Impact Framework call."
                " Defaulting to 10000."
            )
            self.chunk_size_misc_services = 10000

        return self


class Labels(BaseSettings):
    """Configuration for Kubernetes labels used in queries and monitoring."""

    app_label: str = "label_app_kubernetes_io/part-of"
    cluster_label: str = "stack"
    pod_label: str = "pod"
    namespace_label: str = "namespace"


class ApiConfig(BaseSettings):
    """Configuration for API-related settings including Thanos integration."""

    thanos_url: str
    authentication: Literal["azure"] | None = None
    credentials: AzureCredentialsConfig | None = None
    scope: str | None = None
    external_labels: dict[str, str]
    labels: Labels = Labels()
    verify_ssl: bool = True
    provider: str | None = None

    @model_validator(mode="after")
    def validate_api_config(self) -> ApiConfig:
        """Validates that required credentials are present when using Azure authentication."""
        if self.authentication == "azure" and self.credentials is None:
            raise MissingParametersError(
                ErrorCode.CONFIG_MISSING_PARAMETERS,
                ["client_id", "tenant_id", "client_secret"],
            )
        return self


class AppConfig(BaseSettings):
    """Root configuration class containing all Carbon Engine settings."""

    carmen_api: ApiConfig | None = None
    carmen_daemon: DaemonConfig | None = None
    impact_framework: ImpactFrameworkConfig = ImpactFrameworkConfig()
    provider_configs: dict[str, AbstractProviderConfig] = {}
    carbon_values_config: CarbonValuesConfig | None = None


class AppContext():
    """
    Main Application Context class.
    """
    app_config: AppConfig | None = None
