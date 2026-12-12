
import math
from datetime import datetime, timezone


def to_number(value):

    try:
        if value is None:
            return None

        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


def valid_percentage(value):

    number = to_number(value)

    if number is None or not 0 <= number <= 100:
        return None

    return number


def analyze_performance_history(samples):

    timestamp = datetime.now(timezone.utc).isoformat()

    if not isinstance(samples, list) or not samples:

        return {
            "status": "insufficient_data",
            "message": "No performance samples were provided.",
            "timestamp": timestamp
        }

    valid_samples = []
    failed_samples = 0

    for sample in samples:

        if not isinstance(sample, dict) or "error" in sample:
            failed_samples += 1
            continue

        cpu = valid_percentage(
            sample.get("cpu_load_percent")
        )

        memory = valid_percentage(
            sample.get("memory_used_percent")
        )

        available = to_number(
            sample.get("available_memory_gib")
        )

        if available is not None and available < 0:
            available = None

        if cpu is None and memory is None and available is None:
            failed_samples += 1
            continue

        valid_samples.append({
            "cpu": cpu,
            "memory": memory,
            "available": available
        })

    if not valid_samples:

        return {
            "status": "insufficient_data",
            "message": "No valid performance measurements were available.",
            "total_samples": len(samples),
            "failed_samples": failed_samples,
            "timestamp": timestamp
        }

    total = len(valid_samples)

    cpu_values = [
        item["cpu"]
        for item in valid_samples
        if item["cpu"] is not None
    ]

    memory_values = [
        item["memory"]
        for item in valid_samples
        if item["memory"] is not None
    ]

    available_values = [
        item["available"]
        for item in valid_samples
        if item["available"] is not None
    ]

    def calculate_statistics(values):

        if not values:
            return None

        return {
            "average": round(sum(values) / len(values), 2),
            "minimum": round(min(values), 2),
            "maximum": round(max(values), 2),
            "readings": len(values)
        }

    cpu_stats = calculate_statistics(cpu_values)
    memory_stats = calculate_statistics(memory_values)
    available_stats = calculate_statistics(available_values)

    cpu_high = sum(
        value >= 75 for value in cpu_values
    )

    memory_high = sum(
        value >= 85 for value in memory_values
    )

    memory_low = sum(
        value <= 1.0 for value in available_values
    )

    required_samples = max(
        3,
        math.ceil(total * 0.6)
    )

    enough_history = total >= 3

    findings = []
    recommendations = []

    if enough_history and cpu_high >= required_samples:

        findings.append({
            "issue": "Sustained high CPU utilization",
            "severity": "high",
            "evidence": cpu_stats,
            "high_usage_readings": cpu_high,
            "total_readings": len(cpu_values),
            "confidence": "medium",
            "explanation": (
                "CPU utilization remained elevated "
                "across multiple measurements."
            )
        })

        recommendations.append(
            "Review processes consistently consuming CPU resources."
        )

    elif cpu_stats and cpu_stats["maximum"] >= 90:

        findings.append({
            "issue": "Temporary high CPU spike",
            "severity": "medium",
            "evidence": cpu_stats,
            "high_usage_readings": cpu_high,
            "total_readings": len(cpu_values),
            "confidence": "low",
            "explanation": (
                "A high CPU reading was observed, "
                "but sustained CPU pressure was not established."
            )
        })

    if enough_history and memory_high >= required_samples:

        findings.append({
            "issue": "Sustained high memory utilization",
            "severity": "high",
            "evidence": memory_stats,
            "high_usage_readings": memory_high,
            "total_readings": len(memory_values),
            "confidence": "medium",
            "explanation": (
                "Memory utilization remained elevated "
                "across multiple measurements."
            )
        })

        recommendations.append(
            "Review applications consistently consuming memory."
        )

    elif memory_stats and memory_stats["maximum"] >= 90:

        findings.append({
            "issue": "Temporary high memory utilization",
            "severity": "medium",
            "evidence": memory_stats,
            "confidence": "low",
            "explanation": (
                "A high memory reading was observed, "
                "but sustained memory pressure was not established."
            )
        })

    if enough_history and memory_low >= required_samples:

        findings.append({
            "issue": "Consistently low available memory",
            "severity": "high",
            "evidence": available_stats,
            "low_memory_readings": memory_low,
            "total_readings": len(available_values),
            "confidence": "medium",
            "explanation": (
                "Available memory remained low "
                "across multiple measurements."
            )
        })

        recommendations.append(
            "Review background processes and memory consumption."
        )

    elif available_stats and available_stats["minimum"] <= 0.5:

        findings.append({
            "issue": "Temporary low available memory",
            "severity": "medium",
            "evidence": available_stats,
            "confidence": "low",
            "explanation": (
                "Very low available memory was observed "
                "in at least one measurement."
            )
        })

    if findings:

        status = "performance_pressure_detected"

        summary = (
            "Potential performance issues were identified "
            "from repeated system measurements."
        )

        confidence = "medium" if enough_history else "low"

    elif enough_history:

        status = "no_sustained_pressure_detected"

        summary = (
            "No sustained CPU or memory pressure was identified "
            "during the observation period."
        )

        confidence = "low"

    else:

        status = "insufficient_history"

        summary = (
            "More valid samples are required to determine "
            "whether resource pressure is sustained."
        )

        confidence = "unknown"

    limitations = [
        "The analysis is based on a short observation period.",
        "Thresholds are rule-based and are not statistically calibrated.",
        "A correlation does not establish the root cause of slow performance.",
        "WSL2 measurements may describe the Linux environment rather than the complete Windows host.",
        "Disk I/O and thermal throttling are not evaluated by this history analyser."
    ]

    if failed_samples:
        limitations.append(
            f"{failed_samples} samples were unavailable or invalid."
        )

    return {
        "application": "Hardware AI Assistant",
        "timestamp": timestamp,
        "status": status,
        "summary": summary,
        "confidence": confidence,
        "total_samples": len(samples),
        "valid_samples": total,
        "failed_samples": failed_samples,
        "required_samples_for_sustained_finding": required_samples,
        "metrics": {
            "cpu_usage_percent": cpu_stats,
            "memory_usage_percent": memory_stats,
            "available_memory_gib": available_stats
        },
        "findings": findings,
        "recommendations": list(dict.fromkeys(recommendations)),
        "limitations": limitations
    }
