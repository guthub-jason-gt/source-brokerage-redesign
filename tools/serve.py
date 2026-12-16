"""Local preview server that mimics GitHub Pages: /slug serves slug.html. usage: serve.py [port] [dir]"""
import http.server, os, sys

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
root = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else 'site')


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=root, **k)

    def translate_path(self, path):
        p = super().translate_path(path)
        if not os.path.exists(p) and os.path.exists(p + '.html'):
            return p + '.html'
        return p

    def log_message(self, *a):
        pass


http.server.ThreadingHTTPServer(('127.0.0.1', port), H).serve_forever()
