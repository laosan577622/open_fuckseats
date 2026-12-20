from django.core.management.base import BaseCommand
from mcp_connector import serve_stdio


class Command(BaseCommand):
    help = 'Run the FuckSeats desktop MCP connector.'
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument('--client', default='MCP 客户端')
        parser.add_argument('--advanced', action='store_true')

    def handle(self, *args, **options):
        serve_stdio(client=options['client'], advanced=options['advanced'])
