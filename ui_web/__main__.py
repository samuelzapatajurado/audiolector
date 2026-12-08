# -*- coding: utf-8 -*-
"""Permite abrir Audiolector WebView2 con `python -m ui_web [archivo]`."""
import sys
from ui_web.app import main

if __name__ == "__main__":
    main(sys.argv[1:])
