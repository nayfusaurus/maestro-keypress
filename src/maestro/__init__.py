# SPDX-License-Identifier: MPL-2.0
"""Maestro - Heartopia music player."""

__all__ = ["main"]


def main():
    """Load the desktop application when its entry point is called."""
    from maestro.main import main as run

    return run()
