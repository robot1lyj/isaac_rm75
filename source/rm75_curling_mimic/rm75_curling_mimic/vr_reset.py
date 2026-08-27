"""Framework-light safety gates for the reset-only VR collection runtime."""

from __future__ import annotations


class GripRearmGate:
    """Require one post-reset Grip release before accepting a press.

    ``reset`` records the last Grip message sequence seen by the runtime.  Old
    retained input cannot arm the robot; only a newer released frame can do so.
    Once armed, later Grip presses are accepted until the next environment
    reset.
    """

    def __init__(self) -> None:
        self._barrier_sequence = 0
        self._armed = False

    @property
    def armed(self) -> bool:
        return self._armed

    @property
    def barrier_sequence(self) -> int:
        return self._barrier_sequence

    def reset(self, *, last_sequence: int) -> None:
        sequence = int(last_sequence)
        if sequence < 0:
            raise ValueError("last_sequence must be non-negative")
        self._barrier_sequence = sequence
        self._armed = False

    def observe(self, *, grip_active: bool, sequence: int) -> bool:
        """Return whether robot motion is allowed for this Grip sample."""

        sample_sequence = int(sequence)
        if sample_sequence < 0:
            raise ValueError("sequence must be non-negative")
        if sample_sequence <= self._barrier_sequence:
            return False
        if not bool(grip_active):
            self._armed = True
            return False
        return self._armed

