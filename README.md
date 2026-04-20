# nbmgr — NetBox Manager

CLI tool for managing NetBox resources. Currently supports virtualization sync from SmartX CloudTower.

## Features

- **Clusters**: Sync SmartX clusters to NetBox `Cluster` objects with `ClusterType` and `ClusterGroup`.
- **Virtual Machines**: Sync VM name, status, vCPU, memory, disk, and metadata.
- **Interfaces**: Sync VM NICs as NetBox `VMInterface` objects.
- **Disks**: Sync VM disks as NetBox `VirtualDisk` objects.
- **Idempotent**: Uses `custom_fields.smartx_id` to match records; safe to re-run.
- **Dry Run**: Preview changes before applying.
- **Cleanup**: Optionally remove NetBox objects that no longer exist in SmartX.

## Prerequisites

Before running the sync, create the following **Custom Fields** in NetBox under *Customization > Custom Fields*:

| Name          | Type    | Content Types                          | Required |
|---------------|---------|----------------------------------------|----------|
| `smartx_id`   | Text    | Cluster, Virtual Machine               | No       |
| `ha_enabled`  | Boolean | Virtual Machine                        | No       |
| `firmware`    | Text    | Virtual Machine                        | No       |
| `cpu_cores`   | Integer | Virtual Machine                        | No       |
| `cpu_sockets` | Integer | Virtual Machine                        | No       |

These fields are used to store SmartX metadata and ensure idempotent sync.

## Installation

```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install package
pip install -e .
```

## Configuration

Copy `.env.example` to `.env` and fill in your credentials:

```dotenv
SMARTX_URL=http://192.168.1.100
SMARTX_USERNAME=admin
SMARTX_PASSWORD=changeme

NETBOX_URL=https://netbox.example.com
NETBOX_TOKEN=your-netbox-api-token-here
NETBOX_VERIFY_SSL=true
```

## Usage

```bash
# Validate connectivity
netboxmanager validate-config

# Run sync
netboxmanager sync

# Dry run (preview only)
netboxmanager sync --dry-run

# Sync with cleanup of orphaned objects
netboxmanager sync --cleanup

# Use custom config file
netboxmanager --config /path/to/.env sync

# Verbose logging
netboxmanager -v sync
```

## Field Mapping

| SmartX                        | NetBox                              |
|------------------------------|-------------------------------------|
| Cluster `name`               | Cluster `name`                      |
| Cluster `id`                 | Cluster `custom_fields.smartx_id`   |
| Cluster `datacenter.name`    | ClusterGroup `name`                 |
| VM `name`                    | VirtualMachine `name`               |
| VM `id`                      | VirtualMachine `custom_fields.smartx_id` |
| VM `status`                  | VirtualMachine `status`             |
| VM `vcpu`                    | VirtualMachine `vcpus`              |
| VM `memory` (bytes)          | VirtualMachine `memory` (MB)        |
| VM `disks` total size        | VirtualMachine `disk` (MB)          |
| VM `cpu_cores/sockets`       | VirtualMachine `description`        |
| VM `ha`                      | `custom_fields.ha_enabled`          |
| VM `firmware`                | `custom_fields.firmware`            |
| VM NICs                      | VMInterface                         |
| VM Disks                     | VirtualDisk                         |

## Requirements

- Python 3.11+
- NetBox 3.6+ (REST API)
- SmartX CloudTower with API access

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run linter
ruff check src

# Run tests
pytest
```
