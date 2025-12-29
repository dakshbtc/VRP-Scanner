"""
Shared package for vrp_scanner services.

Contains shared database models and utilities used by both
vrp_backend and vrp_engine services.
"""
from .models import Credential, Base, utc_now

__all__ = ['Credential', 'Base', 'utc_now']
__version__ = '0.1.0'

