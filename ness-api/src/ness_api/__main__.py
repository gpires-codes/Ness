import sys

from ness_api.actions import scan

if sys.argv[1:2] == [scan.SCAN_ARGUMENT]:
    # Sem carregar a API: este processo só lê uma imagem e termina.
    scan.main(*sys.argv[2:])
else:
    from ness_api.main import start

    start()
