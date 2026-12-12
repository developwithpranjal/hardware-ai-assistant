
import math
import re


def to_number(value):

    try:
        if value is None:
            return None

        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


def parse_capacity_gib(value):

    number = to_number(value)

    if number is not None:
        return round(number, 2) if number > 0 else None

    if not isinstance(value, str):
        return None

    match = re.search(
        r"(\d+(?:\.\d+)?)\s*(KB|MB|GB|TB|KIB|MIB|GIB|TIB)\b",
        value.strip(),
        re.IGNORECASE
    )

    if not match:
        return None

    amount = float(match.group(1))
    unit = match.group(2).upper()

    divisors = {
        "KB": 1024 ** 2,
        "KIB": 1024 ** 2,
        "MB": 1024,
        "MIB": 1024,
        "GB": 1,
        "GIB": 1,
        "TB": 1 / 1024,
        "TIB": 1 / 1024
    }

    result = amount / divisors[unit]

    return round(result, 2) if result > 0 else None


def build_ram_upgrade_assessment(configuration):
    """Create a cautious RAM upgrade assessment from hardware evidence."""

    if not isinstance(configuration, dict):

        return {
            "status": "invalid_data",
            "message": "RAM configuration data is invalid.",
            "upgrade_compatibility_verified": False
        }

    if configuration.get("error"):

        return {
            "status": "inspection_failed",
            "message": configuration.get("error"),
            "upgrade_compatibility_verified": False
        }

    modules = configuration.get("installed_modules", [])

    if not isinstance(modules, list):
        modules = []

    installed_modules = [
        module
        for module in modules
        if isinstance(module, dict)
    ]

    reported_count = configuration.get(
        "installed_module_count"
    )

    if reported_count is None:
        installed_count = len(installed_modules)
    else:
        try:
            installed_count = int(reported_count)
        except (TypeError, ValueError):
            installed_count = None

    if installed_count is not None and installed_count < 0:
        installed_count = None

    module_capacities = []

    for module in installed_modules:

        capacity = parse_capacity_gib(
            module.get("capacity_gib")
            if module.get("capacity_gib") is not None
            else module.get("capacity_reported")
        )

        if capacity is not None:
            module_capacities.append(capacity)

    installed_total = parse_capacity_gib(
        configuration.get("installed_ram_gib")
    )

    if installed_total is None:

        if (
            installed_modules
            and len(module_capacities) == len(installed_modules)
        ):
            installed_total = round(
                sum(module_capacities), 2
            )

    if installed_total is None and installed_count == 0:
        installed_total = 0.0

    maximum_capacity = parse_capacity_gib(
        configuration.get(
            "firmware_reported_max_capacity_gib"
        )
    )

    slot_count_raw = configuration.get(
        "firmware_reported_memory_devices"
    )

    try:

        slot_count = (
            int(slot_count_raw)
            if slot_count_raw is not None
            else None
        )

        if slot_count is not None and slot_count < 0:
            slot_count = None

    except (TypeError, ValueError):
        slot_count = None

    warnings = []
    evidence = []

    if installed_count is not None:

        evidence.append({
            "metric": "Installed memory modules",
            "value": installed_count
        })

    if installed_total is not None:

        evidence.append({
            "metric": "Installed RAM",
            "value_gib": installed_total
        })

    if slot_count is not None:

        evidence.append({
            "metric": "Firmware-reported memory devices",
            "value": slot_count
        })

    if maximum_capacity is not None:

        evidence.append({
            "metric": "Firmware-reported maximum capacity",
            "value_gib": maximum_capacity
        })

    unoccupied_devices = None

    if (
        installed_count is not None
        and slot_count is not None
    ):

        if installed_count <= slot_count:

            unoccupied_devices = slot_count - installed_count

        else:

            warnings.append(
                "Reported installed module count exceeds the "
                "firmware-reported memory device count."
            )

    additional_capacity = None

    if (
        installed_total is not None
        and maximum_capacity is not None
    ):

        if maximum_capacity >= installed_total:

            additional_capacity = round(
                maximum_capacity - installed_total, 2
            )

        else:

            warnings.append(
                "Reported maximum capacity is lower than "
                "installed RAM. Firmware data may be inconsistent."
            )

    if (
        installed_count is not None
        and slot_count is not None
        and maximum_capacity is not None
        and installed_total is not None
    ):

        status = "firmware_data_available"

    elif (
        installed_count is not None
        or installed_total is not None
        or slot_count is not None
        or maximum_capacity is not None
    ):

        status = "partial_data"

    else:

        status = "insufficient_data"

    if unoccupied_devices is not None:

        if unoccupied_devices > 0:

            upgrade_scenario = (
                f"Firmware reports {unoccupied_devices} "
                "unoccupied memory device entries."
            )

        else:

            upgrade_scenario = (
                "Firmware reports all its memory device entries "
                "as occupied. Increasing capacity may require "
                "replacing existing modules."
            )

    else:

        upgrade_scenario = (
            "The available information is insufficient to "
            "determine whether an unoccupied memory device exists."
        )

    if additional_capacity is not None:

        if additional_capacity > 0:

            capacity_summary = (
                f"Firmware reports {additional_capacity} GiB "
                "of theoretical capacity headroom."
            )

        else:

            capacity_summary = (
                "Installed RAM equals the firmware-reported "
                "maximum capacity."
            )

    else:

        capacity_summary = (
            "Maximum upgrade headroom could not be established."
        )

    if installed_modules:

        module_details = []

        for module in installed_modules:

            module_details.append({
                "location": module.get("location"),
                "capacity_gib": parse_capacity_gib(
                    module.get("capacity_gib")
                    if module.get("capacity_gib") is not None
                    else module.get("capacity_reported")
                ),
                "speed_mhz": module.get("speed_mhz"),
                "reported_speed": module.get("speed"),
                "memory_type": module.get("memory_type"),
                "form_factor": module.get("form_factor"),
                "manufacturer": module.get("manufacturer")
            })

    else:

        module_details = []

    warnings.extend([
        "Firmware-reported memory devices are not guaranteed "
        "to represent physically accessible RAM slots.",
        "Firmware-reported maximum capacity does not guarantee "
        "that a specific module or configuration is supported.",
        "CPU memory-controller limits, motherboard design, BIOS, "
        "soldered memory and module compatibility have not been verified.",
        "Consult the manufacturer's service documentation before "
        "purchasing or installing RAM."
    ])

    return {
        "application": "Hardware AI Assistant",
        "status": status,
        "installed_module_count": installed_count,
        "installed_ram_gib": installed_total,
        "firmware_reported_memory_devices": slot_count,
        "firmware_reported_unoccupied_devices": unoccupied_devices,
        "firmware_reported_max_capacity_gib": maximum_capacity,
        "firmware_reported_additional_capacity_gib": additional_capacity,
        "upgrade_scenario": upgrade_scenario,
        "capacity_summary": capacity_summary,
        "installed_modules": module_details,
        "evidence": evidence,
        "warnings": warnings,
        "upgrade_compatibility_verified": False,
        "recommendation": (
            "The firmware information can guide further investigation, "
            "but exact upgrade compatibility has not been verified."
        )
    }
