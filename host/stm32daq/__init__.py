"""STM32-Spectrum host application.

The package is split into a dependency-free core (protocol v1-v8, spectrum
client/reassembly, peak/THD math, session/recorder/interpreter/simulator) and
an optional Qt front end in ``stm32daq.gui`` (spectrum desktop GUI plus the
retained legacy DAQ window/viewer). Importing the core never requires Qt.
"""

__version__ = "0.2.2"
