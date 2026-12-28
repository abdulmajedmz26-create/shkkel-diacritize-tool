"""صفحة محلية لتدقيق النص العربي وتشكيله وقراءته. التشغيل: python app/server.py"""
import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tashkeel import add_tashkeel

HERE = Path(__file__).resolve().parent
LIB = HERE / "lib"
MAVEN = "https://repo1.maven.org/maven2/"
MAX_TEXT = 10_000
VOICES = {"ar-SA-HamedNeural", "ar-SA-ZariyahNeural", "ar-EG-ShakirNeural", "ar-EG-SalmaNeural"}


class UserError(Exception):
    """خطأ تظهر رسالته للمستخدم كما هي."""


def short_path(path):
    """المسار المختصر في ويندوز، لأن Java لا تعمل من مسار عربي إذا كانت لغة النظام غير العربية."""
    path = str(path)
    if os.name != "nt" or path.isascii():
        return path
    import ctypes
    buffer = ctypes.create_unicode_buffer(1024)
    length = ctypes.windll.kernel32.GetShortPathNameW(path, buffer, len(buffer))
    return buffer.value if 0 < length < len(buffer) else path


class Checker:
    """LanguageTool في عملية Java واحدة تبقى تعمل."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = None

    def download(self):
        jars = [line.split() for line in (HERE / "jars.txt").read_text().splitlines()]
        missing = [(sha, path) for sha, path in jars if not (LIB / Path(path).name).exists()]
        if not missing:
            return
        print(f"تنزيل مكتبات التدقيق ({len(missing)} ملفًا، مرة واحدة فقط)...", flush=True)
        LIB.mkdir(exist_ok=True)

        def fetch(item):
            sha, path = item
            for attempt in range(6):
                try:
                    with urllib.request.urlopen(MAVEN + path, timeout=60) as response:
                        data = response.read()
                    break
                except urllib.error.HTTPError as error:
                    if error.code not in (429, 503) or attempt == 5:
                        raise
                    time.sleep(2 ** attempt)  # الخادم يطلب التمهل
            if hashlib.sha256(data).hexdigest() != sha:
                raise UserError(f"الملف المنزّل غير مطابق: {path}")
            target = LIB / Path(path).name
            partial = target.with_suffix(".part")
            partial.write_bytes(data)
            partial.replace(target)

        with ThreadPoolExecutor(3) as pool:
            list(pool.map(fetch, missing))

    def start(self):
        java = shutil.which("java")
        if not java:
            raise UserError("التدقيق يحتاج إلى Java (JDK 17 أو أحدث). ثبّتها ثم أعد تشغيل الأداة.")
        try:
            self.download()
        except OSError as error:
            raise UserError(f"تعذر تنزيل مكتبات التدقيق: {error}") from error
        self.process = subprocess.Popen(
            [short_path(java), "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", "lib/*", "Checker.java"], cwd=short_path(HERE),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def check(self, text):
        with self.lock:
            if self.process is None or self.process.poll() is not None:
                self.start()
            try:
                self.process.stdin.write(base64.b64encode(text.encode()) + b"\n")
                self.process.stdin.flush()
                line = self.process.stdout.readline()
            except OSError:
                line = b""
            if not line:
                self.stop()
                raise UserError("توقف محرك التدقيق. تأكد من أن Java لديك JDK 17 أو أحدث، ثم أعد المحاولة.")
            return json.loads(base64.b64decode(line))

    def stop(self):
        if self.process:
            self.process.kill()
            self.process.wait()
            self.process = None


class Diacritizer:
    def __init__(self):
        self.lock = threading.Lock()
        self.model = None

    def run(self, text):
        with self.lock:
            if self.model is None:
                from catt_tashkeel import CATTEncoderDecoder
                self.model = CATTEncoderDecoder()
            return add_tashkeel(text, lambda part: self.model.do_tashkeel(part, verbose=False))


def speak(text, voice, rate, pitch):
    import edge_tts
    if voice not in VOICES or not -50 <= rate <= 50 or not -50 <= pitch <= 50:
        raise UserError("إعدادات الصوت غير صالحة.")
    try:
        stream = edge_tts.Communicate(text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz").stream_sync()
        return b"".join(part["data"] for part in stream if part["type"] == "audio")
    except edge_tts.exceptions.NoAudioReceived:
        raise UserError("لم تُنتج الخدمة صوتًا. تأكد من أن النص يحوي كلمات.") from None
    except Exception as error:
        print(f"speak: {error!r}", file=sys.stderr)
        raise UserError("تعذر الاتصال بخدمة الصوت. تحقق من الإنترنت ثم أعد المحاولة.") from error


checker, diacritizer = Checker(), Diacritizer()


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, kind="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        """يمنع المواقع الأخرى المفتوحة في المتصفح من استخدام الأداة."""
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (not origin or origin.removeprefix("http://") in hosts)

    def do_GET(self):
        if not self.local():
            self.reply(403, {"error": "مرفوض"})
        elif self.path == "/":
            self.reply(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        else:
            self.reply(404, {"error": "غير موجود"})

    def do_POST(self):
        if not self.local() or self.headers.get_content_type() != "application/json":
            return self.reply(403, {"error": "مرفوض"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > 1_000_000:
                self.close_connection = True
                raise UserError("النص أطول من الحد.")
            data = json.loads(self.rfile.read(length))
            text = data["text"]
            if not text.strip():
                raise UserError("اكتب نصًا أولًا.")
            # الحركات لا تُحسب، حتى لا يتجاوز النص الحد بعد تشكيله
            if sum(not "\u064b" <= c <= "\u0652" for c in text) > MAX_TEXT:
                raise UserError(f"النص أطول من {MAX_TEXT:,} حرف. قسّمه إلى أجزاء.")
            if self.path == "/api/check":
                self.reply(200, {"issues": checker.check(text)})
            elif self.path == "/api/tashkeel":
                result, skipped = diacritizer.run(text)
                self.reply(200, {"text": result, "skipped": skipped})
            elif self.path == "/api/speak":
                audio = speak(text, data["voice"], int(data["rate"]), int(data["pitch"]))
                self.reply(200, audio, "audio/mpeg")
            else:
                self.reply(404, {"error": "غير موجود"})
        except UserError as error:
            self.reply(400, {"error": str(error)})
        except (ValueError, KeyError, TypeError, AttributeError):
            self.reply(400, {"error": "طلب غير صالح."})
        except ConnectionError:
            pass  # أغلق المستخدم الصفحة
        except Exception as error:
            print(f"{self.path}: {error!r}", file=sys.stderr)
            self.reply(500, {"error": "حدث خطأ غير متوقع. التفاصيل في نافذة التشغيل."})

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # في ويندوز يسمح هذا لنسختين باستخدام المنفذ نفسه


def already_running(url):
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.read() == (HERE / "index.html").read_bytes()
    except OSError:
        return False


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="لا تفتح المتصفح تلقائيًا")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    try:
        server = Server(("127.0.0.1", args.port), Handler)
    except OSError as error:
        if already_running(url):
            print(f"الأداة تعمل من قبل على {url}")
            if not args.no_browser:
                webbrowser.open(url)
            return
        sys.exit(f"تعذر استخدام المنفذ {args.port}: {error}\nجرّب منفذًا آخر: --port 8800")
    print(f"الأداة تعمل على {url}\nللإيقاف اضغط Ctrl+C", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        checker.stop()


if __name__ == "__main__":
    main()
