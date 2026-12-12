
import io
import json
from unittest.mock import patch
import main


def test_linux_cpu_detection(monkeypatch):

    monkeypatch.setattr(main, "WINDOWS_HOST_AVAILABLE", False)
    monkeypatch.setattr(main, "IS_WINDOWS", False)

    monkeypatch.setattr(
        main,
        "run_read_only_command",
        lambda *args, **kwargs: {
            "output": (
                "Architecture: x86_64\n"
                "CPU(s): 8\n"
                "Model name: Test Intel CPU\n"
                "Core(s) per socket: 4\n"
                "Thread(s) per core: 2"
            )
        }
    )

    result = main.get_cpu_info()

    assert result["processor"] == "Test Intel CPU"
    assert result["source"] == "Linux lscpu"


def test_linux_ram_detection(monkeypatch):

    monkeypatch.setattr(main, "WINDOWS_HOST_AVAILABLE", False)
    monkeypatch.setattr(main, "IS_WINDOWS", False)

    memory_data = (
        "MemTotal: 8388608 kB\n"
        "MemAvailable: 4194304 kB\n"
    )

    monkeypatch.setattr(
        "builtins.open",
        lambda *args, **kwargs: io.StringIO(memory_data)
    )

    result = main.get_ram_info()

    assert result["total_memory_gib"] == 8.0
    assert result["available_memory_gib"] == 4.0


def test_linux_storage_detection(monkeypatch):

    monkeypatch.setattr(main, "WINDOWS_HOST_AVAILABLE", False)
    monkeypatch.setattr(main, "IS_WINDOWS", False)

    disk_data = json.dumps({
        "blockdevices": [
            {
                "name": "sda",
                "size": 512000000000,
                "type": "disk"
            }
        ]
    })

    monkeypatch.setattr(
        main,
        "run_read_only_command",
        lambda *args, **kwargs: {"output": disk_data}
    )

    result = main.get_storage_info()

    assert result["source"] == "Linux lsblk"
    assert len(result["block_devices"]) == 1


def test_linux_gpu_detection(monkeypatch):

    monkeypatch.setattr(main, "WINDOWS_HOST_AVAILABLE", False)
    monkeypatch.setattr(main, "IS_WINDOWS", False)
    monkeypatch.setattr(main, "IS_WSL", False)

    monkeypatch.setattr(
        main,
        "run_read_only_command",
        lambda *args, **kwargs: {
            "output": "00:02.0 VGA compatible controller: Intel Graphics"
        }
    )

    result = main.get_gpu_info()

    assert result["source"] == "Linux lspci"
    assert len(result["graphics_adapters"]) == 1


def test_linux_disk_space(monkeypatch):

    monkeypatch.setattr(main, "WINDOWS_HOST_AVAILABLE", False)
    monkeypatch.setattr(main, "IS_WINDOWS", False)

    class DiskUsage:
        total = 1000
        used = 400
        free = 600

    monkeypatch.setattr(
        main.shutil,
        "disk_usage",
        lambda path: DiskUsage()
    )

    result = main.get_disk_space_info()

    assert result["source"] == "Linux shutil.disk_usage"
    assert result["volumes"][0]["free_percent"] == 60.0


def test_linux_missing_gpu_command(monkeypatch):

    monkeypatch.setattr(main, "WINDOWS_HOST_AVAILABLE", False)
    monkeypatch.setattr(main, "IS_WINDOWS", False)

    monkeypatch.setattr(
        main,
        "run_read_only_command",
        lambda *args, **kwargs: {
            "error": "Command unavailable: lspci"
        }
    )

    result = main.get_gpu_info()

    assert "error" in result
