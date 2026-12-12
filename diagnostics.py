
from datetime import datetime, timezone
import math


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

    if number is None:
        return None

    if not 0 <= number <= 100:
        return None

    return number


def normalize_volumes(disk_space):

    if not isinstance(disk_space, dict):
        return []

    if "error" in disk_space:
        return []

    volumes = disk_space.get("volumes", [])

    if isinstance(volumes, dict):
        volumes = [volumes]

    if not isinstance(volumes, list):
        return []

    return [
        volume
        for volume in volumes
        if isinstance(volume, dict)
    ]


def analyze_performance(snapshot):

    report_time = datetime.now(
        timezone.utc
    ).isoformat()

    if not isinstance(snapshot, dict):

        return {
            "status": "invalid_data",
            "message": "Performance data is not valid.",
            "timestamp": report_time
        }

    if "error" in snapshot:

        return {
            "status": "inspection_failed",
            "message": snapshot.get("error"),
            "timestamp": report_time
        }

    cpu = valid_percentage(
        snapshot.get("cpu_load_percent")
    )

    memory = valid_percentage(
        snapshot.get("memory_used_percent")
    )

    available = to_number(
        snapshot.get("available_memory_gib")
    )

    if available is not None and available < 0:
        available = None

    findings = []
    recommendations = []
    evidence = []
    limitations = []

    disk_metrics_available = False

    if cpu is not None:

        evidence.append({
            "metric": "CPU usage",
            "value_percent": cpu,
            "source": snapshot.get(
                "source", "System inspection"
            )
        })

        if cpu >= 90:

            findings.append({
                "issue": "Very high CPU utilization",
                "severity": "high",
                "confidence": "medium",
                "explanation": (
                    "The CPU was heavily utilized "
                    "during the inspection snapshot."
                )
            })

            recommendations.append(
                "Review applications consuming CPU resources."
            )

        elif cpu >= 75:

            findings.append({
                "issue": "Elevated CPU utilization",
                "severity": "medium",
                "confidence": "low_to_medium",
                "explanation": (
                    "CPU utilization was elevated "
                    "during the measurement."
                )
            })

            recommendations.append(
                "Monitor CPU usage and identify "
                "resource-intensive applications."
            )

    if memory is not None:

        evidence.append({
            "metric": "Memory usage",
            "value_percent": memory
        })

        if memory >= 90:

            findings.append({
                "issue": "High memory utilization",
                "severity": "high",
                "confidence": "medium",
                "explanation": (
                    "A large portion of memory was "
                    "being used during inspection."
                )
            })

            recommendations.append(
                "Review applications consuming the most memory."
            )

        elif memory >= 80:

            findings.append({
                "issue": "Elevated memory utilization",
                "severity": "medium",
                "confidence": "low_to_medium",
                "explanation": (
                    "Memory utilization was elevated "
                    "during the inspection."
                )
            })

            recommendations.append(
                "Monitor memory consumption of running applications."
            )

    if available is not None:

        evidence.append({
            "metric": "Available memory",
            "value_gib": round(available, 2)
        })

        if available <= 0.5:

            findings.append({
                "issue": "Very low available memory",
                "severity": "high",
                "confidence": "medium",
                "explanation": (
                    "Very little memory was available "
                    "during inspection."
                )
            })

            recommendations.append(
                "Check background applications "
                "and memory consumption."
            )

        elif available <= 1.0:

            findings.append({
                "issue": "Limited available memory",
                "severity": "medium",
                "confidence": "low_to_medium",
                "explanation": (
                    "Available memory was relatively "
                    "low during inspection."
                )
            })

            recommendations.append(
                "Review running applications and their memory usage."
            )

    disk_space = snapshot.get("disk_space")

    if isinstance(disk_space, dict):

        if "error" in disk_space:

            limitations.append(
                "Disk space inspection failed: "
                + str(disk_space.get("error"))
            )

        else:

            volumes = normalize_volumes(disk_space)

            if not volumes:

                limitations.append(
                    "No valid disk volume information was available."
                )

            for volume in volumes:

                free_percent = valid_percentage(
                    volume.get("free_percent")
                )

                if free_percent is None:
                    continue

                disk_metrics_available = True

                drive = (
                    volume.get("drive")
                    or volume.get("mount_point")
                    or "Unknown volume"
                )

                evidence.append({
                    "metric": "Disk free space",
                    "drive": drive,
                    "free_percent": free_percent,
                    "free_gib": volume.get("free_gib"),
                    "total_gib": volume.get("total_gib")
                })

                if free_percent <= 5:

                    findings.append({
                        "issue": "Critically low disk space",
                        "severity": "high",
                        "confidence": "medium",
                        "explanation": (
                            f"Only {free_percent}% free space "
                            f"was reported on {drive}."
                        )
                    })

                    recommendations.append(
                        f"Review unnecessary files on {drive} "
                        "and free up storage safely."
                    )

                elif free_percent <= 10:

                    findings.append({
                        "issue": "Low available disk space",
                        "severity": "medium",
                        "confidence": "low_to_medium",
                        "explanation": (
                            f"Only {free_percent}% free space "
                            f"was reported on {drive}."
                        )
                    })

                    recommendations.append(
                        f"Review storage usage on {drive}."
                    )

    else:

        limitations.append(
            "Disk space information was not provided."
        )

    top_memory = snapshot.get(
        "top_memory_processes", []
    )

    top_cpu = snapshot.get(
        "top_cpu_processes", []
    )

    process_evidence = {
        "top_memory_processes": (
            top_memory[:5]
            if isinstance(top_memory, list)
            else []
        ),

        "top_cpu_processes": (
            top_cpu[:5]
            if isinstance(top_cpu, list)
            else []
        )
    }

    valid_metrics_available = (
        cpu is not None
        or memory is not None
        or available is not None
        or disk_metrics_available
    )

    if findings:

        status = "potential_issues_detected"

        summary = (
            "Possible performance bottlenecks were identified "
            "from the available system measurements."
        )

        confidence = "medium"

    elif valid_metrics_available:

        status = "no_major_pressure_detected"

        summary = (
            "No major CPU, memory or disk-space pressure "
            "was detected in this snapshot. Other performance "
            "problems have not been ruled out."
        )

        confidence = "low"

    else:

        status = "insufficient_data"

        summary = (
            "Insufficient valid performance information "
            "was available for reliable analysis."
        )

        confidence = "unknown"

    limitations.extend([
        "This is a point-in-time inspection.",
        "A single measurement cannot prove the root cause.",
        "Disk free space does not indicate disk health or activity.",
        "CPU temperature and thermal throttling are not evaluated.",
        "WSL2 measurements may describe a virtualized environment.",
        "Process information may be incomplete due to permissions.",
        "Confidence levels are heuristic, not statistically calibrated."
    ])

    report = {
        "application": "Hardware AI Assistant",
        "diagnostic_timestamp": report_time,
        "status": status,
        "summary": summary,
        "confidence": confidence,
        "evidence": evidence,
        "findings": findings,
        "process_evidence": process_evidence,
        "recommendations": list(
            dict.fromkeys(recommendations)
        ),
        "limitations": limitations
    }

    return report

