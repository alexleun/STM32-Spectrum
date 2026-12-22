"""STM32-Spectrum host application.

The package is split into a dependency-free core (protocol v7/v8 parsing and
builders, spectrum UDP client/reassembly, peak/THD math, PID lock) and an
optional Qt front end in ``stm32daq.gui`` with the PySide6 spectrum desktop
GUI. Importing the core never requires Qt.
"""

__version__ = "0.3.0"
