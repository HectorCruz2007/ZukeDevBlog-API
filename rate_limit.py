"""Límite de intentos fallidos (inicio de sesión y cambio de contraseña), guardado en memoria.

Frena a quien prueba contraseñas una tras otra: después de MAX_FAILURES fallos seguidos dentro de la ventana,
se responde 429 hasta que el fallo más viejo salga de ella. Un acierto borra el contador de esa llave.
Se reinicia al apagar la API, y con eso basta para este proyecto (un solo servidor, un solo administrador).
"""

import math
import threading
import time
from collections import deque
from typing import Deque, Dict

MAX_FAILURES = 5            # fallos permitidos por llave (IP + correo)
MAX_FAILURES_PER_IP = 20    # fallos permitidos desde una misma IP, sin importar el correo
WINDOW_SECONDS = 15 * 60

_failures: Dict[str, Deque[float]] = {}
_lock = threading.Lock()


def _recent(key: str, now: float) -> Deque[float]:
    """Fallos de la llave dentro de la ventana (borra los viejos)."""
    queue = _failures.get(key)
    if queue is None:
        return deque()
    while queue and now - queue[0] >= WINDOW_SECONDS:
        queue.popleft()
    if not queue:
        _failures.pop(key, None)
    return queue


def seconds_until_allowed(key: str, limit: int = MAX_FAILURES) -> int:
    """0 si todavía puede intentar; si no, los segundos que faltan para el siguiente intento."""
    with _lock:
        now = time.monotonic()
        queue = _recent(key, now)
        if len(queue) < limit:
            return 0
        return max(1, math.ceil(queue[0] + WINDOW_SECONDS - now))


def register_failure(key: str) -> None:
    with _lock:
        now = time.monotonic()
        if len(_failures) > 10_000:  # evita que crezca sin límite si alguien manda miles de correos distintos
            for old_key in list(_failures):
                _recent(old_key, now)
        _failures.setdefault(key, deque()).append(now)


def clear(key: str) -> None:
    with _lock:
        _failures.pop(key, None)


def reset() -> None:
    """Borra todo (lo usan las pruebas)."""
    with _lock:
        _failures.clear()
