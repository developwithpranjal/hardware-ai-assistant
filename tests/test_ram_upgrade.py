
from ram_upgrade import build_ram_upgrade_assessment


def test_two_occupied_devices():

    configuration = {
        "installed_modules": [
            {"capacity_gib": 4, "location": "Slot 1"},
            {"capacity_gib": 4, "location": "Slot 2"}
        ],
        "installed_module_count": 2,
        "installed_ram_gib": 8,
        "firmware_reported_memory_devices": 2,
        "firmware_reported_max_capacity_gib": 32
    }

    result = build_ram_upgrade_assessment(configuration)

    assert result["status"] == "firmware_data_available"
    assert result["installed_ram_gib"] == 8
    assert result["firmware_reported_unoccupied_devices"] == 0
    assert result["firmware_reported_additional_capacity_gib"] == 24
    assert result["upgrade_compatibility_verified"] is False


def test_one_unoccupied_device():

    configuration = {
        "installed_modules": [
            {"capacity_gib": 16, "location": "Slot 1"}
        ],
        "installed_module_count": 1,
        "installed_ram_gib": 16,
        "firmware_reported_memory_devices": 2,
        "firmware_reported_max_capacity_gib": 64
    }

    result = build_ram_upgrade_assessment(configuration)

    assert result["firmware_reported_unoccupied_devices"] == 1
    assert result["firmware_reported_additional_capacity_gib"] == 48


def test_missing_maximum_capacity():

    configuration = {
        "installed_modules": [
            {"capacity_gib": 8}
        ],
        "installed_module_count": 1,
        "firmware_reported_memory_devices": 2
    }

    result = build_ram_upgrade_assessment(configuration)

    assert result["status"] == "partial_data"
    assert result["firmware_reported_max_capacity_gib"] is None
    assert result["firmware_reported_additional_capacity_gib"] is None


def test_linux_capacity_parsing():

    configuration = {
        "installed_modules": [
            {"capacity_reported": "4096 MB"},
            {"capacity_reported": "4096 MB"}
        ],
        "installed_module_count": 2
    }

    result = build_ram_upgrade_assessment(configuration)

    assert result["installed_ram_gib"] == 8
    assert result["status"] == "partial_data"


def test_inspection_failure():

    result = build_ram_upgrade_assessment({
        "error": "Permission denied"
    })

    assert result["status"] == "inspection_failed"


def test_invalid_input():

    result = build_ram_upgrade_assessment(None)

    assert result["status"] == "invalid_data"
