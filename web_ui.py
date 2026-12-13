"""BM469 şarj paneli. Çıktıları okur, yeni tek tohumlu koşuları bellekte tutar."""

import argparse
import csv
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import webbrowser

from src.ui_data import saved_group, simulate

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
RUN_LOCK = threading.Lock()


def experiment_rows():
    path = ROOT / "outputs/experiments/summary.csv"
    if not path.is_file():
        return []
    fields = ("sessions", "population", "mutation", "crossover", "runs",
              "valid_runs", "bound_hits", "mean_cost", "min_cost", "mean_cpu_s")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [{"case": r["case"], **{k: float(r[k]) if r[k] else None for k in fields}}
                for r in csv.DictReader(stream)]


def build_page(live):
    bundle = {"live": live, "groups": {}, "experiments": [], "errors": []}
    for offset in (0, 25):
        try:
            bundle["groups"][offset] = saved_group(offset)
        except (OSError, ValueError, KeyError, IndexError, TypeError, csv.Error) as exc:
            print(f"Grup {offset + 1} okunamadı. {exc}")
            command = "python run.py" if not offset else "python run.py --offset 25 --count 25 --output-dir outputs/26-50"
            bundle["errors"].append(command)
    try:
        bundle["experiments"] = experiment_rows()
    except (OSError, KeyError, ValueError, csv.Error) as exc:
        print(f"Deney özeti okunamadı. {exc}")
    payload = json.dumps(bundle, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    return ((WEB / "index.html").read_text(encoding="utf-8")
            .replace("/* STYLE */", (WEB / "style.css").read_text(encoding="utf-8"))
            .replace("/* APP */", (WEB / "app.js").read_text(encoding="utf-8"))
            .replace("/* DATA */", payload)).encode("utf-8")


def parameters(data):
    """Yalnızca panelde sunulan küçük, tek koşuluk deneylere izin ver."""
    if not isinstance(data, dict) or type(data.get("offset")) is not int or data["offset"] not in (0, 25):
        raise ValueError("Kayıt grubu geçersiz.")
    for key, low, high in (("seed", 0, 999999), ("population", 8, 120), ("generations", 1, 200)):
        if type(data.get(key)) is not int or not low <= data[key] <= high:
            raise ValueError("Tohum, birey veya nesil değeri izin verilen aralığın dışında.")
    for key in ("mutation", "crossover"):
        if type(data.get(key)) not in (float, int) or not 0 <= data[key] <= 1:
            raise ValueError("Olasılıklar %0 ile %100 arasında olmalı.")
    return {k: data[k] for k in ("offset", "seed", "population", "generations", "mutation", "crossover")}


class PanelHandler(BaseHTTPRequestHandler):
    def reply(self, status, payload, mime="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if mime == "text/html":
            self.send_header("Vary", "Accept-Encoding")
            encodings = self.headers.get("Accept-Encoding", "").lower().split(",")
            if "gzip" in (name.strip() for name in encodings):
                payload = gzip.compress(payload, compresslevel=5)
                self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def local_host(self):
        port = self.server.server_port
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self.local_host() or self.path.split("?")[0] not in ("/", "/index.html"):
            return self.reply(404, {"error": "Sayfa bulunamadı."})
        self.reply(200, build_page(True), "text/html")

    def do_POST(self):
        if (not self.local_host() or self.path != "/run"
                or self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get_content_type() != "application/json"):
            return self.reply(403, {"error": "Bu işlemi yerel panelden başlatın."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024:
                raise ValueError("İstek boyutu hatalı.")
            options = parameters(json.loads(self.rfile.read(size)))
        except (ValueError, TypeError):
            return self.reply(400, {"error": "Lütfen parametreleri kontrol edin."})
        if not RUN_LOCK.acquire(blocking=False):
            return self.reply(409, {"error": "Bir simülasyon sürüyor. Tamamlanınca tekrar deneyin."})
        try:
            result = simulate(**options)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            print(f"Simülasyon hatası. {exc}")
            return self.reply(422, {"error": "Veri dosyasını ve parametreleri kontrol edin."})
        finally:
            RUN_LOCK.release()
        self.reply(200, result)


def main():
    parser = argparse.ArgumentParser(description="Yerel elektrikli araç şarj paneli")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="Tarayıcıyı otomatik açma")
    parser.add_argument("--export", type=Path, help="Bağımsız HTML kopyası üret ve çık")
    args = parser.parse_args()
    if args.export:
        if args.export.suffix.lower() != ".html":
            parser.error("Çıktı uzantısı .html olmalı.")
        args.export.write_bytes(build_page(False))
        print(args.export.resolve())
        return
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), PanelHandler)
    except OSError:
        parser.error("Port kullanılamıyor. Örneğin --port 8766 ile tekrar deneyin.")
    with server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"VoltPlan   {url}   Kapatmak için Ctrl+C", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
