import http.server
import socketserver
import json
import psutil # pip install psutil
import subprocess
import os

PORT = 8000

class RenderNodeHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/status':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            
            # System Stats
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
            
            # Check AME Process
            ame_running = False
            for proc in psutil.process_iter(['name']):
                if "Adobe Media Encoder" in proc.info['name']:
                    ame_running = True
                    break
            
            data = {
                "cpu": cpu,
                "ram": ram,
                "ame_running": ame_running,
                "hostname": os.environ.get('COMPUTERNAME', 'Unknown')
            }
            self.wfile.write(json.dumps(data).encode())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == '/start_ame':
            self.send_response(200)
            self.end_headers()
            try:
                # Adjust path to your generic AME installation or use shortcut
                subprocess.Popen(r"C:\Program Files\Adobe\Adobe Media Encoder 2024\Adobe Media Encoder.exe")
                self.wfile.write(b"AME Started")
            except Exception as e:
                self.wfile.write(f"Error: {str(e)}".encode())
                
        elif self.path == '/kill_ame':
            self.send_response(200)
            self.end_headers()
            os.system("taskkill /f /im \"Adobe Media Encoder.exe\"")
            self.wfile.write(b"AME Killed")
        else:
            self.send_error(404)

def run_agent():
    # Allow restart of port
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), RenderNodeHandler) as httpd:
        print(f"Render Node Agent running on port {PORT}...")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    run_agent()
