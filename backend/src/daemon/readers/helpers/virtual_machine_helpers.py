"""
This module contains helper functions for the daemon, including VM creation and logging of missing regions.
"""

import re

from backend.src.core.yaml_config_loader import app_config
from backend.src.schemas.virtual_machine import VirtualMachine
from backend.src.utils.helpers import (
    get_ci_for_region,
    str_to_float,
    get_row_data,
)
from backend.src.common.constants import (
    SOURCE_PROVIDER,
    SOURCE_RESOURCE_NAME,
    SOURCE_REGION,
    SOURCE_COST,
    SOURCE_VM_SIZE,
    SOURCE_VM_NB_VCPUS,
    UNKNOWN,
)


# Matches Azure VM sizes like Standard_D32as_v5 or Standard_B2ms and captures
# the vCPU count immediately following the family letters.
_VM_SIZE_VCPU_RE = re.compile(r"(?i)standard_[a-z]+(\d+)")


def parse_vcpu_count_from_azure_vm_size(vm_size: str) -> int | None:
    """
    Extract the vCPU count from an Azure VM size name
    (e.g. Standard_D32as_v5 -> 32, Standard_E4s_v3 -> 4).

    Returns None when vm_size is empty or does not match the standard pattern.
    Constrained-core variants (e.g. Standard_E32-8s_v3) are not handled separately.
    """
    if not vm_size:
        return None
    m = _VM_SIZE_VCPU_RE.match(vm_size)
    if m:
        return int(m.group(1))
    return None


def _parse_vcpu_count_from_row(row: dict[str, str]) -> int | None:
    """Parse VmNbCpus from input CSV row; returns None if absent or non-numeric."""
    raw = get_row_data(row, SOURCE_VM_NB_VCPUS, "")
    if not raw:
        return None
    try:
        return int(float(raw))
    except (ValueError, TypeError):
        return None


def create_vm(row: dict[str, str], vm_id: str) -> VirtualMachine:
    """
    Creates a new VirtualMachine instance based on the provided row data.
    """
    region = get_row_data(row, SOURCE_REGION, UNKNOWN)
    provider = get_row_data(row, SOURCE_PROVIDER, UNKNOWN)
    provider_config = app_config.provider_configs.get(provider)
    return VirtualMachine(
        id=vm_id,
        name=get_row_data(row, SOURCE_RESOURCE_NAME, ""),
        provider=provider,
        region=region,
        vm_size=get_row_data(row, SOURCE_VM_SIZE, UNKNOWN),
        vcpu_count=_parse_vcpu_count_from_row(row),
        # Vnext: carbon_intensity should be a time_series, populated each time a VM datapoint is found 
        carbon_intensity=get_ci_for_region(region),
        pue=(
            provider_config.get_pue()
            if provider_config
            else app_config.carbon_values_config.default_pue
        ),
    )
