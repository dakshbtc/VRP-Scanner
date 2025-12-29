# vrp_shared

Shared package for vrp_scanner services.

Contains shared database models and utilities used by both `vrp_backend` and `vrp_engine` services.

## Installation

For local development, install as an editable package:

```bash
cd vrp_shared
pip install -e .
```

Or from the project root:

```bash
pip install -e ./vrp_shared
```

## Usage

```python
from vrp_shared.models import Credential, Base, utc_now
```

## Models

- **Credential**: Model for storing broker access tokens

## Docker

The shared package is automatically installed in Docker containers during the build process.

