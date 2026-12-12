
from storage_analysis import analyze_storage


def test_windows_nvme_detection():

    raw = {
        "source": "Windows Get-PhysicalDisk",
        "disks": [
            {
                "model": "Test NVMe SSD",
                "media_type": "SSD",
                "bus_type": "NVMe",
                "capacity_gib": 476.94,
                "health_status": "Healthy"
            }
        ]
    }

    result = analyze_storage(raw)

    disk = result["devices"][0]

    assert disk["media_type"] == "SSD"
    assert disk["interface"] == "NVMe"
    assert disk["capacity_gib"] == 476.94


def test_windows_raid_interface_not_guessed():

    raw = {
        "source": "Windows Get-PhysicalDisk",
        "disks": [
            {
                "model": "NVMe KIOXIA SSD",
                "media_type": "SSD",
                "bus_type": "RAID",
                "capacity_gib": 476.94,
                "health_status": "Healthy"
            }
        ]
    }

    result = analyze_storage(raw)

    disk = result["devices"][0]

    assert disk["media_type"] == "SSD"
    assert disk["interface"] == "Unknown (RAID abstraction)"

    assert any(
        "not confirmed" in warning
        for warning in disk["warnings"]
    )


def test_windows_sata_hdd():

    raw = {
        "disks": [
            {
                "model": "Test HDD",
                "media_type": "HDD",
                "bus_type": "SATA",
                "capacity_gib": 931.5
            }
        ]
    }

    result = analyze_storage(raw)

    disk = result["devices"][0]

    assert disk["media_type"] == "HDD"
    assert disk["interface"] == "SATA"


def test_linux_nvme_device():

    raw = {
        "source": "Linux lsblk",
        "block_devices": [
            {
                "name": "nvme0n1",
                "model": "Test NVMe",
                "size": 512110190592,
                "type": "disk",
                "rota": 0,
                "tran": "nvme"
            }
        ]
    }

    result = analyze_storage(raw)

    disk = result["devices"][0]

    assert disk["interface"] == "NVMe"
    assert disk["media_type"] == "Non-rotational (SSD-like)"


def test_linux_sata_rotational_disk():

    raw = {
        "block_devices": [
            {
                "name": "sda",
                "model": "Test Drive",
                "size": 1000000000000,
                "type": "disk",
                "rota": 1,
                "tran": "sata"
            }
        ]
    }

    result = analyze_storage(raw)

    disk = result["devices"][0]

    assert disk["interface"] == "SATA"
    assert disk["media_type"] == "Rotational (HDD-like)"


def test_unknown_interface():

    raw = {
        "block_devices": [
            {
                "name": "sda",
                "model": "Unknown Drive",
                "size": 512000000000,
                "type": "disk",
                "rota": None,
                "tran": None
            }
        ]
    }

    result = analyze_storage(raw)

    disk = result["devices"][0]

    assert disk["interface"] == "Not reported"
    assert disk["media_type"] == "Unknown"


def test_missing_storage_data():

    result = analyze_storage({
        "block_devices": []
    })

    assert result["status"] == "insufficient_data"


def test_invalid_storage_input():

    result = analyze_storage(None)

    assert result["status"] == "invalid_data"


def test_failed_storage_inspection():

    result = analyze_storage({
        "error": "Permission denied"
    })

    assert result["status"] == "inspection_failed"
