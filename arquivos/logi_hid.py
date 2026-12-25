"""Logi Bateria: acesso ao hidapi com serializa��o do estado global.

O hidapi 0.16.0 no Windows chama `hid_init()` em toda enumera��o/abertura e
guarda o erro global em `last_global_error_str`, liberado/regravado sem lock.
Como v�rias fontes do Logi Bateria consultam HID em paralelo, duas threads
podem liberar o mesmo ponteiro ao mesmo tempo e corromper o heap nativo
(`0xc0000374`, STATUS_HEAP_CORRUPTION), derrubando o processo inteiro.

Este m�dulo concentra as chamadas que passam por `hid_init()`/erro global
(`enumerate`, `open` e `open_path`) sob um mesmo lock. As leituras e escritas
de um `device` usam apenas o estado do pr�prio aparelho, ent�o continuam
acontecendo em paralelo entre fontes diferentes.
"""
import threading

import hid as _hid

_LOCK = threading.RLock()


def enumerate(vendor_id=0, product_id=0):
    """Lista dispositivos HID com as chamadas do hidapi serializadas."""
    with _LOCK:
        return _hid.enumerate(vendor_id, product_id)


class device:
    """Envolve `hid.device` protegendo a abertura contra a corrida do hidapi."""

    def __init__(self):
        self._dev = None

    def _abrir(self, metodo, *args, **kwargs):
        if self._dev is not None:
            raise RuntimeError('already open')
        dev = _hid.device()
        with _LOCK:
            getattr(dev, metodo)(*args, **kwargs)
        self._dev = dev

    def open(self, *args, **kwargs):
        return self._abrir("open", *args, **kwargs)

    def open_path(self, path):
        return self._abrir("open_path", path)

    def close(self):
        dev, self._dev = self._dev, None
        if dev is not None:
            dev.close()

    def __getattr__(self, name):
        dev = self.__dict__.get("_dev")
        if dev is None:
            raise AttributeError(name)
        return getattr(dev, name)
