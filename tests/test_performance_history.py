
from performance_history import analyze_performance_history


def make_sample(cpu=30, memory=50, available=4):

    return {
        "cpu_load_percent": cpu,
        "memory_used_percent": memory,
        "available_memory_gib": available
    }


def test_sustained_high_cpu():

    samples = [
        make_sample(cpu=90),
        make_sample(cpu=92),
        make_sample(cpu=95),
        make_sample(cpu=91),
        make_sample(cpu=93)
    ]

    result = analyze_performance_history(samples)

    assert result["status"] == "performance_pressure_detected"

    assert any(
        item["issue"] == "Sustained high CPU utilization"
        for item in result["findings"]
    )


def test_temporary_cpu_spike():

    samples = [
        make_sample(cpu=30),
        make_sample(cpu=35),
        make_sample(cpu=95),
        make_sample(cpu=32),
        make_sample(cpu=30)
    ]

    result = analyze_performance_history(samples)

    assert any(
        item["issue"] == "Temporary high CPU spike"
        for item in result["findings"]
    )


def test_sustained_memory_pressure():

    samples = [
        make_sample(memory=92, available=0.4),
        make_sample(memory=94, available=0.3),
        make_sample(memory=93, available=0.5),
        make_sample(memory=91, available=0.4),
        make_sample(memory=95, available=0.2)
    ]

    result = analyze_performance_history(samples)

    assert result["status"] == "performance_pressure_detected"


def test_normal_performance_history():

    samples = [
        make_sample(cpu=20, memory=45, available=4),
        make_sample(cpu=30, memory=50, available=3.5),
        make_sample(cpu=25, memory=55, available=3),
        make_sample(cpu=35, memory=52, available=3.2),
        make_sample(cpu=28, memory=48, available=3.8)
    ]

    result = analyze_performance_history(samples)

    assert result["status"] == "no_sustained_pressure_detected"
    assert result["findings"] == []


def test_insufficient_history():

    result = analyze_performance_history([
        make_sample(cpu=30)
    ])

    assert result["status"] == "insufficient_history"


def test_missing_samples():

    result = analyze_performance_history([])

    assert result["status"] == "insufficient_data"


def test_failed_samples():

    samples = [
        {"error": "Permission denied"},
        {"error": "Inspection unavailable"}
    ]

    result = analyze_performance_history(samples)

    assert result["status"] == "insufficient_data"
    assert result["failed_samples"] == 2
