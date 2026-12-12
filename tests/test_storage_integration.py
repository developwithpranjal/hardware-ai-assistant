
from unittest.mock import patch
import main


@patch("main.get_storage_info")
def test_storage_compatibility_integration(mock_storage):

    mock_storage.return_value = {
        "source": "Windows Get-PhysicalDisk",
        "disks": [
            {
                "model": "NVMe KIOXIA SSD",
                "media_type": "SSD",
                "bus_type": "RAID",
                "capacity_gib": 476.94,
                "capacity_gb_decimal": 512.11,
                "health_status": "Healthy"
            }
        ]
    }

    result = main.get_storage_compatibility_report()

    assessment = result["storage_assessment"]

    assert assessment["status"] == "analysis_completed"

    assert assessment["device_count"] == 1

    disk = assessment["devices"][0]

    assert disk["media_type"] == "SSD"

    assert disk["interface"] == "Unknown (RAID abstraction)"

    assert disk["capacity_gib"] == 476.94

    mock_storage.assert_called_once()


@patch("main.get_storage_info")
def test_storage_compatibility_handles_failure(mock_storage):

    mock_storage.return_value = {
        "error": "Storage inspection unavailable"
    }

    result = main.get_storage_compatibility_report()

    assert (
        result["storage_assessment"]["status"]
        == "inspection_failed"
    )
