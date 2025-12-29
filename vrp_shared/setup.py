"""
Setup file for vrp_shared package.
"""
from setuptools import setup

setup(
    name="vrp-shared",
    version="0.1.0",
    description="Shared models and utilities for vrp_scanner services",
    packages=["vrp_shared"],
    package_dir={"vrp_shared": "."},
    install_requires=[
        "sqlalchemy>=2.0.0",
        "pytz>=2023.3",
    ],
    python_requires=">=3.10",
)

