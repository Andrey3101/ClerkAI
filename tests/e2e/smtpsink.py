"""Локальный SMTP-приёмник для e2e: сохраняет письма в каталог ./mail."""
import os, time
from aiosmtpd.controller import Controller

OUT = os.path.join(os.path.dirname(__file__), "mail"); os.makedirs(OUT, exist_ok=True)

class Handler:
    async def handle_DATA(self, server, session, envelope):
        name = os.path.join(OUT, f"{time.time_ns()}.eml")
        with open(name, "wb") as f:
            f.write(envelope.content)
        return "250 OK"

if __name__ == "__main__":
    c = Controller(Handler(), hostname="127.0.0.1", port=2525); c.start()
    while True:
        time.sleep(3600)
