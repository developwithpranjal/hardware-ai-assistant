# Hardware AI Assistant

An AI-powered laptop hardware inspection and performance diagnostic assistant built with Python and Google Gemini.

The assistant collects system information through predefined, read-only inspection tools, converts the results into structured data, and uses an LLM to answer natural-language hardware questions.

## Features

- Natural-language hardware Q&A
- Gemini automatic function calling
- CPU information inspection
- Physical RAM module detection
- RAM usage and availability monitoring
- GPU detection
- SSD/HDD and storage inspection
- Disk-space analysis
- Evidence-based performance diagnostics
- CPU and RAM performance history
- SQLite-based local history storage
- Follow-up conversation support
- English by default with user-requested language switching
- Automated unit, integration and portability tests

## Technology Stack

- Python
- Google Gemini API
- Google GenAI Python SDK
- SQLite
- Pytest
- Windows PowerShell / WMI / CIM
- Linux system utilities and /proc

## Project Architecture

User
 |
 v
CLI Chat Interface
 |
 v
Gemini AI Orchestrator
 |
 v
Registered Python Hardware Tools
 |
 +---- Windows Hardware Inspection
 |
 +---- Linux Hardware Inspection
 |
 v
Structured Hardware Data
 |
 +---- Diagnostic Engine
 |
 +---- Performance History
 |
 +---- SQLite Storage
 |
 v
AI-generated Hardware Answers

## Project Structure

hardware-ai-assistant/

    main.py
    diagnostics.py
    performance_history.py
    history_store.py
    requirements.txt
    requirements-dev.txt
    .env.example
    .gitignore
    README.md

    tests/
        test_diagnostics.py
        test_diagnostic_integration.py
        test_portability.py
        test_performance_history.py
        test_performance_history_integration.py
        test_history_store.py

## Installation

Clone the repository:

    git clone https://github.com/developwithpranjal/hardware-ai-assistant.git
    cd hardware-ai-assistant

Create a virtual environment:

    python3 -m venv .venv

Activate it on Linux:

    source .venv/bin/activate

Install application dependencies:

    python -m pip install -r requirements.txt

Install development and testing dependencies:

    python -m pip install -r requirements-dev.txt

## API Configuration

Generate a Gemini API key using Google AI Studio:

https://aistudio.google.com/apikey

Linux:

    export GEMINI_API_KEY="YOUR_API_KEY"

Windows PowerShell:

    $env:GEMINI_API_KEY="YOUR_API_KEY"

Optional model configuration:

    export GEMINI_MODEL="YOUR_SUPPORTED_MODEL_ID"

Never commit real API keys to version control.

## Run the Application

    python main.py

## Supported CLI Commands

    /help
    /status
    /reset
    /collect
    /history
    /diagnose
    exit

## Example Questions

- What is my laptop model?
- How much physical RAM do I have?
- How many RAM modules are installed?
- Which graphics adapters are detected?
- Is my storage an SSD or HDD?
- How much disk space is available?
- Why is my laptop running slowly?
- How has my memory usage changed over time?

## Diagnostic Engine

The rule-based diagnostic engine evaluates available CPU utilization, memory usage, available memory and disk-space measurements.

It reports possible findings, supporting evidence, recommendations and limitations.

A single measurement is not treated as proof of the root cause.

## Performance History

The application can collect multiple CPU and RAM measurements and store selected metrics in a local SQLite database.

Historical analysis uses previously saved measurements.

This is on-demand collection, not an always-running background monitoring service.

## Running Tests

Run the complete test suite:

    python -m pytest tests/ -v

The test suite covers diagnostic rules, integration behaviour, mocked Linux portability, performance history and database storage.

## Safety

- Hardware inspection uses registered Python functions.
- No arbitrary user-generated shell commands are executed.
- Inspection commands are read-only.
- Administrator permissions are not requested automatically.
- Missing hardware data and permission failures are handled explicitly.

## Privacy

Hardware inspection takes place on the user's machine.

When Gemini is used, selected hardware inspection results are transmitted to the configured Gemini API for response generation.

Performance history is stored locally in SQLite.

API keys and local database files should not be committed to the repository.

## Platform Limitations

- Windows uses PowerShell and WMI/CIM where available.
- Linux uses system inspection utilities and kernel interfaces.
- WSL2 can expose virtualized hardware rather than physical Windows hardware.
- Some firmware information requires elevated permissions.
- Hardware temperature and exact upgrade compatibility may not be available on every system.

## Current Development Status

The application includes hardware inspection, Gemini tool calling, rule-based diagnostics, performance history and SQLite storage.

Cross-platform compatibility and real-machine validation should be performed before production use.

## License

Add an appropriate open-source license before public distribution.
