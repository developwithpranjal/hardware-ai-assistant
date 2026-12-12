
from diagnostics import analyze_performance


def test_high_cpu_usage():

    snapshot = {
        "cpu_load_percent": 95,
        "memory_used_percent": 50,
        "available_memory_gib": 4
    }

    result = analyze_performance(snapshot)

    assert result["status"] == "potential_issues_detected"

    assert any(
        finding["issue"] == "Very high CPU utilization"
        for finding in result["findings"]
    )


def test_high_memory_usage():

    snapshot = {
        "cpu_load_percent": 40,
        "memory_used_percent": 95,
        "available_memory_gib": 0.4
    }

    result = analyze_performance(snapshot)

    assert result["status"] == "potential_issues_detected"

    assert any(
        finding["issue"] == "High memory utilization"
        for finding in result["findings"]
    )


def test_normal_performance():

    snapshot = {
        "cpu_load_percent": 30,
        "memory_used_percent": 50,
        "available_memory_gib": 5
    }

    result = analyze_performance(snapshot)

    assert result["status"] == "no_major_pressure_detected"


def test_missing_data():

    snapshot = {
        "cpu_load_percent": None,
        "memory_used_percent": None,
        "available_memory_gib": None
    }

    result = analyze_performance(snapshot)

    assert result["status"] == "insufficient_data"


def test_inspection_failure():

    snapshot = {
        "error": "Permission denied"
    }

    result = analyze_performance(snapshot)

    assert result["status"] == "inspection_failed"


def test_invalid_input():

    result = analyze_performance(None)

    assert result["status"] == "invalid_data"
