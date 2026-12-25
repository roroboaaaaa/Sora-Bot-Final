import os
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

def run_health_server():
    port = int(os.environ.get("PORT", 10000))
    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()

if __name__ == "__main__":
    # اول وب‌سرور رو توی ترد جدا شروع کن
    threading.Thread(target=run_health_server, daemon=True).start()
    # بعد ربات رو اجرا کن
    from bot import main as bot_main
    bot_main()
