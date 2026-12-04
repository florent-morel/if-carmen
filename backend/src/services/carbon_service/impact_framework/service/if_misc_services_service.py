"""
Impact Framework service for Misc Services model - extends IFService
"""
import concurrent
import logging
from typing import List

from backend.src.core.yaml_config_loader import app_config
from backend.src.common.constants import DAILY_SECONDS
from backend.src.schemas.resource import Resource, ResourceType
from backend.src.schemas.misc_services_resource import MiscServicesResource
from backend.src.services.carbon_service.impact_framework.models.carbon.misc_services import (
    MiscServicesModel,
)
from backend.src.services.carbon_service.impact_framework.models.model_utilities import (
    ModelUtilities,
)
from backend.src.services.carbon_service.impact_framework.service.if_service import (
    IFService,
)

logger = logging.getLogger(__name__)


class IFMiscServicesService(IFService):
    """
    Specialized Impact Framework service for Misc Services model
    """

    TEMPLATE_FILENAME = "misc_services_template.yml.j2"
    PIPELINE_FILENAME = "misc_services_pipeline.yml"
    RESOURCE_TYPE = ResourceType.MISC_SERVICES

    def __init__(self, duration):
        super().__init__("horizontal", duration)

    def run_engine(
        self,
        misc_services_resources: List[MiscServicesResource],
    ) -> List[MiscServicesResource]:
        """
        Executes the Impact Framework (IF) model to estimate impact for misc resources.
        """
        # Divide into chunks
        chunks = [
            misc_services_resources[x: x + app_config.impact_framework.chunk_size_misc_services]
            for x in range(0, len(misc_services_resources), app_config.impact_framework.chunk_size_misc_services)
        ]

        def compute_metrics_for_chunk(chunk, index):
            self.run_if(chunk, file_id=index)
            self.parse_if_output(chunk, file_id=index)

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [
                executor.submit(compute_metrics_for_chunk, chunk, i)
                for i, chunk in enumerate(chunks)
            ]
            concurrent.futures.wait(futures)

        return misc_services_resources

    def get_models_info(self, data, provider: str = ""):
        """
        Load misc_services-specific models
        """
        super().get_models_info(data, provider)

        if "misc_services-model" in data["hardware_models"]:
            data["hardware_models"][
                "misc_services-model"
            ] = MiscServicesModel().__dict__

    @staticmethod
    def get_resource_inputs(
        misc_services_resource: MiscServicesResource,
        model: ModelUtilities = MiscServicesModel,
        fallback_duration: int = DAILY_SECONDS,
    ):
        """
        Get Misc Services model specific inputs
        """
        return IFService._build_resource_inputs(
            misc_services_resource,
            [model],
            fallback_duration,
        )
