# Keycloak Upgrade Agent

A cross-platform Python agent designed to detect, backup, and upgrade Keycloak installations on Windows and Linux systems.

## Features

*   **Detection**: Identifies existing Keycloak installations and versions.
*   **Dependency Check**: Verifies Java installation and version.
*   **Backup**: Automatically backs up the existing Keycloak directory (configuration, themes, providers) to a zip file before making changes.
*   **Smart Upgrade**:
    *   Downloads the specified Keycloak version from the official GitHub releases.
    *   Performs a "side-install" (initializes the new version in a separate directory) to avoid overwriting and corruption.
    *   **Configuration Migration**: Attempts to carry over `conf/keycloak.conf` to the new installation.
*   **Verification**: Health check capabilities to ensure the new instance is reachable.
*   **Reporting**: Generates detailed logs and a structured summary report of the upgrade process.

## Prerequisites

*   **Python 3.x** installed on the system.
*   **Java**: Keycloak requires an appropriate Java JDK/JRE (version 11, 17, or 21 depending on Keycloak version).
*   **Internet Access**: Required to download Keycloak release binaries.

## Installation

No special installation is required. Simply place the `keycloak_upgrade_agent.py` script on the target machine.

## Usage

Run the script from the command line using Python 3.

### Basic Upgrade

To upgrade Keycloak to a specific version (e.g., 23.0.3), pointing to your current installation:

```bash
python keycloak_upgrade_agent.py --target-version 23.0.3 --install-path /opt/keycloak
```

### Dry Run (Recommended)

To see what the agent *would* do without making changes:

```bash
python keycloak_upgrade_agent.py --target-version 23.0.3 --install-path /opt/keycloak --dry-run
```

### Argument Reference

| Argument | Description | Required | Default |
| :--- | :--- | :--- | :--- |
| `--target-version` | The Keycloak version to install (e.g., `23.0.3`). | **Yes** | - |
| `--install-path` | Path to the existing Keycloak installation directory. | **Yes** | - |
| `--dry-run` | Simulate the process without making changes. | No | `False` |
| `--backup-dir` | Directory to store backups. | No | `../keycloak_backups` |
| `--log-dir` | Directory to store logs and reports. | No | `cwd/keycloak_upgrade_logs_<timestamp>` |
| `--health-url` | URL to perform a health check against after upgrade (e.g., `http://localhost:8080`). | No | `None` |

## Output

The agent creates a timestamped log directory containing:
*   `README.md`: A summary report of the run.
*   `agent.log`: Detailed execution log.
*   Downloads and temporary files (cleaned up in production usage, kept for debug).

## Rollback

Since the agent performs a side-installation:
1.  Stop the new Keycloak service.
2.  Start the old Keycloak service from the original directory.
3.  If configuration files were moved/modified destructively (not the case here), restore from the backup zip file created in `backup-dir`.
