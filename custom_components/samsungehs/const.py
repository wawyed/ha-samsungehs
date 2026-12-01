"""Constants for samsungehs."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "samsungehs"

# Seconds of bus silence before the client sends. pysamsungnasa waits 0.05 s;
# a longer gap gives the wired controller and other bus devices room to finish.
BUS_IDLE_GAP = 0.1
