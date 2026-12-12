
from unittest.mock import patch
import main


@patch("main.get_memory_configuration")
def test_ram_upgrade_assessment_integration(mock_memory):

    mock_memory.return_value = {
        "installed_modules": [
            {
                "capacity_gib": 4,
                "location": "Slot 1"
            },
            {
                "capacity_gib": 4,
                "location": "Slot 2"
            }
        ],
        "installed_module_count": 2,
        "installed_ram_gib": 8,
        "firmware_reported_memory_devices": 2,
        "firmware_reported_max_capacity_gib": 32
    }

    result = main.get_ram_upgrade_assessment()

    assessment = result["upgrade_assessment"]

    assert assessment["status"] == "firmware_data_available"

    assert assessment["installed_ram_gib"] == 8

    assert assessment["firmware_reported_unoccupied_devices"] == 0

    assert assessment["firmware_reported_additional_capacity_gib"] == 24

    assert assessment["upgrade_compatibility_verified"] is False

    mock_memory.assert_called_once()
