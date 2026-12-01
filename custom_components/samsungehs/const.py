"""Constants for samsungehs."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "samsungehs"

# Control writes are confirmed by reading the value back from the unit.
WRITE_ATTEMPTS = 2  # first send plus one resend
WRITE_VERIFY_READS = 3  # read-backs per send
WRITE_VERIFY_DELAY = 1.0  # seconds before each read-back; the unit applies in 1-2 s
WRITE_VERIFY_READ_TIMEOUT = 3.0  # seconds to wait for each read-back
WRITE_VERIFY_TOLERANCE = 0.05  # numeric values match within this
