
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
    print("ERROR: Required package or project file is missing.")
    print("Check requirements.txt and supporting Python files.")
    print("Details:", error)
    sys.exit(1)


APP_NAME = "Hardware AI Assistant"

MODEL_NAME = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.8-flash"
)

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


def json_safe(data):

    try:
        return json.dumps(data, default=str)

    except (TypeError, ValueError):
        return str(data)


def as_list(value):

    if isinstance(value, list):
        return value

    if isinstance(value, dict):

        if "error" in value:
            return []

        return [value]

    return []


def to_gib(value):

    try:
        return round(float(value) / (1024 ** 3), 2)

    except (TypeError, ValueError):
        return None


def kb_to_gib(value):

    try:
        return round(float(value) / (1024 ** 2), 2)

    except (TypeError, ValueError):
        return None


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


def run_read_only_command(command, timeout=15):

    try:

        result = subprocess.run(
            command,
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

        return {
            "output": result.stdout.strip()
        }

    except FileNotFoundError:

        return {
            "error": f"Command unavailable: {command[0]}"
        }

    except subprocess.TimeoutExpired:

        return {
            "error": "Inspection command timed out"
        }

    except OSError as error:

        return {
            "error": str(error)
        }


def run_powershell_json(script):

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

    except OSError as error:

        return {"error": str(error)}


@trace_tool
def get_system_info():
    """Get the computer manufacturer, model and operating system."""

    if WINDOWS_HOST_AVAILABLE:

        data = run_powershell_json(
            "Get-CimInstance Win32_ComputerSystem | "
            "Select-Object Manufacturer, Model, TotalPhysicalMemory | "
            "ConvertTo-Json -Compress"
        )

        if isinstance(data, dict) and "error" in data:

            if IS_WINDOWS:
                return data

        elif isinstance(data, dict):

            return {
                "manufacturer": data.get("Manufacturer"),
                "model": data.get("Model"),
                "physical_memory_gib": to_gib(
                    data.get("TotalPhysicalMemory")
                ),
                "operating_system": platform.platform(),
                "source": "Windows WMI/CIM"
            }

    return {
        "manufacturer": "Not available",
        "model": platform.node(),
        "operating_system": platform.platform(),
        "source": "Linux system information"
    }


@trace_tool
def get_cpu_info():
    """Inspect CPU name, architecture, cores and logical processors."""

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
    """Get total, used and available memory."""

    if WINDOWS_HOST_AVAILABLE:

        data = run_powershell_json(
            "Get-CimInstance Win32_OperatingSystem | "
            "Select-Object TotalVisibleMemorySize, FreePhysicalMemory | "
            "ConvertTo-Json -Compress"
        )

        if not (isinstance(data, dict) and "error" in data):

            if isinstance(data, dict):

                total = data.get("TotalVisibleMemorySize")
                free = data.get("FreePhysicalMemory")

                if total is not None and free is not None:

                    total_gib = kb_to_gib(total)
                    available_gib = kb_to_gib(free)

                    return {
                        "total_memory_gib": total_gib,
                        "available_memory_gib": available_gib,
                        "used_memory_gib": round(
                            total_gib - available_gib, 2
                        ),
                        "source": "Windows WMI/CIM"
                    }

        if IS_WINDOWS:
            return data

    try:

        memory = {}

        with open("/proc/meminfo", "r", encoding="utf-8") as file:

            for line in file:

                key, value = line.split(":", 1)

                if key in ["MemTotal", "MemAvailable"]:

                    memory[key] = int(
                        value.strip().split()[0]
                    )

        if (
            "MemTotal" not in memory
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
    """Inspect installed RAM modules and firmware-reported capacity."""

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

        if isinstance(data, dict) and "error" in data:

            if IS_WINDOWS:
                return data

        elif isinstance(data, dict):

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

            return {
                "installed_modules": modules,
                "installed_module_count": len(modules),
                "installed_ram_gib": round(
                    sum(
                        item["capacity_gib"]
                        for item in modules
                    ), 2
                ),
                "firmware_reported_memory_devices": array.get(
                    "MemoryDevices"
                ),
                "firmware_reported_max_capacity_gib": kb_to_gib(
                    array.get("MaxCapacity")
                ),
                "upgrade_compatibility_verified": False,
                "source": "Windows WMI/CIM",
                "note": (
                    "Firmware-reported capacity and device count do not "
                    "guarantee physical upgrade compatibility."
                )
            }
    if IS_WSL and not WINDOWS_HOST_AVAILABLE:

        return {
            "status": "not_available_in_wsl",
            "source": "WSL2",
            "installed_modules": [],
            "upgrade_compatibility_verified": False,
            "message": (
                "WSL2 does not expose physical SMBIOS/DMI "
                "memory information."
            ),
            "recommendation": (
                "Use Windows WMI or inspect the machine "
                "from native Linux."
            )
        }

    if not shutil.which("dmidecode"):

        return {
            "error": "dmidecode is not installed"
        }

    result = run_read_only_command(
        ["dmidecode", "--type", "memory"]
    )

    if "output" not in result:

        return {
            "error": "Physical memory information unavailable",
            "details": result.get("details"),
            "note": (
                "Root permissions may be required. "
                "Automatic elevation is not performed."
            )
        }

    modules = []

    for block in re.split(
        r"\n\s*Memory Device\s*\n",
        result["output"]
    )[1:]:

        fields = {}

        for line in block.splitlines():

            if ":" in line:

                key, value = line.split(":", 1)

                fields[key.strip()] = value.strip()

        size = fields.get("Size", "")

        if not size or "No Module Installed" in size:
            continue

        modules.append({
            "location": fields.get("Locator"),
            "capacity_reported": size,
            "speed": fields.get("Speed"),
            "manufacturer": fields.get("Manufacturer"),
            "part_number": fields.get("Part Number")
        })

    return {
        "installed_modules": modules,
        "installed_module_count": len(modules),
        "source": "Linux dmidecode",
        "upgrade_compatibility_verified": False,
        "note": (
            "Hardware information depends on firmware availability "
            "and permissions."
        )
    }


@trace_tool
def get_ram_upgrade_assessment():
    """Evaluate RAM upgrade possibilities using reported hardware evidence."""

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
    """Inspect storage devices, capacity, media type and reported interface."""

    if WINDOWS_HOST_AVAILABLE:

        script = """
        Get-PhysicalDisk |
        Select-Object FriendlyName, MediaType, BusType, Size, HealthStatus |
        ConvertTo-Json -Depth 5 -Compress
        """

        data = run_powershell_json(script)

        if not (isinstance(data, dict) and "error" in data):

            disks = []

            for disk in as_list(data):

                bus = str(disk.get("BusType", "Unknown"))

                if bus.upper() == "NVME":
                    interface = "NVMe reported"

                elif bus.upper() == "SATA":
                    interface = "SATA reported"

                else:
                    interface = (
                        "Not conclusively identified; "
                        f"Windows reports {bus}"
                    )

                size = disk.get("Size")

                disks.append({
                    "model": disk.get("FriendlyName"),
                    "media_type": disk.get("MediaType"),
                    "bus_type": bus,
                    "interface_assessment": interface,
                    "capacity_gib": to_gib(size),
                    "capacity_gb_decimal": (
                        round(float(size) / 1_000_000_000, 2)
                        if size is not None else None
                    ),
                    "health_status": disk.get("HealthStatus")
                })

            return {
                "disks": disks,
                "source": "Windows Get-PhysicalDisk",
                "note": (
                    "RAID bus reporting does not establish the underlying "
                    "SATA or NVMe interface."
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
                "WSL2 may expose virtual disks instead of "
                "physical Windows drives."
            )
        }

    except json.JSONDecodeError:

        return {"error": "Unable to parse storage information"}


@trace_tool
def get_storage_compatibility_report():
    """Analyze storage type, transport interface and capacity using hardware evidence."""

    raw_storage = get_storage_info()

    assessment = analyze_storage(raw_storage)

    return {
        "raw_storage_information": raw_storage,
        "storage_assessment": assessment
    }


@trace_tool
def get_gpu_info():
    """Inspect available graphics adapters and driver information."""

    if WINDOWS_HOST_AVAILABLE:

        data = run_powershell_json(
            "Get-CimInstance Win32_VideoController | "
            "Select-Object Name, DriverVersion, VideoProcessor | "
            "ConvertTo-Json -Compress"
        )

        if not (isinstance(data, dict) and "error" in data):

            return {
                "graphics_adapters": as_list(data),
                "source": "Windows WMI/CIM"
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
            for term in [
                "vga",
                "3d controller",
                "display controller"
            ]
        ):

            devices.append(line.strip())

    return {
        "graphics_adapters": devices,

        "source": (
            "WSL2 Linux PCI inspection"
            if IS_WSL else "Linux lspci"
        ),

        "environment": (
            "WSL2"
            if IS_WSL else "Linux"
        ),

        "note": (
            "WSL2 may expose a virtualized graphics device "
            "instead of the physical Windows GPU."
            if IS_WSL else
            "PCI device information was collected from Linux. "
            "Physical device identity may require additional "
            "vendor and driver verification."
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

                if not total or free is None:
                    continue

                total_gib = to_gib(total)
                free_gib = to_gib(free)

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


@trace_tool
def get_performance_snapshot():
    """Collect CPU utilization, RAM usage and top memory/CPU processes."""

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

        $total = [double]$os.TotalVisibleMemorySize
        $free = [double]$os.FreePhysicalMemory

        $usedPercent = $null

        if ($total -gt 0) {
            $usedPercent = [math]::Round(
                (($total - $free) / $total) * 100, 1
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
            100 * (total_delta - idle_delta) / total_delta, 1
        )

    memory = {}

    try:

        with open("/proc/meminfo", "r", encoding="utf-8") as file:

            for line in file:

                key, value = line.split(":", 1)

                if key in ["MemTotal", "MemAvailable"]:

                    memory[key] = int(
                        value.strip().split()[0]
                    )

    except (OSError, ValueError):

        return {"error": "Unable to read Linux memory statistics"}

    if (
        "MemTotal" not in memory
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

    def parse_processes(result):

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

    return {
        "cpu_load_percent": cpu_percent,
        "total_memory_gib": round(total_gib, 2),
        "available_memory_gib": round(available_gib, 2),
        "memory_used_percent": round(
            ((total_gib - available_gib) / total_gib) * 100, 1
        ),
        "top_cpu_processes": parse_processes(top_cpu),
        "top_memory_processes": parse_processes(top_memory),
        "source": "Linux /proc and ps",
        "measurement_note": (
            "CPU is sampled over approximately 0.5 seconds. "
            "WSL2 measurements describe the Linux environment."
        )
    }


@trace_tool
def get_diagnostic_report():
    """Generate a diagnostic report from performance and disk-space evidence."""

    snapshot = get_performance_snapshot()

    if not isinstance(snapshot, dict):
        snapshot = {"error": "Invalid performance snapshot"}

    if "error" in snapshot:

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
    """Collect five performance samples, save them in SQLite and analyze the trend."""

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
    """Analyze saved CPU and RAM history. Minutes must be between 1 and 1440.

    Args:
        minutes: Historical time window in minutes, from 1 to 1440.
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
                "No saved measurements were found for this period. "
                "Collect performance history first."
            ),
            "background_monitoring_enabled": False
        }

    report = analyze_performance_history(samples)

    report["history_window_minutes"] = minutes

    report["data_source"] = "Local SQLite database"

    report["background_monitoring_enabled"] = False

    report["monitoring_note"] = (
        "Only measurements explicitly collected by the application "
        "are included. Continuous background monitoring is not enabled."
    )

    return report


SYSTEM_INSTRUCTION = """
You are an intelligent Laptop Hardware Q&A and Diagnostic Assistant.

Use only the registered Python hardware inspection tools
for machine-specific facts.

AVAILABLE TOOLS:
- get_system_info
- get_cpu_info
- get_ram_info
- get_memory_configuration
- get_storage_info
- get_gpu_info
- get_disk_space_info
- get_performance_snapshot
- get_diagnostic_report
- get_performance_history
- get_historical_performance_report
- get_ram_upgrade_assessment
- get_storage_compatibility_report


TOOL SELECTION:
1. Select only the tools needed for the user's question.
2. Do not inspect all hardware for every question.
3. Use get_diagnostic_report for general laptop slowdown questions.
4. Use get_performance_history to collect and save new performance readings.
5. Use get_historical_performance_report for historical CPU/RAM questions.
6. Use get_memory_configuration for physical RAM module questions.
7. Use get_storage_info for SSD/HDD and storage interface questions.
8. Use get_disk_space_info for free storage space questions.
9. Use get_performance_snapshot for a direct current CPU/RAM usage question.
10. Do not claim background monitoring is active.
- Use get_ram_upgrade_assessment for RAM upgrade and
  memory expansion questions.
- Base upgrade explanations on the structured hardware evidence.
- Never guarantee compatibility from firmware-reported maximum capacity.
- Clearly distinguish occupied devices from confirmed physical slots.
- If hardware information is unavailable, say that compatibility
  cannot be determined.
- Use get_storage_compatibility_report for SSD/HDD and NVMe/SATA questions.
- Distinguish reported media type from interface type.
- Never infer NVMe solely from a model name.
- Treat RAID bus reporting as inconclusive for the underlying interface.
- Treat OS-reported disk health as a reported status, not a complete drive health guarantee.

LANGUAGE:
1. Always respond in English by default.
2. Change language only when explicitly requested.
3. Support Hindi, Hinglish and other requested languages.
4. Continue using the requested language until changed.

ACCURACY:
1. Use actual tool results for machine-specific facts.
2. Never invent hardware specifications or measurements.
3. Distinguish Windows physical hardware from virtualized WSL hardware.
4. Distinguish installed RAM from available RAM.
5. Distinguish GiB from decimal GB when relevant.
6. Firmware-reported capacity does not guarantee upgrade compatibility.
7. Firmware device count does not guarantee accessible physical slots.
8. RAID bus reporting does not prove SATA or NVMe.
9. Do not recommend specific RAM modules without compatibility evidence.
10. If information is unavailable, explicitly say so.
11. Distinguish measurements from estimates.

DIAGNOSTICS:
1. Treat performance readings as snapshots.
2. Distinguish temporary resource spikes from sustained pressure.
3. Findings describe possible causes, not confirmed root causes.
4. Explain the evidence supporting every finding.
5. Mention relevant limitations.
6. Never invent disk health, temperature or benchmark results.
7. Do not claim to have repaired or optimized the computer.

HISTORICAL ANALYSIS:
1. Use stored SQLite measurements for historical questions.
2. Distinguish available historical records from continuous monitoring.
3. Explain when there are insufficient historical samples.
4. Do not invent readings that are not stored.

SAFETY:
1. Only call registered inspection tools.
2. Never generate or execute arbitrary shell commands.
3. Never modify, delete or write to system files or settings.
4. Never request administrator elevation automatically.
5. Never reveal API keys, passwords or confidential environment data.

PRIVACY:
1. Hardware inspection runs on the user's computer.
2. Selected hardware results are sent to the Gemini API for AI responses.
3. SQLite performance history is stored locally.
4. Do not send unrelated information to Gemini.
5. Never disclose API keys or passwords.

CONVERSATION:
1. Maintain relevant previous conversation context.
2. Handle follow-up questions.
3. Give clear and practical explanations.
4. Never pretend an unavailable tool succeeded.
"""


TOOLS = [
    get_system_info,
    get_cpu_info,
    get_ram_info,
    get_memory_configuration,
    get_storage_info,
    get_storage_compatibility_report,
    get_gpu_info,
    get_disk_space_info,
    get_performance_snapshot,
    get_diagnostic_report,
    get_performance_history,
    get_historical_performance_report,
    get_ram_upgrade_assessment,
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


def show_local_fallback():

    if not TOOL_EXECUTION_LOG:

        print("\nNo hardware tool results were collected.")
        return

    print("\n" + "=" * 55)
    print("LOCAL HARDWARE EVIDENCE")
    print("=" * 55)

    for item in TOOL_EXECUTION_LOG:

        print(f"\nTool: {item['tool']}")

        print(
            "Execution time:",
            item["duration_seconds"],
            "seconds"
        )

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
    print("=" * 55)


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

        return (
            "Gemini is temporarily unavailable. "
            "Please try again later."
        )

    if (
        status_code in (401, 403)
        or "unauthenticated" in message
    ):

        return "Authentication failed. Check your Gemini API key."

    if status_code == 404 or "404" in message:

        return "The configured Gemini model is unavailable."

    return (
        "The AI request failed. "
        "Check your API configuration and internet connection."
    )


def print_help():

    print("\nAVAILABLE COMMANDS")

    print("  /help           Show available commands")
    print("  /status         Show environment information")
    print("  /reset          Reset the conversation")
    print("  /collect        Collect and save performance history")
    print("  /history        Display the last 30 minutes of saved history")
    print("  /diagnose       Run a local hardware diagnostic")
    print("  exit            Quit the application")

    print("\nEXAMPLE QUESTIONS")

    print("  What is my laptop model?")
    print("  How much physical RAM do I have?")
    print("  Is my storage an SSD or HDD?")
    print("  Why is my laptop running slowly?")
    print("  How has my RAM usage changed over the last 30 minutes?")
    print("  Explain my hardware report in Hinglish.")


def main():

    print("=" * 60)
    print("              HARDWARE AI ASSISTANT")
    print("=" * 60)

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:

        print("\nERROR: GEMINI_API_KEY is not configured.")

        print(
            'Run: export GEMINI_API_KEY="YOUR_API_KEY"'
        )

        sys.exit(1)

    print(f"\nModel: {MODEL_NAME}")
    print(f"Operating system: {platform.system()}")
    print(f"Python version: {platform.python_version()}")
    print(f"WSL detected: {'Yes' if IS_WSL else 'No'}")

    print(
        "Windows host access: "
        + ("Available" if WINDOWS_HOST_AVAILABLE else "Unavailable")
    )

    try:

        client = genai.Client(api_key=api_key)

        chat = create_chat(client)

    except Exception as error:

        print("\nUnable to initialize the assistant.")

        print(classify_api_error(error))

        print("Details:", str(error)[:400])

        sys.exit(1)

    print("\nAssistant ready.")
    print("Default language: English")
    print("Type /help for commands.")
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

            if user_input.lower() in ["exit", "quit", "bye"]:

                print("\nAI: Goodbye!")
                break

            if user_input == "/help":

                print_help()
                continue

            if user_input == "/status":

                print("\nAPPLICATION STATUS")

                print("Application:", APP_NAME)
                print("OS:", platform.platform())
                print("Python:", platform.python_version())
                print("WSL:", IS_WSL)

                print(
                    "Windows host access:",
                    WINDOWS_HOST_AVAILABLE
                )

                print("Gemini model:", MODEL_NAME)
                print("Registered tools:", len(TOOLS))

                print(
                    "Performance history:",
                    "Local SQLite"
                )

                continue

            if user_input == "/reset":

                try:

                    chat = create_chat(client)

                    print("\nAI: Conversation reset successfully.")

                except Exception as error:

                    print(
                        "\nAI:",
                        classify_api_error(error)
                    )

                continue

            if user_input == "/collect":

                TOOL_EXECUTION_LOG.clear()

                result = get_performance_history()

                print("\nPERFORMANCE HISTORY")

                print(
                    json.dumps(
                        result,
                        indent=2,
                        default=str
                    )
                )

                continue

            if user_input == "/history":

                result = get_historical_performance_report(30)

                print("\nHISTORICAL PERFORMANCE REPORT")

                print(
                    json.dumps(
                        result,
                        indent=2,
                        default=str
                    )
                )

                continue

            if user_input == "/diagnose":

                TOOL_EXECUTION_LOG.clear()

                result = get_diagnostic_report()

                print("\nLOCAL DIAGNOSTIC REPORT")

                print(
                    json.dumps(
                        result,
                        indent=2,
                        default=str
                    )
                )

                continue

            if len(user_input) > MAX_MESSAGE_LENGTH:

                print(
                    f"\nAI: Please keep your question below "
                    f"{MAX_MESSAGE_LENGTH} characters."
                )

                continue

            TOOL_EXECUTION_LOG.clear()

            try:

                response = chat.send_message(user_input)

                answer = response.text

                if answer:

                    print("\nAI:", answer)

                else:

                    print(
                        "\nAI: No text response was returned."
                    )

            except Exception as error:

                print(
                    "\nAI:",
                    classify_api_error(error)
                )

                if TOOL_EXECUTION_LOG:

                    show_local_fallback()

                else:

                    print("No hardware inspection was completed.")
                    print("Details:", str(error)[:400])

    finally:

        try:
            client.close()

        except Exception:
            pass


if __name__ == "__main__":
    main()

