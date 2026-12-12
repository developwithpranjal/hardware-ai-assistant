
from unittest.mock import patch
import main


@patch("main.get_performance_snapshot")
def test_diagnostic_tool_integration(mock_snapshot):

    mock_snapshot.return_value = {
        "cpu_load_percent": 95,
        "memory_used_percent": 94,
        "available_memory_gib": 0.4,
        "top_memory_processes": [],
        "top_cpu_processes": []
    }

    result = main.get_diagnostic_report()

    assert "performance_snapshot" in result
    assert "diagnostic_report" in result

    report = result["diagnostic_report"]

    assert report["status"] == "potential_issues_detected"

    assert len(report["findings"]) >= 1

    assert report["evidence"]

    assert report["recommendations"]


@patch("main.get_performance_snapshot")
def test_diagnostic_handles_inspection_failure(mock_snapshot):

    mock_snapshot.return_value = {
        "error": "Permission denied"
    }

    result = main.get_diagnostic_report()

    assert result["status"] == "inspection_failed"

    assert result["diagnostic_report"]["status"] == "inspection_failed"


@patch("main.get_performance_snapshot")
def test_diagnostic_handles_normal_performance(mock_snapshot):

    mock_snapshot.return_value = {
        "cpu_load_percent": 30,
        "memory_used_percent": 45,
        "available_memory_gib": 4.0
    }

    result = main.get_diagnostic_report()

    report = result["diagnostic_report"]

    assert report["status"] == "no_major_pressure_detected"

    assert report["findings"] == []
