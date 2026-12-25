#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Zero-dependency local preview server for public/ directory."""
import http.server
import os
import socketserver

PORT = 8765
PUBLIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'public')


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)


if __name__ == '__main__':
    with socketserver.TCPServer(('127.0.0.1', PORT), Handler) as httpd:
        print(f'Serving {PUBLIC_DIR} at http://127.0.0.1:{PORT}')
        httpd.serve_forever()
