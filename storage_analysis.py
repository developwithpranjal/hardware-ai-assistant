
import math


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


def normalize_bus(value):

    if value is None:
        return None

    bus = str(value).strip().lower()

    if bus in ("17", "nvme"):
        return "NVMe"

    if bus in ("11", "sata"):
        return "SATA"

    if bus in ("8", "raid"):
        return "RAID"

    if bus in ("sas",):
        return "SAS"

    if bus in ("7", "usb"):
        return "USB"

    return None


def normalize_media(value):

    if value is None:
        return "Unknown"

    media = str(value).strip().lower()

    if media == "ssd":
        return "SSD"

    if media == "hdd":
        return "HDD"

    return "Unknown"


def calculate_capacity(device, windows):

    gib = to_number(device.get("capacity_gib"))

    if gib is not None and gib >= 0:
        return round(gib, 2)

    if windows:

        decimal_gb = to_number(
            device.get("capacity_gb_decimal")
        )

        if decimal_gb is not None and decimal_gb >= 0:
            return round(decimal_gb / 1.073741824, 2)

    size_bytes = to_number(device.get("size"))

    if size_bytes is not None and size_bytes >= 0:
        return round(size_bytes / (1024 ** 3), 2)

    return None


def flatten_block_devices(devices):

    flattened = []

    if not isinstance(devices, list):
        return flattened

    for device in devices:

        if not isinstance(device, dict):
            continue

        if device.get("type") == "disk":
            flattened.append(device)

        children = device.get("children", [])

        if isinstance(children, list):
            flattened.extend(
                flatten_block_devices(children)
            )

    return flattened


def analyze_windows_disk(disk):

    bus = normalize_bus(disk.get("bus_type"))

    media = normalize_media(
        disk.get("media_type")
    )

    capacity = calculate_capacity(
        disk,
        windows=True
    )

    if bus in ("NVMe", "SATA", "SAS", "USB"):
        interface = bus

    elif bus == "RAID":
        interface = "Unknown (RAID abstraction)"

    else:
        interface = "Unknown"

    model = disk.get("model") or "Unknown"

    warnings = []

    if bus == "RAID":

        warnings.append(
            "Windows reports RAID. The underlying SATA or NVMe "
            "interface cannot be conclusively identified."
        )

        if "nvme" in str(model).lower():

            warnings.append(
                "The model name contains NVMe, but the interface "
                "is not confirmed by the reported bus type."
            )

    if disk.get("health_status") is not None:

        warnings.append(
            "Health status is reported by Windows storage APIs; "
            "this is not a complete physical drive health assessment."
        )

    return {
        "model": model,
        "media_type": media,
        "interface": interface,
        "reported_bus_type": disk.get("bus_type"),
        "capacity_gib": capacity,
        "capacity_gb_decimal": disk.get(
            "capacity_gb_decimal"
        ),
        "windows_reported_health": disk.get(
            "health_status"
        ),
        "evidence_source": "Windows Get-PhysicalDisk",
        "warnings": warnings
    }


def analyze_linux_disk(disk):

    bus = normalize_bus(disk.get("tran"))

    rota = disk.get("rota")

    if isinstance(rota, str):

        normalized_rota = rota.strip().lower()

        if normalized_rota in ("0", "false", "no"):
            rota = False

        elif normalized_rota in ("1", "true", "yes"):
            rota = True

        else:
            rota = None

    elif isinstance(rota, int) and rota in (0, 1):
        rota = bool(rota)

    elif isinstance(rota, bool):
        pass

    else:
        rota = None

    warnings = []

    if rota is False:

        media = "Non-rotational (SSD-like)"

        warnings.append(
            "Linux reports a non-rotational device. "
            "This flag alone does not prove flash-media type."
        )

    elif rota is True:

        media = "Rotational (HDD-like)"

        warnings.append(
            "Linux reports a rotational device."
        )

    else:

        media = "Unknown"

        warnings.append(
            "Rotational information is unavailable."
        )

    if bus in ("NVMe", "SATA", "SAS", "USB"):
        interface = bus

    elif bus == "RAID":
        interface = "Unknown (RAID abstraction)"

    else:
        interface = "Not reported"

    if interface == "Not reported":

        warnings.append(
            "The storage transport was not reported by lsblk."
        )

    size = calculate_capacity(
        disk,
        windows=False
    )

    return {
        "model": disk.get("model") or "Unknown",
        "device": disk.get("name"),
        "media_type": media,
        "interface": interface,
        "reported_transport": disk.get("tran"),
        "capacity_gib": size,
        "rotational_flag": rota,
        "evidence_source": "Linux lsblk",
        "warnings": warnings
    }


def analyze_storage(raw_data):
    """Normalize storage information without guessing unknown interfaces."""

    if not isinstance(raw_data, dict):

        return {
            "status": "invalid_data",
            "devices": [],
            "message": "Storage information is invalid."
        }

    if raw_data.get("error"):

        return {
            "status": "inspection_failed",
            "devices": [],
            "message": raw_data.get("error")
        }

    source = raw_data.get("source", "Unknown")

    if "disks" in raw_data:

        raw_disks = raw_data.get("disks")

        if not isinstance(raw_disks, list):
            raw_disks = []

        devices = [
            analyze_windows_disk(disk)
            for disk in raw_disks
            if isinstance(disk, dict)
        ]

    elif "block_devices" in raw_data:

        raw_disks = flatten_block_devices(
            raw_data.get("block_devices")
        )

        devices = [
            analyze_linux_disk(disk)
            for disk in raw_disks
        ]

    else:

        return {
            "status": "insufficient_data",
            "devices": [],
            "message": (
                "No recognized storage information structure was provided."
            )
        }

    if not devices:

        return {
            "status": "insufficient_data",
            "source": source,
            "devices": [],
            "message": "No storage devices could be identified."
        }

    return {
        "application": "Hardware AI Assistant",
        "status": "analysis_completed",
        "source": source,
        "device_count": len(devices),
        "devices": devices,
        "overall_note": (
            "Classifications are based on operating-system-reported "
            "hardware evidence. Unknown interfaces are not inferred."
        )
    }
