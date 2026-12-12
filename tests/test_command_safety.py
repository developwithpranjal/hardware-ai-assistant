
import subprocess
from unittest.mock import patch

import main


def test_unapproved_command_is_blocked():

    with patch("main.subprocess.run") as mock_run:

        result = main.run_read_only_command([
            "bash",
            "-c",
            "echo unsafe"
        ])

    assert result["error"] == "Command is not allow-listed"

    mock_run.assert_not_called()


def test_shell_execution_is_disabled():

    completed = subprocess.CompletedProcess(
        args=["lscpu"],
        returncode=0,
        stdout="CPU(s): 8",
        stderr=""
    )

    with patch(
        "main.subprocess.run",
        return_value=completed
    ) as mock_run:

        result = main.run_read_only_command(["lscpu"])

    assert result["output"] == "CPU(s): 8"

    assert mock_run.call_args.kwargs["shell"] is False


def test_invalid_timeout_is_rejected():

    with patch("main.subprocess.run") as mock_run:

        result = main.run_read_only_command(
            ["lscpu"],
            timeout=1000
        )

    assert "error" in result

    mock_run.assert_not_called()


def test_permission_error_is_handled():

    with patch(
        "main.subprocess.run",
        side_effect=PermissionError("Access denied")
    ):

        result = main.run_read_only_command(
            ["dmidecode", "--type", "memory"]
        )

    assert "Permission denied" in result["error"]


def test_non_string_arguments_are_rejected():

    with patch("main.subprocess.run") as mock_run:

        result = main.run_read_only_command([
            "lscpu",
            None
        ])

    assert "error" in result

    mock_run.assert_not_called()
