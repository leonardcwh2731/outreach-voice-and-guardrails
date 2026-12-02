"""Shim for older pip/setuptools that cannot read [project] from pyproject.toml.

Modern tooling uses pyproject.toml; this only repeats the fields an old setuptools needs.
"""

from setuptools import find_packages, setup

setup(
    name="outreach-voice",
    version="0.1.0",
    package_dir={"": "src"},
    packages=find_packages("src"),
    python_requires=">=3.9",
)
