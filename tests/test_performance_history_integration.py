
from unittest.mock import patch
import main


@patch("main.time.sleep")
@patch("main.get_performance_snapshot")
def test_performance_history_integration(
    mock_snapshot,
    mock_sleep
):

    mock_snapshot.return_value = {
        "cpu_load_percent": 90,
        "memory_used_percent": 92,
        "available_memory_gib": 0.4,
        "top_memory_processes": [],
        "top_cpu_processes": []
    }

    result = main.get_performance_history()

    assert result["status"] == "performance_pressure_detected"

    assert result["total_samples"] == 5

    assert result["valid_samples"] == 5

    assert len(result["findings"]) >= 1

    assert mock_snapshot.call_count == 5

    assert mock_sleep.call_count == 4

    assert result["sampling_configuration"]["interval_seconds_between_samples"] == 2


@patch("main.time.sleep")
@patch("main.get_performance_snapshot")
def test_performance_history_handles_failed_samples(
    mock_snapshot,
    mock_sleep
):

    mock_snapshot.return_value = {
        "error": "Inspection unavailable"
    }

    result = main.get_performance_history()

    assert result["status"] == "insufficient_data"

    assert result["failed_samples"] == 5
