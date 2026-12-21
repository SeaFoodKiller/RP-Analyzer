"""M3.2-R independent test data producer driving pinned real MCS 3e7fe9f."""

from .mcs_runner import DEFAULT_MCS_PORT, MCS_SHA, ManagedMcsInstance, execute_command_tape, verify_mcs_checkout
from .render_logs import LEAK_PATTERN, scan_visible_leaks

__all__ = [
    "DEFAULT_MCS_PORT",
    "MCS_SHA",
    "LEAK_PATTERN",
    "ManagedMcsInstance",
    "execute_command_tape",
    "scan_visible_leaks",
    "verify_mcs_checkout",
]
