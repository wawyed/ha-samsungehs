"""Constants for samsungehs."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "samsungehs"

# Live values that are not broadcast are polled on this interval (seconds).
CONF_POLL_INTERVAL = "poll_interval"
DEFAULT_POLL_INTERVAL = 15
MIN_POLL_INTERVAL = 5
MAX_POLL_INTERVAL = 300

# Settings (FSVs, modes, flags) are not broadcast and rarely change, so they
# are polled far less often than live values. Minutes, set in the options.
CONF_SETTINGS_POLL_INTERVAL = "settings_poll_interval"
DEFAULT_SETTINGS_POLL_INTERVAL = 15
MIN_SETTINGS_POLL_INTERVAL = 1
MAX_SETTINGS_POLL_INTERVAL = 1440

# Control writes are confirmed by reading the value back from the unit.
WRITE_ATTEMPTS = 2  # first send plus one resend
WRITE_VERIFY_READS = 3  # read-backs per send
WRITE_VERIFY_DELAY = 1.0  # seconds before each read-back; the unit applies in 1-2 s
WRITE_VERIFY_TOLERANCE = 0.05  # numeric values match within this
