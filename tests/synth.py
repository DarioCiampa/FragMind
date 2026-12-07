# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-export dei generatori sintetici usati dai test e dal self-test."""

from fragmind.synth import make_label_map, make_rock_pile

__all__ = ["make_label_map", "make_rock_pile"]
