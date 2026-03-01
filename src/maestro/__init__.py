"""Maestro - Heartopia music player."""


def main():
    """Entry point - lazy import to avoid circular/missing imports."""
    from maestro.main import main as _main

    return _main()


__all__ = ["main"]
