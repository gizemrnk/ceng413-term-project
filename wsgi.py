"""WSGI entry point for Gunicorn and the Flask CLI (``flask --app wsgi ...``)."""

from tracker import create_app

app = create_app()
