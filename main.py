
import os
import sys
import re
import json
import time
import platform
import shutil
import subprocess

from functools import wraps

try:
    from google import genai
    from google.genai import types

    from diagnostics import analyze_performance
    from performance_history import analyze_performance_history

    from history_store import (
        save_samples,
        get_recent_samples
    )

    from ram_upgrade import build_ram_upgrade_assessment
    from storage_analysis import analyze_storage

except ImportError as error:
    print("ERROR: A required package or project file is missing.")
    print("Check requirements.txt and supporting Python files.")
    print("Details:", error)
    sys.exit(1)


APP_NAME = "Hardware AI Assistant"
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

MAX_TOOL_CALLS = 8
MAX_MESSAGE_LENGTH = 3000
MAX_LOG_LENGTH = 2000

SAMPLE_COUNT = 5
SAMPLE_INTERVAL = 2

TOOL_EXECUTION_LOG = []

IS_WINDOWS = platform.system() == "Windows"
IS_LINUX = platform.system() == "Linux"


def detect_wsl():

    if os.getenv("WSL_DISTRO_NAME"):
        return True

    try:
        with open("/proc/version", "r", encoding="utf-8") as file:
            return "microsoft" in file.read().lower()
    except OSError:
        return False


IS_WSL = detect_wsl()


def find_powershell():

    if IS_WINDOWS:
        return (
            shutil.which("powershell.exe")
            or shutil.which("powershell")
            or "powershell.exe"
        )

    if IS_WSL:
        executable = shutil.which("powershell.exe")

        if executable:
            return executable

        possible_path = (
            "/mnt/c/Windows/System32/WindowsPowerShell/"
            "v1.0/powershell.exe"
        )

        if os.path.isfile(possible_path):
            return possible_path

    return None


POWERSHELL = find_powershell()
WINDOWS_HOST_AVAILABLE = bool(POWERSHELL)


def as_list(value):

    if isinstance(value, list):
        return value

    if isinstance(value, dict):
        return [value]

    return []


def to_gib(value):

    try:
        number = float(value)

        if not (0 <= number < float("inf")):
            return None

        return round(number / (1024 ** 3), 2)

    except (TypeError, ValueError):
        return None


def kb_to_gib(value):

    try:
        number = float(value)

        if not (0 <= number < float("inf")):
            return None

        return round(number / (1024 ** 2), 2)

    except (TypeError, ValueError):
        return None


def json_safe(data):

    try:
        return json.dumps(data, default=str)
    except (TypeError, ValueError):
        return str(data)


def trace_tool(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        print(f"\n[TOOL CALL] {function.__name__}")

        started = time.time()

        try:
            result = function(*args, **kwargs)

        except Exception as error:
            result = {
                "error": "Tool execution failed",
                "details": str(error)
            }

        TOOL_EXECUTION_LOG.append({
            "tool": function.__name__,
            "result": result,
            "duration_seconds": round(
                time.time() - started, 3
            )
        })

        output = json_safe(result)

        print("[TOOL RESULT]")
        print(output[:MAX_LOG_LENGTH])

        if len(output) > MAX_LOG_LENGTH:
            print("[Output shortened in terminal log]")

        return result

    return wrapper


ALLOWED_LINUX_COMMANDS = {
    "lscpu": {
        ()
    },
    "lsblk": {
        (
            "-J",
            "-b",
            "-o",
            "NAME,MODEL,SIZE,TYPE,ROTA,TRAN,FSTYPE,MOUNTPOINT"
        )
    },
    "lspci": {
        ()
    },
    "dmidecode": {
        ("--type", "memory")
    },
    "ps": {
        (
            "-eo",
            "pid=,comm=,%cpu=,%mem=",
            "--sort=-%cpu"
        ),
        (
            "-eo",
            "pid=,comm=,%cpu=,%mem=",
            "--sort=-%mem"
        )
    }
}


def run_read_only_command(command, timeout=15):
    """Execute only exact allow-listed Linux inspection commands."""

    if not isinstance(command, (list, tuple)) or not command:
        return {"error": "Invalid command request"}

    if not all(isinstance(arg, str) for arg in command):
        return {"error": "All command arguments must be strings"}

    if not 1 <= len(command) <= 20:
        return {"error": "Invalid command argument count"}

    if command[0] != os.path.basename(command[0]):
        return {"error": "Executable paths are not allowed"}

    executable = command[0]
    arguments = tuple(command[1:])

    allowed = ALLOWED_LINUX_COMMANDS.get(executable)

    if allowed is None or arguments not in allowed:
        
        return {"error": "Command is not allow-listed"}
        

    if any("\x00" in argument for argument in command):
        return {"error": "Invalid null character in command"}

    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or not 0 < timeout <= 30
    ):
        return {"error": "Invalid command timeout"}

    try:

        result = subprocess.run(
            list(command),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
            check=False
        )

        if result.returncode != 0:
            return {
                "error": "Command failed",
                "details": result.stderr.strip()[:500]
            }

        return {"output": result.stdout.strip()}

    except FileNotFoundError:
        return {"error": f"Command unavailable: {executable}"}

    except subprocess.TimeoutExpired:
        return {"error": "Inspection command timed out"}

    except PermissionError:
        return {
            "error": (
                "Permission denied. Required hardware information "
                "is unavailable with current privileges."
            )
        }

    except OSError as error:
        return {"error": str(error)}


def run_powershell_json(script):
    """Run only fixed internal PowerShell hardware inspection scripts."""

    if not POWERSHELL:
        return {"error": "Windows PowerShell is unavailable"}

    safe_script = (
        "$ErrorActionPreference = 'Stop'; "
        "$ProgressPreference = 'SilentlyContinue'; "
        + script
    )

    try:

        result = subprocess.run(
            [
                POWERSHELL,
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                safe_script
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            shell=False,
            check=False
        )

        if result.returncode != 0:
            return {
                "error": "Windows hardware inspection failed",
                "details": result.stderr.strip()[:500]
            }

        output = result.stdout.strip()

        if not output:
            return {"error": "Windows returned no hardware data"}

        try:
            return json.loads(output)
        except json.JSONDecodeError:
            return {"error": "Unable to parse Windows hardware data"}

    except FileNotFoundError:
        return {"error": "PowerShell executable was not found"}

    except subprocess.TimeoutExpired:
        return {"error": "Windows inspection timed out"}

    except PermissionError:
        return {"error": "Windows inspection permission denied"}

    except OSError as error:
        return {"error": str(error)}


def read_sysfs_value(path):

    try:
        with open(path, "r", encoding="utf-8") as file:
            value = file.read().strip()

        return value if value else None

    except OSError:
        return None


def read_linux_cpu_times():

    try:
        with open("/proc/stat", "r", encoding="utf-8") as file:
            values = file.readline().split()[1:]

        numbers = [int(value) for value in values]

        total = sum(numbers)
        idle = numbers[3] + (
            numbers[4] if len(numbers) > 4 else 0
        )

        return total, idle

    except (OSError, ValueError, IndexError):
        return None


def parse_linux_processes(result):

    processes = []

    if "output" not in result:
        return processes

    for line in result["output"].splitlines()[:5]:

        parts = line.split(None, 3)

        if len(parts) == 4:
            processes.append({
                "pid": parts[0],
                "name": parts[1],
                "cpu_percent": parts[2],
                "memory_percent": parts[3]
            })

    return processes


def parse_dmi_fields(block):

    fields = {}

    for line in block.splitlines():

        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()

    return fields


def get_dmi_records(output, record_type):

    pattern = (
        r"(?ms)^Handle\s+0x[0-9A-Fa-f]+,\s*"
        rf"DMI type {record_type},.*?\n"
        r"(.*?)(?=^Handle\s+0x|\Z)"
    )

    return [
        match.group(1)
        for match in re.finditer(pattern, output)
    ]


def parse_dmi_capacity(value):

    if not value:
        return None

    match = re.search(
        r"(\d+(?:\.\d+)?)\s*(KB|MB|GB|TB)\b",
        value,
        re.IGNORECASE
    )

    if not match:
        return None

    amount = float(match.group(1))
    unit = match.group(2).upper()

    factors = {
        "KB": 1 / (1024 ** 2),
        "MB": 1 / 1024,
        "GB": 1,
        "TB": 1024
    }

    return round(amount * factors[unit], 2)


@trace_tool
def get_system_info():
    """Inspect system manufacturer, model and operating system."""

    if WINDOWS_HOST_AVAILABLE:

        data = run_powershell_json(
            "Get-CimInstance Win32_ComputerSystem | "
            "Select-Object Manufacturer, Model, TotalPhysicalMemory | "
            "ConvertTo-Json -Compress"
        )

        if isinstance(data, dict) and "error" not in data:
            return {
                "manufacturer": data.get("Manufacturer"),
                "model": data.get("Model"),
                "physical_memory_gib": to_gib(
                    data.get("TotalPhysicalMemory")
                ),
                "operating_system": platform.platform(),
                "source": "Windows WMI/CIM"
            }

        if IS_WINDOWS:
            return data

    return {
        "manufacturer": read_sysfs_value(
            "/sys/class/dmi/id/sys_vendor"
        ),
        "model": read_sysfs_value(
            "/sys/class/dmi/id/product_name"
        ),
        "product_version": read_sysfs_value(
            "/sys/class/dmi/id/product_version"
        ),
        "operating_system": platform.platform(),
        "source": "Linux DMI/sysfs",
        "note": "WSL2 may not expose physical DMI information."
    }


@trace_tool
def get_cpu_info():
    """Inspect CPU model, architecture and processor counts."""

    if WINDOWS_HOST_AVAILABLE:

        data = run_powershell_json(
            "Get-CimInstance Win32_Processor | "
            "Select-Object Name, NumberOfCores, "
            "NumberOfLogicalProcessors, MaxClockSpeed | "
            "ConvertTo-Json -Compress"
        )

        if not (isinstance(data, dict) and "error" in data):
            return {
                "processors": as_list(data),
                "source": "Windows WMI/CIM"
            }

        if IS_WINDOWS:
            return data

    result = run_read_only_command(["lscpu"])

    if "output" not in result:
        return result

    cpu_data = {}

    for line in result["output"].splitlines():

        if ":" in line:
            key, value = line.split(":", 1)
            cpu_data[key.strip()] = value.strip()

    return {
        "processor": cpu_data.get("Model name", "Unknown"),
        "architecture": cpu_data.get("Architecture", "Unknown"),
        "logical_processors": cpu_data.get("CPU(s)", "Unknown"),
        "cores_per_socket": cpu_data.get(
            "Core(s) per socket", "Unknown"
        ),
        "threads_per_core": cpu_data.get(
            "Thread(s) per core", "Unknown"
        ),
        "source": "Linux lscpu",
        "note": "WSL2 may expose virtualized CPU information."
    }


@trace_tool
def get_ram_info():
    """Inspect total, used and available memory."""

    if WINDOWS_HOST_AVAILABLE:

        data = run_powershell_json(
            "Get-CimInstance Win32_OperatingSystem | "
            "Select-Object TotalVisibleMemorySize, FreePhysicalMemory | "
            "ConvertTo-Json -Compress"
        )

        if isinstance(data, dict) and "error" not in data:

            total = data.get("TotalVisibleMemorySize")
            free = data.get("FreePhysicalMemory")

            total_gib = kb_to_gib(total)
            available_gib = kb_to_gib(free)

            if total_gib is not None and available_gib is not None:
                return {
                    "total_memory_gib": total_gib,
                    "available_memory_gib": available_gib,
                    "used_memory_gib": round(
                        total_gib - available_gib, 2
                    ),
                    "source": "Windows WMI/CIM"
                }

            return {"error": "Invalid Windows memory values"}

        if IS_WINDOWS:
            return data

    try:

        memory = {}

        with open("/proc/meminfo", "r", encoding="utf-8") as file:

            for line in file:

                key, value = line.split(":", 1)

                if key in ("MemTotal", "MemAvailable"):
                    memory[key] = int(value.strip().split()[0])

        if (
            memory.get("MemTotal", 0) <= 0
            or "MemAvailable" not in memory
        ):
            return {"error": "Incomplete RAM information"}

        total = memory["MemTotal"] / (1024 ** 2)
        available = memory["MemAvailable"] / (1024 ** 2)

        return {
            "total_memory_gib": round(total, 2),
            "available_memory_gib": round(available, 2),
            "used_memory_gib": round(total - available, 2),
            "source": "Linux /proc/meminfo",
            "note": (
                "In WSL2, these values describe the Linux environment, "
                "not necessarily all physical Windows RAM."
            )
        }

    except (OSError, ValueError) as error:
        return {"error": str(error)}


@trace_tool
def get_memory_configuration():
    """Inspect physical RAM modules and firmware-reported array capacity."""

    if WINDOWS_HOST_AVAILABLE:

        script = """
        $modules = @(
            Get-CimInstance Win32_PhysicalMemory |
            Select-Object DeviceLocator, Capacity, Speed,
            Manufacturer, PartNumber, FormFactor, SMBIOSMemoryType
        )

        $arrays = @(
            Get-CimInstance Win32_PhysicalMemoryArray |
            Select-Object MemoryDevices, MaxCapacity
        )

        [PSCustomObject]@{
            modules = $modules
            arrays = $arrays
        } | ConvertTo-Json -Depth 6 -Compress
        """

        data = run_powershell_json(script)

        if isinstance(data, dict) and "error" not in data:

            form_factors = {
                8: "DIMM",
                12: "SO-DIMM"
            }

            memory_types = {
                24: "DDR3",
                26: "DDR4",
                34: "DDR5"
            }

            modules = []

            for module in as_list(data.get("modules")):

                capacity = to_gib(module.get("Capacity"))

                if capacity is None or capacity <= 0:
                    continue

                modules.append({
                    "location": module.get("DeviceLocator"),
                    "capacity_gib": capacity,
                    "speed_mhz": module.get("Speed"),
                    "manufacturer": module.get("Manufacturer"),
                    "part_number": module.get("PartNumber"),
                    "form_factor": form_factors.get(
                        module.get("FormFactor"), "Unknown"
                    ),
                    "memory_type": memory_types.get(
                        module.get("SMBIOSMemoryType"), "Unknown"
                    )
                })

            arrays = as_list(data.get("arrays"))
            array = arrays[0] if arrays else {}

            try:
                device_count = int(array["MemoryDevices"])
            except (KeyError, TypeError, ValueError):
                device_count = None

            return {
                "installed_modules": modules,
                "installed_module_count": len(modules),
                "installed_ram_gib": round(
                    sum(item["capacity_gib"] for item in modules), 2
                ),
                "firmware_reported_memory_devices": device_count,
                "firmware_reported_max_capacity_gib": kb_to_gib(
                    array.get("MaxCapacity")
                ),
                "upgrade_compatibility_verified": False,
                "source": "Windows WMI/CIM",
                "note": (
                    "Firmware device count and maximum capacity "
                    "do not guarantee physical slot accessibility "
                    "or upgrade compatibility."
                )
            }

        if IS_WINDOWS:
            return data

    if IS_WSL:
        return {
            "status": "not_available_in_wsl",
            "source": "WSL2",
            "installed_modules": [],
            "upgrade_compatibility_verified": False,
            "message": (
                "WSL2 does not expose physical SMBIOS/DMI memory "
                "information through its Linux environment."
            ),
            "recommendation": (
                "Use Windows WMI or inspect the machine from native Linux."
            )
        }

    result = run_read_only_command([
        "dmidecode",
        "--type",
        "memory"
    ])

    if "output" not in result:
        return {
            "error": "Physical memory information unavailable",
            "details": result.get("details"),
            "note": (
                "dmidecode may require root permissions. "
                "Automatic elevation is not performed."
            )
        }

    output = result["output"]

    array_records = get_dmi_records(output, 16)
    module_records = get_dmi_records(output, 17)

    array_fields = (
        parse_dmi_fields(array_records[0])
        if array_records else {}
    )

    modules = []

    for block in module_records:

        fields = parse_dmi_fields(block)

        size = fields.get("Size", "")

        if (
            not size
            or "No Module Installed" in size
            or size.lower() in ("unknown", "not installed")
        ):
            continue

        modules.append({
            "location": fields.get("Locator"),
            "capacity_reported": size,
            "speed": fields.get("Speed"),
            "manufacturer": fields.get("Manufacturer"),
            "part_number": fields.get("Part Number"),
            "memory_type": fields.get("Type"),
            "form_factor": fields.get("Form Factor")
        })

    try:
        device_count = int(
            array_fields.get("Number Of Devices")
        )
    except (TypeError, ValueError):
        device_count = None

    installed_capacity = sum(
        (
            parse_dmi_capacity(module.get("capacity_reported"))
            or 0
        )
        for module in modules
    )

    return {
        "installed_modules": modules,
        "installed_module_count": len(modules),
        "installed_ram_gib": (
            round(installed_capacity, 2)
            if modules else None
        ),
        "firmware_reported_memory_devices": device_count,
        "firmware_reported_max_capacity_gib": parse_dmi_capacity(
            array_fields.get("Maximum Capacity")
        ),
        "source": "Linux dmidecode",
        "upgrade_compatibility_verified": False,
        "note": (
            "Firmware-reported memory information is not proof "
            "of actual motherboard upgrade compatibility."
        )
    }


@trace_tool
def get_ram_upgrade_assessment():
    """Assess RAM upgrade possibilities using reported hardware evidence."""

    configuration = get_memory_configuration()

    assessment = build_ram_upgrade_assessment(
        configuration
    )

    return {
        "memory_configuration": configuration,
        "upgrade_assessment": assessment
    }


@trace_tool
def get_storage_info():
    """Inspect physical storage devices and reported bus information."""

    if WINDOWS_HOST_AVAILABLE:

        script = """
        Get-PhysicalDisk |
        Select-Object FriendlyName, MediaType, BusType, Size, HealthStatus |
        ConvertTo-Json -Depth 5 -Compress
        """

        data = run_powershell_json(script)

        if isinstance(data, dict) and "error" not in data:

            disks = []

            for disk in as_list(data):

                size = disk.get("Size")

                try:
                    decimal_capacity = (
                        round(float(size) / 1_000_000_000, 2)
                        if size is not None else None
                    )
                except (TypeError, ValueError):
                    decimal_capacity = None

                disks.append({
                    "model": disk.get("FriendlyName"),
                    "media_type": disk.get("MediaType"),
                    "bus_type": str(
                        disk.get("BusType", "Unknown")
                    ),
                    "capacity_gib": to_gib(size),
                    "capacity_gb_decimal": decimal_capacity,
                    "health_status": disk.get("HealthStatus")
                })

            return {
                "disks": disks,
                "source": "Windows Get-PhysicalDisk",
                "note": (
                    "RAID bus reporting does not establish the "
                    "underlying SATA or NVMe interface."
                )
            }

        if IS_WINDOWS:
            return data

    result = run_read_only_command([
        "lsblk",
        "-J",
        "-b",
        "-o",
        "NAME,MODEL,SIZE,TYPE,ROTA,TRAN,FSTYPE,MOUNTPOINT"
    ])

    if "output" not in result:
        return result

    try:
        data = json.loads(result["output"])

        return {
            "block_devices": data.get("blockdevices", []),
            "source": "Linux lsblk",
            "note": (
                "WSL2 may expose virtual disks rather than "
                "physical Windows storage devices."
            )
        }

    except json.JSONDecodeError:
        return {"error": "Unable to parse storage information"}


@trace_tool
def get_storage_compatibility_report():
    """Analyze storage media, interface and capacity using collected evidence."""

    raw_storage = get_storage_info()

    assessment = analyze_storage(raw_storage)

    return {
        "raw_storage_information": raw_storage,
        "storage_assessment": assessment
    }


@trace_tool
def get_gpu_info():
    """Inspect detected graphics adapters."""

    if WINDOWS_HOST_AVAILABLE:

        data = run_powershell_json(
            "Get-CimInstance Win32_VideoController | "
            "Select-Object Name, DriverVersion, VideoProcessor | "
            "ConvertTo-Json -Compress"
        )

        if not (isinstance(data, dict) and "error" in data):
            return {
                "graphics_adapters": as_list(data),
                "source": "Windows WMI/CIM",
                "environment": "Windows host",
                "physical_host_query": True
            }

        if IS_WINDOWS:
            return data

    result = run_read_only_command(["lspci"])

    if "output" not in result:
        return result

    devices = []

    for line in result["output"].splitlines():

        if any(
            term in line.lower()
            for term in (
                "vga",
                "3d controller",
                "display controller"
            )
        ):
            devices.append(line.strip())

    return {
        "graphics_adapters": devices,
        "source": (
            "WSL2 Linux PCI inspection"
            if IS_WSL else "Linux lspci"
        ),
        "environment": "WSL2" if IS_WSL else "Linux",
        "physical_gpu_identity_verified": not IS_WSL,
        "note": (
            "WSL2 may expose a virtualized graphics device "
            "rather than the physical Windows GPU."
            if IS_WSL else
            "PCI device identification may require driver "
            "or vendor-specific verification."
        )
    }


@trace_tool
def get_disk_space_info():
    """Inspect used and available space on local storage volumes."""

    if WINDOWS_HOST_AVAILABLE:

        script = """
        Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" |
        Select-Object DeviceID, VolumeName, Size, FreeSpace |
        ConvertTo-Json -Compress
        """

        data = run_powershell_json(script)

        if not (isinstance(data, dict) and "error" in data):

            volumes = []

            for volume in as_list(data):

                total = volume.get("Size")
                free = volume.get("FreeSpace")

                total_gib = to_gib(total)
                free_gib = to_gib(free)

                if (
                    total_gib is None
                    or free_gib is None
                    or total_gib <= 0
                ):
                    continue

                volumes.append({
                    "drive": volume.get("DeviceID"),
                    "label": volume.get("VolumeName"),
                    "total_gib": total_gib,
                    "used_gib": round(
                        total_gib - free_gib, 2
                    ),
                    "free_gib": free_gib,
                    "free_percent": round(
                        float(free) / float(total) * 100, 2
                    )
                })

            return {
                "volumes": volumes,
                "source": "Windows WMI/CIM"
            }

        if IS_WINDOWS:
            return data

    try:

        usage = shutil.disk_usage("/")

        if usage.total <= 0:
            return {"error": "Invalid filesystem capacity"}

        return {
            "volumes": [{
                "mount_point": "/",
                "total_gib": to_gib(usage.total),
                "used_gib": to_gib(usage.used),
                "free_gib": to_gib(usage.free),
                "free_percent": round(
                    usage.free / usage.total * 100, 2
                )
            }],
            "source": "Linux shutil.disk_usage",
            "note": (
                "In WSL2, this describes the Linux filesystem, "
                "not necessarily the physical Windows drive."
            )
        }

    except OSError as error:
        return {"error": str(error)}


@trace_tool
def get_performance_snapshot():
    """Collect CPU utilization, memory usage and top processes."""

    if WINDOWS_HOST_AVAILABLE:

        script = """
        $cpu = @(
            Get-CimInstance Win32_Processor |
            Select-Object Name, LoadPercentage
        )

        $os = Get-CimInstance Win32_OperatingSystem

        $topMemory = @(
            Get-Process |
            Sort-Object WorkingSet64 -Descending |
            Select-Object -First 5 ProcessName, Id,
            @{Name='Memory_MiB';Expression={
                [math]::Round($_.WorkingSet64 / 1MB, 1)
            }}
        )

        $total = [double]$os.TotalVisibleMemorySize
        $free = [double]$os.FreePhysicalMemory

        $usedPercent = $null

        if ($total -gt 0) {
            $usedPercent = [math]::Round(
                (($total - $free) / $total) * 100, 1
            )
        }

        $loads = @(
            $cpu |
            Where-Object { $null -ne $_.LoadPercentage } |
            ForEach-Object { [double]$_.LoadPercentage }
        )

        $average = $null

        if ($loads.Count -gt 0) {
            $average = [math]::Round(
                ($loads | Measure-Object -Average).Average, 1
            )
        }

        [PSCustomObject]@{
            cpu_load_percent = $average
            cpu_processors = $cpu
            total_memory_gib = [math]::Round($total / 1048576, 2)
            available_memory_gib = [math]::Round($free / 1048576, 2)
            memory_used_percent = $usedPercent
            top_memory_processes = $topMemory
            source = 'Windows WMI/CIM'
            measurement_note = 'Point-in-time OS-reported snapshot.'
        } | ConvertTo-Json -Depth 6 -Compress
        """

        data = run_powershell_json(script)

        if not (isinstance(data, dict) and "error" in data):
            return data

        if IS_WINDOWS:
            return data

    first = read_linux_cpu_times()

    if first is None:
        return {"error": "Unable to read Linux CPU statistics"}

    time.sleep(0.5)

    second = read_linux_cpu_times()

    if second is None:
        return {"error": "Unable to collect second CPU sample"}

    total_delta = second[0] - first[0]
    idle_delta = second[1] - first[1]

    cpu_percent = None

    if total_delta > 0:
        cpu_percent = round(
            100 * (total_delta - idle_delta) / total_delta,
            1
        )

    memory = {}

    try:

        with open("/proc/meminfo", "r", encoding="utf-8") as file:

            for line in file:

                key, value = line.split(":", 1)

                if key in ("MemTotal", "MemAvailable"):
                    memory[key] = int(value.strip().split()[0])

    except (OSError, ValueError):
        return {"error": "Unable to read Linux memory statistics"}

    if (
        memory.get("MemTotal", 0) <= 0
        or "MemAvailable" not in memory
    ):
        return {"error": "Incomplete Linux memory information"}

    total_gib = memory["MemTotal"] / (1024 ** 2)
    available_gib = memory["MemAvailable"] / (1024 ** 2)

    top_cpu = run_read_only_command([
        "ps",
        "-eo",
        "pid=,comm=,%cpu=,%mem=",
        "--sort=-%cpu"
    ])

    top_memory = run_read_only_command([
        "ps",
        "-eo",
        "pid=,comm=,%cpu=,%mem=",
        "--sort=-%mem"
    ])

    return {
        "cpu_load_percent": cpu_percent,
        "total_memory_gib": round(total_gib, 2),
        "available_memory_gib": round(available_gib, 2),
        "memory_used_percent": round(
            ((total_gib - available_gib) / total_gib) * 100,
            1
        ),
        "top_cpu_processes": parse_linux_processes(top_cpu),
        "top_memory_processes": parse_linux_processes(top_memory),
        "source": "Linux /proc and ps",
        "measurement_note": (
            "CPU is sampled over approximately 0.5 seconds. "
            "WSL2 measurements describe the Linux environment."
        )
    }


@trace_tool
def get_diagnostic_report():
    """Generate a CPU, RAM and disk-space diagnostic report."""

    snapshot = get_performance_snapshot()

    if not isinstance(snapshot, dict) or "error" in snapshot:
        return {
            "status": "inspection_failed",
            "performance_snapshot": snapshot,
            "diagnostic_report": analyze_performance(snapshot)
        }

    disk_space = get_disk_space_info()
    snapshot["disk_space"] = disk_space

    report = analyze_performance(snapshot)

    return {
        "performance_snapshot": snapshot,
        "disk_space": disk_space,
        "diagnostic_report": report
    }


@trace_tool
def get_performance_history():
    """Collect and save five performance readings, then analyze them."""

    samples = []

    print(
        f"\nCollecting {SAMPLE_COUNT} performance samples..."
    )

    for index in range(SAMPLE_COUNT):

        snapshot = get_performance_snapshot()

        if isinstance(snapshot, dict):
            snapshot["captured_at_epoch"] = time.time()

        samples.append(snapshot)

        print(
            f"Sample {index + 1}/{SAMPLE_COUNT} collected."
        )

        if index < SAMPLE_COUNT - 1:
            time.sleep(SAMPLE_INTERVAL)

    storage_result = save_samples(samples)

    report = analyze_performance_history(samples)

    report["storage_result"] = storage_result

    report["sampling_configuration"] = {
        "sample_count_requested": SAMPLE_COUNT,
        "interval_seconds_between_samples": SAMPLE_INTERVAL,
        "database_storage": "Local SQLite"
    }

    return report


@trace_tool
def get_historical_performance_report(minutes: int = 30):
    """Analyze saved performance measurements from 1 to 1440 minutes.

    Args:
        minutes: Historical time window in minutes.
    """

    if (
        isinstance(minutes, bool)
        or not isinstance(minutes, int)
        or not 1 <= minutes <= 1440
    ):
        return {
            "status": "invalid_time_window",
            "message": (
                "Choose a time window between 1 and 1440 minutes."
            )
        }

    samples = get_recent_samples(minutes)

    if not samples:
        return {
            "status": "insufficient_history",
            "history_window_minutes": minutes,
            "message": (
                "No saved measurements were found. "
                "Collect performance history first."
            ),
            "background_monitoring_enabled": False
        }

    report = analyze_performance_history(samples)

    report["history_window_minutes"] = minutes
    report["data_source"] = "Local SQLite database"
    report["background_monitoring_enabled"] = False

    report["monitoring_note"] = (
        "Only explicitly collected measurements are included. "
        "Continuous background monitoring is not enabled."
    )

    return report


SYSTEM_INSTRUCTION = """
You are Hardware AI Assistant, a laptop hardware Q&A and diagnostic assistant.

Use registered Python functions for machine-specific hardware information.
Never guess hardware specifications or measurements.

AVAILABLE TOOLS:
- get_system_info
- get_cpu_info
- get_ram_info
- get_memory_configuration
- get_ram_upgrade_assessment
- get_storage_info
- get_storage_compatibility_report
- get_gpu_info
- get_disk_space_info
- get_performance_snapshot
- get_diagnostic_report
- get_performance_history
- get_historical_performance_report

TOOL SELECTION:
1. Select only the tools required for the user's question.
2. Use get_system_info for manufacturer and model.
3. Use get_cpu_info for processor details.
4. Use get_ram_info for current memory usage.
5. Use get_memory_configuration for installed RAM modules and firmware data.
6. Use get_ram_upgrade_assessment for RAM upgrade questions.
7. Use get_storage_info for raw storage information.
8. Use get_storage_compatibility_report for SSD/HDD and NVMe/SATA questions.
9. Use get_gpu_info for GPU questions.
10. Use get_disk_space_info for available disk space.
11. Use get_performance_snapshot for current CPU/RAM utilization.
12. Use get_diagnostic_report for general performance diagnosis.
13. Use get_performance_history to collect and save new readings.
14. Use get_historical_performance_report for historical questions.

FOLLOW-UP QUESTIONS:
1. Maintain relevant conversation context.
2. Understand questions such as "and what about the GPU?"
3. Do not ask the user to repeat known information.
4. Collect new evidence when the follow-up requires it.

LANGUAGE:
1. Always respond in English by default.
2. Switch language only when explicitly requested.
3. Support Hindi, Hinglish and other requested languages.
4. Continue using the requested language until changed.

ACCURACY:
1. Use actual tool results for hardware claims.
2. Distinguish physical Windows hardware from virtualized WSL hardware.
3. Distinguish installed RAM from available RAM.
4. Distinguish decimal GB from binary GiB.
5. Firmware device count does not guarantee accessible physical slots.
6. Firmware maximum capacity does not guarantee upgrade compatibility.
7. Never recommend specific RAM modules without sufficient compatibility evidence.
8. Never infer NVMe solely from a model name.
9. Treat RAID bus reporting as inconclusive about the underlying interface.
10. Treat OS-reported disk health as a reported status, not a complete drive health guarantee.
11. Say when information is unavailable.

DIAGNOSTICS:
1. Treat performance readings as point-in-time measurements.
2. Distinguish temporary spikes from sustained resource pressure.
3. Explain the evidence behind every finding.
4. Treat findings as possible causes, not confirmed root causes.
5. Do not invent temperature, benchmark or disk-health results.
6. Explain relevant measurement limitations.

HISTORICAL ANALYSIS:
1. Use stored SQLite measurements for historical questions.
2. Use only measurements actually present in the database.
3. Never claim background monitoring is active.
4. Explain when historical measurements are insufficient.

SAFETY:
1. Only call registered hardware inspection tools.
2. Never generate or execute arbitrary shell commands.
3. Never modify or delete system settings or files.
4. Never request administrator elevation automatically.
5. Explain permission and missing-utility limitations.

PRIVACY:
1. Hardware inspection runs on the user's computer.
2. Selected hardware results and relevant conversation content are sent to Google's Gemini API when cloud AI is used.
3. Performance history is stored locally in SQLite.
4. Performance samples store selected numeric metrics, timestamps and source information.
5. Performance snapshots can include process names and IDs; these may be sent to Gemini when relevant.
6. Never reveal API keys or passwords.

CONVERSATION:
1. Give clear and practical answers.
2. Explain technical concepts simply when requested.
3. Never pretend an unavailable tool succeeded.
4. Never guarantee compatibility without adequate evidence.
"""


TOOLS = [
    get_system_info,
    get_cpu_info,
    get_ram_info,
    get_memory_configuration,
    get_ram_upgrade_assessment,
    get_storage_info,
    get_storage_compatibility_report,
    get_gpu_info,
    get_disk_space_info,
    get_performance_snapshot,
    get_diagnostic_report,
    get_performance_history,
    get_historical_performance_report
]


def create_chat(client):

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=TOOLS,
        temperature=0.2,
        automatic_function_calling=(
            types.AutomaticFunctionCallingConfig(
                maximum_remote_calls=MAX_TOOL_CALLS
            )
        )
    )

    return client.chats.create(
        model=MODEL_NAME,
        config=config
    )


def classify_api_error(error):

    message = str(error).lower()
    status_code = getattr(error, "code", None)

    if (
        status_code == 429
        or "429" in message
        or "resource_exhausted" in message
    ):
        return (
            "Gemini API quota or rate limit reached. "
            "Check your Google AI Studio usage and limits."
        )

    if (
        status_code == 503
        or "503" in message
        or "service unavailable" in message
    ):
        return "Gemini is temporarily unavailable. Try again later."

    if (
        status_code in (401, 403)
        or "unauthenticated" in message
    ):
        return "Authentication failed. Check your Gemini API key."

    if status_code == 404 or "404" in message:
        return (
            "The configured Gemini model is unavailable. "
            "Check GEMINI_MODEL."
        )

    return (
        "The AI request failed. Check API configuration "
        "and internet connectivity."
    )


def print_help():

    print("\nAVAILABLE COMMANDS")
    print("  /help           Show available commands")
    print("  /status         Show environment information")
    print("  /privacy        Explain data handling")
    print("  /reset          Reset the conversation")
    print("  /collect        Collect and save performance history")
    print("  /history        Show saved performance history")
    print("  /diagnose       Run hardware diagnostics")
    print("  /ram-upgrade    Assess RAM upgrade possibilities")
    print("  /storage        Assess storage compatibility")
    print("  exit            Quit the application")

    print("\nEXAMPLE QUESTIONS")
    print("  What is my laptop model?")
    print("  How much physical RAM do I have?")
    print("  How many RAM modules are installed?")
    print("  Can I upgrade my RAM to 16 GB?")
    print("  Is my storage an SSD or HDD?")
    print("  Is my SSD NVMe or SATA?")
    print("  Which GPU do I have?")
    print("  Why is my laptop running slowly?")
    print("  How has my RAM usage changed over time?")
    print("  Explain my hardware report in Hinglish.")


def print_privacy_information():

    print("\nPRIVACY INFORMATION")

    print(
        "\n1. Hardware inspection commands execute locally "
        "on your computer."
    )

    print(
        "\n2. When Gemini is enabled, relevant conversation "
        "content and selected hardware results are sent "
        "to Google's Gemini API."
    )

    print(
        "\n3. Performance history is stored locally in SQLite."
    )

    print(
        "\n4. The history database stores selected numeric "
        "metrics, timestamps and source information."
    )

    print(
        "\n5. Performance snapshots may include process names "
        "and IDs. These can be sent to Gemini when relevant."
    )

    print("\n6. Continuous background monitoring is not enabled.")

    print(
        "\n7. No local LLM is bundled in this version. "
        "Natural-language AI answers require Gemini."
    )

    print(
        "\n8. Local inspection commands remain available "
        "without Gemini API access."
    )


def print_json_report(title, report):

    print("\n" + "=" * 55)
    print(title)
    print("=" * 55)

    print(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
            default=str
        )
    )

    print("=" * 55)


def run_local_command(user_input):

    if user_input == "/diagnose":

        TOOL_EXECUTION_LOG.clear()

        result = get_diagnostic_report()

        print_json_report(
            "LOCAL DIAGNOSTIC REPORT",
            result
        )

        return True

    if user_input == "/collect":

        TOOL_EXECUTION_LOG.clear()

        result = get_performance_history()

        print_json_report(
            "PERFORMANCE HISTORY",
            result
        )

        return True

    if user_input == "/history":

        result = get_historical_performance_report(30)

        print_json_report(
            "HISTORICAL PERFORMANCE REPORT",
            result
        )

        return True

    if user_input == "/ram-upgrade":

        result = get_ram_upgrade_assessment()

        print_json_report(
            "RAM UPGRADE ASSESSMENT",
            result
        )

        return True

    if user_input == "/storage":

        result = get_storage_compatibility_report()

        print_json_report(
            "STORAGE COMPATIBILITY REPORT",
            result
        )

        return True

    return False


def show_local_fallback():

    if not TOOL_EXECUTION_LOG:
        print("\nNo hardware tool results were collected.")
        return

    print("\nLOCAL HARDWARE EVIDENCE")

    for item in TOOL_EXECUTION_LOG:

        print(f"\nTool: {item['tool']}")

        print(
            json.dumps(
                item["result"],
                indent=2,
                ensure_ascii=False,
                default=str
            )[:4000]
        )

    print("\nGemini could not generate the final explanation.")
    print("Collected evidence is shown above.")


def main():

    print("=" * 60)
    print("              HARDWARE AI ASSISTANT")
    print("=" * 60)

    print(f"\nApplication: {APP_NAME}")
    print(f"Model: {MODEL_NAME}")
    print(f"Operating system: {platform.system()}")
    print(f"Python version: {platform.python_version()}")
    print(f"WSL detected: {'Yes' if IS_WSL else 'No'}")

    print(
        "Windows host access: "
        + ("Available" if WINDOWS_HOST_AVAILABLE else "Unavailable")
    )

    api_key = os.getenv("GEMINI_API_KEY")

    client = None
    chat = None

    if api_key:

        try:
            client = genai.Client(api_key=api_key)
            chat = create_chat(client)
            print("\nGemini AI: Connected")

        except Exception as error:

            print("\nGemini initialization failed.")
            print(classify_api_error(error))

            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass

            client = None
            chat = None

            print("Starting in local-only mode.")

    else:

        print("\nGemini API key not configured.")
        print("Starting in local-only mode.")

    print("\nAssistant ready.")
    print("Default language: English")
    print("Type /help for commands.")
    print("Type /privacy for data-handling information.")
    print("=" * 60)

    try:

        while True:

            try:
                user_input = input("\nYou: ").strip()

            except (KeyboardInterrupt, EOFError):
                print("\nAI: Goodbye!")
                break

            if not user_input:
                continue

            if user_input.lower() in ("exit", "quit", "bye"):
                print("\nAI: Goodbye!")
                break

            if len(user_input) > MAX_MESSAGE_LENGTH:
                print(
                    f"\nAI: Please keep your question below "
                    f"{MAX_MESSAGE_LENGTH} characters."
                )
                continue

            if user_input == "/help":
                print_help()
                continue

            if user_input == "/privacy":
                print_privacy_information()
                continue

            if user_input == "/status":

                print("\nAPPLICATION STATUS")
                print("Application:", APP_NAME)
                print("OS:", platform.platform())
                print("Python:", platform.python_version())
                print("WSL:", IS_WSL)
                print("Windows host access:", WINDOWS_HOST_AVAILABLE)
                print("Gemini connected:", chat is not None)
                print("Gemini model:", MODEL_NAME)
                print("Registered tools:", len(TOOLS))
                print("History storage: Local SQLite")
                print("Background monitoring: Disabled")

                continue

            if user_input == "/reset":

                if client is None:
                    print(
                        "\nAI: Gemini is unavailable in local-only mode."
                    )
                    continue

                try:
                    chat = create_chat(client)
                    print("\nAI: Conversation reset successfully.")

                except Exception as error:
                    print("\nAI:", classify_api_error(error))

                continue

            if run_local_command(user_input):
                continue

            if chat is None:
                print(
                    "\nAI: Natural-language AI responses require "
                    "Gemini API access. Configure GEMINI_API_KEY "
                    "to enable cloud AI."
                )

                print(
                    "Local commands remain available: "
                    "/diagnose, /collect, /history, "
                    "/ram-upgrade and /storage."
                )

                continue

            TOOL_EXECUTION_LOG.clear()

            try:

                response = chat.send_message(user_input)
                answer = response.text

                if answer:
                    print("\nAI:", answer)

                else:
                    print("\nAI: No text response was returned.")

                    if TOOL_EXECUTION_LOG:
                        show_local_fallback()

            except Exception as error:

                print("\nAI:", classify_api_error(error))

                if TOOL_EXECUTION_LOG:
                    show_local_fallback()
                else:
                    print("No hardware inspection was completed.")
                    print("Details:", str(error)[:400])

    finally:

        if client is not None:

            try:
                client.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()

