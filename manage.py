#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys


def main():
    """Run administrative tasks."""
    if sys.argv[1:2] == ['open_api_mcp']:
        from mcp_connector import main as connect
        return connect(sys.argv[2:])
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    if not any(str(arg).strip().lower() == 'test' for arg in sys.argv[1:]):
        from database_security import prepare_desktop_database

        prepare_desktop_database()
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
