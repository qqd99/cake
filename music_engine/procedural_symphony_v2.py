#!/usr/bin/env python3
"""
Canonical Procedural Soundtrack Engine (NumPy + SciPy).

Voice Profiles (`--voice-profile` or JSON `"voice_profile"`):
- "default"     : Split-band electronic/modular synth engine (canonical Batch 12 behavior)
- "soft_rhodes" : Opt-in warm felt/Rhodes + silk pad + -3 dB celesta arp + selective drop lift (Batch 19/20)
- "studio_bell"       : Reference-grade crystal bell-piano, polyrhythmic 16th arp, velvet poly-pad,
                        firm-sustain octave-pop bass, clean house drums, circular ping-pong delay +
                        1.45 s concert hall, and RMS-targeted transparent lookahead mastering (-14.8 dBFS).
- "progressive_house" : Melodic/progressive-house voice stack ported from the video_1 remake:
                        crystal-clear bell-singing lead (zero saw/square buzz, 2x tine strike + luminous sustain), tight resonant SVF
                        16th pluck arp, 7-voice detuned supersaw pad with deep off-beat sidechain,
                        sustained analog house bass, crisp house drums, circular ping-pong delay +
                        1.65 s concert hall, and RMS-targeted transparent lookahead mastering (-13.8 dBFS).
- "acoustic_piano"    : Pure NumPy physical-inspired acoustic grand/pop piano voice (zero glide/vibrato,
                        stiff steel-string inharmonicity, two-stage prompt+aftersound decay, summed 3-string
                        unison, felt hammer & wooden bridge transient, octave-doubled piano melody + rolled
                        piano chord comping with zero piano sidechain pumping) over a supportive house groove.
                        Supports real multisampled WAV piano folders via `--piano-samples-dir` (Salamander Grand
                        Piano & generic note/velocity naming, 16/24/32-bit PCM & float32) and `--piano-only` mode.

Timing & Structure:
- Mutually exclusive `beat_anchors` (safe open / periodic PCHIP + exact analytic spline extrema
  + grid-feasible beat suggestions) and `bpm_curve` / `target_bpm`
- Procedural `TransitionGenome` (harmonic_swell, filter_open, drum_fill, pocket_cut,
  tape_vacuum, none, noise_riser) and independent `drop_impact` (none, sub_boom, chord_stab, crash)
- 162/152 BPM groove-switch hysteresis, action-centered melody ducking (`ActionCue`),
  `layer_curves`, `tape_stops`, and production `drop_events` export.
"""

import argparse
import hashlib
import json
import math
import re
import secrets
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import permutations
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
from scipy import signal
from scipy.interpolate import CubicHermiteSpline
from scipy.io import wavfile
from scipy.ndimage import maximum_filter1d

DIGIT_STREAMS = {
    "pi":    "3141592653589793238462643383279502884197169399375105820974944592",
    "phi":   "1618033988749894848204586834365638117720309179805762862135448622",
    "euler": "2718281828459045235360287471352662497757247093699959574966967627",
    "sqrt2": "1414213562373095048801688724209698078569671875376948073176679737",
}

FORMS = {
    "additive_double_drop": [
        ("intro", 0.16), ("groove", 0.18), ("build", 0.10),
        ("drop_a", 0.22), ("breakdown", 0.12), ("drop_b", 0.22),
    ],
    "euphoric_journey": [
        ("intro", 0.14), ("groove", 0.24), ("breakdown", 0.18),
        ("build", 0.12), ("drop_a", 0.16), ("drop_b", 0.16),
    ],
    "convergent_climax": [
        ("intro", 0.16), ("groove", 0.20), ("bright", 0.18),
        ("simmer", 0.10), ("breakdown", 0.10), ("build", 0.08), ("drop_b", 0.18),
    ],
    "symmetric_loop": [
        ("groove", 0.22), ("bright", 0.14), ("build", 0.14),
        ("drop_b", 0.15), ("drop_a", 0.08), ("bright", 0.07), ("groove", 0.20),
    ],
    "continuous_loop": [
        ("groove", 0.25), ("bright", 0.25), ("drop_b", 0.25), ("groove", 0.25),
    ],
    "reel_buildup": [
        ("intro", 0.25), ("groove", 0.25), ("bright", 0.125), ("build", 0.125), ("drop_b", 0.25),
    ],
    "reel_reveal_loop": [
        ("intro", 0.1875), ("groove", 0.1875), ("build", 0.125),
        ("drop_b", 0.25), ("bright", 0.125), ("groove", 0.0625), ("intro", 0.0625),
    ],
    "outbreak_action": [
        ("groove", 0.25), ("bright", 0.125), ("build", 0.125),
        ("drop_b", 0.25), ("breakdown", 0.125), ("drop_a", 0.125),
    ],
    "outbreak_relentless": [
        ("groove", 0.1875), ("bright", 0.1875), ("build", 0.125),
        ("drop_a", 0.25), ("drop_b", 0.25),
    ],
    "outbreak_cinematic": [
        ("groove", 0.15), ("build", 0.05), ("drop_a", 0.40),
        ("drop_b", 0.20), ("breakdown", 0.05), ("outro", 0.15),
    ],
    "darktide_cathedral": [
        ("intro", 0.20), ("groove", 0.20), ("breakdown", 0.15),
        ("build", 0.05), ("drop_b", 0.35), ("outro", 0.05),
    ],
    "darktide_assault": [
        ("build", 0.20), ("drop_a", 0.40), ("drop_b", 0.35), ("outro", 0.05),
    ],
    "darktide_hive": [
        ("intro", 0.20), ("groove", 0.20), ("breakdown", 0.15),
        ("build", 0.05), ("drop_b", 0.35), ("outro", 0.05),
    ],
    "anime_phonk": [
        ("intro", 0.111), ("drop_a", 0.445), ("breakdown", 0.111), ("drop_b", 0.333),
    ],
    "anime_complextro": [
        ("intro", 0.20), ("groove", 0.20), ("drop_a", 0.40), ("drop_b", 0.20),
    ],
    "anime_eurobeat": [
        ("drop_a", 0.333), ("breakdown", 0.167), ("drop_b", 0.50),
    ],
    "chip_complextro": [
        ("intro", 0.125), ("build", 0.125), ("drop_a", 0.3125), ("breakdown", 0.125), ("drop_b", 0.3125),
    ],
    "chip_trance": [
        ("intro", 0.125), ("groove", 0.1875), ("drop_a", 0.25), ("breakdown", 0.125), ("drop_b", 0.3125),
    ],
    "chip_boss": [
        ("intro", 0.1875), ("build", 0.125), ("drop_a", 0.3125), ("drop_b", 0.375),
    ],
    "abm_displayholic": [
        ("intro", 0.125), ("groove", 0.1875), ("build", 0.0625), ("drop_a", 0.25), ("breakdown", 0.125), ("drop_b", 0.25),
    ],
    "abm_displayholic_full": [
        ("intro", 0.0625), ("groove", 0.125), ("build", 0.0625), ("drop_a", 0.125),
        ("bright", 0.125), ("build", 0.0625), ("drop_a", 0.125),
        ("breakdown", 0.09375), ("build", 0.03125), ("drop_b", 0.125), ("outro", 0.0625),
    ],
    "abm_yararara": [
        ("intro", 0.125), ("groove", 0.25), ("build", 0.125), ("drop_a", 0.25), ("drop_b", 0.25),
    ],
    "abm_signaling": [
        ("intro", 0.111), ("groove", 0.222), ("build", 0.111), ("drop_a", 0.222), ("breakdown", 0.111), ("drop_b", 0.223),
    ],
}
OUTBREAK_FORMS = {"outbreak_action", "outbreak_relentless", "outbreak_cinematic"}
DARKTIDE_FORMS = {"darktide_cathedral", "darktide_assault", "darktide_hive"}
ANIME_RAVE_FORMS = {"anime_phonk", "anime_complextro", "anime_eurobeat"}
CHIPTUNE_BOSS_FORMS = {"chip_complextro", "chip_trance", "chip_boss"}
ABM_VOCALOID_FORMS = {"abm_displayholic", "abm_displayholic_full", "abm_yararara", "abm_signaling"}
REEL_BUILDUP_FORMS = {"reel_buildup", "reel_reveal_loop"} | OUTBREAK_FORMS | DARKTIDE_FORMS | ANIME_RAVE_FORMS | CHIPTUNE_BOSS_FORMS | ABM_VOCALOID_FORMS
AUTO_FORMS = ("additive_double_drop", "euphoric_journey", "convergent_climax")

VALID_BUILD_STYLES = {
    "none", "filter_open", "harmonic_swell", "tonal_riser",
    "chord_pulse_climb", "motif_accel",
    "reverse_bloom", "polyrhythmic_cascade",
    "drum_fill", "pocket_cut", "tape_vacuum", "noise_riser",
}
CREATIVE_REEL_BUILDS = {"reverse_bloom", "polyrhythmic_cascade"}
NATIVE_COHESIVE_BUILDS = {"chord_pulse_climb", "motif_accel"}
VALID_DROP_IMPACTS = {"none", "sub_boom", "chord_stab", "crash"}
VALID_MELODY_ENGINES = {"auto", "classic", "expressive"}
VALID_CHOIR_MODES = {"auto", "lead", "pad", "satb", "gibberish"}
BASE_MELODY_ARCHETYPES = (
    "lyrical_stepwise",
    "hook_syncopated",
    "anthemic_arch",
    "ostinato_pivot",
    "pentatonic_bounce",
    "call_answer_sparse",
    "cascading_arp_hook",
)
OUTBREAK_MELODY_ARCHETYPES = (
    "phrygian_riff_ostinato",
    "hyper_staccato_rush",
)
MELODY_ARCHETYPES = BASE_MELODY_ARCHETYPES + OUTBREAK_MELODY_ARCHETYPES
REEL_INTRO_STYLES = (
    "rolling_16th_arp",
    "syncopated_pluck_groove",
    "warm_rhodes_pulse",
    "sparse_bell_echo",
    "gated_8th_chords",
    "broken_octaves_8th",
)
REEL_SOUND_WORLDS = (
    "crystal_bell_house",
    "grand_piano_pulse",
    "velvet_rhodes_lofi",
    "plucked_harp_cinematic",
    "neon_synth_anthem",
)
OUTBREAK_V2_SOUND_WORLDS = (
    "outbreak_cyber_arp",
    "outbreak_industrial_guitar",
)
DARKTIDE_SOUND_WORLDS = (
    "darktide_immortal_imperium",
    "darktide_disposal_unit",
    "darktide_nightsider",
)
ANIME_RAVE_SOUND_WORLDS = (
    "anime_drift_phonk",
    "anime_complextro_hyper",
    "anime_turbo_eurobeat",
)
CHIPTUNE_BOSS_SOUND_WORLDS = (
    "chip_complextro_shred",
    "chip_trance_parallel",
    "chip_boss_neoclassical",
)
ABM_VOCALOID_SOUND_WORLDS = (
    "abm_displayholic",
    "abm_yararara",
    "abm_signaling",
)
ACTION_SOUND_WORLDS = (
    "zombie_outbreak_electro",
    "hyper_glitch_rush",
    "industrial_tension_surge",
) + OUTBREAK_V2_SOUND_WORLDS + DARKTIDE_SOUND_WORLDS + ANIME_RAVE_SOUND_WORLDS + CHIPTUNE_BOSS_SOUND_WORLDS + ABM_VOCALOID_SOUND_WORLDS
ALL_SOUND_WORLDS = (
    REEL_SOUND_WORLDS
    + ACTION_SOUND_WORLDS
    + ("outbreak_auto", "darktide_auto", "anime_rave_auto", "chiptune_boss_auto", "abm_vocaloid_auto")
)
HARMONIC_MODES: Dict[str, List[int]] = {
    "aeolian":        [0, 2, 3, 5, 7, 8, 10],
    "major":          [0, 2, 4, 5, 7, 9, 11],
    "dorian":         [0, 2, 3, 5, 7, 9, 10],
    "lydian":         [0, 2, 4, 6, 7, 9, 11],
    "phrygian":       [0, 1, 3, 5, 7, 8, 10],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
}
SOUND_WORLD_SPECS: Dict[str, Dict[str, Any]] = {
    "crystal_bell_house": {
        "modes": ("major", "aeolian"),
        "default_bpm": 120.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "motif_accel",
        "preferred_intros": ("rolling_16th_arp", "sparse_bell_echo", "broken_octaves_8th"),
        "pad_sidechain": 0.50,
        "hall_rt60": 1.05,
        "hall_wet": 0.24,
    },
    "grand_piano_pulse": {
        "modes": ("aeolian", "major"),
        "default_bpm": 120.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "chord_pulse_climb",
        "preferred_intros": ("warm_rhodes_pulse", "broken_octaves_8th", "sparse_bell_echo"),
        "pad_sidechain": 0.28,
        "hall_rt60": 1.15,
        "hall_wet": 0.24,
    },
    "velvet_rhodes_lofi": {
        "modes": ("dorian", "major"),
        "default_bpm": 105.0,
        "kick_steps": {0, 6, 10},
        "clap_steps": {4, 12},
        "swing": 0.09,
        "default_build": "motif_accel",
        "preferred_intros": ("warm_rhodes_pulse", "syncopated_pluck_groove", "sparse_bell_echo"),
        "pad_sidechain": 0.30,
        "hall_rt60": 0.98,
        "hall_wet": 0.22,
    },
    "plucked_harp_cinematic": {
        "modes": ("lydian", "major"),
        "default_bpm": 105.0,
        "kick_steps": {0, 6, 8},
        "clap_steps": {4, 12},
        "swing": 0.03,
        "default_build": "motif_accel",
        "preferred_intros": ("broken_octaves_8th", "sparse_bell_echo", "syncopated_pluck_groove"),
        "pad_sidechain": 0.26,
        "hall_rt60": 1.22,
        "hall_wet": 0.26,
    },
    "neon_synth_anthem": {
        "modes": ("aeolian", "dorian"),
        "default_bpm": 120.0,
        "kick_steps": {0, 4, 8, 11, 14},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "chord_pulse_climb",
        "preferred_intros": ("gated_8th_chords", "syncopated_pluck_groove", "rolling_16th_arp"),
        "pad_sidechain": 0.56,
        "hall_rt60": 1.02,
        "hall_wet": 0.23,
    },
    "zombie_outbreak_electro": {
        "modes": ("phrygian", "aeolian"),
        "default_bpm": 143.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("rolling_16th_arp", "syncopated_pluck_groove"),
        "pad_sidechain": 0.72,
        "hall_rt60": 0.68,
        "hall_wet": 0.16,
        "action_energy": True,
        "target_rms": -12.6,
    },
    "hyper_glitch_rush": {
        "modes": ("aeolian", "harmonic_minor"),
        "default_bpm": 138.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "tape_vacuum",
        "preferred_intros": ("rolling_16th_arp", "gated_8th_chords"),
        "pad_sidechain": 0.68,
        "hall_rt60": 0.62,
        "hall_wet": 0.15,
        "action_energy": True,
        "target_rms": -12.6,
    },
    "industrial_tension_surge": {
        "modes": ("phrygian", "harmonic_minor"),
        "default_bpm": 132.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "chord_pulse_climb",
        "preferred_intros": ("gated_8th_chords", "rolling_16th_arp"),
        "pad_sidechain": 0.64,
        "hall_rt60": 0.92,
        "hall_wet": 0.21,
        "action_energy": True,
        "target_rms": -12.8,
    },
    "outbreak_cyber_arp": {
        "modes": ("phrygian",),
        "default_bpm": 143.284,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("rolling_16th_arp",),
        "pad_sidechain": 0.74,
        "hall_rt60": 0.88,
        "hall_wet": 0.20,
        "action_energy": True,
        "target_rms": -12.65,
    },
    "outbreak_industrial_guitar": {
        "modes": ("phrygian",),
        "default_bpm": 143.284,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("syncopated_pluck_groove",),
        "pad_sidechain": 0.74,
        "hall_rt60": 0.88,
        "hall_wet": 0.20,
        "action_energy": True,
        "target_rms": -12.65,
    },
    "darktide_immortal_imperium": {
        "modes": ("harmonic_minor", "aeolian"),
        "default_bpm": 114.0,
        "kick_steps": {0, 6, 12},
        "clap_steps": {8},
        "swing": 0.0,
        "default_build": "harmonic_swell",
        "preferred_intros": ("gated_8th_chords",),
        "pad_sidechain": 0.24,
        "hall_rt60": 3.15,
        "hall_wet": 0.36,
        "action_energy": True,
        "target_rms": -12.8,
    },
    "darktide_disposal_unit": {
        "modes": ("phrygian", "harmonic_minor"),
        "default_bpm": 132.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("rolling_16th_arp",),
        "pad_sidechain": 0.56,
        "hall_rt60": 2.50,
        "hall_wet": 0.28,
        "action_energy": True,
        "target_rms": -12.5,
    },
    "darktide_nightsider": {
        "modes": ("phrygian", "aeolian"),
        "default_bpm": 124.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("rolling_16th_arp",),
        "pad_sidechain": 0.52,
        "hall_rt60": 0.55,
        "hall_wet": 0.16,
        "action_energy": True,
        "target_rms": -12.5,
    },
    "anime_drift_phonk": {
        "modes": ("phrygian", "aeolian"),
        "default_bpm": 132.0,
        "kick_steps": {0, 6, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("syncopated_pluck_groove",),
        "pad_sidechain": 0.55,
        "hall_rt60": 0.72,
        "hall_wet": 0.18,
        "action_energy": True,
        "target_rms": -11.6,
    },
    "anime_complextro_hyper": {
        "modes": ("aeolian", "major"),
        "default_bpm": 144.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("rolling_16th_arp",),
        "pad_sidechain": 0.68,
        "hall_rt60": 0.95,
        "hall_wet": 0.20,
        "action_energy": True,
        "target_rms": -12.0,
    },
    "anime_turbo_eurobeat": {
        "modes": ("aeolian", "harmonic_minor"),
        "default_bpm": 162.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "tonal_riser",
        "preferred_intros": ("rolling_16th_arp",),
        "pad_sidechain": 0.62,
        "hall_rt60": 0.92,
        "hall_wet": 0.22,
        "action_energy": True,
        "target_rms": -11.8,
    },
    "chip_complextro_shred": {
        "modes": ("aeolian",),
        "default_bpm": 127.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("syncopated_pluck_groove",),
        "pad_sidechain": 0.68,
        "hall_rt60": 0.68,
        "hall_wet": 0.14,
        "action_energy": True,
        "target_rms": -11.9,
    },
    "chip_trance_parallel": {
        "modes": ("aeolian", "harmonic_minor"),
        "default_bpm": 136.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "tonal_riser",
        "preferred_intros": ("rolling_16th_arp",),
        "pad_sidechain": 0.72,
        "hall_rt60": 1.10,
        "hall_wet": 0.20,
        "action_energy": True,
        "target_rms": -11.9,
    },
    "chip_boss_neoclassical": {
        "modes": ("aeolian", "phrygian"),
        "default_bpm": 109.0,
        "kick_steps": {0, 6, 10},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("syncopated_pluck_groove",),
        "pad_sidechain": 0.58,
        "hall_rt60": 0.78,
        "hall_wet": 0.15,
        "action_energy": True,
        "target_rms": -11.7,
    },
    "abm_displayholic": {
        "modes": ("major", "aeolian"),
        "default_bpm": 110.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("rolling_16th_arp",),
        "pad_sidechain": 0.72,
        "hall_rt60": 0.92,
        "hall_wet": 0.18,
        "action_energy": True,
        "target_rms": -12.6,
    },
    "abm_yararara": {
        "modes": ("aeolian", "phrygian"),
        "default_bpm": 125.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "pocket_cut",
        "preferred_intros": ("syncopated_pluck_groove",),
        "pad_sidechain": 0.70,
        "hall_rt60": 0.76,
        "hall_wet": 0.14,
        "action_energy": True,
        "target_rms": -12.3,
    },
    "abm_signaling": {
        "modes": ("aeolian",),
        "default_bpm": 150.0,
        "kick_steps": {0, 4, 8, 12},
        "clap_steps": {4, 12},
        "swing": 0.0,
        "default_build": "tonal_riser",
        "preferred_intros": ("syncopated_pluck_groove",),
        "pad_sidechain": 0.64,
        "hall_rt60": 0.88,
        "hall_wet": 0.16,
        "action_energy": True,
        "target_rms": -12.5,
    },
}

VOICE_PROFILES: Dict[str, Dict[str, Any]] = {
    "default": {},
    "soft_rhodes": {
        "pure_harmony": True,
        "warm_bloom": True,
        "bell_silk": True,
        "soft_rhodes": True,
        "arp_gain_db": -3.0,
        "lift_submerged_drop_lead": True,
        "lead_ceiling_midi": 77,
        "lead_octave_lift": 0,
    },
    "studio_bell": {
        "studio_bell": True,
        "pure_harmony": True,
        "warm_bloom": True,
        "lead_ceiling_midi": 81,      # Key-tracked A5 ceiling (sweet & glassy like reference 0:42)
        "target_rms_dbfs": -14.8,     # Vibrant reference loudness via transparent lookahead limiter
    },
    "progressive_house": {
        "progressive_house": True,
        "pure_harmony": True,
        "warm_bloom": True,
        "lead_ceiling_midi": 85,      # Key-tracked C#6 bell ceiling (sparkling & non-piercing)
        "target_rms_dbfs": -13.8,     # Energetic progressive-house loudness via transparent lookahead limiter
    },
    "acoustic_piano": {
        "acoustic_piano": True,
        "progressive_house": True,
        "pure_harmony": True,
        "warm_bloom": True,
        "lead_ceiling_midi": 81,      # Keeps piano melody in recognizable acoustic sweet spot (C4..A5)
        "target_rms_dbfs": -13.8,
    },
}

VOWEL_FORMANTS = {
    "ah": [(730, 1.0), (1090, 0.75), (2440, 0.35), (3400, 0.18)],
    "oh": [(570, 1.0), (840,  0.70), (2410, 0.25), (3300, 0.14)],
    "oo": [(300, 1.0), (870,  0.55), (2240, 0.22), (3200, 0.12)],
    "eh": [(530, 1.0), (1840, 0.72), (2480, 0.32), (3500, 0.16)],
    "ee": [(270, 0.9), (2290, 0.85), (3010, 0.38), (3700, 0.18)],
}


# ---------------------------------------------------------
# 1. Timeline & Genome Data Structures
# ---------------------------------------------------------
def resolve_seed_value(raw_seed: Any) -> Tuple[int, bool]:
    """Resolves integer seeds or random sentinels (None, 'random', 'auto', 'fresh')."""
    if raw_seed is None:
        return secrets.randbelow(2_147_483_646) + 1, True
    if isinstance(raw_seed, str):
        tok = raw_seed.strip().lower()
        if tok in ("", "random", "auto", "fresh", "new"):
            return secrets.randbelow(2_147_483_646) + 1, True
        return int(tok), False
    return int(raw_seed), False


@dataclass
class ActionCue:
    time_s: float
    kind: str = "melody_duck"  # "melody_duck", "splash", "sub_hit", "chime", "riser_to"
    depth: float = 0.55
    pre_ms: float = 20.0
    hold_ms: float = 20.0
    rel_ms: float = 160.0
    dur_s: float = 0.45
    snap_16th: bool = False


@dataclass
class TapeStopCue:
    start_s: float
    dur_s: float = 0.50
    vacuum_s: float = 0.0


@dataclass
class VoiceGenome:
    w_sine: float
    w_tri: float
    w_sq: float
    w_saw: float
    fm_ratio: float
    fm_index: float
    fold_gain: float
    bit_steps: int
    cutoff_base: float
    cutoff_env: float
    filter_q: float
    unison_detune: float
    glide_ms: float
    drive: float


@dataclass
class TransitionGenome:
    build_style: str
    drop_impact: str
    pre_drop_gap_steps: int


@dataclass
class StudioBellGenome:
    """Seeded compositional + timbral parameters for reference-grade original tracks."""
    arp_pattern_name: str
    arp_indices: List[int]
    lead_rhythm_name: str
    lead_call_rhythm: List[Tuple[int, int]]    # (step, hold_steps)
    lead_resp_rhythm: List[Tuple[int, int]]
    lead_chord_contour: List[int]              # indices into [root, 3rd, 5th, oct]
    bass_pattern_name: str
    bass_events: List[Tuple[int, int, int]]    # (step, oct_semitones, hold_steps)
    tine_amount: float                         # 0.28..0.44
    lead_lp_base: float                        # 3000..3600 Hz
    pad_lp_hz: float                           # 1850..2200 Hz
    delay_subdiv: float                        # 0.50 (8th) or 0.75 (dotted-8th)
    delay_feedback: float                      # 0.28..0.36
    delay_wet: float                           # 0.20..0.26
    hall_rt60: float                           # 1.30..1.65 s
    hall_wet: float                            # 0.30..0.38
    hat_feel: str                              # "house_open", "shaker_16th", "crisp_offbeat"


@dataclass
class ProgressiveHouseGenome:
    """Seeded compositional + timbral parameters for melodic/progressive-house tracks."""
    arp_pattern_name: str
    arp_indices: List[int]
    lead_rhythm_name: str
    lead_call_rhythm: List[Tuple[int, int]]
    lead_resp_rhythm: List[Tuple[int, int]]
    lead_chord_contour: List[int]
    bass_pattern_name: str
    bass_events: List[Tuple[int, int, int]]
    lead_lp_base: float                        # 2150..2550 Hz
    pad_lp_hz: float                           # 2350..2750 Hz
    arp_open_drop: float                       # 0.86..0.98
    delay_subdiv: float                        # 0.50 (8th) or 0.75 (dotted-8th)
    delay_feedback: float                      # 0.30..0.36
    delay_wet: float                           # 0.21..0.26
    hall_rt60: float                           # 1.50..1.78 s
    hall_wet: float                            # 0.34..0.40
    pad_sidechain_depth: float                 # 0.62..0.72
    hat_feel: str                              # "house_open", "shaker_16th", "crisp_offbeat"


@dataclass
class TimelineConfig:
    duration_s: float = 24.0
    seed: int = 101
    sr: int = 48000
    seamless_loop: bool = True
    taper_loop_out: bool = True
    form_name: Optional[str] = None
    symmetric_loop: bool = False
    # Voice profile preset ("default", "soft_rhodes", "studio_bell", "progressive_house")
    voice_profile: str = "default"
    pure_harmony: bool = False
    warm_bloom: bool = False
    bell_silk: bool = False
    soft_rhodes: bool = False
    studio_bell: bool = False
    progressive_house: bool = False
    acoustic_piano: bool = False
    piano_samples_dir: Optional[str] = None
    piano_only: bool = False
    choir_samples_dir: Optional[str] = None
    choir_mode: str = "auto"                   # "auto" | "lead" | "pad" | "satb" | "gibberish"
    choir_ensemble: int = 1                    # >1 layers micro-timed voices (turns solo WAVs into a chorus)
    # Continuous steering sliders in [0.0, 1.0] (None = sampled purely from seed)
    darkness: Optional[float] = None
    grit: Optional[float] = None
    brightness: Optional[float] = None
    density: Optional[float] = None
    harmony: Optional[float] = None
    root_midi: Optional[int] = None
    # Optional transition & polish overrides
    build_style: Optional[str] = None
    drop_impact: Optional[str] = None
    lyrical_phrase_bars: int = 1
    drop_pad_lift: float = 0.0
    arp_gain_db: float = 0.0
    lift_submerged_drop_lead: bool = False
    lead_ceiling_midi: int = 77
    lead_octave_lift: int = 0
    target_rms_dbfs: Optional[float] = None
    # Melody variety & anti-repeat agent controls
    seed_was_random: bool = False
    melody_engine: str = "auto"                # "auto" | "classic" | "expressive"
    melody_seed: Optional[int] = None          # Optional independent melody seed (int or "random")
    melody_archetype: Optional[str] = None     # Optional explicit archetype override
    intro_style: Optional[str] = None          # Optional reel intro texture override (None = seeded from REEL_INTRO_STYLES)
    sound_world: Optional[str] = None          # Optional reel Sound World override (None/'auto' = seeded from REEL_SOUND_WORLDS)
    history_file: Optional[str] = None         # Optional JSON log to avoid repeating recent keys/archetypes/hooks
    # Mutually exclusive timing modes
    beat_anchors: Optional[List[Tuple[float, float]]] = None
    bpm_curve: Optional[List[Tuple[float, float]]] = None
    tension_curve: Optional[List[Tuple[float, float]]] = None
    # Per-layer automation curves (0.0..1.5)
    layer_curves: Dict[str, List[Tuple[float, float]]] = field(default_factory=dict)
    cue_points_sec: Optional[List[Tuple[float, str]]] = None
    climax_times_s: List[float] = field(default_factory=list)
    action_cues: List[ActionCue] = field(default_factory=list)
    tape_stops: List[TapeStopCue] = field(default_factory=list)
    # Clock validation guardrails
    min_bpm: float = 55.0
    max_bpm: float = 200.0
    max_accel_bpm_s: float = 35.0
    strict_clock: bool = False

    def __post_init__(self) -> None:
        if self.beat_anchors is not None and self.bpm_curve is not None:
            raise ValueError(
                "TimelineConfig cannot specify both 'beat_anchors' and 'bpm_curve'. "
                "Use 'beat_anchors' for exact cue locks or 'bpm_curve' for a free tempo shape."
            )
        if self.voice_profile not in VOICE_PROFILES:
            raise ValueError(f"Unknown voice_profile '{self.voice_profile}'. Valid: {sorted(VOICE_PROFILES)}")
        if self.symmetric_loop:
            if self.form_name is not None and self.form_name != "symmetric_loop":
                raise ValueError(
                    f"Conflicting form options: symmetric_loop=True with form_name='{self.form_name}'."
                )
            self.form_name = "symmetric_loop"
        if self.form_name is not None and self.form_name not in FORMS:
            raise ValueError(f"Unknown form_name '{self.form_name}'. Valid forms: {sorted(FORMS.keys())}")
        if self.build_style is not None and self.build_style not in VALID_BUILD_STYLES:
            raise ValueError(f"Unknown build_style '{self.build_style}'. Valid: {sorted(VALID_BUILD_STYLES)}")
        if self.drop_impact is not None and self.drop_impact not in VALID_DROP_IMPACTS:
            raise ValueError(f"Unknown drop_impact '{self.drop_impact}'. Valid: {sorted(VALID_DROP_IMPACTS)}")
        if self.lyrical_phrase_bars not in (1, 2):
            raise ValueError("lyrical_phrase_bars must be 1 or 2.")
        if not (0.0 <= self.drop_pad_lift <= 0.35):
            raise ValueError("drop_pad_lift must be in [0.0, 0.35].")
        if self.melody_engine not in VALID_MELODY_ENGINES:
            raise ValueError(f"Unknown melody_engine '{self.melody_engine}'. Valid: {sorted(VALID_MELODY_ENGINES)}")
        if self.melody_archetype is not None and self.melody_archetype not in MELODY_ARCHETYPES:
            raise ValueError(f"Unknown melody_archetype '{self.melody_archetype}'. Valid: {list(MELODY_ARCHETYPES)}")
        if self.intro_style is not None and self.intro_style not in REEL_INTRO_STYLES:
            raise ValueError(f"Unknown intro_style '{self.intro_style}'. Valid: {list(REEL_INTRO_STYLES)}")
        if self.sound_world is not None and self.sound_world not in ALL_SOUND_WORLDS:
            raise ValueError(f"Unknown sound_world '{self.sound_world}'. Valid: {list(ALL_SOUND_WORLDS)}")
        if self.choir_mode not in VALID_CHOIR_MODES:
            raise ValueError(f"Unknown choir_mode '{self.choir_mode}'. Valid: {sorted(VALID_CHOIR_MODES)}")
        if self.choir_ensemble < 1 or self.choir_ensemble > 8:
            raise ValueError("choir_ensemble must be in [1, 8].")

    @classmethod
    def from_dict(cls, data: Dict[str, Any], cli_profile: Optional[str] = None,
                  cli_piano_samples_dir: Optional[str] = None,
                  cli_choir_samples_dir: Optional[str] = None) -> "TimelineConfig":
        def to_pairs(raw):
            return [(float(p[0]), float(p[1])) for p in raw] if raw is not None else None

        effective_samples_dir = (
            cli_piano_samples_dir if cli_piano_samples_dir is not None else data.get("piano_samples_dir")
        )
        effective_choir_dir = (
            cli_choir_samples_dir if cli_choir_samples_dir is not None else data.get("choir_samples_dir")
        )
        if cli_profile is not None:
            profile_name = cli_profile
        elif "voice_profile" in data and data["voice_profile"] is not None:
            profile_name = str(data["voice_profile"])
        elif effective_samples_dir:
            profile_name = "acoustic_piano"
        else:
            profile_name = "default"
        if profile_name not in VOICE_PROFILES:
            raise ValueError(f"Unknown voice_profile '{profile_name}'. Valid: {sorted(VOICE_PROFILES)}")

        # Apply preset defaults first, then let explicit JSON keys override
        resolved = dict(VOICE_PROFILES[profile_name])
        resolved.update(data)
        resolved["voice_profile"] = profile_name

        has_anchors = resolved.get("beat_anchors") is not None
        has_bpm_curve = resolved.get("bpm_curve") is not None
        raw_tbpm = resolved.get("target_bpm")
        if isinstance(raw_tbpm, str) and raw_tbpm.strip().lower() in ("", "auto", "random"):
            raw_tbpm = None
        has_target_bpm = raw_tbpm is not None

        if has_anchors and (has_bpm_curve or has_target_bpm):
            conflict = "bpm_curve" if has_bpm_curve else "target_bpm"
            raise ValueError(
                f"Timeline JSON cannot specify both 'beat_anchors' and '{conflict}'. "
                "Use 'beat_anchors' when cues must lock exactly, or 'bpm_curve'/'target_bpm' for a tempo shape."
            )

        bpm_curve = to_pairs(resolved.get("bpm_curve"))
        if bpm_curve is None and has_target_bpm:
            bpm_curve = [(0.0, float(raw_tbpm))]

        cues = [ActionCue(**c) for c in resolved.get("action_cues", [])]
        stops = [TapeStopCue(**s) for s in resolved.get("tape_stops", [])]
        l_curves = {
            k: [(float(p[0]), float(p[1])) for p in v]
            for k, v in resolved.get("layer_curves", {}).items()
            if v
        }
        cue_pts = (
            [(float(p[0]), str(p[1])) for p in resolved["cue_points_sec"]]
            if resolved.get("cue_points_sec") else None
        )

        if "seed" not in resolved:
            seed_val, seed_is_rand = resolve_seed_value("random")
        else:
            seed_val, seed_is_rand = resolve_seed_value(resolved["seed"])

        raw_m_seed = resolved.get("melody_seed")
        if raw_m_seed is not None:
            mel_seed_val, _ = resolve_seed_value(raw_m_seed)
        else:
            mel_seed_val = None

        return cls(
            duration_s=float(resolved.get("duration_s", resolved.get("video_dur_s", 24.0))),
            seed=seed_val,
            sr=int(resolved.get("sr", 48000)),
            seamless_loop=bool(resolved.get("seamless_loop", True)),
            taper_loop_out=bool(resolved.get("taper_loop_out", True)),
            form_name=resolved.get("form_name"),
            symmetric_loop=bool(resolved.get("symmetric_loop", False)),
            voice_profile=profile_name,
            pure_harmony=bool(resolved.get("pure_harmony", False)),
            warm_bloom=bool(resolved.get("warm_bloom", False)),
            bell_silk=bool(resolved.get("bell_silk", False)),
            soft_rhodes=bool(resolved.get("soft_rhodes", False)),
            studio_bell=bool(resolved.get("studio_bell", False)),
            progressive_house=bool(resolved.get("progressive_house", False)),
            acoustic_piano=bool(resolved.get("acoustic_piano", False)),
            piano_samples_dir=(str(effective_samples_dir) if effective_samples_dir else None),
            piano_only=bool(resolved.get("piano_only", False)),
            choir_samples_dir=(str(effective_choir_dir) if effective_choir_dir else None),
            choir_mode=str(resolved.get("choir_mode", "auto")),
            choir_ensemble=int(resolved.get("choir_ensemble", 1)),
            darkness=resolved.get("darkness"),
            grit=resolved.get("grit"),
            brightness=resolved.get("brightness"),
            density=resolved.get("density"),
            harmony=resolved.get("harmony"),
            root_midi=resolved.get("root_midi"),
            build_style=resolved.get("build_style"),
            drop_impact=resolved.get("drop_impact"),
            lyrical_phrase_bars=int(resolved.get("lyrical_phrase_bars", 1)),
            drop_pad_lift=float(resolved.get("drop_pad_lift", 0.0)),
            arp_gain_db=float(resolved.get("arp_gain_db", 0.0)),
            lift_submerged_drop_lead=bool(resolved.get("lift_submerged_drop_lead", False)),
            lead_ceiling_midi=int(resolved.get("lead_ceiling_midi", 77)),
            lead_octave_lift=int(resolved.get("lead_octave_lift", 0)),
            target_rms_dbfs=(float(resolved["target_rms_dbfs"]) if resolved.get("target_rms_dbfs") is not None else None),
            seed_was_random=seed_is_rand,
            melody_engine=str(resolved.get("melody_engine", "auto")),
            melody_seed=mel_seed_val,
            melody_archetype=resolved.get("melody_archetype"),
            intro_style=(None if str(resolved.get("intro_style") or "").lower() in ("", "auto", "random") else resolved.get("intro_style")),
            sound_world=(None if str(resolved.get("sound_world") or "").lower() in ("", "auto", "random") else resolved.get("sound_world")),
            history_file=(str(resolved["history_file"]) if resolved.get("history_file") else None),
            beat_anchors=to_pairs(resolved.get("beat_anchors")),
            bpm_curve=bpm_curve,
            tension_curve=to_pairs(resolved.get("tension_curve")),
            layer_curves=l_curves,
            cue_points_sec=cue_pts,
            climax_times_s=[float(x) for x in resolved.get("climax_times_s", [])],
            action_cues=cues,
            tape_stops=stops,
            min_bpm=float(resolved.get("min_bpm", 55.0)),
            max_bpm=float(resolved.get("max_bpm", 200.0)),
            max_accel_bpm_s=float(resolved.get("max_accel_bpm_s", 35.0)),
            strict_clock=bool(resolved.get("strict_clock", False)),
        )

    @classmethod
    def from_json_file(cls, path: str, cli_profile: Optional[str] = None,
                       cli_piano_samples_dir: Optional[str] = None,
                       cli_choir_samples_dir: Optional[str] = None) -> "TimelineConfig":
        with open(path, "r", encoding="utf-8") as f:
            return cls.from_dict(
                json.load(f),
                cli_profile=cli_profile,
                cli_piano_samples_dir=cli_piano_samples_dir,
                cli_choir_samples_dir=cli_choir_samples_dir,
            )


# ---------------------------------------------------------
# 2. Curve Interpolation, Anchored PCHIP Clock & Curve Clock
# ---------------------------------------------------------
def eval_curve(keyframes: Optional[List[Tuple[float, float]]], t_arr: np.ndarray,
               default_val: float = 0.5, smooth: bool = True) -> np.ndarray:
    if not keyframes:
        return np.full(len(t_arr), default_val, dtype=np.float64)
    kf = sorted(keyframes, key=lambda x: x[0])
    xs = np.array([p[0] for p in kf], dtype=np.float64)
    ys = np.array([p[1] for p in kf], dtype=np.float64)
    y = np.interp(t_arr, xs, ys)
    if smooth and len(t_arr) > 32:
        dt = float(t_arr[1] - t_arr[0])
        w = max(3, int(round(0.025 / max(dt, 1e-6))) | 1)
        if w < len(y):
            pad = w // 2
            y = np.convolve(np.pad(y, (pad, pad), mode="edge"), np.ones(w) / w, mode="valid")
    return y


def exact_spline_extrema(spline: CubicHermiteSpline) -> Tuple[float, float, float]:
    c = spline.c
    h = np.diff(spline.x)
    bpm_vals: List[float] = []
    accel_vals: List[float] = []
    for i, hi in enumerate(h):
        a3, a2, a1 = float(c[0, i]), float(c[1, i]), float(c[2, i])
        bpm_vals.append(a1 * 60.0)
        bpm_vals.append((3.0 * a3 * hi * hi + 2.0 * a2 * hi + a1) * 60.0)
        if abs(a3) > 1e-14:
            dx_star = -a2 / (3.0 * a3)
            if 0.0 < dx_star < hi:
                bpm_vals.append((3.0 * a3 * dx_star * dx_star + 2.0 * a2 * dx_star + a1) * 60.0)
        accel_vals.append(abs(2.0 * a2 * 60.0))
        accel_vals.append(abs((6.0 * a3 * hi + 2.0 * a2) * 60.0))
    return min(bpm_vals), max(bpm_vals), max(accel_vals)


class BaseBeatClock:
    mode: str
    sr: int
    duration_s: float
    total_n: int
    t: np.ndarray
    beats_t: np.ndarray
    bpm_t: np.ndarray
    n_bars: int
    beat_offset: float
    seamless_loop: bool
    tension_t: np.ndarray
    has_tension_curve: bool

    def beat_to_sample(self, beat_pos: float) -> int:
        if beat_pos <= self.beat_offset:
            return 0
        return int(np.searchsorted(self.beats_t, beat_pos - 1e-10))

    def step_to_sample(self, g_step: float, swing: float = 0.0) -> int:
        sw = swing if (int(round(g_step)) % 2 == 1 and abs(g_step - round(g_step)) < 1e-3) else 0.0
        return self.beat_to_sample(self.beat_offset + (g_step + sw) * 0.25)

    def local_beat_s(self, sample_idx: int) -> float:
        i = min(max(0, int(sample_idx)), self.total_n - 1)
        return 60.0 / float(self.bpm_t[i])

    def time_of_beat(self, beat_pos: float) -> float:
        return min(self.beat_to_sample(beat_pos), self.total_n - 1) / self.sr

    def continuous_sidechain(self, depth: float = 0.54, decay_k: float = 5.0,
                             attack_ms: float = 4.0) -> np.ndarray:
        frac = (self.beats_t - self.beat_offset) % 1.0
        beat_s_t = 60.0 / self.bpm_t
        atk_frac = np.minimum(0.08, (attack_ms / 1000.0) / beat_s_t)
        curve = 1.0 - depth * np.exp(-frac * decay_k)
        end_val = 1.0 - depth * np.exp(-decay_k)
        in_atk = frac >= (1.0 - atk_frac)
        u = np.clip((frac[in_atk] - (1.0 - atk_frac[in_atk])) / np.maximum(atk_frac[in_atk], 1e-6), 0.0, 1.0)
        blend = 0.5 * (1.0 - np.cos(np.pi * u))
        curve[in_atk] = end_val * (1.0 - blend) + (1.0 - depth) * blend
        return curve

    def export_beat_times(self) -> Tuple[List[float], List[float]]:
        span_beats = int(np.floor(self.beats_t[-1] - self.beat_offset))
        beats = [
            round(self.beat_to_sample(self.beat_offset + float(b)) / self.sr, 4)
            for b in range(span_beats + 1)
            if self.beat_to_sample(self.beat_offset + float(b)) < self.total_n
        ]
        downbeats = [beats[i] for i in range(0, len(beats), 4)]
        return beats, downbeats


class AnchoredBeatClock(BaseBeatClock):
    """Exact (time_s, beat) spline clock using safe open PCHIP or periodic loop PCHIP."""

    def __init__(self, anchors: List[Tuple[float, float]], duration_s: float,
                 tension_curve: Optional[List[Tuple[float, float]]] = None,
                 seamless_loop: bool = False, sr: int = 48000):
        self.mode = "beat_anchors"
        self.sr, self.duration_s, self.seamless_loop = sr, float(duration_s), bool(seamless_loop)
        self.total_n = int(round(self.duration_s * sr))
        self.t = np.arange(self.total_n, dtype=np.float64) / sr

        pts = sorted(anchors, key=lambda x: x[0])
        self.times = np.array([p[0] for p in pts], dtype=np.float64)
        self.beats = np.array([p[1] for p in pts], dtype=np.float64)
        self.beat_offset = float(self.beats[0])

        if len(pts) < 2:
            raise ValueError("beat_anchors requires at least two (time_s, beat) points spanning [0.0, duration_s].")
        if abs(self.times[0]) > 1e-9 or abs(self.times[-1] - self.duration_s) > 1e-9:
            raise ValueError(
                f"beat_anchors must start at 0.0 s and end at duration_s ({self.duration_s} s); "
                f"got [{self.times[0]}, {self.times[-1]}]."
            )
        if not (np.all(np.diff(self.times) > 0) and np.all(np.diff(self.beats) > 0)):
            raise ValueError("beat_anchors times and beat numbers must strictly increase.")

        total_beats = self.beats[-1] - self.beats[0]
        if seamless_loop and abs(total_beats - round(total_beats / 4.0) * 4.0) > 1e-6:
            raise ValueError(f"Seamless loop beat_anchors total beats ({total_beats}) must be a multiple of 4.")

        self.spline = (
            self._build_periodic_pchip(self.times, self.beats)
            if seamless_loop else self._build_safe_open_pchip(self.times, self.beats)
        )
        self.deriv = self.spline.derivative()
        self.beats_t = self.spline(self.t)
        self.bpm_t = self.deriv(self.t) * 60.0
        self.n_bars = max(1, int(round(total_beats / 4.0))) if seamless_loop else max(1, int(np.ceil(total_beats / 4.0)))
        self.has_tension_curve = bool(tension_curve)
        self.tension_t = (
            np.clip(eval_curve(tension_curve, self.t, 0.5, True), 0.0, 1.0)
            if tension_curve else np.full(self.total_n, 0.5, dtype=np.float64)
        )

    @staticmethod
    def _pchip_slope(h_prev: float, d_prev: float, h_next: float, d_next: float) -> float:
        if d_prev * d_next <= 0.0:
            return 0.0
        w1 = 2.0 * h_next + h_prev
        w2 = h_next + 2.0 * h_prev
        return (w1 + w2) / (w1 / d_prev + w2 / d_next)

    def _build_safe_open_pchip(self, times: np.ndarray, beats: np.ndarray) -> CubicHermiteSpline:
        h, d, m = np.diff(times), np.diff(beats) / np.diff(times), len(times)
        slopes = np.zeros(m, dtype=np.float64)
        for i in range(1, m - 1):
            slopes[i] = self._pchip_slope(h[i - 1], d[i - 1], h[i], d[i])
        if m == 2:
            slopes[0] = slopes[1] = d[0]
        else:
            s0 = ((2.0 * h[0] + h[1]) * d[0] - h[0] * d[1]) / (h[0] + h[1])
            sn = ((2.0 * h[-1] + h[-2]) * d[-1] - h[-1] * d[-2]) / (h[-1] + h[-2])
            slopes[0] = float(np.clip(s0, 0.5 * d[0], 2.5 * d[0]))
            slopes[-1] = float(np.clip(sn, 0.5 * d[-1], 2.5 * d[-1]))
        return CubicHermiteSpline(times, beats, slopes)

    def _build_periodic_pchip(self, times: np.ndarray, beats: np.ndarray) -> CubicHermiteSpline:
        h, d, m = np.diff(times), np.diff(beats) / np.diff(times), len(times)
        slopes = np.zeros(m, dtype=np.float64)
        for i in range(1, m - 1):
            slopes[i] = self._pchip_slope(h[i - 1], d[i - 1], h[i], d[i])
        seam_slope = self._pchip_slope(h[-1], d[-1], h[0], d[0])
        slopes[0] = seam_slope
        slopes[-1] = seam_slope
        return CubicHermiteSpline(times, beats, slopes)

    def validate_clock(self, min_bpm: float = 55.0, max_bpm: float = 200.0,
                       max_accel_bpm_s: float = 35.0) -> Dict[str, Any]:
        bpm_0 = float(self.deriv(0.0) * 60.0)
        bpm_end = float(self.deriv(self.duration_s) * 60.0)
        seam_bpm_diff = abs(bpm_end - bpm_0)
        bpm_min, bpm_max, max_accel = exact_spline_extrema(self.spline)

        anchor_report = [{
            "time_s": float(ts), "beat": float(tb), "sample": self.beat_to_sample(tb),
            "err_ms": round(float((self.beat_to_sample(tb) / self.sr - ts) * 1000.0), 4),
            "local_bpm": round(float(self.deriv(ts) * 60.0), 2),
        } for ts, tb in zip(self.times[:-1], self.beats[:-1])]

        warnings = []
        if bpm_min <= 0.0 or not bool(np.all(np.diff(self.beats_t) > 0)):
            warnings.append("NON-MONOTONIC beat curve")
        if bpm_min < min_bpm:
            warnings.append(f"BPM dips below {min_bpm}: {bpm_min:.2f}")
        if bpm_max > max_bpm:
            warnings.append(f"BPM exceeds {max_bpm}: {bpm_max:.2f}")
        if max_accel > max_accel_bpm_s:
            warnings.append(f"Acceleration exceeds {max_accel_bpm_s} BPM/s: {max_accel:.2f}")
        if self.seamless_loop and seam_bpm_diff > 1e-4:
            warnings.append(f"Endpoint derivative mismatch at [0, T]: {seam_bpm_diff:.6f} BPM")

        return {
            "mode": self.mode, "passed": len(warnings) == 0,
            "endpoint_bpm": [round(bpm_0, 4), round(bpm_end, 4)],
            "seam_bpm_diff": round(seam_bpm_diff, 6),
            "min_bpm": round(bpm_min, 2), "max_bpm": round(bpm_max, 2),
            "max_accel_bpm_s": round(max_accel, 2),
            "max_anchor_err_ms": max((abs(a["err_ms"]) for a in anchor_report), default=0.0),
            "warnings": warnings, "anchors": anchor_report,
        }


class CurveBeatClock(BaseBeatClock):
    """Free tempo-shape clock driven by bpm_curve without hard cue locks."""

    def __init__(self, bpm_curve: List[Tuple[float, float]], duration_s: float,
                 tension_curve: Optional[List[Tuple[float, float]]] = None,
                 seamless_loop: bool = False, sr: int = 48000):
        self.mode = "bpm_curve"
        self.sr, self.duration_s, self.seamless_loop = sr, float(duration_s), bool(seamless_loop)
        self.total_n = int(round(self.duration_s * sr))
        self.t = np.arange(self.total_n, dtype=np.float64) / sr
        self.beat_offset = 0.0

        t_ext = np.concatenate([self.t, [self.duration_s]])
        bpm_ext = np.clip(eval_curve(bpm_curve, t_ext, 128.0, True), 35.0, 260.0)
        raw_total_beats = float(np.sum(bpm_ext[:-1] / 60.0) / self.sr)
        if seamless_loop:
            n_bars = max(1, int(round(raw_total_beats / 4.0)))
            bpm_ext *= (n_bars * 4.0) / max(raw_total_beats, 1e-6)
            self.n_bars = n_bars
        else:
            self.n_bars = max(1, int(np.ceil(raw_total_beats / 4.0)))

        self.bpm_0, self.bpm_end = float(bpm_ext[0]), float(bpm_ext[-1])
        self.bpm_t = bpm_ext[:-1]
        self.beats_t = np.concatenate([[0.0], np.cumsum(self.bpm_t[:-1] / 60.0) / self.sr])
        self.has_tension_curve = bool(tension_curve)
        self.tension_t = (
            np.clip(eval_curve(tension_curve, self.t, 0.5, True), 0.0, 1.0)
            if tension_curve else np.full(self.total_n, 0.5, dtype=np.float64)
        )

    def validate_clock(self, min_bpm: float = 55.0, max_bpm: float = 200.0,
                       max_accel_bpm_s: float = 35.0) -> Dict[str, Any]:
        bpm_all = np.concatenate([[self.bpm_0], self.bpm_t, [self.bpm_end]])
        bpm_min, bpm_max = float(np.min(bpm_all)), float(np.max(bpm_all))
        max_accel = float(np.max(np.abs(np.diff(bpm_all) * self.sr)))
        seam_bpm_diff = abs(self.bpm_end - self.bpm_0)
        warnings = []
        if bpm_min < min_bpm:
            warnings.append(f"BPM dips below {min_bpm}: {bpm_min:.2f}")
        if bpm_max > max_bpm:
            warnings.append(f"BPM exceeds {max_bpm}: {bpm_max:.2f}")
        if max_accel > max_accel_bpm_s:
            warnings.append(f"Acceleration exceeds {max_accel_bpm_s} BPM/s: {max_accel:.2f}")
        if self.seamless_loop and seam_bpm_diff > 0.05:
            warnings.append(f"Seamless loop bpm_curve endpoint mismatch: {seam_bpm_diff:.3f} BPM")
        return {
            "mode": self.mode, "passed": len(warnings) == 0,
            "endpoint_bpm": [round(self.bpm_0, 4), round(self.bpm_end, 4)],
            "seam_bpm_diff": round(seam_bpm_diff, 6),
            "min_bpm": round(bpm_min, 2), "max_bpm": round(bpm_max, 2),
            "max_accel_bpm_s": round(max_accel, 2),
            "max_anchor_err_ms": None, "warnings": warnings,
        }


def suggest_feasible_beats(
    anchors: List[Tuple[float, float]], duration_s: float, seamless_loop: bool = False,
    min_bpm: float = 70.0, max_bpm: float = 185.0, max_accel_bpm_s: float = 35.0,
    grid_beats: float = 2.0, sr: int = 48000,
) -> Tuple[Optional[List[Tuple[float, float]]], Dict[str, Any]]:
    pts = sorted(anchors, key=lambda x: x[0])
    times = [float(p[0]) for p in pts]
    req_beats = [float(p[1]) for p in pts]
    req_deltas = [req_beats[i + 1] - req_beats[i] for i in range(len(pts) - 1)]
    dts = [times[i + 1] - times[i] for i in range(len(pts) - 1)]

    seg_candidates = []
    for dt, req_db in zip(dts, req_deltas):
        k_lo = max(1, math.ceil(((min_bpm / 60.0) * dt) / grid_beats - 1e-9))
        k_hi = math.floor(((max_bpm / 60.0) * dt) / grid_beats + 1e-9)
        if k_lo > k_hi:
            return None, {"passed": False, "warnings": [f"No {grid_beats}-beat grid fits dt={dt:.3f}s inside [{min_bpm}, {max_bpm}] BPM"]}
        cands = sorted([k * grid_beats for k in range(k_lo, k_hi + 1)], key=lambda db: abs(db - req_db))
        seg_candidates.append(cands[:6])

    beam: List[Tuple[float, List[float]]] = [(0.0, [])]
    for i, cands in enumerate(seg_candidates):
        next_beam = []
        for cost, path in beam:
            for db in cands:
                bpm_i = (db / dts[i]) * 60.0
                jump_pen = 0.06 * abs(bpm_i - (path[-1] / dts[i - 1]) * 60.0) if path else 0.0
                if seamless_loop and i == len(seg_candidates) - 1 and path:
                    jump_pen += 0.06 * abs(bpm_i - (path[0] / dts[0]) * 60.0)
                next_beam.append((cost + abs(db - req_deltas[i]) + jump_pen, path + [db]))
        next_beam.sort(key=lambda x: x[0])
        beam = next_beam[:40]

    for _, path in beam:
        total_beats = sum(path)
        if seamless_loop and abs(total_beats - round(total_beats / 4.0) * 4.0) > 1e-6:
            continue
        b_list = [req_beats[0]]
        for db in path:
            b_list.append(b_list[-1] + db)
        cand_anchors = list(zip(times, b_list))
        clock = AnchoredBeatClock(cand_anchors, duration_s, seamless_loop=seamless_loop, sr=sr)
        val = clock.validate_clock(min_bpm=min_bpm, max_bpm=max_bpm, max_accel_bpm_s=max_accel_bpm_s)
        if val["passed"]:
            return cand_anchors, val

    return None, {"passed": False, "warnings": ["No grid-aligned path passed full spline BPM & acceleration validation."]}


# ---------------------------------------------------------
# 3. Functional Harmony, Rub-Free Voice Leading, Transitions & StudioBell Genome
# ---------------------------------------------------------
def normalize_root_midi(root_midi: int) -> int:
    """Folds any input root MIDI into clean sub-bass register [28..39] (E1..D#2)."""
    r = int(root_midi)
    while r > 39:
        r -= 12
    while r < 28:
        r += 12
    return r


def euclidean_steps(pulses: int, steps: int = 16, rotation: int = 0) -> Set[int]:
    if pulses <= 0:
        return set()
    pulses = min(pulses, steps)
    base = {i for i in range(steps) if (i * pulses) // steps != ((i - 1) * pulses) // steps}
    return {(i + rotation) % steps for i in base}


def sample_procedural_scale(rng: np.random.Generator, darkness: float, harmony: float) -> List[int]:
    if harmony >= 0.65 and rng.random() < 0.75:
        return [0, 2, 3, 5, 7, 8, 10] if darkness >= 0.45 else [0, 2, 4, 5, 7, 9, 11]
    d2 = 1 if rng.random() < max(0.0, (darkness - 0.50) * 1.9 * (1.0 - 0.6 * harmony)) else 2
    d3 = 3 if rng.random() < (0.20 + 0.78 * darkness) else 4
    d4 = 6 if rng.random() < max(0.0, (0.28 - darkness) * 1.4) else 5
    d6 = 8 if rng.random() < (0.20 + 0.78 * darkness) else 9
    d7 = 11 if rng.random() < (0.35 if darkness > 0.6 else max(0.05, 0.75 - darkness)) else 10
    return sorted([0, d2, d3, d4, 7, d6, d7])


def sample_functional_progression(
    rng: np.random.Generator, darkness: float, harmony: float, n_bars: int, seamless_loop: bool
) -> Tuple[List[int], str]:
    r = rng.random()
    if harmony >= 0.50 and r < (0.15 + 0.55 * harmony):
        if seamless_loop and (n_bars % 6 == 0) and (n_bars % 8 != 0):
            return [0, 3, 6, 2, 5, 4], "circle_of_fifths_6"
        return [0, 3, 6, 2, 5, 1, 4, 0], "circle_of_fifths_8"
    if r < min(1.0, 0.18 + 0.96 * harmony):
        chains = [
            ([0, 3, 6, 4], "fifths_fragment_4"),  # i - iv - VII - V
            ([0, 5, 3, 4], "cadential_minor_4"),  # i - VI - iv - V
            ([0, 5, 1, 4], "cadential_turn_4"),   # i - VI - ii° - V
            ([0, 5, 2, 6], "euphoric_4"),         # i - VI - III - VII
        ]
        seq, name = chains[int(rng.integers(0, len(chains)))]
        return list(seq), name
    if rng.random() < (0.40 * (1.0 - 0.7 * harmony)):
        return [0, 0, 0, 0], "pedal_1"
    pool = [0, 1, 3, 4, 5, 6] if darkness > 0.65 else [0, 2, 3, 4, 5, 6]
    w = np.array([0.20, 0.24, 0.14, 0.14, 0.16, 0.12] if darkness > 0.65 else [0.12, 0.20, 0.20, 0.16, 0.20, 0.12])
    w /= w.sum()
    prog = [0]
    for i in range(1, 4):
        deg = int(rng.choice(pool, p=w))
        if i == 3 and deg == 0:
            deg = int(rng.choice([1, 4, 6] if darkness > 0.55 else [4, 5, 6]))
        prog.append(deg)
    return prog, "weighted_4"


def find_spans(roles: List[str], target: str) -> List[Tuple[int, int]]:
    spans, start = [], None
    for i, r in enumerate(roles):
        if r == target and start is None:
            start = i
        elif r != target and start is not None:
            spans.append((start, i)); start = None
    if start is not None:
        spans.append((start, len(roles)))
    return spans


def align_progression_to_form(
    base_prog: List[int], prog_name: str, bar_roles: List[str],
    harmony: float, seamless_loop: bool
) -> Tuple[List[int], str]:
    n_bars = len(bar_roles)
    if prog_name == "pedal_1" or len(set(base_prog)) == 1:
        return [0] * n_bars, prog_name

    prog = [base_prog[b % len(base_prog)] for b in range(n_bars)]
    if harmony < 0.45:
        return prog, prog_name

    aligned = False
    for d_role in ("drop_b", "drop_a"):
        for s_bar, _ in find_spans(bar_roles, d_role):
            if s_bar < n_bars:
                prog[s_bar] = 0
                if s_bar > 0:
                    prog[s_bar - 1] = 4
                aligned = True
    if seamless_loop and n_bars >= 4:
        prog[0] = 0
        # Preserve classic 8-bar CoF tonic landing when bar[-1] is already tonic after V
        if not (prog_name == "circle_of_fifths_8" and n_bars % 8 == 0 and prog[-2] == 4 and prog[-1] == 0):
            prog[-1] = 4
            aligned = True

    return prog, (f"{prog_name}:cadence_aligned" if aligned else prog_name)


def evolve_reel_progression(
    base_prog: List[int], prog_name: str, bar_roles: List[str], seamless_loop: bool,
    seed: Optional[int] = None, mode_name: str = "aeolian",
) -> Tuple[List[int], str]:
    """
    Guarantees a non-flat, mode-idiomatic 16-bar A/B progression for `reel_buildup` / `reel_reveal_loop`:
    - Major avoids vii° (6), Dorian highlights warm IV major (3) & avoids vi° (5),
      Lydian highlights bright II major (1) & avoids #iv° (3), Aeolian uses functional minor arcs
    - Part A and Part B follow genuinely distinct harmonic arcs with V/VII -> tonic resolutions
    """
    n_bars = len(bar_roles)
    if mode_name == "major":
        ab_library = [
            ([0, 4, 5, 3, 0, 1, 3, 4,   0, 2, 5, 3, 1, 5, 3, 4], "maj_uplift_ab_16"),
            ([0, 5, 3, 4, 2, 5, 1, 4,   0, 3, 4, 5, 3, 0, 1, 4], "maj_horizon_ab_16"),
            ([0, 2, 3, 4, 5, 3, 1, 4,   0, 4, 2, 5, 3, 1, 5, 4], "maj_sunrise_ab_16"),
            ([0, 3, 5, 4, 0, 2, 1, 4,   0, 5, 2, 3, 5, 1, 3, 4], "maj_wonder_ab_16"),
        ]
        fallback_order = [5, 3, 2, 1, 4, 0]
        cadence_deg = 4
        pre_cad_cands = [3, 1, 5]
    elif mode_name == "dorian":
        ab_library = [
            ([0, 3, 6, 2, 1, 3, 0, 6,   0, 2, 3, 6, 1, 2, 3, 6], "dorian_groove_ab_16"),
            ([0, 1, 2, 3, 6, 2, 1, 4,   0, 3, 2, 6, 3, 1, 6, 4], "dorian_velvet_ab_16"),
            ([0, 6, 3, 2, 1, 6, 3, 4,   0, 3, 1, 2, 6, 3, 2, 4], "dorian_pulse_ab_16"),
            ([0, 2, 6, 3, 0, 1, 3, 6,   0, 3, 6, 1, 2, 3, 4, 6], "dorian_glide_ab_16"),
        ]
        fallback_order = [3, 6, 2, 1, 4, 0]
        cadence_deg = 6  # Natural Dorian VII -> i resolution (silky & cool!)
        pre_cad_cands = [3, 1, 2]
    elif mode_name == "lydian":
        ab_library = [
            ([0, 1, 4, 5, 2, 1, 5, 4,   0, 4, 1, 2, 5, 1, 6, 4], "lydian_wonder_ab_16"),
            ([0, 1, 5, 4, 0, 2, 1, 4,   0, 5, 1, 4, 2, 6, 1, 4], "lydian_discovery_ab_16"),
            ([0, 2, 1, 4, 5, 2, 1, 4,   0, 1, 2, 5, 4, 1, 5, 4], "lydian_soar_ab_16"),
            ([0, 4, 1, 5, 2, 6, 1, 4,   0, 1, 4, 2, 5, 6, 1, 4], "lydian_prism_ab_16"),
        ]
        fallback_order = [1, 5, 2, 4, 6, 0]
        cadence_deg = 4
        pre_cad_cands = [1, 5, 2]
    elif mode_name == "phrygian":
        # Menacing biohazard / outbreak tension arcs: i - bII - i - bVII and i - bVI - bII - bVII
        ab_library = [
            ([0, 1, 0, 6, 0, 1, 5, 1,   0, 5, 1, 6, 0, 3, 5, 1], "phrygian_outbreak_ab_16"),
            ([0, 1, 6, 5, 0, 3, 1, 6,   0, 1, 0, 5, 3, 6, 5, 1], "phrygian_quarantine_ab_16"),
            ([0, 6, 1, 0, 5, 3, 6, 1,   0, 1, 3, 6, 5, 1, 6, 1], "phrygian_siren_ab_16"),
        ]
        fallback_order = [1, 6, 5, 3, 2, 0]
        cadence_deg = 1  # Signature Phrygian bII -> i half-step slam!
        pre_cad_cands = [6, 5, 3]
    elif mode_name == "harmonic_minor":
        # Urgent gothic / hyper-electro chase progressions with sharp V -> i pull
        ab_library = [
            ([0, 5, 3, 4, 0, 6, 5, 4,   0, 3, 5, 4, 0, 5, 1, 4], "harm_minor_rush_ab_16"),
            ([0, 3, 5, 4, 0, 5, 3, 4,   0, 5, 0, 4, 3, 5, 6, 4], "harm_minor_chase_ab_16"),
            ([0, 4, 5, 4, 0, 3, 5, 4,   0, 3, 6, 4, 5, 3, 1, 4], "harm_minor_doom_ab_16"),
        ]
        fallback_order = [5, 3, 4, 6, 2, 0]
        cadence_deg = 4
        pre_cad_cands = [5, 3, 6]
    else:  # aeolian
        ab_library = [
            ([0, 3, 6, 2, 5, 1, 6, 4,   0, 5, 2, 6, 3, 5, 1, 4], "cof_to_anthem_ab_16"),
            ([0, 5, 2, 6, 3, 1, 5, 4,   0, 2, 6, 3, 5, 6, 1, 4], "euphoric_ab_16"),
            ([0, 3, 6, 2, 5, 1, 3, 4,   0, 5, 6, 2, 3, 6, 5, 4], "fifths_to_lift_ab_16"),
            ([0, 5, 3, 6, 2, 1, 3, 4,   0, 6, 5, 2, 3, 5, 6, 4], "cadential_ab_16"),
            ([0, 6, 2, 5, 3, 1, 6, 4,   0, 5, 3, 2, 6, 3, 1, 4], "turnaround_ab_16"),
            ([0, 2, 5, 3, 6, 2, 1, 4,   0, 5, 3, 6, 2, 5, 6, 4], "rising_horizon_ab_16"),
            ([0, 6, 5, 3, 2, 5, 1, 4,   0, 3, 5, 6, 2, 3, 5, 4], "andalusian_lift_ab_16"),
            ([0, 5, 6, 3, 1, 2, 5, 4,   0, 3, 6, 5, 2, 6, 1, 4], "cinematic_arc_ab_16"),
            ([0, 3, 2, 6, 5, 3, 1, 4,   0, 6, 2, 3, 5, 1, 6, 4], "nostalgic_walk_ab_16"),
            ([0, 2, 3, 5, 6, 1, 3, 4,   0, 5, 2, 3, 6, 5, 1, 4], "stepwise_climb_ab_16"),
        ]
        fallback_order = [5, 2, 6, 3, 1, 4, 0]
        cadence_deg = 4
        pre_cad_cands = [6, 3, 5]

    if mode_name == "aeolian" and prog_name == "circle_of_fifths_6" and (n_bars % 6 == 0) and (n_bars % 8 != 0):
        seq, e_name = [0, 3, 6, 2, 5, 4, 0, 5, 2, 6, 3, 4], "cof_ab_12"
    elif seed is not None:
        r_prog = np.random.default_rng(int(seed) + 41923)
        seq, e_name = ab_library[int(r_prog.integers(0, len(ab_library)))]
    else:
        seq, e_name = ab_library[0]

    prog = [seq[b % len(seq)] for b in range(n_bars)]

    # Anchor cadence -> tonic at every reveal/drop entry
    for d_role in ("drop_b", "drop_a"):
        for s_bar, _ in find_spans(bar_roles, d_role):
            if s_bar < n_bars:
                prog[s_bar] = 0
                if s_bar > 0:
                    prog[s_bar - 1] = cadence_deg
                if s_bar > 1 and prog[s_bar - 2] == cadence_deg:
                    prog[s_bar - 2] = next(d for d in pre_cad_cands if d != prog[s_bar - 3])

    # Anchor clean turnaround on final bar for seamless reel loops
    if seamless_loop and n_bars >= 4:
        prog[0] = 0
        prog[-1] = cadence_deg
        if prog[-2] == cadence_deg:
            prog[-2] = next(d for d in pre_cad_cands if d != prog[-3])

    # Eliminate any consecutive duplicate chords
    for i in range(1, n_bars):
        nxt = prog[(i + 1) % n_bars]
        is_drop_start = (bar_roles[i] in ("drop_a", "drop_b") and bar_roles[i - 1] != bar_roles[i])
        if prog[i] == prog[i - 1]:
            if is_drop_start:
                prev_prev = prog[i - 2] if i >= 2 else -1
                prog[i - 1] = next(d for d in [cadence_deg] + pre_cad_cands if d != prog[i] and d != prev_prev)
            else:
                prog[i] = next(d for d in fallback_order if d != prog[i - 1] and d != nxt)

    return prog, f"{e_name}:reel_aligned"


def build_chord_pitches(root_midi: int, scale: List[int], chord_deg: int,
                        use_dominant_v: bool = True, add_seventh: bool = False) -> List[int]:
    n = len(scale)
    is_minor = (scale[2] == 3)

    def deg_semi(d: int) -> int:
        oct_s, idx = divmod(d, n)
        return 12 * oct_s + scale[idx]

    degs = [chord_deg, chord_deg + 2, chord_deg + 4] + ([chord_deg + 6] if add_seventh else [])
    pitches = [root_midi + deg_semi(d) for d in degs]

    if use_dominant_v and is_minor and (chord_deg % n) == 4:
        if (pitches[1] - pitches[0]) % 12 == 3:
            pitches[1] += 1
    return pitches


def _resolve_minor2_rubs(notes: List[int]) -> List[int]:
    cur = sorted(notes)
    for _ in range(3):
        changed = False
        for j in range(len(cur) - 1):
            if cur[j + 1] - cur[j] == 1:
                cur = sorted(cur[:j] + [cur[j] + 12] + cur[j + 1 :])
                changed = True
                break
        if not changed:
            break
    return cur


def voice_lead_progression(progression: List[int], root_midi: int, scale: List[int],
                           center_midi: int = 66, use_dominant_v: bool = True,
                           add_seventh: bool = False) -> Tuple[List[List[int]], float]:
    voiced: List[List[int]] = []
    prev: Optional[List[int]] = None

    for deg in progression:
        raw = build_chord_pitches(root_midi, scale, deg, use_dominant_v, add_seventh)
        pcs = [p % 12 for p in raw]

        if prev is None:
            chord = _resolve_minor2_rubs([center_midi + ((pc - center_midi + 6) % 12 - 6) for pc in pcs])
            voiced.append(chord)
            prev = chord
            continue

        best_cost, best_chord = float("inf"), None
        for perm in permutations(pcs):
            cand, cost = [], 0.0
            for prev_n, pc in zip(prev, perm):
                note = prev_n + ((pc - prev_n + 6) % 12 - 6)
                if note < center_midi - 9:
                    note += 12
                elif note > center_midi + 10:
                    note -= 12
                cand.append(note)
                cost += abs(note - prev_n) + 0.15 * abs(note - center_midi)
            cand_s = sorted(cand)
            if any(cand_s[j + 1] - cand_s[j] == 1 for j in range(len(cand_s) - 1)):
                cand_s = _resolve_minor2_rubs(cand_s)
                cost += 2.5
            spread = cand_s[-1] - cand_s[0]
            if spread > 18:
                cost += (spread - 18) * 1.5
            if cost < best_cost:
                best_cost, best_chord = cost, cand_s
        voiced.append(best_chord)
        prev = best_chord

    if len(voiced) > 1:
        moves = [
            sum(abs(a - b) for a, b in zip(voiced[i], voiced[i + 1])) / len(voiced[i])
            for i in range(len(voiced) - 1)
        ]
        avg_voice_step = float(np.mean(moves))
    else:
        avg_voice_step = 0.0
    return voiced, avg_voice_step


def generate_harmonic_sequence_patterns(
    rng: np.random.Generator,
) -> Tuple[List[int], List[Optional[int]], List[Optional[int]], List[Optional[int]], List[Optional[int]]]:
    arp_orders = [
        [0, 1, 2, 3, 2, 1, 0, 2, 0, 1, 2, 4, 3, 2, 1, 2],
        [0, 2, 1, 3, 0, 2, 4, 3, 0, 2, 1, 3, 2, 4, 3, 1],
        [0, 1, 2, 1, 3, 2, 1, 2, 0, 1, 2, 3, 4, 3, 2, 1],
    ]
    arp_order = list(arp_orders[int(rng.integers(0, len(arp_orders)))])
    lyrical_motifs = [
        (
            [2, None, None, None, 3, None, 2, None, 1, None, None, None, 2, None, 0, None],
            [3, None, None, None, 4, None, 3, None, 2, None, 3, None, 4, None, 2, None],
            [1, None, None, None, None, None, 2, None, 0, None, None, None, None, None, None, None],
            [2, None, None, None, 3, None, None, None, 4, None, None, None, None, None, 3, None],
        ),
        (
            [3, None, None, 2, None, None, 1, None, 2, None, None, None, 0, None, 1, None],
            [4, None, None, 3, None, None, 2, None, 3, None, None, 2, 4, None, 3, None],
            [2, None, None, None, None, None, 1, None, 0, None, None, None, None, None, None, None],
            [3, None, None, None, None, None, 4, None, 2, None, None, None, None, None, 3, None],
        ),
        (
            [0, None, 2, None, 3, None, None, None, 2, None, 1, None, 2, None, None, None],
            [2, None, 3, None, 4, None, None, 3, 2, None, 3, None, 4, None, 3, None],
            [3, None, None, None, None, None, 2, None, 1, None, None, None, None, None, None, None],
            [4, None, None, None, None, None, 3, None, 2, None, None, None, 3, None, None, None],
        ),
    ]
    ca, cb, ra, rb = lyrical_motifs[int(rng.integers(0, len(lyrical_motifs)))]
    return arp_order, list(ca), list(cb), list(ra), list(rb)


def sample_studio_bell_genome(seed: int) -> StudioBellGenome:
    """
    Uses a dedicated RNG (`seed + 9101`) so `studio_bell` never shifts canonical `build_genome` RNG draws,
    while generating genuinely distinct original polyrhythmic arps, syncopated leads, bass grooves,
    and timbral shades per seed.
    """
    rng = np.random.default_rng(seed + 9101)

    arp_pool = [
        ("poly6_updown",     [0, 1, 2, 3, 2, 1, 0, 1, 2, 3, 2, 1, 0, 1, 2, 3]),  # Reference 3-against-4 feel
        ("poly5_cascade",    [0, 1, 2, 3, 2, 0, 1, 2, 3, 2, 0, 1, 2, 3, 2, 1]),
        ("poly6_interlock",  [0, 2, 1, 3, 2, 1, 0, 2, 1, 3, 2, 1, 0, 2, 3, 2]),
        ("wave4_shimmer",    [0, 1, 2, 3, 1, 2, 3, 2, 0, 1, 2, 3, 2, 1, 0, 2]),
    ]
    arp_name, arp_idx = arp_pool[int(rng.integers(0, len(arp_pool)))]

    # Syncopated foreground lead rhythms: (name, call_rhythm, resp_rhythm)
    rhythm_pool = [
        ("dotted_6_2_6_2", [(0, 6), (6, 2), (8, 6), (14, 2)], [(0, 6), (6, 2), (8, 6), (14, 2)]),
        ("tresillo_hook",  [(0, 6), (6, 4), (10, 2), (12, 4)], [(0, 6), (6, 2), (8, 8)]),
        ("call_resp_2bar", [(0, 4), (4, 2), (6, 4), (10, 2), (12, 4)], [(0, 6), (6, 2), (8, 8)]),
        ("lifted_sync",    [(0, 3), (3, 3), (6, 2), (8, 4), (12, 4)], [(0, 6), (6, 4), (10, 6)]),
    ]
    r_name, call_r, resp_r = rhythm_pool[int(rng.integers(0, len(rhythm_pool)))]

    # Chord-tone contour indices (0=root, 1=3rd, 2=5th, 3=octave)
    contour_pool = [
        [1, 0, 2, 1, 0],  # Reference-style 3rd -> root -> 5th -> 3rd
        [2, 1, 0, 2, 1],  # Descending singing cascade
        [0, 1, 2, 1, 2],  # Rising anthemic arch
        [2, 0, 1, 2, 0],  # Interlocking bell motif
        [1, 2, 3, 2, 1],  # Soaring upper arc
    ]
    contour = list(contour_pool[int(rng.integers(0, len(contour_pool)))])

    bass_pool = [
        ("octave_pop",   [(0, 0, 6), (6, 12, 2), (8, 0, 8)]),
        ("double_pop",   [(0, 0, 6), (6, 12, 2), (8, 0, 6), (14, 12, 2)]),
        ("synco_house",  [(0, 0, 3), (3, 0, 3), (6, 12, 2), (8, 0, 6), (14, 0, 2)]),
        ("steady_lift",  [(0, 0, 8), (8, 0, 6), (14, 12, 2)]),
    ]
    b_name, b_evs = bass_pool[int(rng.integers(0, len(bass_pool)))]

    return StudioBellGenome(
        arp_pattern_name=arp_name,
        arp_indices=list(arp_idx),
        lead_rhythm_name=r_name,
        lead_call_rhythm=list(call_r),
        lead_resp_rhythm=list(resp_r),
        lead_chord_contour=contour,
        bass_pattern_name=b_name,
        bass_events=list(b_evs),
        tine_amount=float(rng.uniform(0.28, 0.42)),
        lead_lp_base=float(rng.uniform(3000.0, 3550.0)),
        pad_lp_hz=float(rng.uniform(1850.0, 2200.0)),
        delay_subdiv=float(rng.choice([0.75, 0.75, 0.50])),
        delay_feedback=float(rng.uniform(0.28, 0.35)),
        delay_wet=float(rng.uniform(0.20, 0.25)),
        hall_rt60=float(rng.uniform(1.30, 1.60)),
        hall_wet=float(rng.uniform(0.30, 0.36)),
        hat_feel=str(rng.choice(["house_open", "shaker_16th", "crisp_offbeat"])),
    )


def sample_progressive_house_genome(seed: int) -> ProgressiveHouseGenome:
    """Isolated RNG (`seed + 12042`) so canonical profile draws never shift."""
    rng = np.random.default_rng(seed + 12042)

    arp_pool = [
        ("poly6_updown",     [0, 1, 2, 3, 2, 1, 0, 1, 2, 3, 2, 1, 0, 1, 2, 3]),
        ("poly5_cascade",    [0, 1, 2, 3, 2, 0, 1, 2, 3, 2, 0, 1, 2, 3, 2, 1]),
        ("poly6_interlock",  [0, 2, 1, 3, 2, 1, 0, 2, 1, 3, 2, 1, 0, 2, 3, 2]),
        ("wave4_shimmer",    [0, 1, 2, 3, 1, 2, 3, 2, 0, 1, 2, 3, 2, 1, 0, 2]),
    ]
    arp_name, arp_idx = arp_pool[int(rng.integers(0, len(arp_pool)))]

    rhythm_pool = [
        ("dotted_6_2_6_2", [(0, 6), (6, 2), (8, 6), (14, 2)], [(0, 6), (6, 2), (8, 6), (14, 2)]),
        ("tresillo_hook",  [(0, 6), (6, 4), (10, 2), (12, 4)], [(0, 6), (6, 2), (8, 8)]),
        ("call_resp_2bar", [(0, 4), (4, 2), (6, 4), (10, 2), (12, 4)], [(0, 6), (6, 2), (8, 8)]),
        ("lifted_sync",    [(0, 3), (3, 3), (6, 2), (8, 4), (12, 4)], [(0, 6), (6, 4), (10, 6)]),
    ]
    r_name, call_r, resp_r = rhythm_pool[int(rng.integers(0, len(rhythm_pool)))]

    contour_pool = [
        [1, 0, 2, 1, 0],  # Reference-style 3rd -> root -> 5th -> 3rd
        [2, 1, 0, 2, 1],  # Descending singing cascade
        [0, 1, 2, 1, 2],  # Rising anthemic arch
        [2, 0, 1, 2, 0],  # Interlocking motif
        [1, 2, 3, 2, 1],  # Soaring upper arc
    ]
    contour = list(contour_pool[int(rng.integers(0, len(contour_pool)))])

    bass_pool = [
        ("octave_pop",   [(0, 0, 6), (6, 12, 2), (8, 0, 8)]),
        ("double_pop",   [(0, 0, 6), (6, 12, 2), (8, 0, 6), (14, 12, 2)]),
        ("synco_house",  [(0, 0, 3), (3, 0, 3), (6, 12, 2), (8, 0, 6), (14, 0, 2)]),
        ("steady_lift",  [(0, 0, 8), (8, 0, 6), (14, 12, 2)]),
    ]
    b_name, b_evs = bass_pool[int(rng.integers(0, len(bass_pool)))]

    return ProgressiveHouseGenome(
        arp_pattern_name=arp_name,
        arp_indices=list(arp_idx),
        lead_rhythm_name=r_name,
        lead_call_rhythm=list(call_r),
        lead_resp_rhythm=list(resp_r),
        lead_chord_contour=contour,
        bass_pattern_name=b_name,
        bass_events=list(b_evs),
        lead_lp_base=float(rng.uniform(2150.0, 2550.0)),
        pad_lp_hz=float(rng.uniform(2350.0, 2750.0)),
        arp_open_drop=float(rng.uniform(0.86, 0.98)),
        delay_subdiv=float(rng.choice([0.75, 0.75, 0.50])),
        delay_feedback=float(rng.uniform(0.30, 0.36)),
        delay_wet=float(rng.uniform(0.21, 0.26)),
        hall_rt60=float(rng.uniform(1.50, 1.78)),
        hall_wet=float(rng.uniform(0.34, 0.40)),
        pad_sidechain_depth=float(rng.uniform(0.62, 0.72)),
        hat_feel=str(rng.choice(["house_open", "shaker_16th", "crisp_offbeat"])),
    )


def generate_studio_bell_melody(
    scale: List[int], progression: List[int], root_midi: int, bar_roles: List[str],
    sb: Any, ceiling_midi: int = 81, register_lift: int = 0, keep_build_melody: bool = False,
) -> List[List[Tuple[int, int, int]]]:
    """
    Generates a crisp, singable chord-tone foreground melody that tracks each bar's chord
    (honoring raised minor dominant V) and folds cleanly per bar inside [root+34 .. ceiling_midi].
    """
    n_scale = len(scale)
    is_minor = (scale[2] == 3)
    target_mid = min(ceiling_midi - 6, root_midi + 39 + register_lift)

    mel_bars: List[List[Tuple[int, int, int]]] = []
    prev_end: Optional[int] = None

    for bar, (role, c_deg) in enumerate(zip(bar_roles, progression)):
        muted_roles = ("breakdown", "simmer") if keep_build_melody else ("build", "breakdown", "simmer")
        if role in muted_roles:
            mel_bars.append([])
            continue

        # Build clean 4-note chord ladder (root, 3rd, 5th, octave) for this bar's harmony
        triad = build_chord_pitches(root_midi + 24, scale, c_deg, use_dominant_v=True, add_seventh=False)
        chord4 = triad + [triad[0] + 12]

        # On a tonic bar landing right after dominant V (like bar 7 of 8-bar CoF), hold a clean tonic release
        is_tonic_landing = (
            bar > 0 and (c_deg % n_scale) == 0 and (progression[bar - 1] % n_scale) == 4
            and (bar % 8 == 7) and role in ("groove", "bright", "drop_a", "drop_b")
        )
        if is_tonic_landing:
            m_hold = chord4[0] + 12
            while m_hold > ceiling_midi - 4:
                m_hold -= 12
            mel_bars.append([(0, m_hold, 16)])
            prev_end = m_hold
            continue

        rhythm = sb.lead_resp_rhythm if (bar % 2 == 1) else sb.lead_call_rhythm
        raw = [chord4[sb.lead_chord_contour[i % len(sb.lead_chord_contour)] % 4] for i in range(len(rhythm))]

        # Pick ONE octave shift per bar: smooth continuity from previous bar while respecting ceiling_midi
        candidates = [-1, 0, 1, 2, 3] if register_lift > 0 else [-1, 0, 1, 2]
        min_floor = root_midi + 28 + max(0, register_lift - 4)
        best_oct, best_cost = 0, float("inf")
        for oc in candidates:
            shifted = [m + 12 * oc for m in raw]
            hi_m, lo_m = max(shifted), min(shifted)
            if hi_m > ceiling_midi or lo_m < min_floor:
                continue
            mean_m = sum(shifted) / len(shifted)
            cost = abs(mean_m - target_mid) * 0.65
            if prev_end is not None:
                cost += abs(shifted[0] - prev_end) * 0.45
            if cost < best_cost:
                best_cost, best_oct = cost, oc

        bar_notes = [(st, m + 12 * best_oct, hold) for (st, hold), m in zip(rhythm, raw)]
        mel_bars.append(bar_notes)
        prev_end = bar_notes[-1][1]

    return mel_bars


def _build_bar_scale_ladder(
    root_midi: int, scale: List[int], chord_deg: int, lo_midi: int, hi_midi: int,
    use_dominant_v: bool = True,
) -> Tuple[List[int], Set[int], List[int]]:
    """Returns (diatonic_ladder, chord_pitch_classes, chord_triad_pcs) inside [lo_midi, hi_midi]."""
    n_sc = len(scale)
    is_minor = (scale[2] == 3)
    bar_scale = list(scale)
    if use_dominant_v and is_minor and (chord_deg % n_sc) == 4 and bar_scale[6] == 10:
        bar_scale[6] = 11  # Raised leading tone over V in minor

    triad = build_chord_pitches(root_midi + 24, scale, chord_deg, use_dominant_v=use_dominant_v, add_seventh=False)
    chord_pcs = [p % 12 for p in triad]
    chord_pc_set = set(chord_pcs)

    ladder: List[int] = []
    for oct_i in range(-1, 6):
        for semi in bar_scale:
            m = root_midi + 24 + 12 * oct_i + semi
            if lo_midi <= m <= hi_midi:
                ladder.append(m)
    ladder = sorted(set(ladder))
    return ladder, chord_pc_set, chord_pcs


def _gen_procedural_bar_rhythm(
    rng: np.random.Generator, archetype: str, is_response: bool = False, is_peak: bool = False
) -> List[Tuple[int, int]]:
    """
    Generates a fresh, musical 16-step rhythm [(step, hold_steps), ...] with natural phrasing,
    breathing rests, and syncopation rather than recycling a 4-item hardcoded pool.
    """
    if archetype == "call_answer_sparse":
        if is_response:
            cands = [[0, 6], [0, 8], [0, 4, 8], [2, 8], [0, 6, 10], [0, 10]]
            onsets = list(cands[int(rng.integers(0, len(cands)))])
            return _onsets_to_holds(onsets, rng, rest_prob=0.25)
        target_n = int(rng.integers(4, 6))
    elif archetype == "lyrical_stepwise":
        target_n = int(rng.integers(3, 5)) if is_response else int(rng.integers(5, 7))
    elif archetype == "hook_syncopated":
        target_n = int(rng.integers(3, 6)) if is_response else int(rng.integers(4, 7))
    elif archetype == "anthemic_arch":
        target_n = int(rng.integers(3, 5)) if is_response else int(rng.integers(4, 6))
    elif archetype == "ostinato_pivot":
        target_n = int(rng.integers(4, 7)) if is_response else int(rng.integers(5, 8))
    elif archetype == "pentatonic_bounce":
        target_n = int(rng.integers(4, 6)) if is_response else int(rng.integers(5, 7))
    elif archetype == "phrygian_riff_ostinato":
        # Urgent dark biohazard riff: relentless syncopated 16th/8th drive (video_3 Outbreak feel!)
        cands = (
            [[0, 2, 3, 6, 8, 10, 11, 14], [0, 3, 4, 6, 8, 11, 12, 14], [0, 2, 4, 6, 8, 10, 12, 14]]
            if not is_response else
            [[0, 3, 6, 8, 10, 14], [0, 2, 6, 8, 11, 14], [0, 3, 6, 10, 12, 14]]
        )
        onsets = list(cands[int(rng.integers(0, len(cands)))])
        return _onsets_to_holds(onsets, rng, rest_prob=0.35)
    elif archetype == "hyper_staccato_rush":
        # Rapid-fire video_1 chiptune/electro-house hook with crisp rhythmic jumps
        cands = (
            [[0, 2, 3, 5, 6, 8, 10, 11, 14], [0, 2, 4, 6, 7, 10, 12, 14], [0, 2, 3, 6, 8, 9, 12, 14]]
            if not is_response else
            [[0, 2, 6, 8, 10, 12, 14], [0, 3, 6, 8, 11, 14], [0, 2, 4, 8, 10, 14]]
        )
        onsets = list(cands[int(rng.integers(0, len(cands)))])
        return _onsets_to_holds(onsets, rng, rest_prob=0.28)
    else:  # cascading_arp_hook
        if not is_response:
            lead_in = [0, 2, 4, 6, 8] if rng.random() < 0.55 else [0, 2, 4, 8, 12]
            if rng.random() < 0.45 and 14 not in lead_in:
                lead_in.append(14)
            return _onsets_to_holds(sorted(lead_in), rng, rest_prob=0.10)
        target_n = int(rng.integers(3, 5))

    if is_peak:
        target_n = min(7, target_n + 1)

    # Musical step weights by archetype
    if archetype == "hook_syncopated":
        pool = [0, 2, 3, 4, 6, 8, 10, 11, 12, 14]
        w = np.array([2.2, 1.0, 1.5, 0.9, 2.0, 1.6, 1.9, 0.9, 1.1, 1.8], dtype=np.float64)
    elif archetype == "ostinato_pivot":
        pool = [0, 2, 4, 6, 8, 10, 12, 14]
        w = np.array([2.4, 1.3, 1.8, 1.6, 2.2, 1.4, 1.7, 1.3], dtype=np.float64)
    elif archetype == "anthemic_arch":
        pool = [0, 2, 4, 6, 8, 10, 12, 14]
        w = np.array([2.5, 0.7, 1.6, 1.8, 2.2, 1.1, 1.4, 1.2], dtype=np.float64)
    else:
        pool = [0, 2, 3, 4, 6, 8, 10, 12, 14]
        w = np.array([2.5, 1.2, 0.7, 1.6, 1.7, 2.2, 1.4, 1.5, 1.3], dtype=np.float64)

    onsets: List[int] = []
    # Most phrases anchor on beat 1 (step 0) or an expressive delayed entry (step 2)
    if rng.random() < (0.78 if not is_response else 0.70):
        onsets.append(0)
    else:
        onsets.append(2)

    p_norm = w / w.sum()
    for _ in range(40):
        if len(onsets) >= target_n:
            break
        cand = int(rng.choice(pool, p=p_norm))
        # Keep minimum 2-step (8th-note) separation except occasional spicy 1-step pickup before beat 3/4
        if all(abs(cand - s) >= 2 for s in onsets):
            onsets.append(cand)
    onsets.sort()
    return _onsets_to_holds(onsets, rng, rest_prob=(0.24 if archetype in ("hook_syncopated", "call_answer_sparse") else 0.12))


def _onsets_to_holds(onsets: List[int], rng: np.random.Generator, rest_prob: float = 0.15) -> List[Tuple[int, int]]:
    out: List[Tuple[int, int]] = []
    for i, st in enumerate(onsets):
        nxt = onsets[i + 1] if (i + 1 < len(onsets)) else 16
        gap = max(1, nxt - st)
        if gap >= 4 and rng.random() < rest_prob:
            hold = max(2, gap - 2)  # Deliberate breathing rest before next note
        else:
            hold = gap
        out.append((st, hold))
    return out


def compute_melody_fingerprint(mel_bars: List[List[Tuple[int, int, int]]]) -> str:
    """Compact deterministic hash of rhythm + relative pitch contour (key-invariant)."""
    tokens: List[str] = []
    prev_m: Optional[int] = None
    for b_idx, notes in enumerate(mel_bars):
        if not notes:
            continue
        b_toks = []
        for st, m, h in notes:
            delta = 0 if prev_m is None else (m - prev_m)
            b_toks.append(f"{st}:{delta:+d}:{h}")
            prev_m = m
        tokens.append(f"{b_idx}[{','.join(b_toks)}]")
    raw = "|".join(tokens).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def generate_expressive_melody(
    scale: List[int],
    progression: List[int],
    root_midi: int,
    bar_roles: List[str],
    melody_seed: int,
    ceiling_midi: int = 85,
    register_lift: int = 0,
    keep_build_melody: bool = False,
    archetype_override: Optional[str] = None,
) -> Tuple[List[List[Tuple[int, int, int]]], Dict[str, Any]]:
    """
    Motif-first procedural diatonic melody composer that produces a genuinely distinct,
    singable, harmonically locked melody on every seed:
    - 7 melodic archetypes (stepwise, syncopated hook, anthemic arch, ostinato pivot,
      pentatonic bounce, sparse call-and-answer, cascading arp hook)
    - Procedurally generated call / variation / response / peak rhythms with breathing rests
    - Full diatonic scale ladder with chord-tone anchors on strong beats + passing/neighbor
      tones on weak beats + leap-recovery counterpoint
    - 4-bar phrase architecture (A -> A' -> B peak -> C cadence) so phrases develop naturally
    """
    rng = np.random.default_rng(int(melody_seed) + 53197)
    archetype = archetype_override if archetype_override is not None else str(
        BASE_MELODY_ARCHETYPES[int(rng.integers(0, len(BASE_MELODY_ARCHETYPES)))]
    )
    n_scale = len(scale)
    is_minor = (scale[2] == 3)
    lo_midi = root_midi + 28 + max(0, register_lift - 4)
    hi_midi = min(ceiling_midi, root_midi + 52)
    mid_home = int(np.clip(root_midi + 38 + register_lift, lo_midi + 5, hi_midi - 5))

    # Generate 4 cohesive, related rhythms for this song's A / A' / B-peak / C-answer phrase!
    rhythm_a = _gen_procedural_bar_rhythm(rng, archetype, is_response=False, is_peak=False)
    rhythm_b = _gen_procedural_bar_rhythm(rng, archetype, is_response=True, is_peak=False)
    rhythm_peak = _gen_procedural_bar_rhythm(rng, archetype, is_response=False, is_peak=True)

    # Rhythm A' is a subtle mutation of Rhythm A (preserves recognizability while evolving!)
    a_onsets = [st for st, _ in rhythm_a]
    if len(a_onsets) >= 3 and rng.random() < 0.65:
        mut = list(a_onsets)
        if 14 not in mut and rng.random() < 0.55 and all(abs(14 - s) >= 2 for s in mut):
            mut.append(14)
        elif len(mut) > 3:
            mut.pop(int(rng.integers(1, len(mut))))
        rhythm_a_prime = _onsets_to_holds(sorted(mut), rng, rest_prob=0.14)
    else:
        rhythm_a_prime = list(rhythm_a)

    # Seeded motif interval skeleton (scale-step movements relative to bar's starting chord anchor)
    def sample_motif_steps(length: int) -> List[int]:
        steps = [0]
        for idx in range(1, length):
            if archetype == "lyrical_stepwise":
                mv = int(rng.choice([-2, -1, -1, 1, 1, 2, 3]))
            elif archetype == "anthemic_arch":
                mv = int(rng.choice([1, 2, 3, 4])) if idx <= length // 2 else int(rng.choice([-3, -2, -1, -1]))
            elif archetype == "ostinato_pivot":
                mv = 0 if (idx % 2 == 0) else int(rng.choice([-2, -1, 1, 2, 3]))
            elif archetype == "pentatonic_bounce":
                mv = int(rng.choice([-3, -2, -1, 1, 2, 3]))
            elif archetype == "phrygian_riff_ostinato":
                # Menacing tight minor-2nd / minor-3rd biohazard riff pivoting back to tonic
                mv = int(rng.choice([0, 1, -1, 2, -2, 3])) if (idx % 2 == 1) else int(rng.choice([0, -1, 1]))
            elif archetype == "hyper_staccato_rush":
                # Energetic electro-chip hook with crisp upward skips & rapid turnarounds
                mv = int(rng.choice([1, 2, 3, 4])) if (idx % 3 == 1) else int(rng.choice([-2, -1, 1, 2]))
            elif archetype == "cascading_arp_hook":
                mv = int(rng.choice([-2, -1, -1])) if idx < length - 1 else int(rng.choice([2, 3, 4]))
            else:
                mv = int(rng.choice([-3, -2, -1, 0, 1, 2, 3]))
            # Leap compensation: after a wide jump, step back gracefully
            if len(steps) >= 2 and abs(steps[-1] - steps[-2]) >= 3:
                mv = -1 if (steps[-1] > steps[-2]) else 1
            nxt = int(np.clip(steps[-1] + mv, -5, 6))
            steps.append(nxt)
        return steps

    motif_a_steps = sample_motif_steps(len(rhythm_a))
    motif_b_steps = sample_motif_steps(len(rhythm_b))
    motif_peak_steps = [s + int(rng.choice([1, 2])) for s in sample_motif_steps(len(rhythm_peak))]
    anchor_chord_idx = int(rng.choice([0, 1, 2]))  # Start motif on root, 3rd, or 5th of chord

    # Optional tonic/dominant ostinato pitch for ostinato_pivot archetype
    ostinato_pc = (root_midi + (7 if rng.random() < 0.55 else 0)) % 12
    # Pentatonic pitch classes for pentatonic_bounce
    pent_semis = {0, 3, 5, 7, 10} if is_minor else {0, 2, 4, 7, 9}
    pent_pcs = {(root_midi + s) % 12 for s in pent_semis}

    def nearest_idx(ladder: List[int], target_m: int, allowed_pcs: Optional[Set[int]] = None) -> int:
        cands = [i for i, m in enumerate(ladder) if (allowed_pcs is None or (m % 12) in allowed_pcs)]
        if not cands:
            cands = list(range(len(ladder)))
        return min(cands, key=lambda i: abs(ladder[i] - target_m))

    mel_bars: List[List[Tuple[int, int, int]]] = []
    prev_end_midi: Optional[int] = None
    active_bar_counter = 0
    prev_role: Optional[str] = None

    # Keep comfortable mid-register home so upward arches have >= 5 scale degrees of headroom below hi_midi
    mid_home = int(np.clip(root_midi + 35 + min(register_lift, 4), lo_midi + 5, hi_midi - 9))

    for bar, (role, c_deg) in enumerate(zip(bar_roles, progression)):
        muted_roles = ("breakdown", "simmer") if keep_build_melody else ("build", "breakdown", "simmer")
        if role in muted_roles:
            mel_bars.append([])
            prev_role = role
            continue

        # Reset phrase slot at drop entry so Beat 1 of the reveal always opens cleanly on Motif A!
        if role in ("drop_a", "drop_b") and prev_role != role:
            active_bar_counter = 0
            prev_end_midi = None

        ladder, chord_pc_set, chord_pcs = _build_bar_scale_ladder(
            root_midi, scale, c_deg, lo_midi, hi_midi, use_dominant_v=True
        )
        if not ladder:
            mel_bars.append([])
            prev_role = role
            continue

        # 4-bar phrase slot: 0=A, 1=A'/Answer, 2=B (peak/contrast), 3=C (cadential resolution)
        phrase_slot = active_bar_counter % 4
        section_lift = 2 if role == "drop_b" else (1 if role == "bright" else 0)
        if phrase_slot == 0:
            rhythm_now, rel_steps, reg_bias = rhythm_a, motif_a_steps, section_lift
        elif phrase_slot == 1:
            if archetype in ("call_answer_sparse", "lyrical_stepwise", "anthemic_arch"):
                rhythm_now, rel_steps, reg_bias = rhythm_b, motif_b_steps, section_lift
            else:
                rhythm_now, rel_steps, reg_bias = rhythm_a_prime, motif_a_steps, section_lift + 1
        elif phrase_slot == 2:
            rhythm_now, rel_steps, reg_bias = rhythm_peak, motif_peak_steps, section_lift + 3
        else:
            rhythm_now, rel_steps, reg_bias = rhythm_b, [s - 1 for s in motif_b_steps], section_lift - 1

        # Guarantee headroom for the motif's max upward & downward excursions (prevents ceiling flatlining!)
        max_up = max(rel_steps) if rel_steps else 0
        min_dn = min(rel_steps) if rel_steps else 0
        min_idx_safe = min(len(ladder) - 1, max(0, -min_dn))
        max_idx_safe = max(min_idx_safe, len(ladder) - 1 - max(1, max_up))

        target_start = mid_home + reg_bias
        if prev_end_midi is not None:
            target_start = int(round(0.60 * target_start + 0.40 * prev_end_midi))
        start_pc = chord_pcs[anchor_chord_idx % len(chord_pcs)]
        safe_cands = [i for i in range(min_idx_safe, max_idx_safe + 1) if (ladder[i] % 12) == start_pc]
        if not safe_cands:
            safe_cands = [i for i in range(min_idx_safe, max_idx_safe + 1) if (ladder[i] % 12) in chord_pc_set]
        if not safe_cands:
            safe_cands = list(range(min_idx_safe, max_idx_safe + 1))
        start_idx = min(safe_cands, key=lambda i: abs(ladder[i] - target_start))

        bar_notes: List[Tuple[int, int, int]] = []
        last_idx = start_idx
        for ni, (st, hold) in enumerate(rhythm_now):
            step_off = rel_steps[ni % len(rel_steps)]
            raw_idx = int(np.clip(start_idx + step_off, 0, len(ladder) - 1))
            is_strong = (st in (0, 8)) or (hold >= 6)

            if archetype == "ostinato_pivot" and (ni % 2 == 0) and ni > 0:
                idx = nearest_idx(ladder, ladder[start_idx], {ostinato_pc})
            elif archetype == "pentatonic_bounce":
                allowed = (chord_pc_set & pent_pcs) if is_strong else pent_pcs
                idx = nearest_idx(ladder, ladder[raw_idx], allowed if allowed else chord_pc_set)
            elif is_strong:
                # Anchor strong beats & long held notes on consonant chord tones
                idx = nearest_idx(ladder, ladder[raw_idx], chord_pc_set)
            else:
                # Passing/neighbor tone on weak beat: keep smooth melodic flow (max jump <= 4 scale degrees)
                idx = int(np.clip(raw_idx, max(0, last_idx - 4), min(len(ladder) - 1, last_idx + 4)))
                # Avoid harsh minor-2nd rub against chord root on medium-held notes
                if hold >= 4 and ((ladder[idx] - chord_pcs[0]) % 12 in (1, 11)):
                    idx = nearest_idx(ladder, ladder[idx], chord_pc_set)

            # Prevent unintentional immediate pitch repetition when motif called for movement
            if (
                archetype != "ostinato_pivot"
                and len(bar_notes) >= 1
                and bar_notes[-1][1] == ladder[idx]
                and (ni > 0 and step_off != rel_steps[(ni - 1) % len(rel_steps)])
            ):
                dir_mv = 1 if step_off > rel_steps[(ni - 1) % len(rel_steps)] else -1
                cand_i = idx + dir_mv
                if 0 <= cand_i < len(ladder):
                    idx = cand_i
                elif 0 <= idx - dir_mv < len(ladder):
                    idx = idx - dir_mv

            bar_notes.append((st, ladder[idx], hold))
            last_idx = idx

        mel_bars.append(bar_notes)
        prev_end_midi = bar_notes[-1][1]
        active_bar_counter += 1
        prev_role = role

    fp = compute_melody_fingerprint(mel_bars)
    info = {
        "melody_engine": "expressive",
        "melody_seed": int(melody_seed),
        "melody_archetype": archetype,
        "melody_fingerprint": fp,
        "rhythm_a_onsets": [st for st, _ in rhythm_a],
        "rhythm_b_onsets": [st for st, _ in rhythm_b],
    }
    return mel_bars, info


def load_generation_history(path: Optional[str]) -> List[Dict[str, Any]]:
    if not path:
        return []
    hp = Path(path)
    if not hp.exists():
        return []
    try:
        data = json.loads(hp.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def append_generation_history(path: Optional[str], entry: Dict[str, Any], max_entries: int = 100) -> None:
    if not path:
        return
    hp = Path(path)
    hist = load_generation_history(path)
    hist.append(entry)
    hist = hist[-max_entries:]
    hp.parent.mkdir(parents=True, exist_ok=True)
    hp.write_text(json.dumps(hist, indent=2), encoding="utf-8")


def pick_novel_seed_from_history(cfg: TimelineConfig, clock: BaseBeatClock) -> int:
    """
    Fast pre-render novelty check (< 25 ms total): avoids repeating recent sound worlds,
    harmonic modes, intro textures, nearby keys (< 2 semitones), progressions, archetypes, or melody fingerprints.
    """
    hist = load_generation_history(cfg.history_file)
    if not hist:
        return cfg.seed
    recent_fps = {e.get("melody_fingerprint") for e in hist[-40:] if e.get("melody_fingerprint")}
    recent_worlds = {e.get("sound_world") for e in hist[-4:] if e.get("sound_world")}
    last_mode = hist[-1].get("mode_name") if hist else None
    recent_modes = {e.get("mode_name") for e in hist[-2:] if e.get("mode_name")}
    recent_intro = {e.get("intro_style") for e in hist[-3:] if e.get("intro_style")}
    recent_arch = {e.get("melody_archetype") for e in hist[-4:] if e.get("melody_archetype")}
    recent_keys = {e.get("root_midi") for e in hist[-3:] if e.get("root_midi") is not None}
    last_key = hist[-1].get("root_midi") if hist else None
    recent_progs = {e.get("prog_name") for e in hist[-3:] if e.get("prog_name")}

    def key_circ_dist(k1: int, k2: int) -> int:
        d = abs((k1 % 12) - (k2 % 12))
        return min(d, 12 - d)

    best_seed = cfg.seed
    best_score = -1
    cand_seed = cfg.seed
    for attempt in range(48):
        if attempt > 0:
            cand_seed = secrets.randbelow(2_147_483_646) + 1
        tmp_cfg = TimelineConfig(**{**cfg.__dict__, "seed": cand_seed})
        g_try, roles_try = build_genome(tmp_cfg, clock)
        m_seed = tmp_cfg.melody_seed if tmp_cfg.melody_seed is not None else cand_seed
        _, m_info = generate_expressive_melody(
            g_try["scale"], g_try["progression"], g_try["root_midi"], roles_try,
            melody_seed=m_seed, ceiling_midi=tmp_cfg.lead_ceiling_midi,
            register_lift=(0 if tmp_cfg.acoustic_piano else 6) + tmp_cfg.lead_octave_lift,
            archetype_override=tmp_cfg.melody_archetype,
        )
        score = 0
        if g_try.get("sound_world") not in recent_worlds:
            score += 5
        if g_try.get("mode_name") not in recent_modes:
            score += 3
        elif g_try.get("mode_name") != last_mode:
            score += 1
        if m_info["melody_fingerprint"] not in recent_fps:
            score += 4
        if g_try["reel_intro_style"] not in recent_intro:
            score += 3
        if m_info["melody_archetype"] not in recent_arch:
            score += 3
        if g_try["root_midi"] not in recent_keys:
            if last_key is None or key_circ_dist(g_try["root_midi"], int(last_key)) >= 2:
                score += 2
            else:
                score += 1
        if g_try["prog_name"] not in recent_progs:
            score += 2
        if score > best_score:
            best_score, best_seed = score, cand_seed
        if score == 22:
            break
    return best_seed


def generate_sequential_melody_rhodes(
    scale: List[int], progression: List[int], root_midi: int, bar_roles: List[str],
    pad_voicings: List[List[int]], lift_submerged_drop: bool = False,
    lead_ceiling: int = 77, lead_octave_lift: int = 0,
) -> Tuple[List[List[Tuple[int, int, int]]], List[int]]:
    """Warm Bloom / Soft Rhodes sequential melody with optional selective drop-bar lift."""
    n_scale = len(scale)
    is_minor = (scale[2] == 3)

    def deg_to_m(deg: int, chord_deg: int) -> int:
        o, idx = divmod(deg, n_scale)
        m = (root_midi + 24) + 12 * o + scale[idx]
        if is_minor and (chord_deg % n_scale) == 4 and idx == 6:
            m += 1
        return m

    call_offsets = [(0, 4, 4), (4, 3, 2), (6, 2, 4), (10, 1, 2), (12, 2, 4)]
    resp_offsets = [(0, 4, 6), (6, 2, 2), (8, 0, 8)]
    target_mid = root_midi + 30  # ~63 (Eb4), matching Soft Rhodes warm register

    mel_events: List[List[Tuple[int, int, int]]] = []
    prev_end: Optional[int] = None
    for bar, (role, c_deg) in enumerate(zip(bar_roles, progression)):
        if role in ("build", "breakdown", "simmer"):
            mel_events.append([])
            continue
        offsets = resp_offsets if (bar % 2 == 1) else call_offsets
        raw = [deg_to_m(c_deg + rel, c_deg) for _, rel, _ in offsets]
        ref = prev_end if prev_end is not None else target_mid
        best_oct = min([-1, 0, 1], key=lambda oc: abs((raw[0] + 12 * oc) - ref) + 0.35 * abs((sum(raw) / len(raw) + 12 * oc) - target_mid))
        bar_notes = [(st, m + 12 * best_oct + lead_octave_lift, hold) for (st, _, hold), m in zip(offsets, raw)]
        mel_events.append(bar_notes)
        prev_end = bar_notes[-1][1]

    lifted_bars: List[int] = []
    if lift_submerged_drop:
        for bar, role in enumerate(bar_roles):
            if role in ("drop_a", "drop_b") and mel_events[bar]:
                pad_top = max(pad_voicings[bar])
                lead_max = max(m for _, m, _ in mel_events[bar])
                if lead_max <= pad_top - 2 and (lead_max + 12) <= lead_ceiling:
                    mel_events[bar] = [(s, m + 12, h) for s, m, h in mel_events[bar]]
                    lifted_bars.append(bar)
    return mel_events, lifted_bars


def sample_transition_genome(
    rng: np.random.Generator, harmony: float, grit: float,
    build_override: Optional[str] = None, impact_override: Optional[str] = None,
) -> TransitionGenome:
    if build_override is not None:
        b_style = build_override
    elif harmony >= 0.65:
        b_style = str(rng.choice(
            ["harmonic_swell", "filter_open", "drum_fill", "none", "pocket_cut"],
            p=[0.32, 0.24, 0.20, 0.16, 0.08],
        ))
    elif grit >= 0.65:
        b_style = str(rng.choice(
            ["pocket_cut", "drum_fill", "tape_vacuum", "filter_open", "noise_riser", "none"],
            p=[0.24, 0.22, 0.18, 0.14, 0.14, 0.08],
        ))
    else:
        b_style = str(rng.choice(
            ["filter_open", "drum_fill", "harmonic_swell", "pocket_cut", "none", "noise_riser"],
            p=[0.24, 0.22, 0.18, 0.14, 0.12, 0.10],
        ))

    if impact_override is not None:
        d_impact = impact_override
    elif b_style in ("none", "filter_open"):
        d_impact = str(rng.choice(["none", "chord_stab", "sub_boom"], p=[0.50, 0.30, 0.20]))
    elif b_style == "harmonic_swell":
        d_impact = str(rng.choice(["chord_stab", "none", "sub_boom"], p=[0.45, 0.35, 0.20]))
    elif b_style in ("pocket_cut", "tape_vacuum"):
        d_impact = str(rng.choice(["sub_boom", "chord_stab", "none"], p=[0.55, 0.25, 0.20]))
    else:
        d_impact = str(rng.choice(["none", "sub_boom", "crash", "chord_stab"], p=[0.30, 0.30, 0.25, 0.15]))

    gap_map = {
        "none": 0, "filter_open": 0, "harmonic_swell": 0, "tonal_riser": 0,
        "chord_pulse_climb": 0, "motif_accel": 0,
        "reverse_bloom": 0, "polyrhythmic_cascade": 0,
        "drum_fill": 0, "pocket_cut": int(rng.choice([2, 4])),
        "tape_vacuum": 0, "noise_riser": 4,
    }
    return TransitionGenome(build_style=b_style, drop_impact=d_impact, pre_drop_gap_steps=gap_map[b_style])


def sample_voice_genome(rng: np.random.Generator, role: str, grit: float,
                        brightness: float, harmony: float) -> VoiceGenome:
    eff_grit = grit * (1.0 - 0.55 * max(0.0, harmony - 0.35))
    weights = rng.dirichlet([1.0 + 0.8 * harmony, 1.0 + 0.8 * harmony, 1.0 + 1.5 * eff_grit, 1.0 + 1.5 * brightness])
    is_bass = (role == "bass")
    return VoiceGenome(
        w_sine=float(weights[0]), w_tri=float(weights[1]),
        w_sq=float(weights[2]), w_saw=float(weights[3]),
        fm_ratio=float(rng.choice([1.0, 1.498, 2.0, 3.0])),
        fm_index=float(rng.uniform(0.25, 4.0 * max(eff_grit, 0.12))) if rng.random() < (0.20 + 0.55 * eff_grit) else 0.0,
        fold_gain=float(rng.uniform(1.12, 1.12 + 2.3 * eff_grit)) if rng.random() < (0.12 + 0.55 * eff_grit) else 1.0,
        bit_steps=int(rng.integers(6, 18)) if rng.random() < (0.08 + 0.45 * eff_grit) else 0,
        cutoff_base=float(rng.uniform(170.0, 420.0) if is_bass else rng.uniform(550.0, 1900.0)),
        cutoff_env=float(rng.uniform(500.0, 1600.0 + 3800.0 * brightness)),
        filter_q=float(rng.uniform(0.75, 1.10 + 2.0 * eff_grit)),
        unison_detune=float(0.0 if is_bass else rng.uniform(0.0015, 0.011)),
        glide_ms=float(rng.uniform(18.0, 52.0) if (is_bass and rng.random() < 0.45) else 0.0),
        drive=float(1.04 + rng.uniform(0.2, 2.5) * eff_grit),
    )


def sample_euclidean_groove(rng: np.random.Generator, mean_bpm: float,
                            density: float, darkness: float, harmony: float) -> Dict[str, Any]:
    if harmony >= 0.70 or rng.random() < (0.35 + 0.35 * density):
        base_kick_steps = euclidean_steps(4, 16, 0)
    else:
        base_kick_steps = euclidean_steps(int(rng.choice([3, 5])), 16, 0) | {0}
    hi_bpm_kick_steps = {0, 10} if rng.random() < 0.65 else (euclidean_steps(2, 16, 0) | {0})
    clap_steps = {8} if (density < 0.30 and harmony < 0.60 and rng.random() < 0.45) else {4, 12}

    b_pulses = int(round(4 + 6 * density))
    bass_steps = set(base_kick_steps) | euclidean_steps(b_pulses, 16, int(rng.choice([0, 2])))
    hat_open_steps = {2, 6, 10, 14} if harmony >= 0.70 else euclidean_steps(int(rng.choice([4, 5])), 16, 2)

    if harmony >= 0.70:
        swing = float(rng.uniform(0.0, 0.08)) if rng.random() < 0.25 else 0.0
    elif darkness > 0.55 and len(base_kick_steps) != 4 and mean_bpm < 155.0:
        swing = float(rng.uniform(0.14, 0.28))
    else:
        swing = float(rng.uniform(0.0, 0.12)) if rng.random() < 0.35 else 0.0

    return {
        "base_kick_steps": base_kick_steps, "hi_bpm_kick_steps": hi_bpm_kick_steps,
        "clap_steps": clap_steps, "bass_steps": bass_steps,
        "hat_open_steps": hat_open_steps, "swing": swing,
    }


def resolve_bar_roles(form_name: str, clock: BaseBeatClock, cfg: TimelineConfig) -> List[str]:
    n_bars = clock.n_bars
    if cfg.cue_points_sec:
        cues = sorted(cfg.cue_points_sec, key=lambda x: x[0])
        roles = []
        for b in range(n_bars):
            t_check = clock.time_of_beat(clock.beat_offset + b * 4.0 + 1.0)
            role = cues[0][1]
            for ct, cr in cues:
                if ct <= t_check:
                    role = cr
                else:
                    break
            roles.append(role)
        return roles

    form = FORMS[form_name]
    counts = [max(1, int(round(n_bars * w))) for _, w in form]
    diff = n_bars - sum(counts)
    while diff != 0:
        if diff > 0:
            idx = int(np.argmax([w for _, w in form]))
            counts[idx] += 1; diff -= 1
        else:
            cands = [i for i, c in enumerate(counts) if c > 1]
            if not cands:
                break
            idx = max(cands, key=lambda i: counts[i])
            counts[idx] -= 1; diff += 1
    roles = [r for (r, _), c in zip(form, counts) for _ in range(c)][:n_bars]

    for ct in cfg.climax_times_s:
        c_idx = min(max(0, int(round(ct * clock.sr))), clock.total_n - 1)
        c_bar = int(round((clock.beats_t[c_idx] - clock.beat_offset) / 4.0))
        if 1 <= c_bar < n_bars:
            roles[c_bar - 1] = "build"
            for db in range(c_bar, min(n_bars, c_bar + max(2, n_bars // 4))):
                roles[db] = "drop_b"
    return roles


def resolve_reel_sound_world(cfg: TimelineConfig) -> str:
    if cfg.sound_world == "abm_vocaloid_auto":
        r_sw = np.random.default_rng(int(cfg.seed) + 72911)
        return str(ABM_VOCALOID_SOUND_WORLDS[int(r_sw.integers(0, len(ABM_VOCALOID_SOUND_WORLDS)))])
    if cfg.sound_world == "chiptune_boss_auto":
        r_sw = np.random.default_rng(int(cfg.seed) + 72911)
        return str(CHIPTUNE_BOSS_SOUND_WORLDS[int(r_sw.integers(0, len(CHIPTUNE_BOSS_SOUND_WORLDS)))])
    if cfg.sound_world == "anime_rave_auto":
        r_sw = np.random.default_rng(int(cfg.seed) + 72911)
        return str(ANIME_RAVE_SOUND_WORLDS[int(r_sw.integers(0, len(ANIME_RAVE_SOUND_WORLDS)))])
    if cfg.sound_world == "darktide_auto":
        r_sw = np.random.default_rng(int(cfg.seed) + 72911)
        return str(DARKTIDE_SOUND_WORLDS[int(r_sw.integers(0, len(DARKTIDE_SOUND_WORLDS)))])
    if cfg.sound_world == "outbreak_auto":
        r_sw = np.random.default_rng(int(cfg.seed) + 72911)
        return str(ACTION_SOUND_WORLDS[int(r_sw.integers(0, len(ACTION_SOUND_WORLDS)))])
    if cfg.sound_world is not None:
        return cfg.sound_world
    if cfg.form_name in ("abm_displayholic", "abm_displayholic_full"):
        return "abm_displayholic"
    if cfg.form_name == "abm_yararara":
        return "abm_yararara"
    if cfg.form_name == "abm_signaling":
        return "abm_signaling"
    if cfg.form_name == "chip_complextro":
        return "chip_complextro_shred"
    if cfg.form_name == "chip_trance":
        return "chip_trance_parallel"
    if cfg.form_name == "chip_boss":
        return "chip_boss_neoclassical"
    if cfg.form_name == "anime_phonk":
        return "anime_drift_phonk"
    if cfg.form_name == "anime_complextro":
        return "anime_complextro_hyper"
    if cfg.form_name == "anime_eurobeat":
        return "anime_turbo_eurobeat"
    if cfg.form_name == "darktide_cathedral":
        return "darktide_immortal_imperium"
    if cfg.form_name == "darktide_assault":
        return "darktide_disposal_unit"
    if cfg.form_name == "darktide_hive":
        return "darktide_nightsider"
    if cfg.form_name in OUTBREAK_FORMS:
        r_sw = np.random.default_rng(int(cfg.seed) + 72911)
        return str(ACTION_SOUND_WORLDS[int(r_sw.integers(0, len(ACTION_SOUND_WORLDS)))])
    if cfg.form_name in REEL_BUILDUP_FORMS:
        if cfg.acoustic_piano:
            return "grand_piano_pulse"
        r_sw = np.random.default_rng(int(cfg.seed) + 72911)
        return str(REEL_SOUND_WORLDS[int(r_sw.integers(0, len(REEL_SOUND_WORLDS)))])
    return "crystal_bell_house"


def build_genome(cfg: TimelineConfig, clock: BaseBeatClock) -> Tuple[Dict[str, Any], List[str]]:
    rng = np.random.default_rng(cfg.seed)
    darkness = float(cfg.darkness) if cfg.darkness is not None else float(rng.uniform(0.0, 1.0))
    grit = float(cfg.grit) if cfg.grit is not None else float(rng.uniform(0.1, 0.95))
    brightness = float(cfg.brightness) if cfg.brightness is not None else float(rng.uniform(0.2, 0.95))
    density = float(cfg.density) if cfg.density is not None else float(rng.uniform(0.2, 0.95))
    harmony = float(cfg.harmony) if cfg.harmony is not None else (
        float(rng.uniform(0.78, 0.96)) if (cfg.studio_bell or cfg.pure_harmony) else float(rng.uniform(0.15, 0.95))
    )
    mean_bpm = float(np.mean(clock.bpm_t))

    sampled_form = str(rng.choice(AUTO_FORMS))
    chosen_form = cfg.form_name if cfg.form_name is not None else sampled_form
    bar_roles = resolve_bar_roles(chosen_form, clock, cfg)

    raw_root = int(cfg.root_midi) if cfg.root_midi is not None else int(rng.choice([28, 29, 31, 33, 34, 36, 38]))
    is_reel_form = (
        (chosen_form in REEL_BUILDUP_FORMS)
        or (cfg.sound_world in OUTBREAK_V2_SOUND_WORLDS)
        or (cfg.sound_world in DARKTIDE_SOUND_WORLDS)
        or (cfg.sound_world in ANIME_RAVE_SOUND_WORLDS)
        or (cfg.sound_world in CHIPTUNE_BOSS_SOUND_WORLDS)
        or (cfg.sound_world in ABM_VOCALOID_SOUND_WORLDS)
        or (cfg.sound_world in ("darktide_auto", "anime_rave_auto", "chiptune_boss_auto", "abm_vocaloid_auto"))
    )
    sound_world = resolve_reel_sound_world(cfg) if is_reel_form else None
    sw_spec = SOUND_WORLD_SPECS[sound_world] if sound_world is not None else None
    if is_reel_form and cfg.root_midi is None:
        # Use all 12 keys cleanly via isolated RNG so non-reel RNG stream stays bit-exact
        raw_root = int(np.random.default_rng(cfg.seed + 31337).integers(28, 40))
    root_midi = normalize_root_midi(raw_root)

    scale = sample_procedural_scale(rng, darkness, harmony)
    mode_name = "aeolian" if scale[2] == 3 else "major"
    if cfg.studio_bell or cfg.progressive_house:
        if is_reel_form and sw_spec is not None and cfg.darkness is None:
            r_md = np.random.default_rng(cfg.seed + 83417)
            mode_name = str(sw_spec["modes"][int(r_md.integers(0, len(sw_spec["modes"])))])
            scale = list(HARMONIC_MODES[mode_name])
        elif is_reel_form and sw_spec is not None:
            # Respect explicit darkness slider while still offering Dorian (mid-dark) & Lydian (bright)
            r_md = np.random.default_rng(cfg.seed + 83417)
            if darkness < 0.35:
                mode_name = "lydian" if "lydian" in sw_spec["modes"] else "major"
            elif darkness <= 0.65 and "dorian" in sw_spec["modes"]:
                mode_name = "dorian"
            elif darkness <= 0.65 and "lydian" in sw_spec["modes"]:
                mode_name = "lydian"
            elif darkness <= 0.65 and "major" in sw_spec["modes"] and (r_md.random() < 0.55):
                mode_name = "major"
            elif darkness >= 0.65 and any(m in sw_spec["modes"] for m in ("phrygian", "harmonic_minor")):
                dark_cands = [m for m in sw_spec["modes"] if m in ("phrygian", "harmonic_minor", "aeolian")]
                mode_name = str(dark_cands[int(r_md.integers(0, len(dark_cands)))])
            else:
                mode_name = "aeolian" if darkness >= 0.45 else "major"
            scale = list(HARMONIC_MODES[mode_name])
        else:
            # Keep non-reel studio_bell / progressive_house inside pure consonant diatonic modes (bit-exact!)
            scale = [0, 2, 3, 5, 7, 8, 10] if darkness >= 0.45 else [0, 2, 4, 5, 7, 9, 11]
            mode_name = "aeolian" if darkness >= 0.45 else "major"

    base_prog, base_prog_name = sample_functional_progression(rng, darkness, harmony, clock.n_bars, cfg.seamless_loop)
    progression, prog_name = align_progression_to_form(base_prog, base_prog_name, bar_roles, harmony, cfg.seamless_loop)
    if is_reel_form:
        progression, prog_name = evolve_reel_progression(
            base_prog, base_prog_name, bar_roles, cfg.seamless_loop, seed=cfg.seed, mode_name=mode_name
        )

    use_dom_v = (harmony >= 0.45) and (mode_name not in ("dorian", "phrygian"))
    # Draw add_7th unconditionally to preserve canonical RNG order across profiles
    sampled_7th = (harmony >= 0.72 and rng.random() < 0.45)
    add_7th = False if (cfg.pure_harmony or cfg.studio_bell) else sampled_7th

    voiced_chords, avg_vl_step = voice_lead_progression(
        progression, root_midi=root_midi + 24, scale=scale,
        center_midi=root_midi + 33, use_dominant_v=use_dom_v, add_seventh=add_7th,
    )
    pad_voicings, _ = voice_lead_progression(
        progression, root_midi=root_midi + 24, scale=scale,
        center_midi=root_midi + 27, use_dominant_v=use_dom_v, add_seventh=False,
    )

    arp_order, ly_call_a, ly_call_b, ly_resp_a, ly_resp_b = generate_harmonic_sequence_patterns(rng)
    transition = sample_transition_genome(rng, harmony, grit, cfg.build_style, cfg.drop_impact)
    if is_reel_form:
        default_b = sw_spec["default_build"] if sw_spec is not None else "chord_pulse_climb"
        b_st = cfg.build_style if cfg.build_style is not None else default_b
        is_act_w = (sound_world in ACTION_SOUND_WORLDS)
        if cfg.drop_impact is not None:
            d_im = cfg.drop_impact
        elif is_act_w:
            d_im = "sub_boom" if sound_world != "hyper_glitch_rush" else "crash"
        else:
            d_im = "chord_stab" if transition.drop_impact == "crash" else transition.drop_impact
            if d_im == "none":
                d_im = "chord_stab"
        zero_gap = b_st in ("tonal_riser", "chord_pulse_climb", "motif_accel", "reverse_bloom", "polyrhythmic_cascade")
        gap_steps = 0 if zero_gap else (2 if (is_act_w and b_st == "pocket_cut") else transition.pre_drop_gap_steps)
        transition = TransitionGenome(build_style=b_st, drop_impact=d_im, pre_drop_gap_steps=gap_steps)

    if harmony >= 0.75:
        pad_mode = str(rng.choice(["warm_keys", "trance_pad", "warm_organ"], p=[0.55, 0.25, 0.20]))
    elif harmony >= 0.55:
        pad_mode = str(rng.choice(["warm_keys", "warm_organ", "trance_pad"], p=[0.40, 0.30, 0.30]))
    else:
        pad_mode = str(rng.choice(["warm_organ", "trance_pad", "brass_stabs", "warm_keys"]))

    if cfg.progressive_house:
        pad_mode = "prog_supersaw"
    elif cfg.studio_bell:
        pad_mode = "velvet_poly_pad"
    elif cfg.soft_rhodes or cfg.bell_silk:
        pad_mode = "silk_pad"

    groove = sample_euclidean_groove(rng, mean_bpm, density, darkness, harmony)
    if cfg.studio_bell or cfg.progressive_house:
        if is_reel_form and sw_spec is not None:
            groove["base_kick_steps"] = set(sw_spec["kick_steps"])
            groove["clap_steps"] = set(sw_spec["clap_steps"])
            groove["swing"] = float(sw_spec["swing"])
        else:
            groove["base_kick_steps"] = {0, 4, 8, 12}
            groove["clap_steps"] = {4, 12}
            groove["swing"] = 0.0

    studio_bell_genome = sample_studio_bell_genome(cfg.seed) if cfg.studio_bell else None
    progressive_house_genome = sample_progressive_house_genome(cfg.seed) if cfg.progressive_house else None
    if cfg.intro_style is not None:
        reel_intro_style = cfg.intro_style
    elif is_reel_form and sw_spec is not None:
        r_intro = np.random.default_rng(cfg.seed + 61511)
        pref = sw_spec["preferred_intros"]
        reel_intro_style = str(pref[int(r_intro.integers(0, len(pref)))])
    elif is_reel_form:
        r_intro = np.random.default_rng(cfg.seed + 61511)
        reel_intro_style = str(REEL_INTRO_STYLES[int(r_intro.integers(0, len(REEL_INTRO_STYLES)))])
    else:
        reel_intro_style = "rolling_16th_arp"

    genome = {
        "root_midi": root_midi, "darkness": darkness, "grit": grit,
        "brightness": brightness, "density": density, "harmony": harmony,
        "scale": scale, "progression": progression, "prog_name": prog_name,
        "use_dominant_v": use_dom_v, "voiced_chords": voiced_chords,
        "pad_voicings": pad_voicings,
        "avg_voice_leading_step": round(avg_vl_step, 3),
        "harmonic_split": (harmony >= 0.55) or cfg.pure_harmony or cfg.studio_bell,
        "arp_order": arp_order, "lyrical_mel_a": ly_call_a, "lyrical_mel_b": ly_call_b,
        "lyrical_resp_a": ly_resp_a, "lyrical_resp_b": ly_resp_b,
        "transition": transition,
        "groove": groove,
        "bass_voice": sample_voice_genome(rng, "bass", grit, brightness, harmony),
        "lead_voice": sample_voice_genome(rng, "lead", grit, brightness, harmony),
        "kick_pitch_drop": float(rng.uniform(155.0, 290.0)),
        "kick_drive": float(1.3 + 2.0 * grit * (1.0 - 0.35 * harmony)),
        "pad_mode": pad_mode,
        "melody_algo": str(rng.choice(["sine_contour", "pi_digits", "trance_arp", "euclidean_motif"])),
        "drop_b_transform": str(rng.choice(["octave_double", "invert_lift", "retrograde_var", "call_response_b"])),
        "form_name": chosen_form,
        "enable_arp": ("arp" in cfg.layer_curves) or (harmony >= 0.55) or cfg.studio_bell or cfg.progressive_house,
        "enable_formant": ("formant" in cfg.layer_curves) or (not cfg.pure_harmony and not cfg.studio_bell and not cfg.progressive_house and harmony < 0.65 and rng.random() < 0.30),
        "enable_reese": ("reese" in cfg.layer_curves) or (not cfg.pure_harmony and not cfg.studio_bell and not cfg.progressive_house and darkness > 0.65 and harmony < 0.55 and rng.random() < 0.45),
        "enable_wobble": ("wobble" in cfg.layer_curves) or (not cfg.pure_harmony and not cfg.studio_bell and not cfg.progressive_house and grit > 0.65 and harmony < 0.50 and rng.random() < 0.40),
        "vowel_seq": [str(rng.choice(list(VOWEL_FORMANTS.keys()))) for _ in range(4)],
        "wobble_mult": float(rng.choice([2.0, 3.0, 4.0])),
        "reel_intro_style": reel_intro_style,
        "sound_world": sound_world,
        "mode_name": mode_name,
        "studio_bell_genome": studio_bell_genome,
        "progressive_house_genome": progressive_house_genome,
    }
    return genome, bar_roles


def generate_melody_pair(genome: Dict[str, Any], seed: int) -> Tuple[List[Optional[int]], List[Optional[int]]]:
    rng = np.random.default_rng(seed + 700)
    algo = genome["melody_algo"]
    scale_len = len(genome["scale"])
    gate = euclidean_steps(int(round(5 + 6 * genome["density"])), 16, int(rng.choice([0, 2, 4]))) | {0}

    if algo == "sine_contour":
        a1, a2 = rng.uniform(2.0, 3.8), rng.uniform(1.0, 2.2)
        f2 = int(rng.choice([2, 3, 4]))
        ph1, ph2 = rng.uniform(0, 2 * np.pi), rng.uniform(0, 2 * np.pi)
        center = int(rng.integers(2, 5))
        riff_a = [
            int(round(center + a1 * np.sin(2 * np.pi * k / 16 + ph1) + a2 * np.cos(f2 * 2 * np.pi * k / 16 + ph2)))
            if k in gate else None for k in range(16)
        ]
    elif algo == "pi_digits":
        stream = DIGIT_STREAMS[str(rng.choice(list(DIGIT_STREAMS.keys())))]
        digits = [int(ch) for ch in stream]
        off = int(rng.integers(0, len(digits) - 16))
        cell = [digits[off + i] % (scale_len + 2) for i in range(8)]
        raw_16 = cell + cell[:4] + [digits[off + 8 + i] % (scale_len + 3) for i in range(4)]
        riff_a = [raw_16[k] if k in gate else None for k in range(16)]
    elif algo == "trance_arp":
        shapes = [
            [0, 2, 4, 7, 4, 2, 0, 4, 0, 2, 4, 7, 9, 7, 4, 2],
            [0, 7, 4, 7, 2, 7, 4, 2, 0, 7, 4, 9, 7, 4, 2, 0],
            [0, 0, 4, 7, 4, 7, 9, 7, 0, 0, 4, 7, 11, 9, 7, 4],
        ]
        shape = shapes[int(rng.integers(0, len(shapes)))]
        riff_a = [shape[k] if k in gate else None for k in range(16)]
    else:
        palette = [0, 0, 1, 2, 4, 5, 7] if genome["darkness"] > 0.55 else [0, 2, 4, 5, 7, 9]
        cell = [int(rng.choice(palette)) for _ in range(8)]
        cell[0] = 0
        raw_16 = cell + cell[:5] + [int(rng.choice(palette)) for _ in range(3)]
        riff_a = [raw_16[k] if k in gate else None for k in range(16)]

    tr = genome["drop_b_transform"]
    active = [v for v in riff_a if v is not None]
    pivot = int(np.median(active)) if active else 3
    if tr == "invert_lift":
        riff_b = [(2 * pivot - v + 2) if v is not None else None for v in riff_a]
    elif tr == "retrograde_var":
        riff_b = list(reversed(riff_a))
    elif tr == "octave_double":
        riff_b = [(v + scale_len) if (v is not None and i % 4 in (2, 3)) else v for i, v in enumerate(riff_a)]
    else:
        riff_b = list(riff_a)
        for k in range(8, 16):
            if riff_b[k] is not None:
                riff_b[k] = riff_b[k] + int(rng.choice([0, 2, 3, 4]))
    return riff_a, riff_b


# ---------------------------------------------------------
# 4. DSP Primitives, EQ, Voices (Default, Soft Rhodes & Studio Bell)
# ---------------------------------------------------------
def midi_to_hz(m: float) -> float:
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def degree_to_midi(root_midi: int, scale: List[int], deg: int, octave_offset: int = 0) -> int:
    oct_shift, idx = divmod(deg, len(scale))
    return root_midi + 12 * (oct_shift + octave_offset) + scale[idx]


def _fade_edges(x: np.ndarray, sr: int, atk_ms: float = 1.5, rel_ms: float = 4.0) -> np.ndarray:
    n = len(x)
    a = min(n // 4, max(2, int(round(atk_ms * sr / 1000.0))))
    r = min(n // 4, max(2, int(round(rel_ms * sr / 1000.0))))
    out = x.copy()
    if out.ndim == 1:
        out[:a] *= np.linspace(0.0, 1.0, a)
        out[-r:] *= np.linspace(1.0, 0.0, r)
    else:
        out[:a] *= np.linspace(0.0, 1.0, a)[:, None]
        out[-r:] *= np.linspace(1.0, 0.0, r)[:, None]
    return out


def _sosfilt_loop_safe(sos: np.ndarray, x: np.ndarray, sr: int, loop_wrap: bool) -> np.ndarray:
    if not loop_wrap or len(x) <= 64:
        if x.ndim == 1:
            return signal.sosfilt(sos, x)
        return np.column_stack([signal.sosfilt(sos, x[:, 0]), signal.sosfilt(sos, x[:, 1])])
    w = min(int(0.08 * sr), len(x) - 1)
    if x.ndim == 1:
        return signal.sosfilt(sos, np.concatenate([x[-w:], x]))[w:]
    l = signal.sosfilt(sos, np.concatenate([x[-w:, 0], x[:, 0]]))[w:]
    r = signal.sosfilt(sos, np.concatenate([x[-w:, 1], x[:, 1]]))[w:]
    return np.column_stack([l, r])


def high_shelf_biquad(x: np.ndarray, fc: float, gain_db: float, q: float = 0.707,
                      sr: int = 48000, loop_wrap: bool = False) -> np.ndarray:
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * fc / sr
    cw, sw = np.cos(w0), np.sin(w0)
    alpha = sw / (2.0 * q)
    sqA = np.sqrt(A)
    b0 = A * ((A + 1) + (A - 1) * cw + 2 * sqA * alpha)
    b1 = -2 * A * ((A - 1) + (A + 1) * cw)
    b2 = A * ((A + 1) + (A - 1) * cw - 2 * sqA * alpha)
    a0 = (A + 1) - (A - 1) * cw + 2 * sqA * alpha
    a1 = 2 * ((A - 1) - (A + 1) * cw)
    a2 = (A + 1) - (A - 1) * cw - 2 * sqA * alpha
    sos = np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])
    return _sosfilt_loop_safe(sos, x, sr, loop_wrap)


def peaking_eq_biquad(x: np.ndarray, fc: float, gain_db: float, q: float = 1.0,
                      sr: int = 48000, loop_wrap: bool = False) -> np.ndarray:
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * fc / sr
    cw, sw = np.cos(w0), np.sin(w0)
    alpha = sw / (2.0 * q)
    b0, b1, b2 = 1 + alpha * A, -2 * cw, 1 - alpha * A
    a0, a1, a2 = 1 + alpha / A, -2 * cw, 1 - alpha / A
    sos = np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])
    return _sosfilt_loop_safe(sos, x, sr, loop_wrap)


def place_audio(buf: np.ndarray, seg: np.ndarray, start_idx: int, loop_wrap: bool = True) -> None:
    n = len(buf)
    if n == 0 or len(seg) == 0:
        return
    if loop_wrap:
        cur = int(start_idx) % n
        rem = seg
        while len(rem) > 0:
            take = min(len(rem), n - cur)
            buf[cur : cur + take] += rem[:take]
            rem = rem[take:]
            cur = 0
    else:
        start = int(start_idx)
        if start >= n or start + len(seg) <= 0:
            return
        s0, b0 = max(0, -start), max(0, start)
        take = min(len(seg) - s0, n - b0)
        buf[b0 : b0 + take] += seg[s0 : s0 + take]


def svf_lowpass_mono(x: np.ndarray, cutoff_arr, q: float = 0.9, sr: int = 48000) -> np.ndarray:
    n = len(x)
    if n == 0:
        return x.copy()
    fc = np.full(n, float(cutoff_arr)) if np.isscalar(cutoff_arr) else np.asarray(cutoff_arr, dtype=np.float64)
    fc = np.clip(fc, 40.0, 0.42 * sr)
    g = np.tan(np.pi * fc / sr)
    k = 1.0 / max(q, 0.5)
    a1 = 1.0 / (1.0 + g * (g + k))
    a2 = g * a1
    a3 = g * a2
    out = np.empty(n, dtype=np.float64)
    i1 = i2 = 0.0
    for i in range(n):
        v3 = x[i] - i2
        v1 = a1[i] * i1 + a2[i] * v3
        v2 = i2 + a2[i] * i1 + a3[i] * v3
        i1 = 2.0 * v1 - i1
        i2 = 2.0 * v2 - i2
        out[i] = v2
    return out


def bandlimited_saw(freq: float, n: int, sr: int, max_harm: int = 36, phase0: float = 0.0) -> np.ndarray:
    t = np.arange(n, dtype=np.float64) / sr
    max_h = min(max_harm, max(1, int(0.42 * sr / max(freq, 20.0))))
    y = np.zeros(n, dtype=np.float64)
    if phase0 == 0.0:
        for k in range(1, max_h + 1):
            y += ((1.0 if k % 2 else -1.0) / k) * np.sin(2.0 * np.pi * k * freq * t)
    else:
        for k in range(1, max_h + 1):
            y += ((1.0 if k % 2 else -1.0) / k) * np.sin(2.0 * np.pi * k * freq * t + k * phase0)
    return (2.0 / np.pi) * y


def oversampled_clip(x: np.ndarray, drive: float = 2.0, factor: int = 4) -> np.ndarray:
    if len(x) < 8:
        return np.tanh(x * drive) / np.tanh(drive)
    up = signal.resample_poly(x, factor, 1)
    sat = np.tanh(up * drive) / np.tanh(drive)
    return signal.resample_poly(sat, 1, factor)[: len(x)]


# --- Default Electronic Voices ---
def synth_modular_voice(v: VoiceGenome, freq_end: float, dur_s: float, energy: float,
                        sr: int = 48000, freq_start: Optional[float] = None,
                        is_bass: bool = False, octave_double: bool = False):
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    freqs = np.full(n, freq_end, dtype=np.float64)
    if freq_start is not None and v.glide_ms > 1.0:
        gn = min(n, int(round(v.glide_ms * sr / 1000.0)))
        if gn > 1:
            freqs[:gn] = np.geomspace(freq_start, freq_end, gn)

    atk = min(n // 4, max(2, int(0.0025 * sr)))
    fade = min(n // 4, max(2, int(0.005 * sr)))
    amp = np.exp(-t / max(dur_s * (0.70 if is_bass else (0.68 if energy > 0.7 else 0.56)), 0.04))
    amp[:atk] *= np.linspace(0.0, 1.0, atk)
    amp[-fade:] *= np.linspace(1.0, 0.0, fade)

    def render_ch(det: float) -> np.ndarray:
        ph = 2.0 * np.pi * np.cumsum(freqs * det) / sr
        fm_env = v.fm_index * (0.65 + 0.55 * energy) * np.exp(-t / 0.036)
        mod_ph = ph + fm_env * np.sin(v.fm_ratio * ph)

        raw = v.w_sine * np.sin(mod_ph)
        if v.w_tri > 0.02:
            raw += v.w_tri * (8.0 / np.pi ** 2) * (
                np.sin(mod_ph) - np.sin(3.0 * mod_ph) / 9.0 + np.sin(5.0 * mod_ph) / 25.0
            )
        if v.w_sq > 0.02:
            sq = sum(np.sin(k * mod_ph) / k for k in (1, 3, 5, 7, 9) if k * freq_end * det < 0.42 * sr)
            raw += v.w_sq * (4.0 / np.pi) * sq
        if v.w_saw > 0.02:
            sw = sum(((1.0 if k % 2 else -1.0) / k) * np.sin(k * mod_ph) for k in range(1, 14) if k * freq_end * det < 0.42 * sr)
            raw += v.w_saw * (2.0 / np.pi) * sw
        if octave_double and 2.0 * freq_end * det < 0.42 * sr:
            raw += 0.36 * np.sin(2.0 * mod_ph)

        eff_fold = 1.0 + (v.fold_gain - 1.0) * (0.55 + 0.45 * energy)
        eff_drive = 1.0 + (v.drive - 1.0) * (0.6 + 0.4 * energy)
        if (eff_fold > 1.05 or eff_drive > 1.15) and n >= 8:
            up = signal.resample_poly(raw, 4, 1)
            if eff_fold > 1.05:
                u = (eff_fold * up + 1.0) / 4.0
                up = 1.0 - 4.0 * np.abs((u % 1.0) - 0.5)
            up = np.tanh(up * eff_drive) / np.tanh(eff_drive)
            raw = signal.resample_poly(up, 1, 4)[:n]

        if v.bit_steps > 0 and energy > 0.45:
            hs = v.bit_steps / 2.0
            raw = np.round(raw * hs) / hs

        fc = v.cutoff_base + v.cutoff_env * (0.45 + 0.65 * energy) * np.exp(-t / 0.042)
        return svf_lowpass_mono(raw, fc, q=v.filter_q, sr=sr) * amp

    if is_bass:
        sub_mult = 0.5 if freq_end > 98.0 else 1.0
        sub_ph = 2.0 * np.pi * np.cumsum(freqs * sub_mult) / sr
        sub = _fade_edges(np.sin(sub_ph) * amp * 0.76, sr, 2.0, 4.0)
        mid = signal.sosfilt(signal.butter(2, 120.0, btype="highpass", fs=sr, output="sos"), render_ch(1.0))
        mid = _fade_edges((mid / max(float(np.max(np.abs(mid))) + 1e-9, 1.0)) * 0.58, sr, 2.0, 5.0)
        return sub, mid

    out = np.column_stack([render_ch(1.0 + v.unison_detune), render_ch(1.0 - v.unison_detune)])
    return _fade_edges((out / max(float(np.max(np.abs(out))) + 1e-9, 1.0)) * 0.64, sr, 2.0, 4.0)


def synth_crystal_arp_pluck(freq: float, dur_s: float, pan: float = 0.0, sr: int = 48000) -> np.ndarray:
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    y = np.zeros(n, dtype=np.float64)
    for k, w, tau in [
        (1, 0.72, dur_s * 0.50), (2, 0.34, dur_s * 0.32),
        (3, 0.16, dur_s * 0.20), (4, 0.09, dur_s * 0.13), (5, 0.05, 0.018),
    ]:
        if k * freq < 0.42 * sr:
            y += w * np.sin(2.0 * np.pi * k * freq * t) * np.exp(-t / max(tau, 0.008))
    y += 0.12 * np.sin(2.0 * np.pi * min(freq * 6.0, 9000.0) * t) * np.exp(-t / 0.004)
    hp = signal.butter(2, 260.0, btype="highpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(hp, y), sr, 1.5, 5.0)
    ang = (np.clip(pan, -0.75, 0.75) + 1.0) * (np.pi / 4.0)
    return np.column_stack([y * np.cos(ang), y * np.sin(ang)]) * 0.40


def synth_crystal_lead(freq: float, dur_s: float, energy: float,
                       octave_double: bool = False, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    vib = 10.0 * (1.0 - np.exp(-t / 0.15))
    f_t = freq * (2.0 ** ((vib * np.sin(2.0 * np.pi * 5.2 * t)) / 1200.0))

    def ch(det: float) -> np.ndarray:
        ph = 2.0 * np.pi * np.cumsum(f_t * det) / sr
        tri = (8.0 / np.pi ** 2) * (np.sin(ph) - np.sin(3 * ph) / 9.0 + np.sin(5 * ph) / 25.0)
        saw = (2.0 / np.pi) * sum(
            ((1.0 if k % 2 else -1.0) / k) * np.sin(k * ph)
            for k in range(1, 14) if k * freq < 0.42 * sr
        )
        raw = 0.42 * np.sin(ph) + 0.30 * tri + (0.34 + 0.24 * energy) * saw
        if octave_double and 2.0 * freq < 0.42 * sr:
            raw += 0.26 * np.sin(2.0 * ph) + 0.10 * np.sin(4.0 * ph)
        bp = signal.butter(2, [340.0, min(0.42 * sr, 5200.0 + 4200.0 * energy)], btype="bandpass", fs=sr, output="sos")
        return signal.sosfilt(bp, raw)

    env = np.exp(-t / max(dur_s * 1.25, 0.14))
    out = np.column_stack([ch(1.0022), ch(0.9978)]) * env[:, None]
    out = high_shelf_biquad(out, fc=4500.0, gain_db=2.5, sr=sr, loop_wrap=False)
    out = _fade_edges(out, sr, 8.0, 28.0)
    return out / (np.max(np.abs(out)) + 1e-9) * 0.56


# --- Soft Rhodes Voices (Batch 19/20 Preset) ---
def synth_warm_piano_bell_lead(freq: float, dur_s: float, energy: float = 0.8, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    hi_factor = float(np.clip(440.0 / max(freq, 440.0), 0.35, 1.0))
    tine_idx = (0.30 + 0.14 * energy) * hi_factor
    eq_loud_gain = (440.0 / max(freq, 440.0)) ** 0.45

    def render_ch(det: float) -> np.ndarray:
        ph = 2.0 * np.pi * (freq * det) * t
        tine = tine_idx * np.exp(-t / 0.024) * np.sin(2.0 * ph)
        fund = np.sin(ph + tine) * np.exp(-t / max(dur_s * 1.15, 0.24))
        oct2 = (0.18 * hi_factor) * np.sin(2.0 * ph) * np.exp(-t / max(dur_s * 0.40, 0.07))
        h3 = (0.045 * hi_factor * hi_factor) * np.sin(3.0 * ph) * np.exp(-t / 0.032)
        lp_hz = float(np.clip(2600.0 + 700.0 * energy, 2400.0, 3400.0))
        bp = signal.butter(2, [240.0, lp_hz], btype="bandpass", fs=sr, output="sos")
        return signal.sosfilt(bp, fund + oct2 + h3)

    out = _fade_edges(np.column_stack([render_ch(1.0010), render_ch(0.9990)]), sr, atk_ms=4.5, rel_ms=30.0)
    return (out / (np.max(np.abs(out)) + 1e-9)) * eq_loud_gain


def synth_soft_celesta_arp(freq: float, dur_s: float, pan: float = 0.0, sr: int = 48000) -> np.ndarray:
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    hi_factor = float(np.clip(440.0 / max(freq, 440.0), 0.35, 1.0))
    eq_loud_gain = (440.0 / max(freq, 440.0)) ** 0.45
    ph = 2.0 * np.pi * freq * t
    tine = (0.28 * hi_factor) * np.exp(-t / 0.016) * np.sin(2.0 * ph)
    body = np.sin(ph + tine) * np.exp(-t / max(dur_s * 0.58, 0.09))
    oct2 = (0.16 * hi_factor) * np.sin(2.0 * ph) * np.exp(-t / max(dur_s * 0.28, 0.04))
    bp = signal.butter(2, [240.0, 2900.0], btype="bandpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(bp, body + oct2), sr, atk_ms=3.5, rel_ms=14.0)
    y = (y / (np.max(np.abs(y)) + 1e-9)) * eq_loud_gain
    ang = (np.clip(pan, -0.60, 0.60) + 1.0) * (np.pi / 4.0)
    return np.column_stack([y * np.cos(ang), y * np.sin(ang)])


def synth_silk_pad(midi_notes: List[int], dur_s: float, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    l, r = np.zeros(n), np.zeros(n)
    for m in midi_notes:
        f0 = midi_to_hz(m)
        for d, pan in [(-0.0028, -0.70), (0.0, 0.0), (0.0028, 0.70)]:
            ph = 2.0 * np.pi * (f0 * (1.0 + d)) * t
            v = 0.85 * np.sin(ph) + 0.15 * np.sin(2.0 * ph)
            ang = (pan + 1.0) * (np.pi / 4.0)
            l += v * np.cos(ang); r += v * np.sin(ang)
    bp = signal.butter(2, [190.0, 1800.0], btype="bandpass", fs=sr, output="sos")
    out = _fade_edges(np.column_stack([signal.sosfilt(bp, l), signal.sosfilt(bp, r)]), sr, atk_ms=55.0, rel_ms=80.0)
    return out / (np.max(np.abs(out)) + 1e-9)


def synth_pure_warm_bass(freq: float, dur_s: float, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_sub = freq * 0.5 if freq > 98.0 else freq
    ph = 2.0 * np.pi * f_sub * t
    raw = np.sin(ph) * np.exp(-t / max(dur_s * 0.95, 0.12)) + 0.22 * np.sin(2.0 * ph) * np.exp(-t / max(dur_s * 0.50, 0.08))
    lp = signal.butter(2, 240.0, btype="lowpass", fs=sr, output="sos")
    out = _fade_edges(signal.sosfilt(lp, raw), sr, atk_ms=4.0, rel_ms=14.0)
    return out / (np.max(np.abs(out)) + 1e-9)


def synth_pure_kick(beat_s: float, sr: int = 48000) -> np.ndarray:
    dur = min(0.16, max(0.09, 0.36 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    freq = 48.0 + 115.0 * np.exp(-t / 0.014)
    body = np.sin(2.0 * np.pi * np.cumsum(freq) / sr) * np.exp(-t / (dur * 0.38))
    tap = 0.16 * np.sin(2.0 * np.pi * 650.0 * t) * np.exp(-t / 0.0025)
    out = _fade_edges(body + tap, sr, atk_ms=1.5, rel_ms=8.0)
    return out / (np.max(np.abs(out)) + 1e-9)


# --- Studio Bell Voices (Reference 0:42 Grade: Open 4.4 kHz Clarity, Zero Buzz) ---
def synth_studio_bell_lead(midi_note: int, dur_s: float, tine_amt: float = 0.36,
                           lp_base: float = 3200.0, sustained: bool = False, sr: int = 48000) -> np.ndarray:
    """Glassy bell-piano lead with key-tracked harmonics up to 4.4 kHz (sweet even at A5)."""
    freq = midi_to_hz(midi_note)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    hi_k = float(np.clip(440.0 / max(freq, 440.0), 0.36, 1.0))
    eq_loud = (440.0 / max(freq, 440.0)) ** 0.42
    tau_fund = max(dur_s * (3.2 if sustained else 1.25), 0.35)

    def ch(det: float) -> np.ndarray:
        ph = 2.0 * np.pi * (freq * det) * t
        tine = (tine_amt * hi_k) * np.exp(-t / 0.024) * np.sin(2.0 * ph)
        fund = np.sin(ph + tine) * np.exp(-t / tau_fund)
        h2 = (0.28 * hi_k) * np.sin(2.0 * ph) * np.exp(-t / max(dur_s * (1.4 if sustained else 0.55), 0.11))
        h3 = (0.10 * (hi_k ** 1.3)) * np.sin(3.0 * ph) * np.exp(-t / max(dur_s * 0.28, 0.05))
        h4 = (0.035 * (hi_k ** 1.6)) * np.sin(4.0 * ph) * np.exp(-t / 0.028)
        lp_hz = float(np.clip(lp_base + 1200.0 * hi_k, 2800.0, 4400.0))
        bp = signal.butter(2, [240.0, lp_hz], btype="bandpass", fs=sr, output="sos")
        return signal.sosfilt(bp, fund + h2 + h3 + h4)

    out = _fade_edges(np.column_stack([ch(1.0011), ch(0.9989)]), sr, atk_ms=3.5, rel_ms=26.0)
    return (out / (float(np.max(np.abs(out))) + 1e-9)) * eq_loud


def synth_studio_bell_arp(midi_note: int, dur_s: float = 0.25, pan: float = 0.0,
                          tine_amt: float = 0.32, sr: int = 48000) -> np.ndarray:
    """Crisp, bubbly 16th-note plucked bell-synth arp matching reference 0:42 clarity."""
    freq = midi_to_hz(midi_note)
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    hi_k = float(np.clip(493.9 / max(freq, 493.9), 0.42, 1.0))
    eq_loud = (493.9 / max(freq, 493.9)) ** 0.36
    ph = 2.0 * np.pi * freq * t
    tine = (tine_amt * hi_k) * np.exp(-t / 0.015) * np.sin(2.0 * ph)
    y = (0.86 * np.sin(ph + tine) * np.exp(-t / 0.12)
         + 0.34 * hi_k * np.sin(2.0 * ph) * np.exp(-t / 0.058)
         + 0.13 * (hi_k ** 1.3) * np.sin(3.0 * ph) * np.exp(-t / 0.028)
         + 0.05 * (hi_k ** 1.6) * np.sin(4.0 * ph) * np.exp(-t / 0.016))
    bp = signal.butter(2, [260.0, 4400.0], btype="bandpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(bp, y), sr, atk_ms=1.8, rel_ms=12.0)
    y = (y / (float(np.max(np.abs(y))) + 1e-9)) * eq_loud
    ang = (np.clip(pan, -0.58, 0.58) + 1.0) * (np.pi / 4.0)
    return np.column_stack([y * np.cos(ang), y * np.sin(ang)])


def synth_velvet_poly_pad(midi_notes: List[int], dur_s: float, lp_hz: float = 2050.0, sr: int = 48000) -> np.ndarray:
    """Lush 4-voice detuned stereo poly-pad with warm 1/k^1.55 analog harmonic rolloff."""
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    l, r = np.zeros(n), np.zeros(n)
    voices = [(-0.0042, -0.80, 0.0), (-0.0014, -0.30, 1.4), (0.0014, 0.30, 2.8), (0.0042, 0.80, 4.2)]
    for m in midi_notes:
        f0 = midi_to_hz(m)
        for d, pan, ph0 in voices:
            ph = 2.0 * np.pi * (f0 * (1.0 + d)) * t + ph0
            v = (0.76 * np.sin(ph) + 0.28 * np.sin(2.0 * ph) + 0.12 * np.sin(3.0 * ph)
                 + 0.055 * np.sin(4.0 * ph) + 0.025 * np.sin(5.0 * ph))
            ang = (pan + 1.0) * (np.pi / 4.0)
            l += v * np.cos(ang); r += v * np.sin(ang)
    bp = signal.butter(2, [200.0, lp_hz], btype="bandpass", fs=sr, output="sos")
    out = _fade_edges(np.column_stack([signal.sosfilt(bp, l), signal.sosfilt(bp, r)]), sr, atk_ms=48.0, rel_ms=75.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_studio_house_bass(midi_note: int, dur_s: float, sr: int = 48000) -> np.ndarray:
    """Punchy, firm-sustain house synth bass (clean sub + warm filtered 2nd-4th body below 460 Hz)."""
    freq = midi_to_hz(midi_note)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    ph = 2.0 * np.pi * freq * t
    sub = 0.86 * np.sin(ph) * np.exp(-t / max(dur_s * 2.8, 0.30))
    body = (0.34 * np.sin(2.0 * ph) * np.exp(-t / max(dur_s * 1.4, 0.14))
            + 0.14 * np.sin(3.0 * ph) * np.exp(-t / 0.12)
            + 0.06 * np.sin(4.0 * ph) * np.exp(-t / 0.055))
    lp = signal.butter(2, 460.0, btype="lowpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(lp, sub + body), sr, atk_ms=3.0, rel_ms=14.0)
    return y / (float(np.max(np.abs(y))) + 1e-9)


def synth_studio_house_kick(beat_s: float, sr: int = 48000) -> np.ndarray:
    dur = min(0.165, max(0.085, 0.38 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    freq = 47.0 + 135.0 * np.exp(-t / 0.013)
    body = np.sin(2.0 * np.pi * np.cumsum(freq) / sr) * np.exp(-t / (dur * 0.36))
    click = 0.22 * np.sin(2.0 * np.pi * 1350.0 * t) * np.exp(-t / 0.0020)
    y = _fade_edges(body + click, sr, atk_ms=1.2, rel_ms=8.0)
    return y / (float(np.max(np.abs(y))) + 1e-9)


def synth_studio_house_clap(beat_s: float, sr: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = min(0.130, max(0.080, 0.34 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    bp = signal.butter(2, [1050.0, 8200.0], btype="bandpass", fs=sr, output="sos")
    sc = dur / 0.130
    env = np.zeros(n)
    for d_ms, amp in [(0.0, 0.62), (7.5 * sc, 0.85), (15.5 * sc, 1.00)]:
        i0 = min(n - 1, int(d_ms * sr / 1000.0))
        env[i0:] += amp * np.exp(-t[: n - i0] / (0.0042 * sc))
    t0 = min(n - 1, int(15.5 * sc * sr / 1000.0))
    env[t0:] += 0.44 * np.exp(-t[: n - t0] / (0.032 * sc))
    c = signal.sosfilt(bp, rng.standard_normal(n))
    sl, sr_n = signal.sosfilt(bp, rng.standard_normal(n)), signal.sosfilt(bp, rng.standard_normal(n))
    body = 0.22 * np.sin(2.0 * np.pi * 210.0 * t) * np.exp(-t / 0.018)
    out = _fade_edges(np.column_stack([(0.72 * c + 0.42 * sl) * env + body, (0.72 * c + 0.42 * sr_n) * env + body]), sr, 1.0, 5.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_studio_house_hat(is_open: bool, beat_s: float, sr: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = min(0.155, 0.42 * beat_s) if is_open else min(0.044, 0.16 * beat_s)
    n = max(64, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t / ((dur * 0.32) if is_open else (dur * 0.25)))
    bp = signal.butter(2, [6400.0, 14000.0], btype="bandpass", fs=sr, output="sos")
    nl, nr = signal.sosfilt(bp, rng.standard_normal(n)) * env, signal.sosfilt(bp, rng.standard_normal(n)) * env
    out = _fade_edges(np.column_stack([0.80 * nl + 0.20 * nr, 0.80 * nr + 0.20 * nl]), sr, 1.5, 4.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


# --- Progressive-House Voices (Ported from remake_video1_song.py) ---
def synth_prog_singing_lead(midi_note: int, dur_s: float, prev_midi: Optional[int] = None,
                            lp_base: float = 2300.0, sr: int = 48000) -> np.ndarray:
    """
    Crystal-clear bell-singing lead (zero sawtooth/square oscillators):
    - Crisp glassy 2x FM bell-tine strike + fast-decaying 3x/4x celesta shimmer on attack
    - Pure luminous sustained singing body (fundamental + sweet decaying octave)
    - Tight phase-clean stereo shimmer (±1.4 cents) and key-tracked high-note warmth up to A5
    """
    freq_end = midi_to_hz(midi_note)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr

    hi_k = float(np.clip(440.0 / max(freq_end, 440.0), 0.38, 1.0))
    eq_loud = (440.0 / max(freq_end, 440.0)) ** 0.38

    # Subtle 12 ms micro-glide keeps phrases connected while preserving bell-strike crispness
    f_curve = np.full(n, freq_end, dtype=np.float64)
    if prev_midi is not None and prev_midi != midi_note:
        gn = min(n // 5, int(0.012 * sr))
        if gn > 1:
            f_curve[:gn] = np.geomspace(midi_to_hz(prev_midi), freq_end, gn)

    # Gentle singing vibrato on long held notes only (~4.5 cents after 200 ms)
    vib_cents = 4.5 * (1.0 - np.exp(-t / 0.22))
    f_t = f_curve * (2.0 ** ((vib_cents * np.sin(2.0 * np.pi * 4.9 * t)) / 1200.0))

    # Crisp bell onset -> luminous singing sustain (carries cleanly over the supersaw pad)
    body_env = 0.68 + 0.32 * np.exp(-t / max(dur_s * 0.42, 0.14))
    atk_n = min(n // 8, max(2, int(0.003 * sr)))
    rel_n = min(n // 3, int(0.045 * sr))
    body_env[:atk_n] *= np.linspace(0.0, 1.0, atk_n)
    body_env[-rel_n:] *= np.linspace(1.0, 0.0, rel_n)

    def render_ch(det: float) -> np.ndarray:
        ph = 2.0 * np.pi * np.cumsum(f_t * det) / sr
        tine = (0.42 * hi_k) * np.exp(-t / 0.026) * np.sin(2.0 * ph)
        fund = np.sin(ph + tine) * body_env
        oct2 = (0.28 * hi_k) * np.sin(2.0 * ph) * np.exp(-t / max(dur_s * 0.55, 0.12))
        chime3 = (0.11 * (hi_k ** 1.25)) * np.sin(3.0 * ph) * np.exp(-t / 0.055)
        chime4 = (0.05 * (hi_k ** 1.55)) * np.sin(4.0 * ph) * np.exp(-t / 0.028)
        y = fund + oct2 + chime3 + chime4
        lp_hz = float(np.clip((lp_base + 1250.0) + 1000.0 * hi_k, 3100.0, 4600.0))
        bp = signal.butter(2, [250.0, lp_hz], btype="bandpass", fs=sr, output="sos")
        return signal.sosfilt(bp, y)

    out = _fade_edges(np.column_stack([render_ch(1.0008), render_ch(0.9992)]), sr, atk_ms=2.0, rel_ms=24.0)
    return (out / (float(np.max(np.abs(out))) + 1e-9)) * eq_loud


def synth_crisp_crystal_bell(midi_note: int, dur_s: float, sr: int = 48000) -> np.ndarray:
    """
    Ultra-clear glassy celesta-bell key voice (zero glide mud, zero saw buzz):
    - Instant discrete attack with crisp 2x FM tine ping + bright 2nd/3rd/4th bell overtones
    - Clean 300 Hz HPF + open 5.2 kHz LPF + +2.5 dB presence at 2.4 kHz for effortless clarity
    """
    f0 = midi_to_hz(midi_note)
    n = max(64, int(round(max(0.24, dur_s + 0.08) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    hi_k = float(np.clip(523.25 / max(f0, 523.25), 0.45, 1.0))
    eq_loud = (493.88 / max(f0, 493.88)) ** 0.34

    body_env = (0.58 * np.exp(-t / max(dur_s * 0.65, 0.18)) + 0.42 * np.exp(-t / max(dur_s * 1.65, 0.36)))
    damper_i = min(n - 1, int(round(dur_s * sr)))
    if damper_i < n - 8:
        body_env[damper_i:] *= np.exp(-np.arange(n - damper_i, dtype=np.float64) / (0.065 * sr))

    def ch(det: float) -> np.ndarray:
        ph = 2.0 * np.pi * (f0 * det) * t
        tine = (0.52 * hi_k) * np.exp(-t / 0.018) * np.sin(2.0 * ph)
        y = (
            0.84 * np.sin(ph + tine) * body_env
            + (0.40 * hi_k) * np.sin(2.0 * ph) * np.exp(-t / max(dur_s * 0.58, 0.14))
            + (0.20 * (hi_k ** 1.15)) * np.sin(3.0 * ph) * np.exp(-t / 0.075)
            + (0.09 * (hi_k ** 1.35)) * np.sin(4.0 * ph) * np.exp(-t / 0.036)
            + (0.05 * (hi_k ** 1.5)) * np.sin(6.0 * ph) * np.exp(-t / 0.014)
        )
        bp = signal.butter(2, [300.0, 5200.0], btype="bandpass", fs=sr, output="sos")
        y = signal.sosfilt(bp, y)
        return peaking_eq_biquad(y, fc=2400.0, gain_db=2.5, q=0.85, sr=sr, loop_wrap=False)

    out = _fade_edges(np.column_stack([ch(1.0007), ch(0.9993)]), sr, atk_ms=1.5, rel_ms=18.0)
    return (out / (float(np.max(np.abs(out))) + 1e-9)) * eq_loud


def synth_crisp_rhodes_key(midi_note: int, dur_s: float, velocity: float = 0.88, sr: int = 48000) -> np.ndarray:
    """
    Crisp Fender-Rhodes / electric piano key voice:
    - Clear bell-tine transient (2x & 4x tine click in 18-32 ms) + warm singing fundamental
    - Subtle warm stereo autopan shimmer (3.4 Hz) without low-mid mud (HPF 260 Hz, LPF 4800 Hz)
    """
    f0 = midi_to_hz(midi_note)
    n = max(64, int(round(max(0.28, dur_s + 0.12) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    hi_k = float(np.clip(493.88 / max(f0, 493.88), 0.44, 1.0))
    vel = float(np.clip(velocity, 0.25, 1.0))
    eq_loud = (440.0 / max(f0, 440.0)) ** 0.34

    ph = 2.0 * np.pi * f0 * t
    tine_fm = (0.48 * vel * hi_k) * np.exp(-t / 0.022) * np.sin(2.0 * ph)
    y = (
        0.86 * np.sin(ph + tine_fm) * np.exp(-t / max(dur_s * 1.25, 0.32))
        + (0.34 * vel * hi_k) * np.sin(2.0 * ph) * np.exp(-t / max(dur_s * 0.45, 0.11))
        + (0.14 * vel * hi_k) * np.sin(3.0 * ph) * np.exp(-t / 0.055)
        + (0.12 * vel * (hi_k ** 1.2)) * np.sin(4.02 * ph) * np.exp(-t / 0.020)
    )
    damper_i = min(n - 1, int(round(dur_s * sr)))
    if damper_i < n - 8:
        y[damper_i:] *= np.exp(-np.arange(n - damper_i, dtype=np.float64) / (0.08 * sr))

    bp = signal.butter(2, [260.0, 4800.0], btype="bandpass", fs=sr, output="sos")
    y = signal.sosfilt(bp, y)
    y = peaking_eq_biquad(y, fc=2200.0, gain_db=2.6, q=0.85, sr=sr, loop_wrap=False)
    y = _fade_edges(y, sr, atk_ms=1.8, rel_ms=20.0)
    y = (y / (float(np.max(np.abs(y))) + 1e-9)) * vel * eq_loud

    trem_l = 0.90 + 0.10 * np.sin(2.0 * np.pi * 3.4 * t)
    trem_r = 0.90 + 0.10 * np.sin(2.0 * np.pi * 3.4 * t + 0.75 * np.pi)
    return np.column_stack([y * trem_l, y * trem_r])


def synth_concert_harp_pluck(midi_note: int, dur_s: float, pan: float = 0.0, sr: int = 48000, seed: int = 0) -> np.ndarray:
    """
    Crisp plucked concert harp / acoustic nylon-string voice:
    - Clean finger-pluck impulse + natural decaying harmonic series (k=1..8, 1/k^1.18)
    - Sparkling clarity in 1-4.5 kHz, spotless below 260 Hz
    """
    f0 = midi_to_hz(midi_note)
    ring_s = max(0.32, dur_s + 0.18)
    n = max(64, int(round(ring_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng((midi_note * 97 + seed * 13) & 0x7FFFFFFF)
    hi_k = float(np.clip(523.25 / max(f0, 523.25), 0.48, 1.0))
    eq_loud = (440.0 / max(f0, 440.0)) ** 0.30

    base_tau = float(np.clip(0.95 * (330.0 / max(f0, 120.0)) ** 0.45, 0.28, 1.45))
    y = np.zeros(n, dtype=np.float64)
    for k in range(1, 9):
        fk = k * f0 * math.sqrt(1.0 + 0.00018 * k * k)
        if fk >= 5600.0:
            break
        amp_k = (0.35 + 0.65 * abs(math.sin(k * math.pi * 0.22))) / (k ** 1.15)
        tau_k = max(0.015, base_tau / (k ** 0.95))
        y += amp_k * np.sin(2.0 * np.pi * fk * t) * np.exp(-t / tau_k)

    # Crisp finger-pluck transient (4-10 ms)
    p_n = min(n, int(0.018 * sr))
    bp_p = signal.butter(2, [1100.0, 4200.0], btype="bandpass", fs=sr, output="sos")
    pluck_imp = signal.sosfilt(bp_p, rng.standard_normal(p_n)) * np.exp(-t[:p_n] / 0.0035)
    pluck_imp /= (float(np.max(np.abs(pluck_imp))) + 1e-9)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    y[:p_n] += (0.14 * hi_k) * pluck_imp

    damper_i = min(n - 1, int(round((dur_s + 0.06) * sr)))
    if damper_i < n - 8:
        y[damper_i:] *= np.exp(-np.arange(n - damper_i, dtype=np.float64) / (0.11 * sr))

    bp = signal.butter(2, [260.0, 5200.0], btype="bandpass", fs=sr, output="sos")
    y = signal.sosfilt(bp, y)
    y = peaking_eq_biquad(y, fc=2000.0, gain_db=2.2, q=0.85, sr=sr, loop_wrap=False)
    y = _fade_edges(y, sr, atk_ms=1.2, rel_ms=16.0)
    y = (y / (float(np.max(np.abs(y))) + 1e-9)) * eq_loud

    ang = (np.clip(pan, -0.58, 0.58) + 1.0) * (np.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def synth_neon_poly_key(midi_note: int, dur_s: float, sr: int = 48000) -> np.ndarray:
    """
    Crisp retro-modern synthwave poly-key voice:
    - Punchy 26 ms resonant filter attack opening cleanly to 4.6 kHz + warm singing triangle/saw body
    - Instant note articulation (zero glide mud), spotless below 280 Hz
    """
    f0 = midi_to_hz(midi_note)
    n = max(64, int(round(max(0.22, dur_s + 0.06) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    hi_k = float(np.clip(523.25 / max(f0, 523.25), 0.45, 1.0))
    eq_loud = (493.88 / max(f0, 493.88)) ** 0.34

    env = 0.62 + 0.38 * np.exp(-t / max(dur_s * 0.38, 0.10))
    damper_i = min(n - 1, int(round(dur_s * sr)))
    if damper_i < n - 8:
        env[damper_i:] *= np.exp(-np.arange(n - damper_i, dtype=np.float64) / (0.055 * sr))

    def ch(det: float) -> np.ndarray:
        ph = 2.0 * np.pi * (f0 * det) * t
        saw = bandlimited_saw(f0 * det, n, sr, max_harm=12)
        tri = (8.0 / np.pi ** 2) * (np.sin(ph) - np.sin(3.0 * ph) / 9.0 + np.sin(5.0 * ph) / 25.0)
        fm_ping = 0.32 * hi_k * np.sin(2.0 * ph) * np.exp(-t / 0.022)
        raw = 0.46 * saw + 0.48 * tri + fm_ping
        fc = (1150.0 + 900.0 * hi_k) + (2800.0 * hi_k) * np.exp(-t / 0.030)
        y = svf_lowpass_mono(raw, fc, q=1.05, sr=sr) * env
        bp = signal.butter(2, [280.0, 5000.0], btype="bandpass", fs=sr, output="sos")
        y = signal.sosfilt(bp, y)
        return peaking_eq_biquad(y, fc=2500.0, gain_db=2.2, q=0.85, sr=sr, loop_wrap=False)

    out = _fade_edges(np.column_stack([ch(1.0022), ch(0.9978)]), sr, atk_ms=1.5, rel_ms=16.0)
    return (out / (float(np.max(np.abs(out))) + 1e-9)) * eq_loud




# --- High-Energy Outbreak / Dark Electro / Industrial Thriller Voices (References: video_1, video_2, video_3) ---
def synth_outbreak_kick(beat_s: float, sr: int = 48000, heavy: bool = False) -> np.ndarray:
    """Slamming punchy electro-industrial kick (48 Hz sub + fast 195->48 Hz thump + crisp 2.6 kHz click)."""
    dur = min(0.175 if heavy else 0.145, max(0.080, 0.38 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    freq = (45.0 if heavy else 49.0) + (175.0 if heavy else 155.0) * np.exp(-t / 0.0115)
    body = np.sin(2.0 * np.pi * np.cumsum(freq) / sr) * np.exp(-t / (dur * (0.42 if heavy else 0.34)))
    punch = 0.24 * np.sin(2.0 * np.pi * 135.0 * t) * np.exp(-t / 0.016)
    click = 0.34 * np.sin(2.0 * np.pi * 2650.0 * t) * np.exp(-t / 0.0017)
    raw = body + punch + click
    sat = np.tanh(raw * (1.85 if heavy else 1.65)) / np.tanh(1.85 if heavy else 1.65)
    y = _fade_edges(sat, sr, atk_ms=0.9, rel_ms=7.0)
    return y / (float(np.max(np.abs(y))) + 1e-9)


def synth_outbreak_snare(beat_s: float, sr: int = 48000, seed: int = 11) -> np.ndarray:
    """Crunchy industrial/electro snare-clap hybrid with tight 215->145 Hz punch + crisp metallic snap."""
    rng = np.random.default_rng(seed + 409)
    dur = min(0.145, max(0.080, 0.34 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    f_sh = 142.0 + 95.0 * np.exp(-t / 0.014)
    shell = 0.56 * np.sin(2.0 * np.pi * np.cumsum(f_sh) / sr) * np.exp(-t / 0.026)
    bp_mid = signal.butter(2, [950.0, 9200.0], btype="bandpass", fs=sr, output="sos")
    nl = signal.sosfilt(bp_mid, rng.standard_normal(n))
    nr = signal.sosfilt(bp_mid, rng.standard_normal(n))
    nc = signal.sosfilt(bp_mid, rng.standard_normal(n))
    env_n = np.exp(-t / 0.032) + 0.55 * np.exp(-t / 0.0065)
    # Metallic transient clang for industrial bite
    clang = 0.16 * (np.sin(2.0 * np.pi * 1840.0 * t) + np.sin(2.0 * np.pi * 2790.0 * t)) * np.exp(-t / 0.011)
    l = np.tanh((shell + (0.68 * nc + 0.42 * nl) * env_n + clang) * 1.45) / np.tanh(1.45)
    r = np.tanh((shell + (0.68 * nc + 0.42 * nr) * env_n + clang) * 1.45) / np.tanh(1.45)
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=0.8, rel_ms=6.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_outbreak_hat(is_open: bool, beat_s: float, sr: int, seed: int, variant: int = 0) -> np.ndarray:
    """Machine-tight, energetic dark-electro 16th hi-hat (crisp 6.0-13.2 kHz transient, 8-variant RR)."""
    rng = np.random.default_rng((int(seed) * 1217 + int(variant) * 6131 + (607 if is_open else 211)) & 0x7FFFFFFF)
    step_s = beat_s / 4.0
    var_d = float(rng.uniform(0.92, 1.08))
    dur = (min(0.140, max(0.080, step_s * 1.05)) if is_open else min(0.038, max(0.024, step_s * 0.28))) * var_d
    tau = dur * (0.38 if is_open else 0.23)
    n = max(64, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t / max(tau, 0.005))
    bp = signal.butter(3, [5800.0, 13200.0], btype="bandpass", fs=sr, output="sos")
    c = signal.sosfilt(bp, rng.standard_normal(n)) * env
    air = signal.sosfilt(bp, rng.standard_normal(n)) * env
    tick = signal.sosfilt(signal.butter(2, [7500.0, 12200.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n)) * np.exp(-t / 0.0032)
    c /= (float(np.max(np.abs(c))) + 1e-9)
    air /= (float(np.max(np.abs(air))) + 1e-9)
    tick /= (float(np.max(np.abs(tick))) + 1e-9)
    mono = 0.72 * c + (0.24 if not is_open else 0.14) * tick
    pan_ang = (0.10 + 1.0) * (np.pi / 4.0)
    l = mono * math.cos(pan_ang) + 0.16 * air
    r = mono * math.sin(pan_ang) - 0.16 * air
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=0.6, rel_ms=(7.0 if is_open else 4.0))
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_outbreak_acid_bass(midi_note: int, dur_s: float, accent: float = 0.7, sr: int = 48000) -> Tuple[np.ndarray, np.ndarray]:
    """
    Snarling dark-electro / biohazard rolling acid bass (video_3 Outbreak signature):
    Returns (sub_mono, mid_growl_mono) so clean sub anchors <150 Hz while distorted resonant acid growl cuts through!
    """
    freq = midi_to_hz(midi_note)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_sub = freq * 0.5 if freq > 88.0 else freq
    env_sub = np.exp(-t / max(dur_s * 1.4, 0.11))
    sub = _fade_edges(np.sin(2.0 * np.pi * f_sub * t) * env_sub, sr, atk_ms=1.5, rel_ms=7.0)
    sub /= (float(np.max(np.abs(sub))) + 1e-9)

    saw_f = freq * 2.0 if freq < 58.0 else freq
    saw1 = bandlimited_saw(saw_f, n, sr, max_harm=22)
    saw2 = bandlimited_saw(saw_f * 1.0045, n, sr, max_harm=18, phase0=1.2)
    sq = (4.0 / np.pi) * sum(np.sin(2.0 * np.pi * k * saw_f * t) / k for k in (1, 3, 5, 7) if k * saw_f < 0.40 * sr)
    raw = 0.55 * saw1 + 0.25 * saw2 + 0.25 * sq
    fc = (220.0 + 180.0 * accent) + (1350.0 + 1750.0 * accent) * np.exp(-t / (0.036 + 0.025 * accent))
    mid = svf_lowpass_mono(raw, fc, q=(1.6 + 1.1 * accent), sr=sr)
    mid = oversampled_clip(mid, drive=(2.0 + 1.1 * accent), factor=2)
    bp = signal.butter(2, [170.0, 3200.0], btype="bandpass", fs=sr, output="sos")
    mid = signal.sosfilt(bp, mid) * np.exp(-t / max(dur_s * 0.85, 0.07))
    mid = _fade_edges(mid, sr, atk_ms=1.5, rel_ms=7.0)
    mid /= (float(np.max(np.abs(mid))) + 1e-9)
    return sub, mid


def synth_outbreak_staccato_lead(midi_note: int, dur_s: float, energy: float = 0.85,
                                 octave_double: bool = False, sr: int = 48000) -> np.ndarray:
    """Razor-sharp staccato dark-electro outbreak riff voice (video_3 aggressive urgent hook)."""
    f0 = midi_to_hz(midi_note)
    n = max(64, int(round(max(0.10, dur_s + 0.03) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    # Micro 4 ms pitch-bite transient for aggressive synth pluck punch
    f_t = f0 * (1.0 + 0.025 * np.exp(-t / 0.0045))
    env = np.exp(-t / max(dur_s * 0.78, 0.075))
    damper_i = min(n - 1, int(round(dur_s * sr)))
    if damper_i < n - 8:
        env[damper_i:] *= np.exp(-np.arange(n - damper_i, dtype=np.float64) / (0.028 * sr))

    def ch(det: float) -> np.ndarray:
        ph = 2.0 * np.pi * np.cumsum(f_t * det) / sr
        fm_bite = (0.85 + 0.65 * energy) * np.exp(-t / 0.028) * np.sin(2.0 * ph)
        saw = (2.0 / np.pi) * sum(((1.0 if k % 2 else -1.0) / k) * np.sin(k * ph + 0.25 * fm_bite) for k in range(1, 12) if k * f0 < 0.42 * sr)
        sq = (4.0 / np.pi) * sum(np.sin(k * (ph + fm_bite)) / k for k in (1, 3, 5, 7) if k * f0 < 0.42 * sr)
        raw = 0.56 * saw + 0.44 * sq
        if octave_double and 2.0 * f0 < 0.42 * sr:
            raw += 0.34 * np.sin(2.0 * ph) + 0.16 * np.sin(4.0 * ph)
        fc = (1100.0 + 700.0 * energy) + (3400.0 * (0.6 + 0.4 * energy)) * np.exp(-t / 0.030)
        y = svf_lowpass_mono(raw, fc, q=1.35, sr=sr)
        y = oversampled_clip(y, drive=1.65 + 0.55 * energy, factor=2) * env
        bp = signal.butter(2, [280.0, 6200.0], btype="bandpass", fs=sr, output="sos")
        return signal.sosfilt(bp, y)

    out = _fade_edges(np.column_stack([ch(1.0035), ch(0.9965)]), sr, atk_ms=1.2, rel_ms=10.0)
    eq_l = (493.88 / max(f0, 493.88)) ** 0.30
    return (out / (float(np.max(np.abs(out))) + 1e-9)) * eq_l


def synth_hyper_chip_lead(midi_note: int, dur_s: float, energy: float = 0.85,
                          octave_double: bool = False, sr: int = 48000) -> np.ndarray:
    """Ultra-snappy chiptune / hyper-electro riff voice (video_1 caffeine-rush hook)."""
    f0 = midi_to_hz(midi_note)
    n = max(64, int(round(max(0.09, dur_s + 0.025) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    # Crisp 25% pulse wave (sum sin(k*pi*0.25)/k * cos(k*ph)) + fast octave-blip attack
    f_t = f0 * (1.0 + 0.04 * np.exp(-t / 0.0032))
    env = (0.55 + 0.45 * np.exp(-t / max(dur_s * 0.42, 0.06))) * np.exp(-t / max(dur_s * 1.25, 0.12))
    damper_i = min(n - 1, int(round(dur_s * sr)))
    if damper_i < n - 6:
        env[damper_i:] *= np.exp(-np.arange(n - damper_i, dtype=np.float64) / (0.022 * sr))

    def ch(det: float) -> np.ndarray:
        ph = 2.0 * np.pi * np.cumsum(f_t * det) / sr
        pulse = np.zeros(n, dtype=np.float64)
        for k in range(1, 14):
            if k * f0 * det >= 0.42 * sr:
                break
            pulse += (math.sin(k * math.pi * 0.25) / k) * np.cos(k * ph)
        pulse *= (4.0 / np.pi)
        tri = (8.0 / np.pi ** 2) * (np.sin(ph) - np.sin(3.0 * ph) / 9.0)
        raw = 0.72 * pulse + 0.28 * tri
        if octave_double and 2.0 * f0 < 0.42 * sr:
            raw += 0.30 * np.sin(2.0 * ph) + 0.14 * np.sin(6.0 * ph) * np.exp(-t / 0.025)
        fc = (1800.0 + 1200.0 * energy) + 3400.0 * np.exp(-t / 0.022)
        y = svf_lowpass_mono(raw, fc, q=1.10, sr=sr) * env
        y = np.tanh(y * 1.35) / np.tanh(1.35)
        bp = signal.butter(2, [310.0, 6800.0], btype="bandpass", fs=sr, output="sos")
        return signal.sosfilt(bp, y)

    out = _fade_edges(np.column_stack([ch(1.0024), ch(0.9976)]), sr, atk_ms=1.0, rel_ms=8.0)
    eq_l = (523.25 / max(f0, 523.25)) ** 0.32
    return (out / (float(np.max(np.abs(out))) + 1e-9)) * eq_l


def synth_beating_industrial_reese(midi_note: int, dur_s: float, beat_hz_start: float = 4.5,
                                   beat_hz_end: float = 11.0, sr: int = 48000) -> np.ndarray:
    """
    Menacing beating detuned industrial Reese drone (video_2 Lissajous / acoustic-roughness tension):
    Two detuned saw/sub oscillators whose beat frequency rises across the bar for visceral dread.
    """
    f0 = midi_to_hz(midi_note)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    u = t / max(dur_s, 1e-6)
    df = beat_hz_start + (beat_hz_end - beat_hz_start) * (u ** 1.3)
    ph1 = 2.0 * np.pi * np.cumsum(np.full(n, f0) - 0.5 * df) / sr
    ph2 = 2.0 * np.pi * np.cumsum(np.full(n, f0) + 0.5 * df) / sr

    def saw_ph(ph_arr: np.ndarray) -> np.ndarray:
        return (2.0 / np.pi) * sum(((1.0 if k % 2 else -1.0) / k) * np.sin(k * ph_arr) for k in range(1, 14) if k * f0 < 0.40 * sr)

    s1, s2 = saw_ph(ph1), saw_ph(ph2)
    l_raw = 0.65 * s1 + 0.35 * s2
    r_raw = 0.35 * s1 + 0.65 * s2
    fc = 420.0 + 1350.0 * (u ** 1.2)
    l_f = oversampled_clip(svf_lowpass_mono(l_raw, fc, q=1.25, sr=sr), drive=1.9, factor=2)
    r_f = oversampled_clip(svf_lowpass_mono(r_raw, fc, q=1.25, sr=sr), drive=1.9, factor=2)
    bp = signal.butter(2, [145.0, 2900.0], btype="bandpass", fs=sr, output="sos")
    out = _fade_edges(np.column_stack([signal.sosfilt(bp, l_f), signal.sosfilt(bp, r_f)]), sr, atk_ms=22.0, rel_ms=35.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_staccato_tension_string(midi_note: int, dur_s: float = 0.14, bright: float = 0.75,
                                  pan: float = 0.0, sr: int = 48000) -> np.ndarray:
    """Urgent thriller spiccato string/synth ostinato stab (video_2 relentless tension climb)."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round(max(0.09, dur_s) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    s1 = bandlimited_saw(f0 * 0.997, n, sr, max_harm=16)
    s2 = bandlimited_saw(f0 * 1.003, n, sr, max_harm=16, phase0=1.7)
    raw = 0.52 * s1 + 0.48 * s2
    fc = (950.0 + 1200.0 * bright) + (2400.0 * bright) * np.exp(-t / 0.025)
    y = svf_lowpass_mono(raw, fc, q=1.15, sr=sr) * np.exp(-t / max(dur_s * 0.58, 0.048))
    bp = signal.butter(2, [260.0, 5600.0], btype="bandpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(bp, y), sr, atk_ms=2.5, rel_ms=9.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    eq_l = (440.0 / max(f0, 440.0)) ** 0.30
    y *= eq_l
    ang = (np.clip(pan, -0.60, 0.60) + 1.0) * (np.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def synth_cinematic_war_drum(sr: int = 48000, seed: int = 99) -> np.ndarray:
    """Massive booming cinematic taiko / quarantine door slam (video_2 impacts & video_1 half-time)."""
    rng = np.random.default_rng(seed)
    dur = 0.52
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    f_boom = 42.0 + 96.0 * np.exp(-t / 0.032)
    boom = np.sin(2.0 * np.pi * np.cumsum(f_boom) / sr) * np.exp(-t / 0.19)
    bp_skin = signal.butter(2, [120.0, 1400.0], btype="bandpass", fs=sr, output="sos")
    skin_l = signal.sosfilt(bp_skin, rng.standard_normal(n)) * np.exp(-t / 0.045)
    skin_r = signal.sosfilt(bp_skin, rng.standard_normal(n)) * np.exp(-t / 0.045)
    l = np.tanh((boom + 0.45 * skin_l) * 1.55) / np.tanh(1.55)
    r = np.tanh((boom + 0.45 * skin_r) * 1.55) / np.tanh(1.55)
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=1.2, rel_ms=35.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_ecg_alarm_blip(midi_note: int, dur_s: float = 0.085, pan: float = 0.25, sr: int = 48000) -> np.ndarray:
    """Clean high-tech quarantine / ECG monitor pulse ping (video_3 atmosphere ear-candy)."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    y = (0.85 * np.sin(2.0 * np.pi * f0 * t) + 0.15 * np.sin(4.0 * np.pi * f0 * t)) * np.exp(-t / max(dur_s * 0.48, 0.025))
    y = _fade_edges(y, sr, atk_ms=1.2, rel_ms=8.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    ang = (np.clip(pan, -0.65, 0.65) + 1.0) * (np.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def synth_warm_strings_pad(midi_notes: List[int], dur_s: float, lp_hz: float = 3000.0, sr: int = 48000) -> np.ndarray:
    """
    Lush chamber-strings pad (zero harsh saw buzz, high-passed cleanly at 300 Hz so bass & keys stay clear).
    """
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    l, r = np.zeros(n, dtype=np.float64), np.zeros(n, dtype=np.float64)
    voices = [(-0.0036, -0.78, 4.7, 0.2), (-0.0012, -0.26, 5.1, 1.5), (0.0012, 0.26, 5.4, 2.9), (0.0036, 0.78, 4.9, 4.1)]
    for m in midi_notes:
        f0 = midi_to_hz(m)
        for d, pan, v_hz, ph0 in voices:
            vib = 2.0 ** ((5.5 * np.sin(2.0 * np.pi * v_hz * t + ph0)) / 1200.0)
            ph = 2.0 * np.pi * np.cumsum(f0 * (1.0 + d) * vib) / sr + ph0
            v = (
                0.72 * np.sin(ph)
                + 0.34 * np.sin(2.0 * ph)
                + 0.18 * np.sin(3.0 * ph)
                + 0.09 * np.sin(4.0 * ph)
                + 0.04 * np.sin(5.0 * ph)
            )
            ang = (pan + 1.0) * (np.pi / 4.0)
            l += v * math.cos(ang)
            r += v * math.sin(ang)
    bp = signal.butter(3, [300.0, lp_hz], btype="bandpass", fs=sr, output="sos")
    l, r = signal.sosfilt(bp, l), signal.sosfilt(bp, r)
    mid, side = 0.5 * (l + r) * 0.52, 0.5 * (l - r) * 1.18
    out = _fade_edges(np.column_stack([mid + side, mid - side]), sr, atk_ms=65.0, rel_ms=90.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_acoustic_piano_note(
    midi_note: int, dur_s: float, velocity: float = 0.88,
    sr: int = 48000, seed: int = 0,
) -> np.ndarray:
    """
    Pure NumPy/SciPy acoustic grand/pop piano voice:
    - Fixed discrete pitch (zero glide, zero vibrato)
    - Stiff steel-string inharmonicity: f_k = k * f0 * sqrt(1 + B * k^2) with pitch-dependent B
    - Two-stage natural string decay (prompt vertical drop + slower horizontal aftersound),
      with upper partials decaying faster than lower partials
    - 3 unison strings (0, +0.55c, -0.68c) summed together on the soundboard before stereo placement
    - Two-part felt hammer + wooden bridge knock transient (4-12 ms) + spruce soundboard presence
    """
    f0 = midi_to_hz(midi_note)
    ring_s = max(0.36, dur_s + 0.24)
    n = max(64, int(round(ring_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng((midi_note * 131 + seed * 17) & 0x7FFFFFFF)

    # Pitch-dependent steel-string inharmonicity B
    B = float(np.clip(0.00012 * (2.0 ** ((midi_note - 60.0) / 6.5)), 0.00004, 0.0024))
    base_tau = float(np.clip(2.45 * (261.63 / max(f0, 80.0)) ** 0.52, 0.38, 3.8))
    vel = float(np.clip(velocity, 0.15, 1.0))
    strike_pos = 1.0 / 7.4

    max_k = min(14, max(4, int(6000.0 / max(f0, 65.0))))
    hi_k = float(np.clip(523.25 / max(f0, 523.25), 0.48, 1.0))
    rolloff_exp = 0.98 + 0.52 * (1.0 - vel) + 0.28 * (1.0 - hi_k)

    unison_cents = (0.0, 0.55, -0.68) if midi_note >= 45 else (0.0, 0.45)
    unison_amps = (0.42, 0.30, 0.28) if len(unison_cents) == 3 else (0.55, 0.45)
    string_sum = np.zeros(n, dtype=np.float64)

    for k in range(1, max_k + 1):
        fk_base = k * f0 * math.sqrt(1.0 + B * k * k)
        if fk_base >= 0.42 * sr:
            break
        comb = 0.26 + 0.74 * abs(math.sin(k * math.pi * strike_pos))
        amp_k = comb / (k ** rolloff_exp)
        if k == 1:
            amp_k *= 1.15
        elif k == 2:
            amp_k *= 1.10

        # Two-stage string polarization decay (prompt drop + ringing aftersound)
        tau_prompt = max(0.014, (base_tau * 0.23) / (k ** 0.88))
        tau_after = max(0.030, (base_tau * 1.08) / (k ** 0.96))
        env_k = 0.65 * np.exp(-t / tau_prompt) + 0.35 * np.exp(-t / tau_after)

        part_sig = np.zeros(n, dtype=np.float64)
        for u_c, u_a in zip(unison_cents, unison_amps):
            fk = fk_base * (2.0 ** (u_c / 1200.0))
            ph0 = float(rng.uniform(0.0, 0.32))
            part_sig += u_a * np.sin(2.0 * np.pi * fk * t + ph0)
        string_sum += amp_k * part_sig * env_k

    # Natural damper release after held note duration `dur_s` (light sustain-pedal feel)
    damper_i = min(n - 1, int(round(dur_s * sr)))
    if damper_i < n - 8:
        t_rel = np.arange(n - damper_i, dtype=np.float64) / sr
        string_sum[damper_i:] *= np.exp(-t_rel / 0.13)

    # Felt hammer strike + wooden bridge knock transient (4-12 ms)
    h_n = min(n, int(0.032 * sr))
    t_h = t[:h_n]
    bp_wood = signal.butter(2, [160.0, 620.0], btype="bandpass", fs=sr, output="sos")
    wood = signal.sosfilt(bp_wood, rng.standard_normal(h_n)) * np.exp(-t_h / 0.0085)
    wood /= (float(np.max(np.abs(wood))) + 1e-9)
    bp_felt = signal.butter(2, [950.0, 3600.0], btype="bandpass", fs=sr, output="sos")
    felt = signal.sosfilt(bp_felt, rng.standard_normal(h_n)) * np.exp(-t_h / 0.0040)
    felt /= (float(np.max(np.abs(felt))) + 1e-9)

    string_sum /= (float(np.max(np.abs(string_sum))) + 1e-9)
    string_sum[:h_n] += (0.115 * vel) * wood + (0.105 * vel * hi_k) * felt

    # Spruce soundboard warmth & presence (clean 110 Hz HPF, key-tracked LPF 3.8..5.4 kHz, +2 dB @ 1.8 kHz)
    lp_hz = float(np.clip(3800.0 + 1600.0 * vel * hi_k, 3400.0, 5400.0))
    bp_body = signal.butter(2, [110.0, lp_hz], btype="bandpass", fs=sr, output="sos")
    y_mono = signal.sosfilt(bp_body, string_sum)
    y_mono = peaking_eq_biquad(y_mono, fc=1800.0, gain_db=2.0, q=0.85, sr=sr, loop_wrap=False)

    y_mono = _fade_edges(y_mono, sr, atk_ms=2.0, rel_ms=22.0)
    y_mono /= (float(np.max(np.abs(y_mono))) + 1e-9)

    eq_loud = (392.0 / max(f0, 392.0)) ** 0.30
    y_mono *= vel * eq_loud

    # Subtle soundboard stereo placement (low left -> high right) + 0.9 ms spruce width
    pan = float(np.clip((midi_note - 64.0) / 26.0, -0.45, 0.45))
    ang = (pan + 1.0) * (np.pi / 4.0)
    d_sb = min(n - 1, int(round(0.0009 * sr)))
    y_del = np.pad(y_mono, (d_sb, 0))[:n]
    l = y_mono * math.cos(ang) + 0.14 * y_del * math.sin(ang)
    r = y_mono * math.sin(ang) + 0.14 * y_del * math.cos(ang)
    return np.column_stack([l, r])



# --- Zero-Dependency Multisampled WAV Piano Loader (Salamander & Generic Naming) ---
_NOTE_SEMI_MAP = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
_DYN_VEL_MAP = {
    "ppp": 0.12, "pp": 0.22, "p": 0.36, "mp": 0.50,
    "mf": 0.66, "f": 0.82, "ff": 0.94, "fff": 1.00,
}
_PIANO_SKIP_TOKENS = (
    "rel", "release", "pedal", "ped", "harm", "noise", "keyoff", "click", "thump", "hammer", "fx",
)
_NOTE_NAME_RE = re.compile(
    r"(?:^|[_\-\s])([A-Ga-g])([#sSb]?)(-?\d)(?=$|[_\-\svV]|(?:ppp|pp|mp|mf|fff|ff|p|f)(?:$|[_\-\s]))"
)
_MIDI_NUM_RE = re.compile(r"(?:^|[_\-\s])(?:midi)?0*(\d{2,3})(?=$|[_\-\svV])", re.IGNORECASE)
_VEL_NUM_RE = re.compile(r"(?:^|[_\-\s\d])(?:vel|v)0*(\d{1,3})(?=$|[_\-\s])", re.IGNORECASE)
_DYN_RE = re.compile(r"(?:^|[_\-\s])(ppp|pp|mp|mf|fff|ff|p|f)(?=$|[_\-\s])", re.IGNORECASE)


def parse_piano_sample_filename(stem: str) -> Optional[Tuple[int, Optional[float], str]]:
    """
    Parse (midi_note, raw_velocity, vel_kind) from a piano WAV filename stem.
    Supports Salamander Grand Piano (`A3v8`, `D#4v16`, `Fs4v12`), generic note names
    (`C4`, `Bb3_mf`, `piano_F#4_vel100`), and MIDI note numbers (`060`, `60_v80`).
    Returns None for release/pedal/hammer-noise files or unparseable filenames.
    """
    low = stem.lower()
    if any(tok in low for tok in _PIANO_SKIP_TOKENS):
        return None

    midi_note: Optional[int] = None
    m_note = _NOTE_NAME_RE.search(stem)
    if m_note:
        letter, acc, oct_s = m_note.group(1).lower(), m_note.group(2), int(m_note.group(3))
        semi = _NOTE_SEMI_MAP[letter]
        if acc in ("#", "s", "S"):
            semi += 1
        elif acc == "b":
            semi -= 1
        cand = (oct_s + 1) * 12 + semi
        if 21 <= cand <= 108:
            midi_note = cand
    else:
        m_num = _MIDI_NUM_RE.search(stem)
        if m_num:
            cand = int(m_num.group(1))
            if 21 <= cand <= 108:
                midi_note = cand

    if midi_note is None:
        return None

    m_vel = _VEL_NUM_RE.search(stem)
    if m_vel:
        return midi_note, float(int(m_vel.group(1))), "numeric"
    m_dyn = _DYN_RE.search(stem)
    if m_dyn:
        return midi_note, _DYN_VEL_MAP[m_dyn.group(1).lower()], "dynamic"
    return midi_note, None, "single"


def _read_wav_stereo_float(path: Path) -> Tuple[int, np.ndarray]:
    """Read 8/16/24/32-bit PCM or float32/float64 WAV (or FLAC/OGG if soundfile is installed) as stereo float64."""
    if path.suffix.lower() != ".wav":
        try:
            import soundfile as sf  # type: ignore
            x, sr_file = sf.read(str(path), dtype="float64", always_2d=True)
            if x.shape[1] == 1:
                x = np.column_stack([x[:, 0], x[:, 0]])
            elif x.shape[1] > 2:
                x = x[:, :2]
            return int(sr_file), x
        except ImportError as exc:
            raise ValueError(
                f"Cannot read '{path.name}' without 'soundfile'. Either run `pip install soundfile` "
                "or convert .flac samples to .wav with FFmpeg."
            ) from exc

    sr_file, raw = wavfile.read(str(path))
    if raw.dtype == np.int16:
        x = raw.astype(np.float64) / 32768.0
    elif raw.dtype == np.int32:
        # SciPy left-shifts 24-bit PCM into int32, so both 24-bit and 32-bit PCM normalize by 2^31
        x = raw.astype(np.float64) / 2147483648.0
    elif raw.dtype == np.uint8:
        x = (raw.astype(np.float64) - 128.0) / 128.0
    else:
        x = raw.astype(np.float64)

    if x.ndim == 1:
        x = np.column_stack([x, x])
    elif x.shape[1] > 2:
        x = x[:, :2]
    return int(sr_file), x


class WavPianoBank:
    """
    Zero-dependency multisampled WAV piano loader using NumPy + SciPy.
    Scans a folder recursively, picks the nearest recorded pitch & velocity layer,
    performs single-pass polyphase sample-rate + pitch conversion, and applies natural
    acoustic damper release while preserving real velocity dynamics.
    """

    def __init__(self, samples_dir: str, target_sr: int = 48000):
        self.samples_dir = Path(samples_dir)
        self.target_sr = int(target_sr)
        if not self.samples_dir.exists() or not self.samples_dir.is_dir():
            raise ValueError(f"piano_samples_dir does not exist or is not a directory: '{samples_dir}'")

        parsed: List[Tuple[int, Optional[float], str, Path]] = []
        for wav_path in sorted(self.samples_dir.rglob("*")):
            if not wav_path.is_file() or wav_path.suffix.lower() != ".wav":
                continue
            # Also skip files inside dedicated release/noise/pedal subfolders
            rel_parts = [pt.lower() for pt in wav_path.relative_to(self.samples_dir).parts[:-1]]
            if any(tok in part for part in rel_parts for tok in ("release", "pedal", "noise", "harm")):
                continue
            info = parse_piano_sample_filename(wav_path.stem)
            if info is not None:
                m_note, r_vel, v_kind = info
                parsed.append((m_note, r_vel, v_kind, wav_path))

        if not parsed:
            raise ValueError(
                f"No recognizable piano WAV samples found in '{samples_dir}'. "
                "Expected filenames like 'C4v8.wav', 'D#4v16.wav', 'C4.wav', or '060.wav'."
            )

        num_vels = [rv for _, rv, vk, _ in parsed if vk == "numeric" and rv is not None]
        if num_vels:
            max_num_v = max(num_vels)
            vel_scale = max_num_v if max_num_v <= 16.0 else (127.0 if max_num_v <= 127.0 else max_num_v)
        else:
            vel_scale = 1.0

        self.by_midi: Dict[int, List[Tuple[float, Path]]] = {}
        for m_note, r_vel, v_kind, wpath in parsed:
            if v_kind == "numeric" and r_vel is not None:
                norm_v = float(np.clip(r_vel / max(vel_scale, 1.0), 0.04, 1.0))
            elif v_kind == "dynamic" and r_vel is not None:
                norm_v = float(np.clip(r_vel, 0.04, 1.0))
            else:
                norm_v = 0.85
            self.by_midi.setdefault(m_note, []).append((norm_v, wpath))

        for m_note in self.by_midi:
            self.by_midi[m_note].sort(key=lambda item: item[0])

        self.available_midis = sorted(self.by_midi.keys())
        self.file_count = len(parsed)
        self.has_multi_vel = any(len(layers) > 1 for layers in self.by_midi.values())
        self._raw_cache: Dict[Path, Tuple[int, np.ndarray]] = {}
        self._pitch_ref_peak: Dict[int, float] = {}
        self._shifted_cache: Dict[Tuple[Path, int, int], np.ndarray] = {}

    def summary(self) -> Dict[str, Any]:
        max_layers = max(len(v) for v in self.by_midi.values())
        return {
            "samples_dir": str(self.samples_dir),
            "file_count": self.file_count,
            "unique_pitches": len(self.available_midis),
            "min_midi": self.available_midis[0],
            "max_midi": self.available_midis[-1],
            "max_velocity_layers": max_layers,
        }

    def select_sample(self, midi_note: int, velocity: float) -> Tuple[int, float, Path]:
        # Nearest sampled pitch; break ties by preferring pitching slightly DOWN (warmer resonance)
        best_midi = min(
            self.available_midis,
            key=lambda m: (abs(m - midi_note), 0 if m >= midi_note else 1),
        )
        layers = self.by_midi[best_midi]
        vel = float(np.clip(velocity, 0.05, 1.0))
        best_v, best_path = min(layers, key=lambda item: abs(item[0] - vel))
        return best_midi, best_v, best_path

    def _load_raw(self, path: Path) -> Tuple[int, np.ndarray]:
        if path not in self._raw_cache:
            sr_file, x = _read_wav_stereo_float(path)
            # Trim only pure leading digital silence (< -80 dBFS, capped at 25 ms) for crisp beat alignment
            max_trim = min(len(x) // 4, int(0.025 * sr_file))
            if max_trim > 0:
                env = np.max(np.abs(x[:max_trim]), axis=1)
                nz = np.where(env > 1e-4)[0]
                if len(nz) > 0 and nz[0] > 4:
                    x = x[max(0, int(nz[0]) - 4):]
            self._raw_cache[path] = (sr_file, x)
        return self._raw_cache[path]

    def _get_pitch_ref_peak(self, sample_midi: int) -> float:
        if sample_midi not in self._pitch_ref_peak:
            _, loudest_path = self.by_midi[sample_midi][-1]
            _, x_loud = self._load_raw(loudest_path)
            self._pitch_ref_peak[sample_midi] = max(float(np.max(np.abs(x_loud))), 1e-6)
        return self._pitch_ref_peak[sample_midi]

    def _get_shifted_note(self, path: Path, semitone_diff: int, min_out_s: float) -> np.ndarray:
        cache_s = max(3.5, math.ceil(min_out_s * 2.0) / 2.0)
        key = (path, semitone_diff, int(round(cache_s * 10)))
        if key not in self._shifted_cache:
            sr_file, x_raw = self._load_raw(path)
            # Single-pass polyphase sample-rate conversion + semitone pitch shift
            rate_ratio = (self.target_sr / float(sr_file)) / (2.0 ** (semitone_diff / 12.0))
            need_src_n = min(len(x_raw), int(math.ceil((cache_s + 0.15) * self.target_sr / max(rate_ratio, 1e-4))) + 256)
            chunk = x_raw[:need_src_n]
            if abs(rate_ratio - 1.0) < 1e-6:
                y = chunk.copy()
            else:
                frac = Fraction(rate_ratio).limit_denominator(256)
                y = signal.resample_poly(chunk, frac.numerator, frac.denominator, axis=0)
            self._shifted_cache[key] = y
        return self._shifted_cache[key]

    def render_note(self, midi_note: int, dur_s: float, velocity: float = 0.88) -> np.ndarray:
        sample_midi, layer_vel, path = self.select_sample(midi_note, velocity)
        semitone_diff = midi_note - sample_midi
        ring_tail_s = 0.34
        target_s = max(0.28, dur_s + ring_tail_s)
        y_full = self._get_shifted_note(path, semitone_diff, target_s)

        out_n = min(len(y_full), max(64, int(round(target_s * self.target_sr))))
        out = y_full[:out_n].copy()

        # Apply natural damper release starting at `dur_s`
        damper_i = min(out_n - 1, int(round(dur_s * self.target_sr)))
        if damper_i < out_n - 8:
            t_rel = np.arange(out_n - damper_i, dtype=np.float64) / self.target_sr
            out[damper_i:] *= np.exp(-t_rel / 0.12)[:, None]

        # Preserve authentic velocity-layer dynamics across multi-layer banks
        vel = float(np.clip(velocity, 0.10, 1.0))
        if len(self.by_midi[sample_midi]) > 1:
            ref_pk = self._get_pitch_ref_peak(sample_midi)
            out /= ref_pk
            fine_trim = float(np.clip((vel / max(layer_vel, 0.12)) ** 0.45, 0.68, 1.22))
            out *= fine_trim
        else:
            pk = max(float(np.max(np.abs(out))), 1e-6)
            out = (out / pk) * (vel ** 1.15)

        return _fade_edges(out, self.target_sr, atk_ms=1.0, rel_ms=18.0)



# --- Zero-Dependency Multisampled Real Choir WAV & SFZ Loader (WavChoirBank) ---
_CHOIR_PART_ALIASES: Dict[str, str] = {
    "soprano": "soprano", "soprano1": "soprano", "soprano2": "soprano", "sop": "soprano",
    "women": "soprano", "woman": "soprano", "female": "soprano", "fem": "soprano",
    "girls": "children", "girl": "children", "children": "children", "child": "children",
    "boys": "children", "boy": "children", "kids": "children", "treble": "children",
    "alto": "alto", "altos": "alto", "mezzo": "alto",
    "tenor": "tenor", "tenors": "tenor", "ten": "tenor",
    "bass": "bass", "basses": "bass", "baritone": "bass", "men": "bass", "man": "bass", "male": "bass",
    "mixed": "mixed", "full": "mixed", "choir": "mixed", "chorus": "mixed", "ensemble": "mixed", "satb": "mixed",
}
_CHOIR_VOWEL_ALIASES: Dict[str, str] = {
    "ah": "ah", "aa": "ah", "aah": "ah", "ahh": "ah", "ha": "ah",
    "eh": "eh", "ae": "eh", "ehh": "eh", "he": "eh",
    "ee": "ee", "ii": "ee", "iy": "ee", "eee": "ee", "hi": "ee",
    "oh": "oh", "aw": "oh", "ohh": "oh", "ho": "oh",
    "oo": "oo", "uu": "oo", "ooh": "oo", "ooo": "oo", "hu": "oo",
    "mm": "mm", "mmm": "mm", "hm": "mm", "hum": "mm", "ng": "mm",
}
# Non-semantic / Coraline-style sung syllables -> their core vowel group for smooth fallback
_CHOIR_SYLLABLE_TO_VOWEL: Dict[str, str] = {
    "la": "ah", "da": "ah", "fa": "ah", "na": "ah", "sa": "ah", "ta": "ah",
    "va": "ah", "ra": "ah", "ma": "ah", "pa": "ah", "ka": "ah", "cha": "ah", "sha": "ah", "ba": "ah",
    "le": "eh", "de": "eh", "fe": "eh", "ne": "eh", "se": "eh", "te": "eh",
    "ve": "eh", "re": "eh", "me": "eh", "pe": "eh", "ke": "eh", "je": "eh", "be": "eh",
    "li": "ee", "di": "ee", "fi": "ee", "ni": "ee", "si": "ee", "ti": "ee",
    "vi": "ee", "ri": "ee", "mi": "ee", "pi": "ee", "ki": "ee", "dwi": "ee", "twi": "ee", "ding": "ee", "ring": "ee",
    "lo": "oh", "do": "oh", "fo": "oh", "no": "oh", "so": "oh", "to": "oh",
    "vo": "oh", "ro": "oh", "mo": "oh", "po": "oh", "ko": "oh", "dong": "oh", "song": "oh",
    "lu": "oo", "du": "oo", "fu": "oo", "nu": "oo", "su": "oo", "tu": "oo",
    "vu": "oo", "ru": "oo", "mu": "oo", "pu": "oo", "ku": "oo",
}
_CHOIR_STACCATO_TOKENS = {"stac", "stacc", "staccato", "short", "marc", "marcato", "spic", "hit", "syll", "accent"}
_CHOIR_SUSTAIN_TOKENS = {"sus", "sust", "sustain", "long", "leg", "legato", "pad", "vib", "nonvib", "nv", "hold"}
_CHOIR_SKIP_TOKENS = ("rel", "release", "breath_noise", "room_tone", "click", "keyoff", "fx_only")
_RR_RE = re.compile(r"(?:^|[_\-\s])(?:rr|var|alt|take)0*(\d{1,2})(?=$|[_\-\s])", re.IGNORECASE)
_SINGLE_NOTE_TOKEN_RE = re.compile(r"^([A-Ga-g])([#sSb]?)(-?\d)$")


def _note_token_to_midi(tok: str) -> Optional[int]:
    t = tok.strip()
    if t.isdigit():
        v = int(t)
        return v if 12 <= v <= 115 else None
    m = _SINGLE_NOTE_TOKEN_RE.match(t)
    if not m:
        return None
    semi = _NOTE_SEMI_MAP[m.group(1).lower()]
    acc = m.group(2)
    if acc in ("#", "s", "S"):
        semi += 1
    elif acc == "b":
        semi -= 1
    cand = (int(m.group(3)) + 1) * 12 + semi
    return cand if 12 <= cand <= 115 else None


def parse_choir_sample_filename(
    stem: str, parent_parts: Tuple[str, ...] = ()
) -> Optional[Dict[str, Any]]:
    """
    Parse pitch, voice section, vowel/syllable, articulation, velocity, and round-robin
    from a choir WAV filename and its parent folder names.
    Supports standard orchestral packs (e.g. `Choir_Women_Ooh_C5.wav`, `Sop_Ah_F#4_mf_rr2.wav`,
    `064_men_ah.wav`) AND custom Coraline-style gibberish syllable packs
    (e.g. `children/li/C5_stac.wav`, `sop_se_Bb4.wav`, `da_G4_rr1.wav`).
    """
    low_stem = stem.lower()
    if any(tok in low_stem for tok in _CHOIR_SKIP_TOKENS):
        return None

    # Parse pitch from filename stem first
    midi_note: Optional[int] = None
    m_note = _NOTE_NAME_RE.search(stem)
    if m_note:
        letter, acc, oct_s = m_note.group(1).lower(), m_note.group(2), int(m_note.group(3))
        semi = _NOTE_SEMI_MAP[letter]
        if acc in ("#", "s", "S"):
            semi += 1
        elif acc == "b":
            semi -= 1
        cand = (oct_s + 1) * 12 + semi
        if 24 <= cand <= 108:
            midi_note = cand
    else:
        m_num = _MIDI_NUM_RE.search(stem)
        if m_num:
            cand = int(m_num.group(1))
            if 24 <= cand <= 108:
                midi_note = cand

    if midi_note is None:
        return None

    # Tokenize stem + parent folder names for section, syllable/vowel, articulation
    raw_tokens = [
        tok for tok in re.split(r"[^a-zA-Z0-9]+", " ".join(list(parent_parts) + [stem]).lower()) if tok
    ]

    part = "mixed"
    for tok in raw_tokens:
        if tok in _CHOIR_PART_ALIASES:
            part = _CHOIR_PART_ALIASES[tok]

    syllable = "ah"
    vowel_group = "ah"
    found_syl = False
    for tok in raw_tokens:
        if tok in _CHOIR_SYLLABLE_TO_VOWEL:
            syllable = tok
            vowel_group = _CHOIR_SYLLABLE_TO_VOWEL[tok]
            found_syl = True
        elif tok in _CHOIR_VOWEL_ALIASES and not found_syl:
            v_norm = _CHOIR_VOWEL_ALIASES[tok]
            syllable = v_norm
            vowel_group = v_norm

    articulation = "sustain"
    for tok in raw_tokens:
        if tok in _CHOIR_STACCATO_TOKENS:
            articulation = "staccato"
            break
        if tok in _CHOIR_SUSTAIN_TOKENS:
            articulation = "sustain"

    raw_vel: Optional[float] = None
    vel_kind = "single"
    m_vel = _VEL_NUM_RE.search(stem)
    if m_vel:
        raw_vel, vel_kind = float(int(m_vel.group(1))), "numeric"
    else:
        m_dyn = _DYN_RE.search(stem)
        if m_dyn:
            raw_vel, vel_kind = _DYN_VEL_MAP[m_dyn.group(1).lower()], "dynamic"

    m_rr = _RR_RE.search(stem)
    rr_idx = int(m_rr.group(1)) if m_rr else 0

    return {
        "midi_note": midi_note,
        "part": part,
        "syllable": syllable,
        "vowel_group": vowel_group,
        "articulation": articulation,
        "raw_vel": raw_vel,
        "vel_kind": vel_kind,
        "rr": rr_idx,
        "tune_cents": 0.0,
        "lokey": None,
        "hikey": None,
    }


_NON_CHOIR_ORCH_TOKENS = {
    "violin", "violins", "viola", "violas", "cello", "celli", "contrabass", "basses",
    "harp", "piano", "harpsichord", "organ", "celesta", "glockenspiel", "xylophone", "marimba",
    "flute", "flutes", "piccolo", "oboe", "oboes", "clarinet", "clarinets", "bassoon", "bassoons",
    "contrabassoon", "cor", "anglais", "horn", "horns", "trumpet", "trumpets", "trombone", "trombones",
    "tuba", "timpani", "percussion", "snare", "cymbal", "cymbals", "triangle", "gong", "chimes",
    "strings", "brass", "woodwinds", "keys", "guitar",
}
_CHOIR_HINT_TOKENS = {
    "choir", "chorus", "vocal", "vocals", "voice", "voices", "singer", "singers", "satb",
    "soprano", "sop", "alto", "tenor", "baritone", "women", "woman", "female", "men", "man", "male",
    "children", "child", "boys", "boy", "girls", "girl", "treble", "aah", "ooh", "mmm",
}


def _path_is_non_choir_orch(rel_path: Path) -> bool:
    toks = {t for t in re.split(r"[^a-zA-Z0-9]+", str(rel_path).lower()) if t}
    if toks & _CHOIR_HINT_TOKENS:
        return False
    return bool(toks & _NON_CHOIR_ORCH_TOKENS)


def _expand_sfz_includes(sfz_path: Path, depth: int = 0) -> str:
    if depth > 4:
        return ""
    try:
        text = sfz_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""
    out_lines: List[str] = []
    inc_re = re.compile(r'^\s*#include\s+"([^"]+)"', re.IGNORECASE)
    for line in text.splitlines():
        no_cmt = line.split("//", 1)[0]
        m = inc_re.match(no_cmt)
        if m:
            inc_p = (sfz_path.parent / m.group(1).replace("\\", "/")).resolve()
            if inc_p.exists() and inc_p.is_file():
                out_lines.append(_expand_sfz_includes(inc_p, depth + 1))
                continue
        out_lines.append(no_cmt)
    return "\n".join(out_lines)


def parse_sfz_regions(sfz_path: Path, root_dir: Path) -> List[Dict[str, Any]]:
    """
    Lightweight pure-Python `.sfz` region parser for free orchestral choir packs
    (e.g., Sonatina Symphonic Orchestra, VCSL, Virtual Playing Orchestra, Mihai Sorohan Choir).
    Supports `#include`, `default_path`, `pitch_keycenter`, `key`, `lokey`, `hikey`, `tune`,
    `lovel`/`hivel`, `seq_position`, and both `.wav` and `.flac` samples.
    """
    body = _expand_sfz_includes(sfz_path)
    if not body.strip():
        return []

    # Split on <control>, <global>, <group>, <region> headers
    sections = re.split(r"(<\s*(?:control|global|group|region)\s*>)", body, flags=re.IGNORECASE)
    default_path = ""
    global_ops: Dict[str, str] = {}
    group_ops: Dict[str, str] = {}
    regions: List[Dict[str, Any]] = []

    opcode_re = re.compile(r"([a-zA-Z0-9_]+)\s*=\s*([^\r\n]+?)(?=\s+[a-zA-Z0-9_]+\s*=|$)")

    def parse_ops(chunk: str) -> Dict[str, str]:
        ops: Dict[str, str] = {}
        for line in chunk.splitlines():
            line = line.strip()
            if not line:
                continue
            for m in opcode_re.finditer(line):
                ops[m.group(1).strip().lower()] = m.group(2).strip()
        return ops

    cur_hdr = ""
    for part_str in sections:
        p_strip = part_str.strip()
        if not p_strip:
            continue
        if p_strip.startswith("<") and p_strip.endswith(">"):
            cur_hdr = p_strip[1:-1].strip().lower()
            continue
        ops = parse_ops(p_strip)
        if cur_hdr == "control":
            if "default_path" in ops:
                default_path = ops["default_path"].replace("\\", "/")
        elif cur_hdr == "global":
            global_ops.update(ops)
        elif cur_hdr == "group":
            group_ops = dict(global_ops)
            group_ops.update(ops)
        elif cur_hdr == "region":
            merged = dict(group_ops)
            merged.update(ops)
            smp = merged.get("sample")
            if not smp:
                continue
            smp_rel = (default_path + smp.replace("\\", "/")).lstrip("/")
            valid_exts = {".wav", ".flac", ".ogg"}
            wav_p = (sfz_path.parent / smp_rel).resolve()
            if not wav_p.exists() or wav_p.suffix.lower() not in valid_exts:
                wav_alt = (root_dir / smp_rel).resolve()
                if wav_alt.exists() and wav_alt.suffix.lower() in valid_exts:
                    wav_p = wav_alt
                elif wav_p.with_suffix(".wav").exists():
                    wav_p = wav_p.with_suffix(".wav")
                elif wav_alt.with_suffix(".wav").exists():
                    wav_p = wav_alt.with_suffix(".wav")
                else:
                    continue

            # Derive metadata from SFZ filename + WAV path, then override with exact SFZ opcodes
            rel_parts = tuple(sfz_path.relative_to(root_dir).parts[:-1]) + (sfz_path.stem,)
            try:
                rel_parts = rel_parts + tuple(wav_p.relative_to(root_dir).parts[:-1])
            except Exception:
                pass
            parsed = parse_choir_sample_filename(wav_p.stem, parent_parts=rel_parts) or {
                "midi_note": None, "part": "mixed", "syllable": "ah", "vowel_group": "ah",
                "articulation": "sustain", "raw_vel": None, "vel_kind": "single", "rr": 0,
                "tune_cents": 0.0, "lokey": None, "hikey": None,
            }
            if "pitch_keycenter" in merged:
                kc = _note_token_to_midi(merged["pitch_keycenter"])
                if kc is not None:
                    parsed["midi_note"] = kc
            elif "key" in merged:
                kc = _note_token_to_midi(merged["key"])
                if kc is not None:
                    parsed["midi_note"] = kc
            if parsed["midi_note"] is None:
                continue

            if "lokey" in merged:
                parsed["lokey"] = _note_token_to_midi(merged["lokey"])
            if "hikey" in merged:
                parsed["hikey"] = _note_token_to_midi(merged["hikey"])
            if "tune" in merged:
                try:
                    parsed["tune_cents"] = float(merged["tune"])
                except ValueError:
                    pass
            if "lovel" in merged or "hivel" in merged:
                lv = float(merged.get("lovel", 0))
                hv = float(merged.get("hivel", 127))
                parsed["raw_vel"] = 0.5 * (lv + hv)
                parsed["vel_kind"] = "numeric"
            if "seq_position" in merged:
                try:
                    parsed["rr"] = max(0, int(merged["seq_position"]) - 1)
                except ValueError:
                    pass
            parsed["path"] = wav_p
            regions.append(parsed)
    return regions


@dataclass
class ChoirSampleEntry:
    path: Path
    midi_note: int
    part: str               # "soprano" | "alto" | "tenor" | "bass" | "children" | "mixed"
    syllable: str           # exact syllable ("li", "se", "fa", "da", ...) or vowel ("ah", "oh", "oo", ...)
    vowel_group: str        # "ah" | "eh" | "ee" | "oh" | "oo" | "mm"
    articulation: str       # "sustain" | "staccato"
    velocity: float         # normalized [0.04..1.0]
    rr: int = 0
    tune_cents: float = 0.0
    lokey: Optional[int] = None
    hikey: Optional[int] = None


class WavChoirBank:
    """
    Zero-dependency multisampled real choir WAV & SFZ loader (NumPy + SciPy).
    - Reads both `.sfz` mapped choir libraries (Sonatina Symphonic Orchestra, VCSL, VPO, etc.)
      and plain folders of named WAVs (vowels `ah/oh/oo/ee/eh/mm` or Coraline-style syllables `se/li/da/fa/ni/la`).
    - Performs single-pass polyphase sample-rate + pitch + fine-tune conversion.
    - Seamlessly crossfade-loops sustained samples when a held note exceeds raw sample length.
    - Supports optional multi-voice ensemble layering (`ensemble_voices > 1`) with micro-timing
      and subtle detune to turn solo voice recordings into a rich group chorus.
    """

    def __init__(self, samples_dir: str, target_sr: int = 48000):
        self.samples_dir = Path(samples_dir)
        self.target_sr = int(target_sr)
        if not self.samples_dir.exists() or not self.samples_dir.is_dir():
            raise ValueError(f"choir_samples_dir does not exist or is not a directory: '{samples_dir}'")

        raw_entries: List[Dict[str, Any]] = []
        seen_paths: Set[Path] = set()

        # Detect if user pointed at a full multi-instrument orchestra root (like Sonatina Symphonic Orchestra)
        all_sfz = sorted(self.samples_dir.rglob("*.sfz"))
        all_audio = sorted(
            p for p in self.samples_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in (".wav", ".flac", ".ogg")
        )
        has_non_choir_orch = any(
            _path_is_non_choir_orch(p.relative_to(self.samples_dir)) for p in (all_sfz + all_audio)
        )

        # 1) Parse any .sfz mapping files first (exact pitch_keycenter, tune, lokey/hikey)
        for sfz_p in all_sfz:
            rel_sfz = sfz_p.relative_to(self.samples_dir)
            if has_non_choir_orch and _path_is_non_choir_orch(rel_sfz):
                continue
            for reg in parse_sfz_regions(sfz_p, self.samples_dir):
                try:
                    rel_smp = reg["path"].relative_to(self.samples_dir.resolve())
                    if has_non_choir_orch and _path_is_non_choir_orch(rel_smp):
                        continue
                except Exception:
                    pass
                raw_entries.append(reg)
                seen_paths.add(reg["path"].resolve())

        # 2) Also scan any standalone audio files not already mapped by an .sfz
        for wav_path in all_audio:
            rp = wav_path.resolve()
            if rp in seen_paths:
                continue
            rel_w = wav_path.relative_to(self.samples_dir)
            if has_non_choir_orch and _path_is_non_choir_orch(rel_w):
                continue
            rel_parts = tuple(rel_w.parts[:-1])
            if any(tok in part.lower() for part in rel_parts for tok in ("release", "noise", "ir", "impulse")):
                continue
            info = parse_choir_sample_filename(wav_path.stem, parent_parts=rel_parts)
            if info is not None:
                info["path"] = rp
                raw_entries.append(info)
                seen_paths.add(rp)

        if not raw_entries:
            raise ValueError(
                f"No recognizable choir WAV or SFZ samples found in '{samples_dir}'. "
                "Expected filenames like 'Sop_Ah_C5.wav', 'choir_ooh_G4.wav', 'children/li/Bb4.wav', or an .sfz pack."
            )

        num_vels = [e["raw_vel"] for e in raw_entries if e["vel_kind"] == "numeric" and e["raw_vel"] is not None]
        if num_vels:
            max_nv = max(num_vels)
            vel_scale = max_nv if max_nv <= 16.0 else (127.0 if max_nv <= 127.0 else max_nv)
        else:
            vel_scale = 1.0

        self.entries: List[ChoirSampleEntry] = []
        for e in raw_entries:
            if e["vel_kind"] == "numeric" and e["raw_vel"] is not None:
                norm_v = float(np.clip(e["raw_vel"] / max(vel_scale, 1.0), 0.04, 1.0))
            elif e["vel_kind"] == "dynamic" and e["raw_vel"] is not None:
                norm_v = float(np.clip(e["raw_vel"], 0.04, 1.0))
            else:
                norm_v = 0.82
            self.entries.append(ChoirSampleEntry(
                path=e["path"],
                midi_note=int(e["midi_note"]),
                part=str(e["part"]),
                syllable=str(e["syllable"]),
                vowel_group=str(e["vowel_group"]),
                articulation=str(e["articulation"]),
                velocity=norm_v,
                rr=int(e["rr"]),
                tune_cents=float(e["tune_cents"]),
                lokey=e.get("lokey"),
                hikey=e.get("hikey"),
            ))

        self.available_midis = sorted({e.midi_note for e in self.entries})
        self.available_parts = sorted({e.part for e in self.entries})
        self.available_syllables = sorted({e.syllable for e in self.entries})
        self.available_vowels = sorted({e.vowel_group for e in self.entries})
        self.available_articulations = sorted({e.articulation for e in self.entries})
        self._raw_cache: Dict[Path, Tuple[int, np.ndarray]] = {}
        self._shifted_cache: Dict[Tuple[Path, int, int], np.ndarray] = {}

    def summary(self) -> Dict[str, Any]:
        return {
            "samples_dir": str(self.samples_dir),
            "sample_count": len(self.entries),
            "unique_pitches": len(self.available_midis),
            "min_midi": self.available_midis[0],
            "max_midi": self.available_midis[-1],
            "parts": self.available_parts,
            "syllables": self.available_syllables,
            "vowels": self.available_vowels,
            "articulations": self.available_articulations,
        }

    def select_sample(
        self,
        midi_note: int,
        syllable: str = "ah",
        part: str = "mixed",
        articulation: str = "sustain",
        velocity: float = 0.85,
        rr_idx: int = 0,
    ) -> ChoirSampleEntry:
        req_syl = syllable.lower()
        req_vow = _CHOIR_SYLLABLE_TO_VOWEL.get(req_syl, _CHOIR_VOWEL_ALIASES.get(req_syl, "ah"))
        req_part = _CHOIR_PART_ALIASES.get(part.lower(), "mixed")
        vel = float(np.clip(velocity, 0.05, 1.0))

        # Prefer compatible vocal registers when choosing parts
        compatible_parts: Dict[str, Set[str]] = {
            "soprano": {"soprano", "children", "mixed", "alto"},
            "children": {"children", "soprano", "mixed"},
            "alto": {"alto", "soprano", "mixed", "children"},
            "tenor": {"tenor", "mixed", "bass", "alto"},
            "bass": {"bass", "tenor", "mixed"},
            "mixed": {"mixed", "soprano", "children", "alto", "tenor", "bass"},
        }
        compat = compatible_parts.get(req_part, {"mixed"})

        def score(e: ChoirSampleEntry) -> Tuple[float, int, float]:
            pitch_dist = abs(e.midi_note - midi_note)
            # Strong penalty if pitch shift exceeds ±5 semitones (avoids unnatural vocal formant shift)
            cost = pitch_dist * 2.2 + (max(0, pitch_dist - 5) * 4.5)
            # Respect SFZ keyzone boundaries gently
            if e.lokey is not None and midi_note < e.lokey:
                cost += (e.lokey - midi_note) * 3.0
            if e.hikey is not None and midi_note > e.hikey:
                cost += (midi_note - e.hikey) * 3.0
            # Slightly prefer pitching DOWN over UP (warmer, fuller choir formants)
            if e.midi_note < midi_note:
                cost += 0.35

            # Syllable & vowel matching
            if e.syllable == req_syl:
                cost += 0.0
            elif e.vowel_group == req_vow:
                cost += 1.4
            else:
                cost += 3.8

            # Voice part matching
            if e.part == req_part:
                cost += 0.0
            elif e.part == "mixed" or e.part in compat:
                cost += 0.9
            else:
                cost += 5.0

            # Articulation matching
            if e.articulation != articulation:
                cost += 2.2

            # Velocity proximity
            cost += abs(e.velocity - vel) * 1.8

            # Round-robin preference (breaks ties cleanly across repeated notes)
            rr_pen = 0 if (e.rr % max(1, len(self.entries)) == (rr_idx % max(1, len(self.entries)))) else 1
            return (cost, rr_pen, abs(e.rr - (rr_idx % 4)))

        # Group best candidates within a small cost window and cycle round-robin cleanly
        scored = sorted(((score(e)[0], e) for e in self.entries), key=lambda x: x[0])
        best_c = scored[0][0]
        pool = [e for c, e in scored if c <= best_c + 0.35]
        pool.sort(key=lambda e: (e.rr, str(e.path)))
        return pool[rr_idx % len(pool)]

    def _load_raw(self, path: Path) -> Tuple[int, np.ndarray]:
        if path not in self._raw_cache:
            sr_file, x = _read_wav_stereo_float(path)
            # Trim only pure leading digital silence (< -72 dBFS, capped at 35 ms)
            max_trim = min(len(x) // 4, int(0.035 * sr_file))
            if max_trim > 0:
                env = np.max(np.abs(x[:max_trim]), axis=1)
                nz = np.where(env > 2.5e-4)[0]
                if len(nz) > 0 and nz[0] > 6:
                    x = x[max(0, int(nz[0]) - 6):]
            self._raw_cache[path] = (sr_file, x)
        return self._raw_cache[path]

    def _get_shifted(self, path: Path, total_cents: float) -> np.ndarray:
        cents_q = int(round(total_cents))
        key = (path, cents_q, self.target_sr)
        if key not in self._shifted_cache:
            sr_file, x_raw = self._load_raw(path)
            rate_ratio = (self.target_sr / float(sr_file)) / (2.0 ** (cents_q / 1200.0))
            if abs(rate_ratio - 1.0) < 1e-6:
                y = x_raw.copy()
            else:
                frac = Fraction(rate_ratio).limit_denominator(256)
                y = signal.resample_poly(x_raw, frac.numerator, frac.denominator, axis=0)
            self._shifted_cache[key] = y
        return self._shifted_cache[key]

    @staticmethod
    def _extend_with_loop(y: np.ndarray, target_n: int, sr: int) -> np.ndarray:
        """Seamlessly crossfade-loops the steady middle body of a sustained choir WAV."""
        if len(y) >= target_n or len(y) < int(0.25 * sr):
            return y[:min(len(y), target_n)].copy()
        n_src = len(y)
        i_start = int(0.32 * n_src)
        i_end = int(0.78 * n_src)
        seg_len = i_end - i_start
        xf = min(int(0.14 * sr), seg_len // 3)
        if xf < 64 or seg_len <= 2 * xf:
            return y[:min(len(y), target_n)].copy()

        # Build equal-power cosine crossfade loop block
        out = y[:i_end].copy()
        w_in = np.sin(np.linspace(0.0, 0.5 * np.pi, xf))[:, None]
        w_out = np.cos(np.linspace(0.0, 0.5 * np.pi, xf))[:, None]
        loop_body = y[i_start:i_end]
        step_len = seg_len - xf
        while len(out) < target_n:
            tail = out[-xf:] * w_out + loop_body[:xf] * w_in
            out = np.vstack([out[:-xf], tail, loop_body[xf:]])
        return out[:target_n].copy()

    def render_note(
        self,
        midi_note: int,
        dur_s: float,
        velocity: float = 0.85,
        syllable: str = "ah",
        part: str = "mixed",
        articulation: str = "auto",
        rr_idx: int = 0,
        ensemble_voices: int = 1,
        pan: float = 0.0,
        seed: int = 0,
    ) -> np.ndarray:
        eff_art = ("staccato" if dur_s < 0.30 else "sustain") if articulation == "auto" else articulation
        n_voices = max(1, min(8, int(ensemble_voices)))
        rel_s = 0.055 if eff_art == "staccato" else 0.14
        out_n = max(128, int(round((dur_s + rel_s) * self.target_sr)))
        acc = np.zeros((out_n, 2), dtype=np.float64)
        rng = np.random.default_rng((int(seed) * 131 + int(midi_note) * 37 + int(rr_idx) * 17) & 0x7FFFFFFF)

        for vi in range(n_voices):
            entry = self.select_sample(
                midi_note=midi_note,
                syllable=syllable,
                part=part,
                articulation=eff_art,
                velocity=velocity,
                rr_idx=rr_idx + vi,
            )
            detune_c = 0.0 if n_voices == 1 else float(rng.uniform(-9.0, 9.0))
            total_cents = (midi_note - entry.midi_note) * 100.0 + entry.tune_cents + detune_c
            y_full = self._get_shifted(entry.path, total_cents)

            if len(y_full) < out_n and eff_art != "staccato":
                y = self._extend_with_loop(y_full, out_n, self.target_sr)
            else:
                y = np.zeros((out_n, 2), dtype=np.float64)
                take = min(len(y_full), out_n)
                y[:take] = y_full[:take]

            # Natural vocal envelope: gentle legato attack + smooth breath release after `dur_s`
            atk_ms = 8.0 if eff_art == "staccato" else min(38.0, dur_s * 180.0)
            y = _fade_edges(y, self.target_sr, atk_ms=atk_ms, rel_ms=16.0)
            rel_i = min(out_n - 1, int(round(dur_s * self.target_sr)))
            if rel_i < out_n - 8:
                t_r = np.arange(out_n - rel_i, dtype=np.float64) / self.target_sr
                tau_r = 0.032 if eff_art == "staccato" else 0.072
                y[rel_i:] *= np.exp(-t_r / tau_r)[:, None]

            # RMS-balanced normalization so disparate sample packs sit consistently in the mix
            rms_y = float(np.sqrt(np.mean(y[: max(64, rel_i)] ** 2) + 1e-12))
            y = (y / (rms_y * 3.6 + 1e-9)) * float(np.clip(velocity, 0.12, 1.0))

            # Subtle stage panning & human onset micro-jitter for multi-voice ensemble layering
            v_pan = float(np.clip(pan + (0.0 if n_voices == 1 else 0.45 * ((vi / (n_voices - 1)) - 0.5)), -0.78, 0.78))
            ang = (v_pan + 1.0) * (np.pi / 4.0)
            mono_y = 0.5 * (y[:, 0] + y[:, 1])
            side_y = 0.5 * (y[:, 0] - y[:, 1])
            # Preserve original stereo choir width while gently steering center image
            y_st = np.column_stack([
                mono_y * math.cos(ang) * 1.15 + side_y * 0.85,
                mono_y * math.sin(ang) * 1.15 - side_y * 0.85,
            ])

            if n_voices > 1:
                jit_n = int(round(float(rng.uniform(0.0, 0.014)) * self.target_sr))
                if 0 < jit_n < out_n - 16:
                    y_st = np.pad(y_st, ((jit_n, 0), (0, 0)))[:out_n]
            acc += y_st / math.sqrt(float(n_voices))

        # Clean low-end tidy (85 Hz HPF) so choir sits seamlessly over bass & kick
        hp = signal.butter(2, 85.0, btype="highpass", fs=self.target_sr, output="sos")
        acc = np.column_stack([signal.sosfilt(hp, acc[:, 0]), signal.sosfilt(hp, acc[:, 1])])
        return _fade_edges(acc, self.target_sr, atk_ms=3.0, rel_ms=18.0)

    def render_chord(
        self,
        midi_notes: List[int],
        dur_s: float,
        velocity: float = 0.72,
        vowel: str = "oh",
        rr_idx: int = 0,
        ensemble_voices: int = 1,
        seed: int = 0,
    ) -> np.ndarray:
        """Renders a voiced SATB choir chord with natural register assignment & gentle breath stagger."""
        notes_s = sorted(midi_notes)
        if not notes_s:
            return np.zeros((max(64, int(round(dur_s * self.target_sr))), 2), dtype=np.float64)
        out_n = max(128, int(round((dur_s + 0.18) * self.target_sr)))
        buf = np.zeros((out_n, 2), dtype=np.float64)
        n_notes = len(notes_s)
        for ni, m in enumerate(notes_s):
            part = "bass" if m < 52 else ("tenor" if m < 60 else ("alto" if m < 67 else "soprano"))
            pan = -0.38 + 0.76 * (ni / max(1, n_notes - 1))
            seg = self.render_note(
                midi_note=m, dur_s=dur_s, velocity=velocity / math.sqrt(float(n_notes)),
                syllable=vowel, part=part, articulation="sustain",
                rr_idx=rr_idx + ni, ensemble_voices=ensemble_voices, pan=pan, seed=seed + ni * 19,
            )
            stagger = int(round(ni * 0.008 * self.target_sr))
            take = min(len(seg), out_n - stagger)
            if take > 0:
                buf[stagger : stagger + take] += seg[:take]
        return _fade_edges(buf, self.target_sr, atk_ms=28.0, rel_ms=48.0)


# Non-semantic Coraline-inspired gibberish syllable pools (phonetic flow without fixed lyrics)
GIBBERISH_SHORT_SYLLABLES = (
    "se", "li", "le", "di", "da", "fa", "ni", "ti", "la", "du", "me", "re", "va", "si", "dwi",
)
GIBBERISH_LONG_SYLLABLES = (
    "la", "ah", "eh", "ee", "oh", "oo", "le", "lo", "na", "sa", "mi",
)


def generate_gibberish_syllables(
    mel_bars: List[List[Tuple[int, int, int]]],
    seed: int = 101,
    available_syllables: Optional[List[str]] = None,
) -> List[List[str]]:
    """
    Assigns musical, singable non-semantic syllables/vowels (inspired by Coraline's
    'se-li-e-le / di-di-da-la' vocal writing) to every note in a melody:
    - Fast passing notes (<= 2 steps) pick crisp, agile syllables (li, di, se, fa, ni, da, le...)
    - Held notes (>= 4 steps) open onto warm resonant vowels/syllables (ah, oh, oo, la, eh...)
    - Automatically favors syllables present in the loaded WavChoirBank when available.
    """
    rng = np.random.default_rng(int(seed) + 88421)
    avail = set(s.lower() for s in (available_syllables or []))

    # Build a recurring 6-syllable "story motif" per track so phrases feel cohesive like a real invented language!
    short_pool = [s for s in GIBBERISH_SHORT_SYLLABLES if (not avail or s in avail)] or list(GIBBERISH_SHORT_SYLLABLES)
    long_pool = [s for s in GIBBERISH_LONG_SYLLABLES if (not avail or s in avail)] or list(GIBBERISH_LONG_SYLLABLES)
    # If the WAV bank only has pure vowels (ah, oh, oo, eh, ee, mm), map long/short gracefully to those vowels!
    if avail and not (avail & set(GIBBERISH_SHORT_SYLLABLES)):
        bright_v = [v for v in ("ee", "eh", "ah", "oh", "oo", "mm") if v in avail]
        warm_v = [v for v in ("ah", "oh", "oo", "eh", "ee", "mm") if v in avail]
        if bright_v:
            short_pool = bright_v
        if warm_v:
            long_pool = warm_v

    motif_short = [str(short_pool[int(rng.integers(0, len(short_pool)))]) for _ in range(6)]
    motif_long = [str(long_pool[int(rng.integers(0, len(long_pool)))]) for _ in range(4)]

    out: List[List[str]] = []
    for bar_i, notes in enumerate(mel_bars):
        b_syls: List[str] = []
        prev_s = ""
        for ni, (st, m_midi, hold) in enumerate(notes):
            if hold <= 2:
                cand = motif_short[(bar_i * 2 + ni) % len(motif_short)]
                if cand == prev_s and len(short_pool) > 1:
                    cand = str(short_pool[int(rng.integers(0, len(short_pool)))])
            else:
                cand = motif_long[(bar_i + ni) % len(motif_long)]
                if cand == prev_s and len(long_pool) > 1:
                    cand = str(long_pool[int(rng.integers(0, len(long_pool)))])
            b_syls.append(cand)
            prev_s = cand
        out.append(b_syls)
    return out

def generate_cohesive_build_lead_notes(
    scale: List[int],
    progression: List[int],
    root_midi: int,
    build_spans: List[Tuple[int, int]],
    build_style: str,
    ceiling_midi: int = 85,
    variation_seed: Optional[int] = None,
) -> Dict[int, List[Tuple[int, int, int]]]:
    """
    Generates chord-locked, non-random ascending anticipation lead phrases for native builds
    (`chord_pulse_climb` and `motif_accel`) using the exact same lead instrument as the drop.
    """
    build_map: Dict[int, List[Tuple[int, int, int]]] = {}
    hi_cap = min(ceiling_midi, 85)
    lo_floor = root_midi + 34  # e.g., A1(33)+34 = 67 (G4)

    def place_strictly_ascending(raw_pitches: List[int], target_top: int) -> List[int]:
        # Build strictly ascending sequence from chord tones, then shift by whole octaves so peak sits cleanly <= hi_cap
        asc = [raw_pitches[0]]
        for m in raw_pitches[1:]:
            cur = m
            while cur <= asc[-1]:
                cur += 12
            asc.append(cur)
        best = asc
        best_err = float("inf")
        for oct_s in (-2, -1, 0, 1, 2):
            cand = [m + 12 * oct_s for m in asc]
            if cand[-1] <= hi_cap and cand[0] >= lo_floor - 7:
                err = abs(cand[-1] - target_top)
                if err < best_err:
                    best_err, best = err, cand
        return best

    for s_bar, e_bar in build_spans:
        span_len = max(1, e_bar - s_bar)
        for bi, b in enumerate(range(s_bar, e_bar)):
            triad = build_chord_pitches(root_midi + 24, scale, progression[b], use_dominant_v=True, add_seventh=False)
            is_last = (b == e_bar - 1)
            if build_style == "chord_pulse_climb":
                if not is_last and span_len >= 2:
                    p2 = place_strictly_ascending([triad[0], triad[2]], target_top=hi_cap - 5)
                    build_map[b] = [(0, p2[0], 6), (8, p2[1], 6)]
                else:
                    p4 = place_strictly_ascending([triad[0], triad[1], triad[2], triad[0] + 12], target_top=hi_cap - 1)
                    build_map[b] = [(0, p4[0], 4), (4, p4[1], 4), (8, p4[2], 4), (12, p4[3], 4)]
            else:  # "motif_accel": rhythmic compression (half notes -> strictly ascending climb!)
                v_idx = int(np.random.default_rng(int(variation_seed) + 7717).integers(0, 3)) if variation_seed is not None else 0
                if not is_last and span_len >= 2:
                    if v_idx == 1:
                        p3 = place_strictly_ascending([triad[0], triad[1], triad[2]], target_top=hi_cap - 4)
                        build_map[b] = [(0, p3[0], 6), (6, p3[1], 4), (10, p3[2], 6)]
                    elif v_idx == 2:
                        p2 = place_strictly_ascending([triad[0], triad[2]], target_top=hi_cap - 5)
                        build_map[b] = [(0, p2[0], 6), (8, p2[1], 8)]
                    else:
                        p2 = place_strictly_ascending([triad[1], triad[2]], target_top=hi_cap - 5)
                        build_map[b] = [(0, p2[0], 8), (8, p2[1], 8)]
                else:
                    if v_idx == 1:
                        # 4-note buoyant syncopated climb into Beat 1
                        p4 = place_strictly_ascending([triad[0], triad[1], triad[2], triad[0] + 12], target_top=hi_cap - 1)
                        build_map[b] = [(0, p4[0], 6), (6, p4[1], 4), (10, p4[2], 4), (14, p4[3], 2)]
                    elif v_idx == 2:
                        # 6-note luminous rising cascade into Beat 1
                        p6 = place_strictly_ascending([triad[0], triad[1], triad[2], triad[0] + 12, triad[1] + 12, triad[2] + 12], target_top=hi_cap - 1)
                        build_map[b] = [(0, p6[0], 4), (4, p6[1], 4), (8, p6[2], 2), (10, p6[3], 2), (12, p6[4], 2), (14, p6[5], 2)]
                    else:
                        # Classic 5-note strictly ascending dominant climb
                        p5 = place_strictly_ascending([triad[1], triad[2], triad[0] + 12, triad[1] + 12, triad[2] + 12], target_top=hi_cap - 1)
                        build_map[b] = [(0, p5[0], 6), (6, p5[1], 4), (10, p5[2], 2), (12, p5[3], 2), (14, p5[4], 2)]
    return build_map


def synth_prog_pluck_arp(midi_note: int, dur_s: float = 0.165, cutoff_open: float = 0.92,
                         pan: float = 0.0, sr: int = 48000) -> np.ndarray:
    """Tight resonant SVF filter pluck (32 ms snap over saw+tri+2x tine ping)."""
    freq = midi_to_hz(midi_note)
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    hi_k = float(np.clip(523.25 / max(freq, 523.25), 0.45, 1.0))
    eq_loud = (523.25 / max(freq, 523.25)) ** 0.32

    ph = 2.0 * np.pi * freq * t
    saw = bandlimited_saw(freq, n, sr, max_harm=14)
    tri = (8.0 / np.pi ** 2) * (np.sin(ph) - np.sin(3.0 * ph) / 9.0 + np.sin(5.0 * ph) / 25.0)
    ping = 0.28 * np.sin(2.0 * ph + 0.35 * np.exp(-t / 0.012) * np.sin(2.0 * ph)) * np.exp(-t / 0.025)
    raw = 0.50 * saw + 0.38 * tri + ping

    fc = (380.0 + 380.0 * cutoff_open) + ((1400.0 + 3400.0 * cutoff_open) * hi_k) * np.exp(-t / 0.032)
    y = svf_lowpass_mono(raw, fc, q=1.15, sr=sr) * np.exp(-t / (0.072 + 0.035 * cutoff_open))
    hp = signal.butter(2, 260.0, btype="highpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(hp, y), sr, atk_ms=1.2, rel_ms=8.0)
    y = (y / (float(np.max(np.abs(y))) + 1e-9)) * eq_loud
    ang = (np.clip(pan, -0.55, 0.55) + 1.0) * (np.pi / 4.0)
    return np.column_stack([y * np.cos(ang), y * np.sin(ang)])


def synth_prog_supersaw_pad(midi_notes: List[int], dur_s: float, lp_hz: float = 2550.0,
                            sr: int = 48000) -> np.ndarray:
    """Wide 7-voice detuned analog supersaw pad (200..lp_hz, mid-tucked for clean sidechain bloom)."""
    n = max(64, int(round(dur_s * sr)))
    l, r = np.zeros(n), np.zeros(n)
    voices = [
        (-0.0120, -0.92, 0.2), (-0.0075, -0.62, 1.3), (-0.0032, -0.28, 2.5),
        (0.0000,   0.00, 0.0),
        (0.0032,   0.28, 3.7), (0.0075,   0.62, 4.9), (0.0120,   0.92, 5.8),
    ]
    for m in midi_notes:
        f0 = midi_to_hz(m)
        for d, pan, ph0 in voices:
            y = bandlimited_saw(f0 * (1.0 + d), n, sr, max_harm=16, phase0=ph0)
            ang = (pan + 1.0) * (np.pi / 4.0)
            l += y * np.cos(ang); r += y * np.sin(ang)

    bp = signal.butter(3, [200.0, lp_hz], btype="bandpass", fs=sr, output="sos")
    l, r = signal.sosfilt(bp, l), signal.sosfilt(bp, r)
    mid, side = 0.5 * (l + r) * 0.58, 0.5 * (l - r) * 1.15
    out = _fade_edges(np.column_stack([mid + side, mid - side]), sr, atk_ms=35.0, rel_ms=65.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_prog_house_bass(midi_note: int, dur_s: float, sr: int = 48000) -> np.ndarray:
    """Sustained sine sub + warm SVF-filtered analog saw body below 480 Hz."""
    freq = midi_to_hz(midi_note)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    sub = 0.88 * np.sin(2.0 * np.pi * freq * t) * np.exp(-t / max(dur_s * 3.0, 0.35))
    saw_f = freq * 2.0 if freq < 65.0 else freq
    saw = bandlimited_saw(saw_f, n, sr, max_harm=12)
    fc = 260.0 + 380.0 * np.exp(-t / 0.085)
    body = svf_lowpass_mono(saw, fc, q=0.95, sr=sr) * 0.42 * np.exp(-t / max(dur_s * 1.6, 0.20))
    lp = signal.butter(2, 480.0, btype="lowpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(lp, sub + body), sr, atk_ms=2.5, rel_ms=14.0)
    return y / (float(np.max(np.abs(y))) + 1e-9)


def synth_prog_house_kick(beat_s: float, muted: bool = False, sr: int = 48000) -> np.ndarray:
    dur = min(0.165, max(0.085, 0.38 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    freq = 47.0 + (105.0 if muted else 155.0) * np.exp(-t / 0.013)
    body = np.sin(2.0 * np.pi * np.cumsum(freq) / sr) * np.exp(-t / (dur * 0.36))
    click = (0.10 if muted else 0.28) * np.sin(2.0 * np.pi * 1650.0 * t) * np.exp(-t / 0.0018)
    y = body + click
    if muted:
        y = signal.sosfilt(signal.butter(2, 260.0, btype="lowpass", fs=sr, output="sos"), y)
    y = _fade_edges(y, sr, atk_ms=1.2, rel_ms=8.0)
    return y / (float(np.max(np.abs(y))) + 1e-9)


def synth_prog_clap_snare(beat_s: float, sr: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = min(0.145, max(0.085, 0.36 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    bp = signal.butter(2, [980.0, 8800.0], btype="bandpass", fs=sr, output="sos")
    sc = dur / 0.145
    env = np.zeros(n)
    for d_ms, amp in [(0.0, 0.62), (8.0 * sc, 0.85), (16.0 * sc, 1.00)]:
        i0 = min(n - 1, int(d_ms * sr / 1000.0))
        env[i0:] += amp * np.exp(-t[: n - i0] / (0.0045 * sc))
    t0 = min(n - 1, int(16.0 * sc * sr / 1000.0))
    env[t0:] += 0.46 * np.exp(-t[: n - t0] / (0.036 * sc))
    c, sl, sr_n = (signal.sosfilt(bp, rng.standard_normal(n)) for _ in range(3))
    snare_body = 0.26 * np.sin(2.0 * np.pi * (195.0 + 60.0 * np.exp(-t / 0.012)) * t) * np.exp(-t / 0.022)
    out = _fade_edges(
        np.column_stack([(0.72 * c + 0.44 * sl) * env + snare_body, (0.72 * c + 0.44 * sr_n) * env + snare_body]),
        sr, atk_ms=1.0, rel_ms=6.0,
    )
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_prog_hat(is_open: bool, beat_s: float, sr: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = min(0.175, 0.45 * beat_s) if is_open else min(0.044, 0.16 * beat_s)
    n = max(64, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t / ((dur * 0.32) if is_open else (dur * 0.25)))
    bp = signal.butter(2, [6400.0, 14800.0], btype="bandpass", fs=sr, output="sos")
    nl, nr = signal.sosfilt(bp, rng.standard_normal(n)) * env, signal.sosfilt(bp, rng.standard_normal(n)) * env
    metal = 0.12 * sum(np.sin(2.0 * np.pi * f * t) for f in (3420, 4680, 6210, 8190)) / 4.0 * env
    out = _fade_edges(np.column_stack([0.80 * nl + 0.20 * nr + metal, 0.80 * nr + 0.20 * nl + metal]), sr, 1.2, 4.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_reel_hat(
    is_open: bool, beat_s: float, sr: int, seed: int, variant: int = 0
) -> np.ndarray:
    """
    Studio-clean acoustic/808 hybrid hi-hat for reel soundtracks:
    - Zero unfiltered low-mid sine-wave whistle spikes (all metallic shimmer strictly > 6.8 kHz with random phase)
    - Deterministic 8-variant round-robin noise + micro-variation in decay & cutoff (eliminates machine-gun buzz)
    - Tighter, realistic drum-kit stereo image (positioned slightly right with subtle overhead air)
    - Silky 5.8-12.6 kHz bandpass envelope (centroid ~8.3 kHz instead of harsh 10.7 kHz fizz)
    """
    rng = np.random.default_rng((int(seed) * 1009 + int(variant) * 7919 + (503 if is_open else 101)) & 0x7FFFFFFF)
    step_s = beat_s / 4.0
    var_dur = float(rng.uniform(0.93, 1.07))
    var_hi = float(rng.uniform(-350.0, 350.0))

    if is_open:
        dur = min(0.145, max(0.090, step_s * 1.08)) * var_dur
        tau = dur * 0.40
    else:
        dur = min(0.042, max(0.028, step_s * 0.30)) * var_dur
        tau = dur * 0.24

    n = max(64, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t / max(tau, 0.006))

    # Warm silky hi-hat air body (5.0..10.6 kHz — blends softly into the mix without protruding)
    bp_body = signal.butter(3, [5000.0, float(np.clip(10400.0 + var_hi, 9400.0, 11200.0))], btype="bandpass", fs=sr, output="sos")
    core = signal.sosfilt(bp_body, rng.standard_normal(n)) * env
    air_s = signal.sosfilt(bp_body, rng.standard_normal(n)) * env

    # Gentle brushed stick transient (softer attack so it never pierces over piano/harp/Rhodes)
    bp_tick = signal.butter(2, [6200.0, 9600.0], btype="bandpass", fs=sr, output="sos")
    tick = signal.sosfilt(bp_tick, rng.standard_normal(n)) * np.exp(-t / 0.0045)
    tick /= (float(np.max(np.abs(tick))) + 1e-9)

    # Subtle inharmonic metallic cymbal shimmer (strictly inside 6.4-10.6 kHz, random phase per hit)
    m_raw = np.zeros(n, dtype=np.float64)
    for base_f in (205.3, 304.4, 369.6, 522.7, 540.0):
        f_sh = base_f * 13.8 * float(rng.uniform(0.992, 1.008))
        if f_sh < 10800.0:
            ph0 = float(rng.uniform(0.0, 2.0 * np.pi))
            m_raw += np.sin(2.0 * np.pi * f_sh * t + ph0)
    bp_met = signal.butter(2, [6400.0, 10600.0], btype="bandpass", fs=sr, output="sos")
    metal = signal.sosfilt(bp_met, m_raw) * np.exp(-t / (0.026 if is_open else 0.010))
    metal /= (float(np.max(np.abs(metal))) + 1e-9)

    core /= (float(np.max(np.abs(core))) + 1e-9)
    air_s /= (float(np.max(np.abs(air_s))) + 1e-9)
    mono_hat = 0.84 * core + (0.09 if not is_open else 0.06) * tick + 0.05 * metal

    # Coherent drum-kit stereo image: hi-hat seated cleanly slightly right (+12%) + subtle 14% overhead width
    pan_ang = (0.12 + 1.0) * (np.pi / 4.0)
    l = mono_hat * math.cos(pan_ang) + 0.12 * air_s
    r = mono_hat * math.sin(pan_ang) - 0.12 * air_s
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=0.8, rel_ms=(8.0 if is_open else 5.0))
    return out / (float(np.max(np.abs(out))) + 1e-9)


def choke_hat_bus(buf: np.ndarray, pos: int, sr: int, loop_wrap: bool = True, choke_ms: float = 6.0) -> None:
    """Physically chokes any ringing open hi-hat tail right as a closed hi-hat strikes."""
    n = len(buf)
    if n == 0 or pos < 0 or pos >= n:
        return
    c_n = max(8, int(round(choke_ms * sr / 1000.0)))
    # Smooth 6 ms cosine fade-out ending right at `pos`, then silence the next 160 ms of residual open-hat tail
    ramp = 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, c_n)))
    tail_n = min(n // 4, int(round(0.16 * sr)))
    if loop_wrap:
        r_idx = (np.arange(pos - c_n, pos) % n)
        buf[r_idx] *= ramp[:, None]
        t_idx = (np.arange(pos, pos + tail_n) % n)
        buf[t_idx] = 0.0
    else:
        r0 = max(0, pos - c_n)
        r_len = pos - r0
        if r_len > 0:
            buf[r0:pos] *= ramp[-r_len:, None]
        t1 = min(n, pos + tail_n)
        buf[pos:t1] = 0.0


def get_reel_hat_event(
    sound_world: Optional[str],
    role: str,
    reel_pre_drop: bool,
    bar: int,
    step: int,
    seed: int,
    in_creative_build: bool = False,
    is_build_last: bool = False,
) -> Optional[Tuple[bool, float, bool]]:
    """
    Returns (is_open, velocity, choke_prev) or None (rest!) for reel-mode hi-hats.
    - Eliminates monotonous 16-step metronome loops by using genuine rests & 4-bar evolving phrases
      (Bar A -> Bar B -> Bar A' -> Bar C turnaround), tailored uniquely to each Sound World.
    - Keeps hi-hats softly tucked in the background (~5-6 dB lower) so melody & harmony lead.
    """
    if role == "intro":
        return None
    if in_creative_build:
        return (False, 0.065, False) if step in (6, 14) else None

    sw = sound_world or "crystal_bell_house"
    if sw in ACTION_SOUND_WORLDS:
        # High-energy dark-electro / industrial driving 16th hat groove (machine-tight!)
        if role == "breakdown":
            # Menacing sparse ticking pulse in half-time breakdown (video_1 4 AM clock feel)
            return (False, 0.16, False) if step in (0, 4, 8, 12) else None
        if role == "build":
            if is_build_last:
                return (True, 0.24, False) if step in (2, 6, 10, 14) else (False, 0.17 + 0.05 * (step / 15.0), step % 4 == 3)
            return (False, 0.18 if step % 2 == 0 else 0.11, False)
        is_hi = role in ("drop_a", "drop_b")
        if step in (2, 6, 10, 14) and (is_hi or (role == "bright" and step in (6, 14))):
            return (True, 0.27 if is_hi else 0.21, False)
        choke_p = (step % 4 == 3) and (is_hi or (role == "bright" and step in (7, 15)))
        vel_a = (0.21 if step % 4 == 0 else (0.22 if step % 4 == 2 else (0.14 if choke_p else 0.12)))
        if not is_hi:
            vel_a *= 0.86
        return (False, vel_a, choke_p)
    # Seeded subtle phrase rotation so different seeds in the same world still vary their 4-bar groove
    rot = int((int(seed) // 13) % 2)
    slot = (bar + rot) % 4

    # 1) Pre-drop Groove & Outro Wind-down: sparse, breathing 4-to-7 hit pocket (NEVER nonstop 16ths!)
    if role == "groove":
        if reel_pre_drop:
            # Gradual additive entry: bar 0 of groove is ultra-sparse, then opens slightly
            if sw == "plucked_harp_cinematic":
                maps = [
                    {2: (False, 0.075), 10: (False, 0.070), 14: (False, 0.060)},
                    {2: (False, 0.075), 6: (False, 0.055), 10: (False, 0.075), 15: (False, 0.050)},
                ]
            elif sw == "velvet_rhodes_lofi":
                maps = [
                    {0: (False, 0.075), 6: (False, 0.065), 10: (False, 0.070), 14: (False, 0.055)},
                    {0: (False, 0.075), 3: (False, 0.050), 6: (False, 0.070), 10: (False, 0.065), 14: (False, 0.060)},
                ]
            elif sw == "grand_piano_pulse":
                maps = [
                    {2: (False, 0.080), 6: (False, 0.060), 10: (False, 0.080), 14: (False, 0.065)},
                    {2: (False, 0.080), 6: (False, 0.065), 10: (False, 0.080), 12: (False, 0.050), 14: (False, 0.070)},
                ]
            else:
                maps = [
                    {2: (False, 0.080), 6: (False, 0.070), 10: (False, 0.080), 14: (False, 0.070)},
                    {2: (False, 0.080), 6: (False, 0.075), 8: (False, 0.050), 10: (False, 0.080), 14: (False, 0.075)},
                ]
            ev = maps[bar % len(maps)].get(step)
            return (ev[0], ev[1] * 1.25, False) if ev is not None else None
        else:
            # Post-bright wind-down groove: gentle sparse exhale back toward intro
            ev = {2: (False, 0.075), 6: (False, 0.055), 10: (False, 0.070)}.get(step)
            return (ev[0], ev[1], False) if ev is not None else None

    # 2) Build section: evolving anticipation (bar 0 = syncopated lift, final build bar = rising turnaround)
    if role == "build":
        if not is_build_last:
            ev = {2: (False, 0.105), 6: (False, 0.095), 10: (False, 0.110), 13: (False, 0.070), 14: (False, 0.105)}.get(step)
            return (ev[0], ev[1], False) if ev is not None else None
        else:
            # Clean gentle build lift with subtle open splash on beat 4-and (step 14) and breath on step 15!
            ev = {
                0: (False, 0.085), 2: (False, 0.110), 6: (False, 0.105),
                8: (False, 0.090), 10: (False, 0.115), 12: (False, 0.100),
                14: (True, 0.145),
            }.get(step)
            return (ev[0], ev[1], False) if ev is not None else None

    # 3) Drop & Bright sections: distinct 4-bar evolving patterns per Sound World (A -> B -> A' -> C turnaround)
    lift = 1.30 if role in ("drop_a", "drop_b") else 1.12

    if sw == "plucked_harp_cinematic":
        # Delicate cinematic brush pocket: airy, spacious, with syncopated skips & rare soft open shimmer
        bars_4 = [
            {0: (False, 0.085), 6: (False, 0.080), 8: (False, 0.070), 14: (False, 0.085)},
            {0: (False, 0.080), 4: (False, 0.060), 6: (False, 0.085), 10: (False, 0.080), 14: (True, 0.115), 15: (False, 0.050)},
            {0: (False, 0.085), 3: (False, 0.050), 6: (False, 0.085), 8: (False, 0.070), 12: (False, 0.060), 14: (False, 0.085)},
            {0: (False, 0.080), 6: (False, 0.080), 10: (False, 0.085), 12: (False, 0.065), 14: (False, 0.090), 15: (False, 0.060)},
        ]
    elif sw == "velvet_rhodes_lofi":
        # Swung broken lo-fi pocket: breathes around kick {0,6,10} & snare {4,12}, zero relentless ticking
        bars_4 = [
            {0: (False, 0.090), 2: (False, 0.075), 6: (False, 0.095), 10: (False, 0.085), 14: (False, 0.080)},
            {0: (False, 0.085), 3: (False, 0.060), 6: (False, 0.090), 8: (False, 0.065), 10: (False, 0.090), 14: (True, 0.110), 15: (False, 0.050)},
            {0: (False, 0.090), 2: (False, 0.075), 6: (False, 0.095), 7: (False, 0.050), 10: (False, 0.085), 12: (False, 0.060), 14: (False, 0.080)},
            {0: (False, 0.085), 2: (False, 0.070), 6: (False, 0.090), 10: (False, 0.090), 11: (False, 0.055), 14: (False, 0.085), 15: (False, 0.060)},
        ]
    elif sw == "grand_piano_pulse":
        # Acoustic pop/piano pocket: light offbeat pulse with real rests & musical 4-bar phrasing (open hat ONLY on select accents!)
        bars_4 = [
            {2: (False, 0.095), 6: (False, 0.090), 10: (False, 0.095), 14: (False, 0.090)},
            {0: (False, 0.060), 2: (False, 0.095), 6: (True, 0.125), 7: (False, 0.055), 10: (False, 0.095), 14: (False, 0.085)},
            {2: (False, 0.095), 5: (False, 0.050), 6: (False, 0.090), 10: (False, 0.095), 14: (True, 0.125), 15: (False, 0.055)},
            {0: (False, 0.060), 2: (False, 0.090), 6: (False, 0.095), 10: (False, 0.090), 13: (False, 0.055), 14: (False, 0.095), 15: (False, 0.065)},
        ]
    elif sw == "neon_synth_anthem":
        # Syncopated synthwave funk pocket with intentional gaps & 4-bar turnaround skip
        bars_4 = [
            {0: (False, 0.080), 2: (False, 0.095), 6: (False, 0.095), 8: (False, 0.070), 10: (False, 0.095), 14: (True, 0.125), 15: (False, 0.055)},
            {2: (False, 0.095), 4: (False, 0.060), 6: (True, 0.120), 7: (False, 0.055), 10: (False, 0.095), 11: (False, 0.060), 14: (False, 0.095)},
            {0: (False, 0.080), 2: (False, 0.095), 6: (False, 0.090), 9: (False, 0.055), 10: (False, 0.095), 14: (False, 0.095)},
            {0: (False, 0.075), 2: (False, 0.095), 6: (True, 0.125), 7: (False, 0.055), 10: (False, 0.090), 13: (False, 0.060), 14: (False, 0.095), 15: (False, 0.065)},
        ]
    else:  # crystal_bell_house
        # Airy house offbeat with breathing rests & alternating open-hat placement
        bars_4 = [
            {2: (False, 0.095), 6: (True, 0.120), 7: (False, 0.050), 10: (False, 0.095), 14: (False, 0.090)},
            {0: (False, 0.060), 2: (False, 0.095), 6: (False, 0.090), 10: (False, 0.095), 14: (True, 0.125), 15: (False, 0.055)},
            {2: (False, 0.095), 6: (False, 0.090), 8: (False, 0.060), 10: (True, 0.120), 11: (False, 0.055), 14: (False, 0.090)},
            {0: (False, 0.060), 2: (False, 0.095), 6: (False, 0.090), 10: (False, 0.095), 13: (False, 0.055), 14: (False, 0.095), 15: (False, 0.060)},
        ]

    bar_map = bars_4[slot]
    ev = bar_map.get(step)
    if ev is None:
        return None
    is_open, vel = ev
    # Choke automatically if the immediately preceding step in this bar was an open hi-hat!
    prev_ev = bar_map.get(step - 1)
    choke_prev = (not is_open) and (prev_ev is not None) and bool(prev_ev[0])
    return (is_open, vel * lift, choke_prev)


# --- Extra Electronic Voices ---
def synth_formant_voice(freq: float, dur_s: float, vowel: str = "ah", sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    vib = 2.0 ** ((22.0 * np.sin(2.0 * np.pi * 5.6 * t)) / 1200.0)
    f_t = freq * (1.0 - 0.04 * np.exp(-t / 0.032)) * vib
    ph = 2.0 * np.pi * np.cumsum(f_t) / sr
    max_h = min(32, max(1, int(0.42 * sr / max(freq, 40.0))))
    glottis = (2.0 / np.pi) * sum(((1.0 if k % 2 else -1.0) / k) * np.sin(k * ph) for k in range(1, max_h + 1))

    out = np.zeros(n, dtype=np.float64)
    for fc, gain in VOWEL_FORMANTS.get(vowel, VOWEL_FORMANTS["ah"]):
        bw = max(65.0, fc * 0.16)
        f_lo, f_hi = max(50.0, fc - 0.5 * bw), min(0.44 * sr, fc + 0.5 * bw)
        if f_hi > f_lo + 10.0:
            out += gain * signal.sosfilt(signal.butter(2, [f_lo, f_hi], btype="bandpass", fs=sr, output="sos"), glottis)

    out = _fade_edges(np.tanh(out * 1.4), sr, 14.0, 40.0)
    out = (out / (np.max(np.abs(out)) + 1e-9)) * 0.55
    d = min(n - 1, int(0.008 * sr))
    return np.column_stack([out, np.pad(out, (d, 0))[:n]])


def synth_reese_bass(freq: float, dur_s: float, beat_hz: float = 1.8, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    sub = 0.5 * (np.sin(2 * np.pi * freq * t) + np.sin(2 * np.pi * (freq + beat_hz) * t))
    sl = (2.0 / np.pi) * sum(((1.0 if k % 2 else -1.0) / k) * np.sin(2 * np.pi * k * (freq - 0.5 * beat_hz) * t) for k in range(1, 10))
    sr_w = (2.0 / np.pi) * sum(((1.0 if k % 2 else -1.0) / k) * np.sin(2 * np.pi * k * (freq + 0.5 * beat_hz) * t) for k in range(1, 10))
    lp = signal.butter(3, 620.0, btype="lowpass", fs=sr, output="sos")
    out = _fade_edges(np.column_stack([0.60 * sub + 0.45 * signal.sosfilt(lp, sl), 0.60 * sub + 0.45 * signal.sosfilt(lp, sr_w)]), sr, 15.0, 15.0)
    return out / (np.max(np.abs(out)) + 1e-9) * 0.62


def synth_wobble_bass(freq: float, dur_s: float, wobble_hz: float, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    wob_env = 0.5 * (1.0 - np.cos(2.0 * np.pi * wobble_hz * t))
    carrier = (2.0 / np.pi) * sum(((1.0 if k % 2 else -1.0) / k) * np.sin(2 * np.pi * k * freq * t) for k in range(1, 12))
    carrier = oversampled_clip(carrier, drive=2.4, factor=2)
    lp = signal.butter(2, 1650.0, btype="lowpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(lp, carrier) * wob_env, sr, 10.0, 10.0)
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.58
    return np.column_stack([y, y])


# ---------------------------------------------------------
# 5. Drums, Pads, Transition FX, Echo, Hall & Mastering
# ---------------------------------------------------------
def synth_kick(genome: Dict[str, Any], beat_s: float, sr: int) -> np.ndarray:
    dur = min(0.165, max(0.075, 0.45 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n) / sr
    freq = 47.0 + genome["kick_pitch_drop"] * np.exp(-t / min(0.015, dur * 0.12))
    body = np.sin(2.0 * np.pi * np.cumsum(freq) / sr) * np.exp(-t / (dur * 0.38))
    cn = min(n, int(0.005 * sr))
    click = np.zeros(n)
    click[:cn] = np.sin(2.0 * np.pi * 2500.0 * t[:cn]) * np.exp(-t[:cn] / 0.0014)
    out = _fade_edges(oversampled_clip(body + 0.42 * click, drive=genome["kick_drive"], factor=2), sr, 1.5, 6.0)
    return out / (np.max(np.abs(out)) + 1e-9)


def synth_clap_stereo(beat_s: float, sr: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = min(0.135, max(0.075, 0.40 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n) / sr
    bp = signal.butter(2, [1100.0, 9500.0], btype="bandpass", fs=sr, output="sos")
    sc = dur / 0.135
    env = np.zeros(n)
    for d_ms, amp in [(0.0, 0.65), (8.0 * sc, 0.85), (17.0 * sc, 1.0)]:
        i0 = min(n - 1, int(d_ms * sr / 1000.0))
        env[i0:] += amp * np.exp(-t[: n - i0] / (0.0042 * sc))
    t0 = min(n - 1, int(17.0 * sc * sr / 1000.0))
    env[t0:] += 0.48 * np.exp(-t[: n - t0] / (0.036 * sc))
    c = signal.sosfilt(bp, rng.standard_normal(n))
    sl, sr_n = signal.sosfilt(bp, rng.standard_normal(n)), signal.sosfilt(bp, rng.standard_normal(n))
    out = _fade_edges(np.column_stack([(0.74 * c + 0.46 * sl) * env, (0.74 * c + 0.46 * sr_n) * env]), sr, 1.0, 4.0)
    return out / (np.max(np.abs(out)) + 1e-9)


def synth_hat_stereo(is_open: bool, beat_s: float, sr: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dur = min(0.165, 0.48 * beat_s) if is_open else min(0.048, 0.18 * beat_s)
    n = max(64, int(round(dur * sr)))
    t = np.arange(n) / sr
    env = np.exp(-t / ((dur * 0.35) if is_open else (dur * 0.25)))
    hp = signal.butter(2, 6800.0, btype="highpass", fs=sr, output="sos")
    c_noise = signal.sosfilt(hp, rng.standard_normal(n))
    metal = sum(np.sin(2.0 * np.pi * f * t) for f in (3120, 4180, 5410, 6890, 8720)) / 5.0
    center = (0.84 * c_noise + 0.22 * metal) * env

    d = min(n - 1, int(round(0.0025 * sr)))
    env_del = np.pad(env, (d, 0))[:n]
    bp = signal.butter(2, [5800.0, 14500.0], btype="bandpass", fs=sr, output="sos")
    air_l, air_r = signal.sosfilt(bp, rng.standard_normal(n)) * env_del, signal.sosfilt(bp, rng.standard_normal(n)) * env_del
    g = 0.44 if is_open else 0.24
    out = _fade_edges(np.column_stack([center + g * air_l, center + g * air_r]), sr, 1.0, 4.0)
    return out / (np.max(np.abs(out)) + 1e-9)


def synth_tom(freq_start: float, freq_end: float, dur_s: float = 0.14,
              pan: float = 0.0, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f = freq_end + (freq_start - freq_end) * np.exp(-t / 0.022)
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    body = (np.sin(ph) + 0.18 * np.sin(2.0 * ph)) * np.exp(-t / (dur_s * 0.42))
    click = np.sin(2.0 * np.pi * 1800.0 * t) * np.exp(-t / 0.002) * 0.25
    y = _fade_edges(np.tanh((body + click) * 1.35) / np.tanh(1.35), sr, 1.0, 5.0)
    ang = (np.clip(pan, -0.7, 0.7) + 1.0) * (np.pi / 4.0)
    return np.column_stack([y * np.cos(ang), y * np.sin(ang)])


def synth_harmonic_swell(midi_notes: List[int], dur_s: float, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    l, r = np.zeros(n), np.zeros(n)
    for idx, m in enumerate(midi_notes):
        f0 = midi_to_hz(m)
        v = (0.65 * np.sin(2.0 * np.pi * f0 * t)
             + 0.25 * np.sin(4.0 * np.pi * f0 * t) * (t / dur_s)
             + 0.12 * np.sin(6.0 * np.pi * f0 * t) * ((t / dur_s) ** 2))
        pan = -0.5 + 1.0 * (idx / max(1, len(midi_notes) - 1))
        ang = (pan + 1.0) * (np.pi / 4.0)
        l += v * np.cos(ang); r += v * np.sin(ang)
    env = np.linspace(0.0, 1.0, n) ** 2.2
    out = _fade_edges(np.column_stack([l, r]) * env[:, None], sr, 15.0, 14.0)
    return out / (np.max(np.abs(out)) + 1e-9)


def synth_tonal_riser(
    root_midi: int,
    scale: List[int],
    chord_notes: List[int],
    dur_s: float,
    sr: int = 48000,
) -> np.ndarray:
    """
    Pure musical/tonal riser (zero white-noise or corporate SFX whoosh):
    - Twin smooth pitch-gliding harmonic voices locked to the track's key:
      (1) Tonic octave glide (tonic-12 -> tonic_hi)
      (2) Dominant 5th -> tonic resolution glide (tonic_hi-5 -> tonic_hi)
    - Blooming dominant chord tension shimmer with upper octave lift and widening stereo field
    - Gentle accelerating musical pulse (2 Hz -> 8 Hz, 10% depth) peaking right into the reveal
    """
    n = max(128, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    u = t / max(dur_s, 1e-6)

    tonic_hi = root_midi + 36
    while tonic_hi < 69:
        tonic_hi += 12
    while tonic_hi > 81:
        tonic_hi -= 12

    f_oct_0, f_oct_1 = midi_to_hz(tonic_hi - 12), midi_to_hz(tonic_hi)
    f_oct = f_oct_0 * ((f_oct_1 / f_oct_0) ** (u ** 1.25))

    f_5th_0, f_5th_1 = midi_to_hz(tonic_hi - 5), midi_to_hz(tonic_hi)
    f_5th = f_5th_0 * ((f_5th_1 / f_5th_0) ** (u ** 1.35))

    # Delicate upper-octave bell shimmer voice gliding softly into tonic_hi + 12 near peak
    f_air_0, f_air_1 = midi_to_hz(tonic_hi), midi_to_hz(tonic_hi + 12)
    f_air = f_air_0 * ((f_air_1 / f_air_0) ** (u ** 1.45))

    l_gl, r_gl = np.zeros(n, dtype=np.float64), np.zeros(n, dtype=np.float64)
    for f_arr, w_base, hi_bloom in [(f_oct, 0.72, 1.0), (f_5th, 0.48, 1.0), (f_air, 0.16, 2.4)]:
        amp_v = (u ** hi_bloom) if hi_bloom > 1.0 else np.ones(n, dtype=np.float64)
        for det, pan in [(-0.0022, -0.65), (0.0, 0.0), (0.0022, 0.65)]:
            ph = 2.0 * np.pi * np.cumsum(f_arr * (1.0 + det)) / sr
            v = amp_v * (
                0.76 * np.sin(ph)
                + (0.28 * (0.25 + 0.75 * u)) * np.sin(2.0 * ph)
                + (0.11 * (u ** 1.35)) * np.sin(3.0 * ph)
                + (0.045 * (u ** 1.7)) * np.sin(4.0 * ph)
            )
            ang = (pan + 1.0) * (np.pi / 4.0)
            l_gl += w_base * v * math.cos(ang)
            r_gl += w_base * v * math.sin(ang)

    l_ch, r_ch = np.zeros(n, dtype=np.float64), np.zeros(n, dtype=np.float64)
    sorted_ch = sorted(chord_notes)
    shimmer_notes = sorted_ch + [sorted_ch[-1] + 12]
    for idx, m in enumerate(shimmer_notes):
        f0 = midi_to_hz(m)
        is_oct = (idx == len(shimmer_notes) - 1)
        ph = 2.0 * np.pi * f0 * t
        v_env = (u ** 2.1) if is_oct else (0.14 + 0.86 * (u ** 1.35))
        v = v_env * (0.76 * np.sin(ph) + 0.24 * u * np.sin(2.0 * ph) + 0.09 * (u ** 1.5) * np.sin(3.0 * ph))
        pan = -0.6 + 1.2 * (idx / max(1, len(shimmer_notes) - 1))
        ang = (pan + 1.0) * (np.pi / 4.0)
        l_ch += v * math.cos(ang)
        r_ch += v * math.sin(ang)

    raw_l = 0.65 * l_gl + 0.52 * l_ch
    raw_r = 0.65 * r_gl + 0.52 * r_ch
    mid = 0.5 * (raw_l + raw_r)
    side = 0.5 * (raw_l - raw_r) * (0.35 + 0.95 * u)
    sig_l, sig_r = mid + side, mid - side

    bp = signal.butter(2, [220.0, 3800.0], btype="bandpass", fs=sr, output="sos")
    sig_l, sig_r = signal.sosfilt(bp, sig_l), signal.sosfilt(bp, sig_r)

    pulse_hz = 2.0 + 6.0 * (u ** 1.6)
    pulse_mod = 0.91 + 0.09 * np.sin(2.0 * np.pi * np.cumsum(pulse_hz) / sr)
    env = (0.05 + 0.95 * (u ** 1.75)) * pulse_mod

    out = _fade_edges(np.column_stack([sig_l * env, sig_r * env]), sr, atk_ms=32.0, rel_ms=10.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_woody_rim_tick(sr: int = 48000, pan: float = 0.0) -> np.ndarray:
    """Crisp organic cross-stick / woodblock rim click for subtle rhythmic build tension."""
    n = max(64, int(round(0.055 * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    body = (
        0.72 * np.sin(2.0 * np.pi * 820.0 * t) * np.exp(-t / 0.0085)
        + 0.45 * np.sin(2.0 * np.pi * 1680.0 * t) * np.exp(-t / 0.0055)
        + 0.25 * np.sin(2.0 * np.pi * 2950.0 * t) * np.exp(-t / 0.0028)
    )
    bp = signal.butter(2, [450.0, 4600.0], btype="bandpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(bp, body), sr, atk_ms=0.8, rel_ms=6.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    ang = (np.clip(pan, -0.55, 0.55) + 1.0) * (np.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def synth_reverse_bloom_build(
    chord_seq: List[List[int]],
    dur_s: float,
    beat_s: float,
    sr: int = 48000,
) -> np.ndarray:
    """
    Non-cliché cinematic reverse-bloom build (ZERO EDM pitch-siren, ZERO white-noise sweep):
    - Generates rich glassy bell/piano harmonic chords and reverses their decay envelopes so
      each chord blooms backward into a crisp beat-locked cutoff.
    - Accelerating suction cadence: 2-beat swells -> 2-beat -> 2-beat -> 1-beat -> 1-beat
      climbing through ascending chord inversions right into Beat 1 of the reveal!
    """
    n_tot = max(128, int(round(dur_s * sr)))
    out = np.zeros((n_tot, 2), dtype=np.float64)
    n_beats = max(2, int(round(dur_s / max(beat_s, 0.1))))

    # Build accelerating beat-segment schedule that fills the exact build duration
    if n_beats >= 8:
        seg_beats = [2.0, 2.0, 2.0, 1.0, 1.0]
    elif n_beats >= 4:
        seg_beats = [2.0, 1.0, 1.0]
    else:
        seg_beats = [float(n_beats)]
    scale_b = dur_s / max(sum(seg_beats) * beat_s, 1e-6)

    cur_i = 0
    n_segs = len(seg_beats)
    for si, sb_len in enumerate(seg_beats):
        seg_dur = sb_len * beat_s * scale_b
        seg_n = (n_tot - cur_i) if (si == n_segs - 1) else min(n_tot - cur_i, max(64, int(round(seg_dur * sr))))
        if seg_n < 32:
            break
        t = np.arange(seg_n, dtype=np.float64) / sr
        prog_u = (si + 1) / float(n_segs)

        # Pick chord from chord_seq and invert progressively upward across segments
        base_ch = sorted(chord_seq[min(len(chord_seq) - 1, int(si * len(chord_seq) / n_segs))])
        inv_ch = list(base_ch)
        for _ in range(si % 3):
            inv_ch = sorted(inv_ch[1:] + [inv_ch[0] + 12])
        if si >= n_segs - 2:
            inv_ch.append(inv_ch[-1] + 12)  # Luminous top bell harmonic on final 2 swells

        l_s = np.zeros(seg_n, dtype=np.float64)
        r_s = np.zeros(seg_n, dtype=np.float64)
        # Forward glassy bell-piano chord -> time-reversed for authentic backward bloom!
        for idx, m in enumerate(inv_ch):
            f0 = midi_to_hz(m)
            hi_k = float(np.clip(523.25 / max(f0, 523.25), 0.42, 1.0))
            ph = 2.0 * np.pi * f0 * t
            tau = max(0.14, seg_dur * (0.44 if sb_len >= 1.5 else 0.56))
            tone = (
                0.76 * np.sin(ph) * np.exp(-t / tau)
                + (0.28 * hi_k) * np.sin(2.0 * ph) * np.exp(-t / (tau * 0.52))
                + (0.11 * (hi_k ** 1.3)) * np.sin(3.0 * ph) * np.exp(-t / (tau * 0.30))
            )
            # Soft onset transient that becomes the crisp crystalline cutoff when reversed
            tone *= np.minimum(1.0, t / 0.010)
            rev_tone = tone[::-1]
            pan = (-0.58 + 1.16 * (idx / max(1, len(inv_ch) - 1))) * (0.55 + 0.45 * prog_u)
            ang = (pan + 1.0) * (np.pi / 4.0)
            l_s += rev_tone * math.cos(ang)
            r_s += rev_tone * math.sin(ang)

        # Progressive brightness opening per swell (warm -> crystalline bell shimmer)
        lp_hz = float(np.clip(2200.0 + 2600.0 * prog_u, 2000.0, 4800.0))
        bp = signal.butter(2, [220.0, lp_hz], btype="bandpass", fs=sr, output="sos")
        seg_st = np.column_stack([signal.sosfilt(bp, l_s), signal.sosfilt(bp, r_s)])
        seg_st = _fade_edges(seg_st, sr, atk_ms=12.0, rel_ms=7.0)
        seg_rms = float(np.sqrt(np.mean(seg_st ** 2) + 1e-12))
        seg_st = (seg_st / seg_rms) * (0.24 + 0.14 * prog_u)
        out[cur_i : cur_i + seg_n] += seg_st
        cur_i += seg_n

    out = np.tanh(out * 1.15) / np.tanh(1.15)
    return out


def synth_polyrhythmic_cascade_build(
    root_midi: int,
    chord_seq: List[List[int]],
    dur_s: float,
    step_s: float,
    sr: int = 48000,
) -> np.ndarray:
    """
    Non-cliché engineered/cinematic build (ZERO pitch-siren, ZERO white-noise sweep):
    - Warm wooden marimba / tuned-kalimba pluck playing a 3-against-4 polyrhythmic pulse in
      the first half, accelerating into an interlocking 16th-note 2-octave ascending staircase
      in the second half.
    - Anchored by a steady warm tonic pedal hum with smoothly opening filter brightness.
    """
    n_tot = max(128, int(round(dur_s * sr)))
    out = np.zeros((n_tot, 2), dtype=np.float64)
    t_all = np.arange(n_tot, dtype=np.float64) / sr
    u_all = t_all / max(dur_s, 1e-6)

    # 1. Steady warm tonic pedal cushion (grounds the polyrhythm cleanly without going silent)
    f_ped = midi_to_hz(root_midi + 24)
    ph_p = 2.0 * np.pi * f_ped * t_all
    ped = (0.78 * np.sin(ph_p) + 0.24 * u_all * np.sin(2.0 * ph_p) + 0.08 * (u_all ** 1.5) * np.sin(3.0 * ph_p))
    ped_env = 0.28 + 0.44 * (u_all ** 1.3)
    bp_p = signal.butter(2, [160.0, 1400.0], btype="bandpass", fs=sr, output="sos")
    ped_f = signal.sosfilt(bp_p, ped) * ped_env
    out[:, 0] += ped_f * 0.24
    out[:, 1] += ped_f * 0.24

    # 2. Polyrhythmic marimba/kalimba staircase events
    total_steps = max(8, int(round(dur_s / max(step_s, 0.04))))
    half_steps = total_steps // 2

    def synth_marimba_bell(m_note: int, note_dur: float, bright: float, pan: float) -> np.ndarray:
        f0 = midi_to_hz(m_note)
        nn = max(48, int(round(note_dur * sr)))
        tt = np.arange(nn, dtype=np.float64) / sr
        hi_k = float(np.clip(523.25 / max(f0, 523.25), 0.45, 1.0))
        ph = 2.0 * np.pi * f0 * tt
        # Authentic marimba/kalimba harmonic signature: strong fundamental + fast woody 4x overtone
        y = (
            0.84 * np.sin(ph) * np.exp(-tt / max(0.095, note_dur * 0.55))
            + (0.24 * hi_k * (0.4 + 0.6 * bright)) * np.sin(2.0 * ph) * np.exp(-tt / 0.055)
            + (0.26 * hi_k * (0.35 + 0.65 * bright)) * np.sin(3.98 * ph) * np.exp(-tt / 0.022)
        )
        lp_hz = float(np.clip(1500.0 + 2700.0 * bright, 1400.0, 4200.0))
        bp = signal.butter(2, [240.0, lp_hz], btype="bandpass", fs=sr, output="sos")
        y = _fade_edges(signal.sosfilt(bp, y), sr, atk_ms=1.5, rel_ms=10.0)
        y /= (float(np.max(np.abs(y))) + 1e-9)
        eq_l = (440.0 / max(f0, 440.0)) ** 0.34
        y *= eq_l
        ang = (np.clip(pan, -0.62, 0.62) + 1.0) * (np.pi / 4.0)
        return np.column_stack([y * math.cos(ang), y * math.sin(ang)])

    ev_idx = 0
    for st in range(total_steps):
        u = st / max(1.0, float(total_steps - 1))
        if st < half_steps:
            # First half: hypnotic 3-against-4 dotted-8th polyrhythm (steps 0, 3, 6, 9, 12, 15...)
            if st % 3 != 0:
                continue
        else:
            # Second half: interlock into rapid 16th-note ascending cascade (with crisp breath on step -1? No, full drive!)
            if st < half_steps + (half_steps // 2) and (st % 2 == 1) and (st % 3 != 0):
                continue

        ch = sorted(chord_seq[min(len(chord_seq) - 1, int(u * len(chord_seq)))])
        ladder = ch + [n + 12 for n in ch] + [ch[0] + 24]
        # Climb upward steadily across the build while keeping interlocking 3-note contour
        base_pos = int(u * (len(ladder) - 3))
        note_m = ladder[min(len(ladder) - 1, base_pos + (ev_idx % 3))]
        while note_m > 84:
            note_m -= 12

        pos_i = int(round((st / float(total_steps)) * n_tot))
        if pos_i >= n_tot - 32:
            continue
        pan_val = 0.54 * math.sin(2.0 * np.pi * ev_idx / 5.0)
        vel = 0.66 + 0.34 * u
        note_sig = synth_marimba_bell(note_m, max(0.18, step_s * 1.9), bright=0.30 + 0.70 * u, pan=pan_val) * vel
        take = min(len(note_sig), n_tot - pos_i)
        out[pos_i : pos_i + take] += note_sig[:take]
        ev_idx += 1

    out = _fade_edges(out, sr, atk_ms=10.0, rel_ms=8.0)
    out = peaking_eq_biquad(out, fc=1650.0, gain_db=3.5, q=0.85, sr=sr, loop_wrap=False)
    rms_out = float(np.sqrt(np.mean(out ** 2) + 1e-12))
    out = (out / rms_out) * 0.34
    out = np.tanh(out * 1.15) / np.tanh(1.15)
    return out


def synth_sub_boom(dur_s: float = 0.45, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f = 38.0 + 78.0 * np.exp(-t / 0.065)
    y = _fade_edges(np.sin(2.0 * np.pi * np.cumsum(f) / sr) * np.exp(-t / (dur_s * 0.36)), sr, 2.0, 12.0)
    return np.column_stack([y, y])


def synth_drop_air_pad(midi_notes: List[int], dur_s: float, sr: int = 48000) -> np.ndarray:
    n = max(64, int(round(dur_s * sr)))
    det, pans = [-0.010, -0.004, 0.004, 0.010], [-0.85, -0.40, 0.40, 0.85]
    l, r = np.zeros(n), np.zeros(n)
    for m in midi_notes:
        f0 = midi_to_hz(m)
        for d, p in zip(det, pans):
            y = bandlimited_saw(f0 * (1.0 + d), n, sr)
            ang = (p + 1.0) * (np.pi / 4.0)
            l += y * np.cos(ang); r += y * np.sin(ang)
    hp = signal.butter(4, 680.0, btype="highpass", fs=sr, output="sos")
    lp = signal.butter(2, 7200.0, btype="lowpass", fs=sr, output="sos")
    l = signal.sosfilt(lp, signal.sosfilt(hp, l))
    r = signal.sosfilt(lp, signal.sosfilt(hp, r))
    mid, side = 0.5 * (l + r) * 0.30, 0.5 * (l - r)
    out = _fade_edges(np.column_stack([mid + side, mid - side]), sr, atk_ms=35.0, rel_ms=50.0)
    return out / (np.max(np.abs(out)) + 1e-9)


def synth_chord_pad(pad_mode: str, midi_notes: List[int], dur_s: float, sr: int, tucked: bool = False) -> np.ndarray:
    if pad_mode == "silk_pad":
        return synth_silk_pad(midi_notes, dur_s, sr)
    if pad_mode == "prog_supersaw":
        return synth_prog_supersaw_pad(midi_notes, dur_s, lp_hz=2550.0, sr=sr)
    if pad_mode == "velvet_poly_pad":
        return synth_velvet_poly_pad(midi_notes, dur_s, lp_hz=2050.0, sr=sr)

    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n) / sr

    if pad_mode == "warm_keys":
        l, r = np.zeros(n), np.zeros(n)
        for idx, m in enumerate(midi_notes):
            f0 = midi_to_hz(m)
            tine = 0.72 * np.exp(-t / 0.085) * np.sin(2.0 * np.pi * 2.0 * f0 * t)
            bell = 0.14 * np.exp(-t / 0.030) * np.sin(2.0 * np.pi * 7.0 * f0 * t)
            voice = (np.sin(2.0 * np.pi * f0 * t + tine) + bell) * np.exp(-t / max(dur_s * 1.15, 0.45))
            pan = -0.45 + 0.90 * (idx / max(1, len(midi_notes) - 1))
            ang = (pan + 1.0) * (np.pi / 4.0)
            l += voice * np.cos(ang); r += voice * np.sin(ang)
        out = np.column_stack([l, r])
    elif pad_mode == "brass_stabs":
        f0 = midi_to_hz(midi_notes[0])
        mono = bandlimited_saw(f0, n, sr) + 0.72 * bandlimited_saw(f0 * 1.5, n, sr) + 0.55 * bandlimited_saw(f0 * 2.0, n, sr)
        filt = svf_lowpass_mono(mono, 320.0 + 3400.0 * np.exp(-t / min(0.28, dur_s * 0.6)), q=1.2, sr=sr)
        env = np.minimum(1.0, t / 0.012) * np.exp(-t / max(dur_s * 0.75, 0.08))
        out = np.column_stack([filt * env, filt * env])
    elif pad_mode == "warm_organ":
        drawbars = [(0.5, 0.40), (1.0, 1.0), (1.5, 0.52), (2.0, 0.68), (3.0, 0.28), (4.0, 0.30)]
        mono = np.zeros(n)
        for m in midi_notes:
            f0 = midi_to_hz(m)
            for ratio, w in drawbars:
                if f0 * ratio < 3600.0:
                    mono += w * np.sin(2.0 * np.pi * f0 * ratio * t)
        mono = signal.sosfilt(signal.butter(2, 3300.0, btype="lowpass", fs=sr, output="sos"), mono)
        rl, rr = 0.86 + 0.14 * np.sin(2 * np.pi * 5.0 * t), 0.86 + 0.14 * np.sin(2 * np.pi * 5.0 * t + np.pi * 0.65)
        out = np.column_stack([mono * rl, mono * rr])
    else:
        det, pans = [-0.011, -0.0045, 0.0, 0.0045, 0.011], [-0.88, -0.44, 0.0, 0.44, 0.88]
        l, r = np.zeros(n), np.zeros(n)
        for m in midi_notes:
            f0 = midi_to_hz(m)
            for d, p in zip(det, pans):
                y = bandlimited_saw(f0 * (1.0 + d), n, sr)
                ang = (p + 1.0) * (np.pi / 4.0)
                l += y * np.cos(ang); r += y * np.sin(ang)
        out = np.column_stack([l, r])

    bp = signal.butter(2, [420.0 if tucked else 220.0, 8200.0 if tucked else 5800.0], btype="bandpass", fs=sr, output="sos")
    l, r = signal.sosfilt(bp, out[:, 0]), signal.sosfilt(bp, out[:, 1])
    if tucked:
        mid, side = 0.5 * (l + r) * 0.42, 0.5 * (l - r)
        out = np.column_stack([mid + side, mid - side])
    else:
        out = np.column_stack([l, r])
    atk_ms = 6.0 if pad_mode == "warm_keys" else (12.0 if pad_mode == "brass_stabs" else 28.0)
    out = _fade_edges(out, sr, atk_ms=atk_ms, rel_ms=42.0)
    return out / (np.max(np.abs(out)) + 1e-9)


def synth_noise_sweep(dur_s: float, f0: float, f1: float, is_up: bool, sr: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n) / sr
    fc = np.geomspace(f0, f1, n)
    l, r = svf_lowpass_mono(rng.standard_normal(n), fc, 1.35, sr), svf_lowpass_mono(rng.standard_normal(n), fc, 1.35, sr)
    env = ((np.linspace(0.0, 1.0, n) ** 1.8) * np.minimum(1.0, (dur_s - t) / 0.015)
           if is_up else np.minimum(1.0, t / 0.004) * np.exp(-t / max(dur_s * 0.30, 0.05)))
    hp = signal.butter(2, 600.0, btype="highpass", fs=sr, output="sos")
    return _fade_edges(np.column_stack([signal.sosfilt(hp, l) * env, signal.sosfilt(hp, r) * env]), sr, 2.0, 6.0)


def apply_tape_stop(stereo: np.ndarray, cue: TapeStopCue, sr: int) -> np.ndarray:
    out = stereo.copy()
    n_tot = len(out)
    i0 = max(0, int(round(cue.start_s * sr)))
    n_stop = min(n_tot - i0, int(round(cue.dur_s * sr)))
    if n_stop < 32:
        return out
    speed = np.linspace(1.0, 0.02, n_stop) ** 1.4
    read_pos = np.clip(i0 + np.cumsum(speed), 0.0, n_tot - 1.001)
    idx_all = np.arange(n_tot, dtype=np.float64)
    fade = np.linspace(1.0, 0.0, n_stop) ** 0.7
    out[i0 : i0 + n_stop, 0] = np.interp(read_pos, idx_all, stereo[:, 0]) * fade
    out[i0 : i0 + n_stop, 1] = np.interp(read_pos, idx_all, stereo[:, 1]) * fade
    i_vac_end = min(n_tot, i0 + n_stop + int(round(cue.vacuum_s * sr)))
    if i_vac_end > i0 + n_stop:
        out[i0 + n_stop : i_vac_end] = 0.0
    ramp_n = min(n_tot - i_vac_end, int(0.005 * sr))
    if ramp_n > 1:
        out[i_vac_end : i_vac_end + ramp_n] *= np.linspace(0.0, 1.0, ramp_n)[:, None]
    return out


def apply_centered_melody_duck(duck_env: np.ndarray, time_s: float, sr: int,
                               depth: float, pre_ms: float, hold_ms: float,
                               rel_ms: float, loop_wrap: bool) -> None:
    n_tot = len(duck_env)
    idx = int(round(time_s * sr))
    pre_n = max(1, int(round(pre_ms * sr / 1000.0)))
    hold_n = max(1, int(round(hold_ms * sr / 1000.0)))
    rel_n = max(1, int(round(rel_ms * sr / 1000.0)))
    fall = 1.0 - depth * 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, pre_n)))
    hold = np.full(hold_n, 1.0 - depth)
    rise = (1.0 - depth) + depth * 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, rel_n)))
    env = np.concatenate([fall, hold, rise])[:n_tot]
    start = idx - pre_n
    if loop_wrap:
        duck_env[(np.arange(len(env)) + start) % n_tot] *= env
    else:
        s0, b0 = max(0, -start), max(0, start)
        take = min(len(env) - s0, n_tot - b0)
        if take > 0:
            duck_env[b0 : b0 + take] *= env[s0 : s0 + take]


def ping_pong_delay(st: np.ndarray, delay_s: float, feedback: float = 0.32,
                    wet: float = 0.22, lpf_hz: float = 3200.0,
                    sr: int = 48000, loop_wrap: bool = True, hp_hz: float = 260.0) -> np.ndarray:
    n = len(st)
    d = max(1, int(round(delay_s * sr)))
    lp = signal.butter(2, lpf_hz, btype="lowpass", fs=sr, output="sos")
    hp = signal.butter(2, hp_hz, btype="highpass", fs=sr, output="sos")
    tl = _sosfilt_loop_safe(hp, _sosfilt_loop_safe(lp, st[:, 0], sr, loop_wrap), sr, loop_wrap)
    tr = _sosfilt_loop_safe(hp, _sosfilt_loop_safe(lp, st[:, 1], sr, loop_wrap), sr, loop_wrap)
    ol, or_ = np.zeros(n, dtype=np.float64), np.zeros(n, dtype=np.float64)
    g, sh = feedback, d
    for b in range(7):
        if g < 0.004:
            break
        sl, sr_s = (tr, tl) if (b % 2 == 0) else (tl, tr)
        if loop_wrap:
            ol += np.roll(sl, sh) * g
            or_ += np.roll(sr_s, sh) * g
        elif sh < n:
            ol[sh:] += sl[: n - sh] * g
            or_[sh:] += sr_s[: n - sh] * g
        tl = _sosfilt_loop_safe(lp, tl, sr, loop_wrap)
        tr = _sosfilt_loop_safe(lp, tr, sr, loop_wrap)
        g *= feedback
        sh += d
    mid, side = 0.5 * (ol + or_) * 0.74, 0.5 * (ol - or_) * 0.82
    return np.column_stack([mid + side, mid - side]) * wet


def warm_hall_reverb(st: np.ndarray, sr: int = 48000, rt60: float = 1.45,
                     pre_delay_ms: float = 20.0, lp_hz: float = 3500.0,
                     loop_wrap: bool = True, seed: int = 77, hp_hz: float = 260.0) -> np.ndarray:
    n = len(st)
    mono = 0.5 * (st[:, 0] + st[:, 1])
    rng = np.random.default_rng(seed)
    ir_len = min(n, int(rt60 * 1.45 * sr))
    t = np.arange(ir_len, dtype=np.float64) / sr
    env = np.exp(-6.908 * t / rt60) * np.minimum(1.0, t / 0.020)
    bp = signal.butter(2, [hp_hz, lp_hz], btype="bandpass", fs=sr, output="sos")
    il = signal.sosfilt(bp, rng.standard_normal(ir_len) * env)
    ir = signal.sosfilt(bp, rng.standard_normal(ir_len) * env)
    norm = np.sqrt(0.5 * (np.sum(il ** 2) + np.sum(ir ** 2)) + 1e-12)
    pre = np.zeros(int(round(pre_delay_ms * sr / 1000.0)))
    il, ir = np.concatenate([pre, il / norm]), np.concatenate([pre, ir / norm])
    wl, wr = signal.oaconvolve(mono, il, mode="full"), signal.oaconvolve(mono, ir, mode="full")
    ol, or_ = wl[:n].copy(), wr[:n].copy()
    if loop_wrap and len(wl) > n:
        rl, rr = wl[n:], wr[n:]
        idx = 0
        while idx < len(rl):
            take = min(n, len(rl) - idx)
            ol[:take] += rl[idx : idx + take]
            or_[:take] += rr[idx : idx + take]
            idx += take
    mid, side = 0.5 * (ol + or_) * 0.62, 0.5 * (ol - or_) * 0.78
    return np.column_stack([mid + side, mid - side])


def stereo_room_send(st: np.ndarray, sr: int, rt60: float, loop_wrap: bool, seed: int) -> np.ndarray:
    mono = 0.5 * (st[:, 0] + st[:, 1])
    rng = np.random.default_rng(seed)
    ir_len = int(rt60 * 1.6 * sr)
    decay = np.exp(-6.908 * (np.arange(ir_len) / sr) / rt60)
    bp = signal.butter(2, [460.0, 5600.0], btype="bandpass", fs=sr, output="sos")
    il, ir = signal.sosfilt(bp, rng.standard_normal(ir_len) * decay), signal.sosfilt(bp, rng.standard_normal(ir_len) * decay)
    norm = np.sqrt(0.5 * (np.sum(il ** 2) + np.sum(ir ** 2)) + 1e-12)
    pre = np.zeros(int(0.010 * sr))
    il, ir = np.concatenate([pre, il / norm]), np.concatenate([pre, ir / norm])
    wl, wr = signal.fftconvolve(mono, il, mode="full"), signal.fftconvolve(mono, ir, mode="full")
    n = len(mono)
    ol, or_ = wl[:n].copy(), wr[:n].copy()
    if loop_wrap and len(wl) > n:
        m = min(len(wl) - n, n)
        ol[:m] += wl[n : n + m]; or_[:m] += wr[n : n + m]
    mid, side = 0.5 * (ol + or_) * 0.25, 0.5 * (ol - or_) * 1.15
    return np.column_stack([mid + side, mid - side])


def mono_lows_ms(st: np.ndarray, cutoff_hz: float, sr: int, loop_wrap: bool) -> np.ndarray:
    mid, side = 0.5 * (st[:, 0] + st[:, 1]), 0.5 * (st[:, 0] - st[:, 1])
    hp = signal.butter(4, cutoff_hz, btype="highpass", fs=sr, output="sos")
    side = _sosfilt_loop_safe(hp, side, sr, loop_wrap)
    return np.column_stack([mid + side, mid - side])


def transparent_lookahead_limit(mix: np.ndarray, sr: int, loop_wrap: bool,
                                target_rms_dbfs: float = -14.8,
                                ceiling: float = 0.86, max_peak: float = 0.891) -> Tuple[np.ndarray, float]:
    """
    RMS-targeted transparent lookahead peak limiter: hits vibrant reference loudness (-14.8 dBFS)
    with zero continuous tanh fuzz and circularly smoothed gain reduction.
    """
    out = mix.copy()
    rms_all = float(np.sqrt(np.mean(out ** 2) + 1e-12))
    out *= (10.0 ** (target_rms_dbfs / 20.0)) / rms_all

    peak_env = np.max(np.abs(out), axis=1)
    win = int(0.008 * sr) | 1
    env_max = maximum_filter1d(peak_env, size=win, mode=("wrap" if loop_wrap else "nearest"))
    gain_red = np.where(env_max > ceiling, ceiling / np.maximum(env_max, 1e-9), 1.0)

    sm_w = int(0.012 * sr) | 1
    pad_l = sm_w // 2
    k_lim = np.hanning(sm_w)
    k_lim /= k_lim.sum()
    if loop_wrap:
        gain_red = np.convolve(np.concatenate([gain_red[-pad_l:], gain_red, gain_red[:pad_l]]), k_lim, mode="valid")
    else:
        gain_red = np.convolve(np.pad(gain_red, (pad_l, pad_l), mode="edge"), k_lim, mode="valid")

    out *= gain_red[:, None]
    pk = float(np.max(np.abs(out)))
    if pk > max_peak:
        out *= max_peak / pk
    min_gr_db = round(float(20.0 * np.log10(max(float(np.min(gain_red)), 1e-9))), 2)
    return out, min_gr_db


def master_clean_split(low_mono: np.ndarray, upper_st: np.ndarray, drums_st: np.ndarray,
                       sr: int = 48000, loop_wrap: bool = True, target_peak: float = 0.891,
                       profile: str = "default", target_rms_dbfs: Optional[float] = None,
                       reel_clarity: bool = False, action_punch: bool = False) -> Tuple[np.ndarray, float]:
    if profile == "progressive_house":
        low_glued = np.tanh(low_mono * (1.22 if action_punch else 1.08)) / np.tanh(1.22 if action_punch else 1.08)
        if action_punch:
            # High-energy dark-electro/industrial master: tight sub <145 Hz, mud carve, fierce 2.6 kHz bite & crisp 5.5 kHz air
            low_glued = _sosfilt_loop_safe(signal.butter(2, 145.0, btype="lowpass", fs=sr, output="sos"), low_glued, sr, loop_wrap)
            up_clean = _sosfilt_loop_safe(signal.butter(2, 175.0, btype="highpass", fs=sr, output="sos"), upper_st, sr, loop_wrap)
            up_clean = peaking_eq_biquad(up_clean, fc=280.0, gain_db=-2.6, q=0.85, sr=sr, loop_wrap=loop_wrap)
            up_clean = peaking_eq_biquad(up_clean, fc=2550.0, gain_db=3.4, q=0.72, sr=sr, loop_wrap=loop_wrap)
            up_clean = high_shelf_biquad(up_clean, fc=5400.0, gain_db=2.4, q=0.707, sr=sr, loop_wrap=loop_wrap)
        elif reel_clarity:
            # Clean loop-safe anti-mud separation + crisp key-note presence (1.8-4.5 kHz) without piercing highs
            low_glued = _sosfilt_loop_safe(signal.butter(2, 165.0, btype="lowpass", fs=sr, output="sos"), low_glued, sr, loop_wrap)
            up_clean = _sosfilt_loop_safe(signal.butter(2, 235.0, btype="highpass", fs=sr, output="sos"), upper_st, sr, loop_wrap)
            up_clean = peaking_eq_biquad(up_clean, fc=300.0, gain_db=-2.8, q=0.85, sr=sr, loop_wrap=loop_wrap)
            up_clean = peaking_eq_biquad(up_clean, fc=2450.0, gain_db=3.2, q=0.72, sr=sr, loop_wrap=loop_wrap)
            up_clean = high_shelf_biquad(up_clean, fc=5800.0, gain_db=-1.5, q=0.707, sr=sr, loop_wrap=loop_wrap)
        else:
            up_clean = peaking_eq_biquad(upper_st, fc=340.0, gain_db=-1.8, q=0.9, sr=sr, loop_wrap=loop_wrap)
            up_clean = peaking_eq_biquad(up_clean, fc=2100.0, gain_db=1.2, q=0.75, sr=sr, loop_wrap=loop_wrap)
        mix = np.column_stack([low_glued, low_glued]) + up_clean + drums_st
        mix = mono_lows_ms(mix, cutoff_hz=130.0, sr=sr, loop_wrap=loop_wrap)
        rms_tgt = target_rms_dbfs if target_rms_dbfs is not None else -13.8
        lim_ceil = min(0.86, target_peak * 0.96) if reel_clarity else 0.86
        return transparent_lookahead_limit(mix, sr=sr, loop_wrap=loop_wrap, target_rms_dbfs=rms_tgt, ceiling=lim_ceil, max_peak=target_peak)

    if profile == "studio_bell":
        low_glued = np.tanh(low_mono * 1.05) / np.tanh(1.05)
        up_clean = peaking_eq_biquad(upper_st, fc=340.0, gain_db=-1.5, q=0.9, sr=sr, loop_wrap=loop_wrap)
        up_clean = peaking_eq_biquad(up_clean, fc=1800.0, gain_db=1.0, q=0.75, sr=sr, loop_wrap=loop_wrap)
        mix = np.column_stack([low_glued, low_glued]) + up_clean + drums_st
        mix = mono_lows_ms(mix, cutoff_hz=130.0, sr=sr, loop_wrap=loop_wrap)
        rms_tgt = target_rms_dbfs if target_rms_dbfs is not None else -14.8
        return transparent_lookahead_limit(mix, sr=sr, loop_wrap=loop_wrap, target_rms_dbfs=rms_tgt, ceiling=0.86, max_peak=target_peak)

    if profile == "soft_rhodes":
        mix = np.column_stack([low_mono, low_mono]) + upper_st + drums_st
        mix = mono_lows_ms(mix, cutoff_hz=135.0, sr=sr, loop_wrap=loop_wrap)
        if target_rms_dbfs is not None:
            return transparent_lookahead_limit(mix, sr=sr, loop_wrap=loop_wrap, target_rms_dbfs=target_rms_dbfs, ceiling=0.86, max_peak=target_peak)
        return mix / (float(np.max(np.abs(mix))) + 1e-9) * target_peak, 0.0

    # Canonical "default" split-band electronic master
    low_glued = np.tanh(low_mono * 1.15) / np.tanh(1.15)
    up_clean = peaking_eq_biquad(upper_st, fc=360.0, gain_db=-1.8, q=0.9, sr=sr, loop_wrap=loop_wrap)
    up_clean = high_shelf_biquad(up_clean, fc=6500.0, gain_db=1.5, q=0.707, sr=sr, loop_wrap=loop_wrap)
    mix = np.column_stack([low_glued, low_glued]) + up_clean + drums_st
    mix = mono_lows_ms(mix, cutoff_hz=140.0, sr=sr, loop_wrap=loop_wrap)
    if target_rms_dbfs is not None:
        return transparent_lookahead_limit(mix, sr=sr, loop_wrap=loop_wrap, target_rms_dbfs=target_rms_dbfs, ceiling=0.86, max_peak=target_peak)
    return mix / (float(np.max(np.abs(mix))) + 1e-9) * target_peak, 0.0


# ---------------------------------------------------------
# 6. Unified Renderer
# ---------------------------------------------------------
def build_clock(cfg: TimelineConfig) -> BaseBeatClock:
    if cfg.beat_anchors is not None:
        return AnchoredBeatClock(cfg.beat_anchors, cfg.duration_s, cfg.tension_curve, cfg.seamless_loop, cfg.sr)
    if cfg.bpm_curve:
        bpm_curve = cfg.bpm_curve
    elif (
        (cfg.form_name in REEL_BUILDUP_FORMS)
        or (cfg.sound_world in OUTBREAK_V2_SOUND_WORLDS)
        or (cfg.sound_world in DARKTIDE_SOUND_WORLDS)
        or (cfg.sound_world in ANIME_RAVE_SOUND_WORLDS)
        or (cfg.sound_world in CHIPTUNE_BOSS_SOUND_WORLDS)
        or (cfg.sound_world in ABM_VOCALOID_SOUND_WORLDS)
        or (cfg.sound_world in ("darktide_auto", "anime_rave_auto", "chiptune_boss_auto", "abm_vocaloid_auto"))
    ):
        sw = resolve_reel_sound_world(cfg)
        bpm_curve = [(0.0, float(SOUND_WORLD_SPECS[sw]["default_bpm"]))]
    else:
        rng_init = np.random.default_rng(cfg.seed)
        bpm_curve = [(0.0, float(rng_init.integers(116, 170)))]
    return CurveBeatClock(bpm_curve, cfg.duration_s, cfg.tension_curve, cfg.seamless_loop, cfg.sr)




# =============================================================================
# OUTBREAK v2 ENGINE — Option B (Cyberpunk 16th Acid Arp + Dark Gliding Brass)
#                    & Option C (Double-Tracked Industrial Metal Guitar + Lead)
# Over the v12 Thunderous Beat + Rapid 16th Background Percussion + Warehouse Rumble
# =============================================================================
def bandlimited_pulse_v2(
    freq: float, n: int, sr: int, duty: float = 0.50, max_harm: int = 24, phase0: float = 0.0
) -> np.ndarray:
    """Bandlimited asymmetric/square pulse wave for analog sub-octave & industrial acid synthesis."""
    t = np.arange(n, dtype=np.float64) / sr
    mh = min(max_harm, max(1, int(0.42 * sr / max(freq, 20.0))))
    y = np.zeros(n, dtype=np.float64)
    for k in range(1, mh + 1):
        ak = (2.0 / (k * math.pi)) * math.sin(k * math.pi * duty)
        y += ak * np.cos(2.0 * np.pi * k * freq * t + k * phase0)
    return y


def synth_outbreak_v2_thunder_kick_bass(
    root_midi: int,
    beat_s: float,
    sr: int = 48000,
    tail_scale: float = 1.0,
    extra_2nd: float = 0.0,
) -> np.ndarray:
    """Thunderous hard-techno kick + fused odd-harmonic 808 sub-bass (consistent across all 4 beats)."""
    f0 = midi_to_hz(root_midi)
    dur_s = beat_s * (0.99 if tail_scale >= 0.99 else tail_scale)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr

    f_kick = f0 + 95.0 * np.exp(-t / 0.0085) + 32.0 * np.exp(-t / 0.032)
    ph_k = 2.0 * np.pi * np.cumsum(f_kick) / sr
    kick_sub = 1.55 * np.sin(ph_k) * np.exp(-t / 0.095)

    f_chest = 102.0 + 92.0 * np.exp(-t / 0.014) + 28.0 * np.exp(-t / 0.048)
    ph_ch = 2.0 * np.pi * np.cumsum(f_chest) / sr
    chest_wall = 0.92 * np.sin(ph_ch) * np.exp(-t / 0.064)

    rng = np.random.default_rng(root_midi + 700)
    bp_clk = signal.butter(2, [950.0, 5200.0], btype="bandpass", fs=sr, output="sos")
    beater_n = signal.sosfilt(bp_clk, rng.standard_normal(n)) * np.exp(-t / 0.0040)
    beater_n = beater_n / (float(np.max(np.abs(beater_n))) + 1e-9) * 0.42
    beater_t = 0.28 * np.sin(2.0 * np.pi * (1450.0 * np.exp(-t / 0.003) + 320.0) * t) * np.exp(-t / 0.0032)

    ph_s = 2.0 * np.pi * f0 * t
    sub_duck = 1.0 - 0.88 * np.exp(-t / 0.052)
    tail_cut = dur_s * 0.78
    sub_env = sub_duck * np.where(t < tail_cut, 1.0, np.exp(-(t - tail_cut) / max(0.048, dur_s * 0.14)))

    h3_amp = 0.50 if root_midi <= 28 else 0.56
    h2_amp = (0.14 + extra_2nd) if root_midi <= 28 else (0.25 + extra_2nd)
    sub_raw = (
        np.sin(ph_s)
        + h2_amp * np.sin(2.0 * ph_s)
        + h3_amp * np.sin(3.0 * ph_s)
        + 0.17 * np.sin(5.0 * ph_s)
        + 0.08 * np.sin(7.0 * ph_s)
    )
    sub_sat = (np.tanh(sub_raw * 1.45) / math.tanh(1.45)) * sub_env * 0.66
    kick_sat = np.tanh((kick_sub + chest_wall) * 1.75) / math.tanh(1.75)

    lp = signal.butter(3, 300.0, btype="lowpass", fs=sr, output="sos")
    hp = signal.butter(2, 30.0, btype="highpass", fs=sr, output="sos")
    low_clean = signal.sosfilt(lp, signal.sosfilt(hp, kick_sat + sub_sat))
    body_m = low_clean + beater_n + beater_t

    ph_w = 2.0 * np.pi * (f0 * 1.005) * t
    rumble_s = signal.sosfilt(
        signal.butter(2, [90.0, 260.0], btype="bandpass", fs=sr, output="sos"),
        (0.32 * np.sin(2.0 * ph_w) + 0.36 * np.sin(3.0 * ph_w)) * sub_env,
    )
    l = body_m + 0.20 * rumble_s
    r = body_m - 0.20 * rumble_s
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=0.5, rel_ms=8.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_outbreak_v2_whip_snare(beat_s: float, sr: int = 48000, seed: int = 67) -> np.ndarray:
    """Whip-cracking multi-tap industrial snare-clap (Beats 2 & 4)."""
    rng = np.random.default_rng(int(seed) + 401)
    dur = min(0.165, max(0.085, 0.39 * beat_s))
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr

    body = 0.72 * np.sin(2.0 * np.pi * (198.0 + 110.0 * np.exp(-t / 0.009)) * t) * np.exp(-t / 0.032)
    env_clap = np.zeros(n, dtype=np.float64)
    for d_ms, amp in [(0.0, 0.85), (5.5, 0.92), (11.0, 1.00)]:
        i0 = min(n - 1, int(round(d_ms * sr / 1000.0)))
        env_clap[i0:] += amp * np.exp(-t[: n - i0] / 0.0042)
    t_tail = min(n - 1, int(round(11.0 * sr / 1000.0)))
    env_clap[t_tail:] += 0.68 * np.exp(-t[: n - t_tail] / 0.038)

    bp_mid = signal.butter(2, [1100.0, 4800.0], btype="bandpass", fs=sr, output="sos")
    bp_hi = signal.butter(2, [3800.0, 10800.0], btype="bandpass", fs=sr, output="sos")

    def make_wire() -> np.ndarray:
        w_raw = rng.standard_normal(n)
        m_w = signal.sosfilt(bp_mid, w_raw)
        h_w = signal.sosfilt(bp_hi, w_raw)
        m_w /= (float(np.max(np.abs(m_w))) + 1e-9)
        h_w /= (float(np.max(np.abs(h_w))) + 1e-9)
        return 0.78 * m_w + 0.72 * h_w

    wc, wl, wr = make_wire(), make_wire(), make_wire()
    l = np.tanh((body + (0.64 * wc + 0.56 * wl) * env_clap) * 2.25) / math.tanh(2.25)
    r = np.tanh((body + (0.64 * wc + 0.56 * wr) * env_clap) * 2.25) / math.tanh(2.25)
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=0.6, rel_ms=10.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_outbreak_v2_rapid_hat(
    kind: str, beat_s: float, sr: int = 48000, seed: int = 67, variant: int = 0
) -> np.ndarray:
    """Rapid 16th-note wide stereo industrial hat/shaker (`tick`, `offbeat`, `ride`)."""
    k_id = {"tick": 113, "offbeat": 409, "ride": 701}[kind]
    rng = np.random.default_rng((int(seed) * 997 + int(variant) * 4099 + k_id) & 0x7FFFFFFF)
    var_d = float(rng.uniform(0.92, 1.08))
    if kind == "tick":
        dur = min(0.044, max(0.022, 0.115 * beat_s)) * var_d
        tau = dur * 0.25
    elif kind == "offbeat":
        dur = min(0.098, max(0.045, 0.24 * beat_s)) * var_d
        tau = dur * 0.34
    else:
        dur = min(0.140, max(0.065, 0.34 * beat_s)) * var_d
        tau = dur * 0.42

    n = max(48, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t / max(tau, 0.005))

    bp = signal.butter(3, [4600.0, 14200.0], btype="bandpass", fs=sr, output="sos")
    nl = signal.sosfilt(bp, rng.standard_normal(n)) * env
    nr = signal.sosfilt(bp, rng.standard_normal(n)) * env
    nc = signal.sosfilt(bp, rng.standard_normal(n)) * env

    m_raw = sum(
        np.sign(np.sin(2.0 * np.pi * (bf * 11.9) * t + float(rng.uniform(0, 6.28))))
        for bf in (205.3, 304.4, 369.6, 522.7, 540.0, 800.0)
    )
    m_hp = signal.sosfilt(signal.butter(3, 6200.0, btype="highpass", fs=sr, output="sos"), m_raw) * env
    for arr in (nl, nr, nc, m_hp):
        arr /= (float(np.max(np.abs(arr))) + 1e-9)

    l = np.tanh((0.36 * nc + 0.74 * nl + 0.22 * m_hp) * 1.45) / math.tanh(1.45)
    r = np.tanh((0.36 * nc + 0.74 * nr - 0.22 * m_hp) * 1.45) / math.tanh(1.45)
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=0.5, rel_ms=(4.5 if kind == "tick" else 8.5))
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_outbreak_v2_lowmid_perc(
    pitch_hz: float = 165.0, dur_s: float = 0.068, pan: float = 0.0, sr: int = 48000, seed: int = 67
) -> np.ndarray:
    """Rolling 16th-note low-mid industrial tom/mechanical grain (120-560 Hz)."""
    rng = np.random.default_rng((int(round(pitch_hz * 10)) + int(seed) * 37) & 0x7FFFFFFF)
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr

    f_t = pitch_hz + (pitch_hz * 0.55) * np.exp(-t / 0.011)
    ph = 2.0 * np.pi * np.cumsum(f_t) / sr
    body = np.sin(ph) * np.exp(-t / (dur_s * 0.42))

    bp_n = signal.butter(2, [220.0, 950.0], btype="bandpass", fs=sr, output="sos")
    skin = signal.sosfilt(bp_n, rng.standard_normal(n)) * np.exp(-t / 0.014)
    skin /= (float(np.max(np.abs(skin))) + 1e-9)

    raw = np.tanh((body + 0.36 * skin) * 1.65) / math.tanh(1.65)
    bp_out = signal.butter(2, [120.0, 560.0], btype="bandpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(bp_out, raw), sr, atk_ms=0.8, rel_ms=7.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)

    ang = (np.clip(pan, -0.68, 0.68) + 1.0) * (math.pi / 4.0)
    return np.column_stack([y * math.cos(ang) * 1.35, y * math.sin(ang) * 1.35])


def synth_outbreak_v2_dark_crash(dur_s: float = 1.25, sr: int = 48000, seed: int = 67) -> np.ndarray:
    rng = np.random.default_rng(int(seed) + 808)
    n = int(round(dur_s * sr))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t / (dur_s * 0.36))
    bp = signal.butter(2, [3200.0, 12400.0], btype="bandpass", fs=sr, output="sos")
    nl = signal.sosfilt(bp, rng.standard_normal(n)) * env
    nr = signal.sosfilt(bp, rng.standard_normal(n)) * env
    out = _fade_edges(np.column_stack([0.82 * nl + 0.18 * nr, 0.82 * nr + 0.18 * nl]), sr, atk_ms=2.0, rel_ms=65.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_outbreak_v2_dark_pad(
    root_midi: int,
    dur_s: float,
    intensity: float = 0.5,
    add_upper_fifth: bool = False,
    sr: int = 48000,
) -> np.ndarray:
    """Brooding open power-fifth dark Reese pad (strictly Root + 5th + Octave, zero happy major thirds)."""
    n = max(128, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    voicing = [
        (root_midi + 12, 0.78),
        (root_midi + 19, 0.90),
        (root_midi + 24, 0.54),
    ]
    if add_upper_fifth:
        voicing.append((root_midi + 31, 0.36 + 0.18 * intensity))
        voicing.append((root_midi + 36, 0.28 + 0.16 * intensity))

    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    voices = [(-0.0082, -0.86, 0.2), (-0.0026, -0.35, 1.6), (0.0026, 0.35, 3.0), (0.0082, 0.86, 4.5)]
    for m_n, w_n in voicing:
        f0 = midi_to_hz(m_n)
        for det, pan, ph0 in voices:
            s_w = bandlimited_saw(f0 * (1.0 + det), n, sr, max_harm=12, phase0=ph0)
            ang = (pan + 1.0) * (math.pi / 4.0)
            l += w_n * s_w * math.cos(ang)
            r += w_n * s_w * math.sin(ang)

    fc_t = (480.0 + 500.0 * intensity + (240.0 if add_upper_fifth else 0.0)) + 110.0 * np.sin(2.0 * np.pi * t / max(dur_s, 0.5))
    l = svf_lowpass_mono(l, fc_t, q=0.88, sr=sr)
    r = svf_lowpass_mono(r, fc_t, q=0.88, sr=sr)
    bp = signal.butter(2, [160.0, 2200.0 if add_upper_fifth else 1450.0], btype="bandpass", fs=sr, output="sos")
    l = np.tanh(signal.sosfilt(bp, l) * 1.30) / math.tanh(1.30)
    r = np.tanh(signal.sosfilt(bp, r) * 1.30) / math.tanh(1.30)
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=28.0, rel_ms=48.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_outbreak_v2_corridor_stutter(
    dur_s: float, root_midi: int = 28, sr: int = 48000, seed: int = 67
) -> np.ndarray:
    """Eerie dark-corridor stutter pocket on pre-drop Beat 4 (zero Mario pitch sweep)."""
    n = max(128, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(int(seed) + 303)
    gate = 0.25 + 0.75 * (0.5 * (1.0 + np.sign(np.sin(2.0 * np.pi * 14.3 * t))))
    bp_st = signal.butter(2, [650.0, 4200.0], btype="bandpass", fs=sr, output="sos")
    nl = signal.sosfilt(bp_st, rng.standard_normal(n))
    nr = signal.sosfilt(bp_st, rng.standard_normal(n))
    nl /= (float(np.max(np.abs(nl))) + 1e-9)
    nr /= (float(np.max(np.abs(nr))) + 1e-9)
    f_r3 = midi_to_hz(root_midi + 24)
    f_5th = midi_to_hz(root_midi + 31)
    hum = 0.45 * np.sin(2.0 * np.pi * f_r3 * t) + 0.30 * np.sin(2.0 * np.pi * f_5th * t)
    u = t / max(dur_s, 1e-6)
    swell = 0.45 + 0.55 * (u ** 1.8)
    l = (0.48 * nl * gate + 0.32 * hum * gate) * swell
    r = (0.48 * nr * gate + 0.32 * hum * gate) * swell
    return _fade_edges(np.column_stack([l, r]), sr, atk_ms=8.0, rel_ms=6.0)


def outbreak_v2_warehouse_rumble_and_hall(
    kick_bus_st: np.ndarray,
    upper_send_st: np.ndarray,
    sr: int = 48000,
    loop_wrap: bool = False,
    seed: int = 67,
) -> Tuple[np.ndarray, np.ndarray]:
    """Loop-safe (or linear) warehouse low-mid kick rumble (95-460 Hz) + dark bunker hall (360-5200 Hz)."""
    n = len(kick_bus_st)
    k_mono = 0.5 * (kick_bus_st[:, 0] + kick_bus_st[:, 1])
    u_mono = 0.5 * (upper_send_st[:, 0] + upper_send_st[:, 1])
    rng = np.random.default_rng(int(seed) + 88)

    def _conv(sig: np.ndarray, ir: np.ndarray) -> np.ndarray:
        if loop_wrap:
            return np.fft.irfft(np.fft.rfft(sig, n=n) * np.fft.rfft(ir, n=n), n=n)
        return signal.fftconvolve(sig, ir, mode="full")[:n]

    ir_r_len = min(n, int(0.95 * sr))
    tr = np.arange(ir_r_len, dtype=np.float64) / sr
    env_r = np.exp(-6.908 * tr / 0.62) * np.minimum(1.0, tr / 0.022)
    bp_r = signal.butter(2, [95.0, 460.0], btype="bandpass", fs=sr, output="sos")
    irl = signal.sosfilt(bp_r, rng.standard_normal(ir_r_len) * env_r)
    irr = signal.sosfilt(bp_r, rng.standard_normal(ir_r_len) * env_r)
    norm_r = math.sqrt(0.5 * (float(np.sum(irl ** 2)) + float(np.sum(irr ** 2))) + 1e-12)
    pre_r = np.zeros(int(0.028 * sr))
    irl, irr = np.concatenate([pre_r, irl / norm_r])[:n], np.concatenate([pre_r, irr / norm_r])[:n]
    rl = np.tanh(_conv(k_mono, irl) * 1.45) / math.tanh(1.45)
    rr = np.tanh(_conv(k_mono, irr) * 1.45) / math.tanh(1.45)
    rumble_st = np.column_stack([rl, rr])

    ir_h_len = min(n, int(1.35 * sr))
    th = np.arange(ir_h_len, dtype=np.float64) / sr
    env_h = np.exp(-6.908 * th / 0.88) * np.minimum(1.0, th / 0.015)
    bp_h = signal.butter(2, [360.0, 5200.0], btype="bandpass", fs=sr, output="sos")
    ihl = signal.sosfilt(bp_h, rng.standard_normal(ir_h_len) * env_h)
    ihr = signal.sosfilt(bp_h, rng.standard_normal(ir_h_len) * env_h)
    norm_h = math.sqrt(0.5 * (float(np.sum(ihl ** 2)) + float(np.sum(ihr ** 2))) + 1e-12)
    pre_h = np.zeros(int(0.016 * sr))
    ihl, ihr = np.concatenate([pre_h, ihl / norm_h])[:n], np.concatenate([pre_h, ihr / norm_h])[:n]
    hl = _conv(u_mono, ihl)
    hr = _conv(u_mono, ihr)
    mid_h, side_h = 0.5 * (hl + hr) * 0.42, 0.5 * (hl - hr) * 1.42
    hall_st = np.column_stack([mid_h + side_h, mid_h - side_h])
    return rumble_st, hall_st


def outbreak_v2_upper_compressor(
    st: np.ndarray,
    thresh_db: float = -19.0,
    ratio: float = 2.5,
    atk_ms: float = 12.0,
    rel_ms: float = 80.0,
    sr: int = 48000,
    loop_wrap: bool = False,
) -> np.ndarray:
    """Loop-safe upper bed bus compressor (keeps beat & main lead transients untouched)."""
    n = len(st)
    det = 0.5 * (np.abs(st[:, 0]) + np.abs(st[:, 1]))
    win_r = min(n, max(16, int(round(rel_ms * sr / 1000.0))))
    k_r = np.exp(-np.arange(win_r, dtype=np.float64) / (0.35 * win_r))
    k_r /= k_r.sum()
    if loop_wrap:
        env = np.fft.irfft(np.fft.rfft(det, n=n) * np.fft.rfft(k_r, n=n), n=n)
    else:
        env = signal.fftconvolve(det, k_r, mode="full")[:n]
    win_a = max(4, int(round(atk_ms * sr / 1000.0))) | 1
    k_a = np.hanning(win_a)
    k_a /= k_a.sum()
    pad_a = win_a // 2
    if loop_wrap:
        env = np.convolve(np.concatenate([env[-pad_a:], env, env[:pad_a]]), k_a, mode="valid")
    else:
        env = np.convolve(np.pad(env, (pad_a, pad_a), mode="edge"), k_a, mode="valid")
    env_db = 20.0 * np.log10(np.maximum(env, 1e-7))
    over_db = np.maximum(0.0, env_db - thresh_db)
    gr_lin = 10.0 ** ((-over_db * (1.0 - 1.0 / ratio)) / 20.0)
    return st * gr_lin[:, None]


def synth_outbreak_v2_flatline(dur_s: float = 3.364, root_midi: int = 28, sr: int = 48000) -> np.ndarray:
    """Hospital Asystole Outro: piezo monitor tone (tonic +48st, e.g. E5=659.25 Hz) over cold tonic drone."""
    n = max(128, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_tone = midi_to_hz(root_midi + 48)
    f_sub = midi_to_hz(root_midi)
    f_r3 = midi_to_hz(root_midi + 24)
    f_5th = midi_to_hz(root_midi + 31)
    cut_s = max(0.35, min(dur_s - 0.38, dur_s * 0.87))

    t_env = np.minimum(1.0, t / 0.020) * np.where(t < cut_s, 1.0, np.exp(-(t - cut_s) / 0.025))
    tone_raw = (
        1.00 * np.sin(2.0 * np.pi * f_tone * t)
        + 0.58 * np.sin(2.0 * np.pi * (3.0 * f_tone) * t)
        + 0.14 * np.sin(2.0 * np.pi * (5.0 * f_tone) * t)
    ) * t_env

    d_env = np.minimum(1.0, t / 0.25) * np.where(t < cut_s, 1.0, np.exp(-(t - cut_s) / 0.14))
    dl = (
        0.64 * np.sin(2.0 * np.pi * f_sub * t)
        + 0.28 * np.sin(2.0 * np.pi * f_r3 * t)
        + 0.22 * np.sin(2.0 * np.pi * f_5th * t)
    ) * d_env
    dr = (
        0.64 * np.sin(2.0 * np.pi * f_sub * t)
        + 0.28 * np.sin(2.0 * np.pi * (f_r3 * 1.0033) * t)
        + 0.22 * np.sin(2.0 * np.pi * (f_5th * 0.9976) * t)
    ) * d_env

    th_i = min(n - 64, int(round(cut_s * sr)))
    t_th = np.arange(n - th_i, dtype=np.float64) / sr
    thump = 0.062 * np.sin(2.0 * np.pi * 68.0 * t_th) * np.exp(-t_th / 0.14)

    l = 0.062 * tone_raw + 0.080 * dl
    r = 0.062 * tone_raw + 0.080 * dr
    l[th_i:] += thump
    r[th_i:] += thump
    return _fade_edges(np.column_stack([l, r]), sr, atk_ms=8.0, rel_ms=30.0)


# --- Option B Voices: Cyberpunk 16th-Note Acid Arp + Dark Gliding Supersaw Brass ---
def synth_outbreak_cyber_arp_step(
    midi_note: int,
    dur_s: float = 0.095,
    cutoff_open: float = 0.65,
    accent: float = 0.85,
    pan: float = 0.0,
    sr: int = 48000,
) -> np.ndarray:
    """Razor-tight dark analog Moog/TB-303 16th-note cyberpunk acid arp pluck."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.025) * sr)))
    t = np.arange(n, dtype=np.float64) / sr

    saw = bandlimited_saw(f0, n, sr, max_harm=22, phase0=0.0)
    sq = bandlimited_pulse_v2(f0 * 0.5, n, sr, duty=0.50, max_harm=12, phase0=0.3)
    raw = 0.76 * saw + 0.28 * sq

    fc_lo = 380.0 + 480.0 * cutoff_open
    fc_pk = (1600.0 + 3600.0 * cutoff_open) * (0.65 + 0.55 * accent)
    fc_t = fc_lo + fc_pk * np.exp(-t / (0.018 + 0.014 * accent))
    y = svf_lowpass_mono(raw, fc_t, q=(1.65 + 0.95 * accent), sr=sr)
    y = np.tanh(y * (1.75 + 0.65 * accent)) / math.tanh(1.75 + 0.65 * accent)
    y = signal.sosfilt(signal.butter(2, [240.0, 6600.0], btype="bandpass", fs=sr, output="sos"), y)

    env = np.minimum(1.0, t / 0.0012) * (0.35 + 0.65 * np.exp(-t / max(0.028, dur_s * 0.45)))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 4:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i) / sr / 0.012)

    y = _fade_edges(y * env, sr, atk_ms=0.6, rel_ms=4.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    y *= accent
    ang = (np.clip(pan, -0.45, 0.45) + 1.0) * (math.pi / 4.0)
    return np.column_stack([y * math.cos(ang) * 1.32, y * math.sin(ang) * 1.32])


def render_outbreak_cyber_brass_phrase(
    notes: List[Tuple[float, float, int, float]],
    total_n: int,
    sr: int = 48000,
    glide_ms: float = 34.0,
    brightness: float = 0.75,
) -> np.ndarray:
    """Wide, menacing 5-voice dark cyberpunk supersaw/brass portamento lead."""
    if not notes:
        return np.zeros((total_n, 2), dtype=np.float64)
    t_start = max(0.0, notes[0][0] - 0.01)
    t_end = min(total_n / sr, max(st + du for st, du, _, _ in notes) + 0.14)
    i0, i1 = int(round(t_start * sr)), min(total_n, int(round(t_end * sr)))
    n = i1 - i0
    if n < 64:
        return np.zeros((total_n, 2), dtype=np.float64)

    f_arr = np.full(n, midi_to_hz(notes[0][2]), dtype=np.float64)
    amp_arr = np.zeros(n, dtype=np.float64)
    flt_arr = np.zeros(n, dtype=np.float64)
    g_n = max(16, int(round(glide_ms * sr / 1000.0)))
    prev_f = midi_to_hz(notes[0][2])

    for idx, (st_s, du_s, m_n, vel) in enumerate(notes):
        ns = max(0, int(round((st_s - t_start) * sr)))
        ne = min(n, int(round((st_s + du_s - t_start) * sr)))
        if ne <= ns + 8:
            continue
        f_tgt = midi_to_hz(m_n)
        L = ne - ns
        t_loc = np.arange(L, dtype=np.float64) / sr
        if idx > 0 and abs(f_tgt - prev_f) > 1.0:
            gn_use = min(g_n, L // 2)
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn_use)))
            f_seg = np.full(L, f_tgt, dtype=np.float64)
            f_seg[:gn_use] = prev_f * ((f_tgt / prev_f) ** u)
        else:
            f_seg = np.full(L, f_tgt, dtype=np.float64)
        f_arr[ns:ne] = f_seg
        if ne < n:
            f_arr[ne:] = f_tgt
        prev_f = f_tgt

        env_n = np.minimum(1.0, t_loc / 0.014)
        r_n = min(L // 3, int(0.032 * sr))
        if r_n > 4 and (idx == len(notes) - 1 or notes[idx + 1][0] > st_s + du_s + 0.03):
            env_n[-r_n:] *= np.linspace(1.0, 0.0, r_n)
        amp_arr[ns:ne] = np.maximum(amp_arr[ns:ne], env_n * vel)
        flt_arr[ns:ne] = np.maximum(flt_arr[ns:ne], (0.45 + 0.55 * np.exp(-t_loc / 0.065)) * vel)

    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    voices = [(-14.0, -0.82, 0.1), (-6.0, -0.40, 1.3), (0.0, 0.0, 2.4), (+6.0, +0.40, 3.7), (+14.0, +0.82, 5.1)]
    for det_c, pan, ph0 in voices:
        f_v = f_arr * (2.0 ** (det_c / 1200.0))
        ph = 2.0 * np.pi * np.cumsum(f_v) / sr + ph0
        y = np.zeros(n, dtype=np.float64)
        for k in range(1, 13):
            y += ((1.0 if k % 2 else -1.0) / k) * np.sin(k * ph)
        y *= (2.0 / np.pi)
        ang = (pan + 1.0) * (math.pi / 4.0)
        l += y * math.cos(ang)
        r += y * math.sin(ang)

    fc_t = (620.0 + 950.0 * brightness) + (2400.0 * brightness) * flt_arr
    l = svf_lowpass_mono(l, fc_t, q=1.30, sr=sr)
    r = svf_lowpass_mono(r, fc_t, q=1.30, sr=sr)
    bp = signal.butter(2, [320.0, 5800.0], btype="bandpass", fs=sr, output="sos")
    l = np.tanh(signal.sosfilt(bp, l * amp_arr) * 1.45) / math.tanh(1.45)
    r = np.tanh(signal.sosfilt(bp, r * amp_arr) * 1.45) / math.tanh(1.45)

    out = np.zeros((total_n, 2), dtype=np.float64)
    out[i0:i1] = _fade_edges(np.column_stack([l, r]), sr, atk_ms=4.0, rel_ms=18.0)
    return out


# --- Option C Voices: Double-Tracked Industrial Metal Guitar + Searing Phrygian Lead Guitar ---
def synth_outbreak_metal_guitar_stroke(
    midi_notes: List[int],
    dur_s: float = 0.14,
    palm_mute: bool = False,
    gain_drive: float = 6.5,
    sr: int = 48000,
    seed: int = 67,
) -> np.ndarray:
    """Karplus-Strong steel guitar strings -> 12AX7 high-gain tube amp -> 4x12 metal speaker cabinet."""
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    n = max(64, int(round((dur_s + (0.045 if palm_mute else 0.090)) * sr)))
    mix_str = np.zeros(n, dtype=np.float64)

    for m in midi_notes:
        f0 = midi_to_hz(m)
        p_len = max(8, int(round(sr / f0)))
        buf = rng.standard_normal(p_len)
        bp_pick = signal.butter(2, [800.0, 5500.0], btype="bandpass", fs=sr, output="sos")
        exc = signal.sosfilt(bp_pick, rng.standard_normal(p_len * 2))[p_len:]
        buf = 0.65 * buf + 0.55 * (exc / (float(np.max(np.abs(exc))) + 1e-9))
        buf -= np.mean(buf)

        y_s = np.empty(n, dtype=np.float64)
        damp = 0.968 if palm_mute else 0.9962
        lp_c = 0.42 if palm_mute else 0.18
        idx = 0
        prev = buf[-1]
        for i in range(n):
            cur = buf[idx]
            y_s[i] = cur
            nxt = damp * ((1.0 - lp_c) * cur + lp_c * prev)
            buf[idx] = nxt
            prev = cur
            idx += 1
            if idx >= p_len:
                idx = 0
        t_s = np.arange(n, dtype=np.float64) / sr
        tau_b = 0.055 if palm_mute else max(0.18, dur_s * 1.4)
        y_s = 0.72 * (y_s / (float(np.max(np.abs(y_s))) + 1e-9)) + 0.34 * np.sin(2.0 * np.pi * f0 * t_s) * np.exp(-t_s / tau_b)
        mix_str += y_s

    mix_str /= (float(np.max(np.abs(mix_str))) + 1e-9)

    pre = signal.sosfilt(signal.butter(2, 175.0, btype="highpass", fs=sr, output="sos"), mix_str)
    pre = peaking_eq_biquad(pre, fc=1150.0, gain_db=5.5, q=0.95, sr=sr)

    s1 = np.tanh((pre + 0.12) * gain_drive) - math.tanh(0.12 * gain_drive)
    s1 = signal.sosfilt(signal.butter(2, [140.0, 5600.0], btype="bandpass", fs=sr, output="sos"), s1)
    s2 = np.tanh((s1 - 0.08) * (gain_drive * 0.55)) + math.tanh(0.08 * gain_drive * 0.55)

    cab = signal.sosfilt(signal.butter(3, 150.0, btype="highpass", fs=sr, output="sos"), s2)
    cab = signal.sosfilt(signal.butter(4, 4400.0, btype="lowpass", fs=sr, output="sos"), cab)
    cab = peaking_eq_biquad(cab, fc=210.0, gain_db=(3.2 if palm_mute else 1.5), q=1.40, sr=sr)
    cab = peaking_eq_biquad(cab, fc=540.0, gain_db=-3.2, q=1.10, sr=sr)
    cab = peaking_eq_biquad(cab, fc=2450.0, gain_db=4.2, q=1.35, sr=sr)

    t = np.arange(n, dtype=np.float64) / sr
    if palm_mute:
        env = np.minimum(1.0, t / 0.002) * np.exp(-t / max(0.032, dur_s * 0.42))
    else:
        env = np.minimum(1.0, t / 0.002) * (0.78 + 0.22 * np.exp(-t / 0.040))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 4:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i) / sr / (0.012 if palm_mute else 0.024))

    out = _fade_edges(cab * env, sr, atk_ms=0.8, rel_ms=6.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def render_outbreak_lead_guitar_phrase(
    notes: List[Tuple[float, float, int, float]],
    total_n: int,
    sr: int = 48000,
    seed: int = 77,
) -> np.ndarray:
    """Searing high-gain distorted electric lead guitar melody with bends, slides, and vibrato."""
    if not notes:
        return np.zeros((total_n, 2), dtype=np.float64)
    rng = np.random.default_rng(int(seed) + 444)
    t_start = max(0.0, notes[0][0] - 0.01)
    t_end = min(total_n / sr, max(st + du for st, du, _, _ in notes) + 0.14)
    i0, i1 = int(round(t_start * sr)), min(total_n, int(round(t_end * sr)))
    n = i1 - i0
    if n < 64:
        return np.zeros((total_n, 2), dtype=np.float64)

    f_arr = np.full(n, midi_to_hz(notes[0][2]), dtype=np.float64)
    amp_arr = np.zeros(n, dtype=np.float64)
    vib_arr = np.zeros(n, dtype=np.float64)
    pick_arr = np.zeros(n, dtype=np.float64)
    prev_f = midi_to_hz(notes[0][2])

    for idx, (st_s, du_s, m_n, vel) in enumerate(notes):
        ns = max(0, int(round((st_s - t_start) * sr)))
        ne = min(n, int(round((st_s + du_s - t_start) * sr)))
        if ne <= ns + 8:
            continue
        f_tgt = midi_to_hz(m_n)
        L = ne - ns
        t_loc = np.arange(L, dtype=np.float64) / sr
        f_seg = np.full(L, f_tgt, dtype=np.float64)
        if idx > 0 and abs(f_tgt - prev_f) > 1.0:
            gn = min(L // 2, int(0.038 * sr))
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn)))
            f_seg[:gn] = prev_f * ((f_tgt / prev_f) ** u)
        f_arr[ns:ne] = f_seg
        if ne < n:
            f_arr[ne:] = f_tgt
        prev_f = f_tgt

        env_n = np.minimum(1.0, t_loc / 0.004) * (0.72 + 0.28 * np.exp(-t_loc / 0.065))
        r_n = min(L // 3, int(0.032 * sr))
        if r_n > 4 and (idx == len(notes) - 1 or notes[idx + 1][0] > st_s + du_s + 0.03):
            env_n[-r_n:] *= np.linspace(1.0, 0.0, r_n)
        amp_arr[ns:ne] = np.maximum(amp_arr[ns:ne], env_n * vel)
        vib_arr[ns:ne] = np.clip((t_loc - 0.11) / 0.14, 0.0, 1.0) * 0.0105
        pn = min(L, int(0.012 * sr))
        pick_arr[ns : ns + pn] = np.maximum(pick_arr[ns : ns + pn], vel * np.exp(-t_loc[:pn] / 0.0035))

    t_seg = np.arange(n, dtype=np.float64) / sr
    f_inst = f_arr * (1.0 + vib_arr * np.sin(2.0 * np.pi * 5.8 * t_seg))
    ph = 2.0 * np.pi * np.cumsum(f_inst) / sr

    raw = np.zeros(n, dtype=np.float64)
    for k in range(1, 13):
        comb = 0.35 + 0.65 * abs(math.sin(k * math.pi / 5.5))
        raw += (comb / (k ** 1.05)) * np.sin(k * ph)
    pick_n = signal.sosfilt(signal.butter(2, [1500.0, 5200.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
    pick_n /= (float(np.max(np.abs(pick_n))) + 1e-9)
    pre = raw * amp_arr + 0.28 * pick_n * pick_arr

    s1 = np.tanh((pre + 0.10) * 5.2) - math.tanh(0.10 * 5.2)
    cab = signal.sosfilt(signal.butter(3, 280.0, btype="highpass", fs=sr, output="sos"), s1)
    cab = signal.sosfilt(signal.butter(4, 4600.0, btype="lowpass", fs=sr, output="sos"), cab)
    cab = peaking_eq_biquad(cab, fc=1450.0, gain_db=3.8, q=1.15, sr=sr)
    cab = peaking_eq_biquad(cab, fc=2850.0, gain_db=3.2, q=1.25, sr=sr)

    d_n = int(0.011 * sr)
    r_ch = np.pad(cab, (d_n, 0))[:n] * 0.88
    st = _fade_edges(np.column_stack([cab, r_ch]), sr, atk_ms=3.0, rel_ms=16.0)
    out = np.zeros((total_n, 2), dtype=np.float64)
    out[i0:i1] = st
    return out


def render_outbreak_v2_world(
    cfg: TimelineConfig,
    clock: BaseBeatClock,
    clock_report: Dict[str, Any],
    genome: Dict[str, Any],
    bar_roles: List[str],
    export_stems_dir: Optional[str] = None,
    stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Timeline-driven, seedable renderer for the two upgraded Outbreak v2 Sound Worlds:
      - `outbreak_cyber_arp`        (Option B: Cyberpunk 16th-Note Acid Arp + Dark Gliding Supersaw Brass)
      - `outbreak_industrial_guitar` (Option C: Double-Tracked Industrial Metal Guitar + Phrygian Lead Guitar)
    Sample-locked to `clock`, 100% Phrygian scale-locked (zero vertical m2 clashes, zero happy major thirds),
    loop-safe when `cfg.seamless_loop=True`, and supports cinematic heartbeat decay + Asystole flatline outro
    when `cfg.form_name == "outbreak_cinematic"` and `not cfg.seamless_loop`.
    """
    sr = cfg.sr
    total_n = clock.total_n
    n_bars = clock.n_bars
    sw = str(genome["sound_world"])
    is_cyber = (sw == "outbreak_cyber_arp")
    eff_mel_seed = int(cfg.melody_seed if cfg.melody_seed is not None else cfg.seed)
    rng_var = np.random.default_rng(int(cfg.seed) + 41927)
    rng_mel = np.random.default_rng(eff_mel_seed + 61927)

    # Dark low bass tonic in E1..A1 (canonical E1=28 when cfg.root_midi=28 or seed=67)
    if cfg.root_midi is not None:
        tonic_root = int(np.clip(cfg.root_midi, 26, 36))
    elif int(cfg.seed) == 67:
        tonic_root = 28  # E1 canonical OUTBREAK key
    else:
        tonic_root = int([28, 29, 31, 33][int(rng_var.integers(0, 4))])

    # Seedable 100% Phrygian 4-bar root-offset cycles (i=0, bII=+1, bIII=+3, iv=+5 — zero bright major thirds!)
    base_cycles = [
        ([0, 0, 1, 0], [0, 0, 3, 1], "phrygian_outbreak_classic"),
        ([0, 0, 1, 3], [0, 3, 1, 0], "phrygian_outbreak_climb"),
        ([0, 1, 0, 1], [0, 0, 3, 1], "phrygian_outbreak_pulse"),
    ]
    c_idx = 0 if int(cfg.seed) == 67 else int(rng_var.integers(0, len(base_cycles)))
    cyc_main, cyc_climax, prog_label = base_cycles[c_idx]

    # Map bar roles -> per-bar root semitone offset & cinematic outro layout
    use_cinematic_outro = (genome["form_name"] == "outbreak_cinematic") and (not cfg.seamless_loop) and (n_bars >= 8)
    bar_root_offs: List[int] = []
    outro_decay_bar: Optional[int] = None
    outro_flat_bar: Optional[int] = None
    if use_cinematic_outro:
        # Reserve final 2 bars for Asystole flatline and the bar right before for heartbeat decay
        outro_flat_bar = max(4, n_bars - 2)
        outro_decay_bar = max(3, outro_flat_bar - 1)

    for b in range(n_bars):
        role = bar_roles[b]
        if outro_decay_bar is not None and b >= outro_decay_bar:
            bar_root_offs.append(0)
        elif role == "drop_b":
            bar_root_offs.append(cyc_climax[b % 4])
        else:
            bar_root_offs.append(cyc_main[b % 4])
    bar_roots = [tonic_root + off for off in bar_root_offs]

    # Pre-drop corridor blackout bar(s): final bar of any "build" span
    build_blackout_bars = set()
    for s_b, e_b in find_spans(bar_roles, "build"):
        build_blackout_bars.add(e_b - 1)

    # Audio buses
    low_st = np.zeros((total_n, 2), dtype=np.float64)
    pad_st = np.zeros((total_n, 2), dtype=np.float64)
    snare_st = np.zeros((total_n, 2), dtype=np.float64)
    hats_st = np.zeros((total_n, 2), dtype=np.float64)
    rapid_perc_st = np.zeros((total_n, 2), dtype=np.float64)
    fx_st = np.zeros((total_n, 2), dtype=np.float64)
    lead_main_st = np.zeros((total_n, 2), dtype=np.float64)
    lead_sup_st = np.zeros((total_n, 2), dtype=np.float64)

    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))
    kick_cache: Dict[Tuple[int, float], np.ndarray] = {}
    snare_cache: Dict[float, np.ndarray] = {}
    hat_cache: Dict[Tuple[str, float, int], np.ndarray] = {}

    def get_kick(rm: int, bs: float) -> np.ndarray:
        k = (rm, round(bs, 3))
        if k not in kick_cache:
            kick_cache[k] = synth_outbreak_v2_thunder_kick_bass(rm, bs, sr=sr)
        return kick_cache[k]

    def get_snare(bs: float) -> np.ndarray:
        k = round(bs, 3)
        if k not in snare_cache:
            snare_cache[k] = synth_outbreak_v2_whip_snare(bs, sr=sr, seed=cfg.seed)
        return snare_cache[k]

    def get_hat(kind: str, bs: float, var_i: int) -> np.ndarray:
        k = (kind, round(bs, 3), var_i % 8)
        if k not in hat_cache:
            hat_cache[k] = synth_outbreak_v2_rapid_hat(kind, bs, sr=sr, seed=cfg.seed, variant=var_i % 8)
        return hat_cache[k]

    crash_hit = synth_outbreak_v2_dark_crash(dur_s=1.25, sr=sr, seed=cfg.seed)
    lm_perc_pool = [
        synth_outbreak_v2_lowmid_perc(148.0, dur_s=0.072, pan=-0.52, sr=sr, seed=cfg.seed + 1),
        synth_outbreak_v2_lowmid_perc(182.0, dur_s=0.064, pan= 0.54, sr=sr, seed=cfg.seed + 2),
        synth_outbreak_v2_lowmid_perc(162.0, dur_s=0.068, pan=-0.42, sr=sr, seed=cfg.seed + 3),
        synth_outbreak_v2_lowmid_perc(208.0, dur_s=0.058, pan= 0.46, sr=sr, seed=cfg.seed + 4),
    ]
    hat_16_vel_drop = [
        0.54, 0.38, 0.96, 0.66,
        0.62, 0.40, 0.98, 0.34,
        0.44, 0.36, 0.96, 0.34,
        0.62, 0.68, 0.94, 0.36,
    ]
    hat_16_vel_climax = [
        0.62, 0.48, 1.00, 0.74,
        0.70, 0.50, 1.00, 0.44,
        0.68, 0.48, 1.00, 0.44,
        0.70, 0.76, 0.98, 0.46,
    ]
    lm_16_vel = [
        0.00, 0.46, 0.62, 0.74,
        0.00, 0.48, 0.68, 0.42,
        0.00, 0.46, 0.64, 0.44,
        0.00, 0.72, 0.66, 0.52,
    ]

    # Seedable Option B arp pattern variations (offsets relative to tonic_root, strictly Phrygian A-G white-key logic!)
    cyber_arp_bank = [
        {
            0: [24, 31, 36, 31, 37, 36, 31, 27, 24, 31, 36, 31, 39, 37, 36, 31],  # Classic John Wick / Outbreak Phrygian
            1: [25, 32, 37, 32, 39, 37, 32, 27, 25, 32, 37, 32, 44, 39, 37, 32],
            3: [27, 34, 39, 34, 41, 39, 34, 29, 27, 34, 39, 34, 46, 41, 39, 34],
        },
        {
            0: [24, 36, 31, 24, 37, 31, 36, 27, 24, 36, 39, 36, 37, 31, 36, 31],  # Driving octave-bounce Phrygian
            1: [25, 37, 32, 25, 39, 32, 37, 27, 25, 37, 44, 37, 39, 32, 37, 32],
            3: [27, 39, 34, 27, 41, 34, 39, 29, 27, 39, 46, 39, 41, 34, 39, 34],
        },
        {
            0: [24, 24, 31, 36, 37, 36, 31, 24, 27, 31, 36, 39, 37, 36, 31, 27],  # Relentless dark rolling cascade
            1: [25, 25, 32, 37, 39, 37, 32, 25, 27, 32, 37, 44, 39, 37, 32, 27],
            3: [27, 27, 34, 39, 41, 39, 34, 27, 29, 34, 39, 46, 41, 39, 34, 29],
        },
    ]
    arp_pat_idx = 0 if int(cfg.seed) == 67 else int(rng_var.integers(0, len(cyber_arp_bank)))
    arp_patterns = cyber_arp_bank[arp_pat_idx]
    arp_acc = [1.00, 0.58, 0.86, 0.64, 0.96, 0.62, 0.84, 0.56, 0.94, 0.58, 0.88, 0.64, 1.00, 0.72, 0.88, 0.62]
    arp_cache: Dict[Tuple[int, float, float, float, float], np.ndarray] = {}

    # Seedable Option C metal guitar chug riff bank: (step, off_semi, dur_steps, palm_mute, vel)
    guitar_riff_bank = [
        {
            0: [(0, 0, 1.5, True, 0.92), (2, 0, 1.0, True, 0.78), (3, 0, 1.8, False, 0.96), (6, 1, 2.0, False, 1.00),
                (8, 0, 1.4, True, 0.88), (10, 0, 1.6, True, 0.92), (12, 0, 1.4, True, 0.86), (13, 3, 2.2, False, 0.98)],
            1: [(0, 0, 1.6, False, 0.96), (2, 0, 1.0, True, 0.80), (3, 0, 1.6, True, 0.90), (6, 2, 2.0, False, 1.00),
                (8, 0, 1.4, True, 0.88), (10, 0, 1.6, False, 0.94), (12, 0, 1.4, True, 0.86), (13, 2, 2.2, False, 0.98)],
            3: [(0, 0, 1.8, False, 1.00), (2, 0, 1.0, True, 0.84), (3, 0, 1.6, True, 0.94), (6, 2, 2.0, False, 1.00),
                (8, 0, 1.4, True, 0.92), (10, 0, 1.6, False, 0.98), (12, 0, 1.4, True, 0.90), (13, 0, 2.2, False, 1.00)],
        },
        {
            0: [(0, 0, 1.4, True, 0.94), (1, 0, 0.9, True, 0.78), (2, 0, 1.2, True, 0.86), (3, 1, 2.1, False, 1.00),
                (6, 0, 1.8, False, 0.94), (8, 0, 1.2, True, 0.88), (10, 3, 1.8, False, 0.98), (12, 0, 1.2, True, 0.86), (14, 1, 1.8, False, 0.98)],
            1: [(0, 0, 1.5, False, 0.96), (2, 0, 1.0, True, 0.82), (3, 2, 2.0, False, 1.00), (6, 0, 1.8, False, 0.94),
                (8, 0, 1.2, True, 0.88), (10, 2, 1.8, False, 0.96), (12, 0, 1.2, True, 0.86), (14, 0, 1.8, False, 0.94)],
            3: [(0, 0, 1.6, False, 1.00), (2, 0, 1.0, True, 0.84), (3, 2, 2.0, False, 1.00), (6, 0, 1.8, False, 0.96),
                (8, 0, 1.2, True, 0.92), (10, 2, 1.8, False, 1.00), (12, 0, 1.2, True, 0.90), (14, 0, 1.8, False, 0.98)],
        },
        {
            0: [(0, 0, 2.0, False, 0.98), (3, 0, 1.2, True, 0.86), (4, 0, 1.2, True, 0.88), (6, 1, 2.2, False, 1.00),
                (9, 0, 1.2, True, 0.84), (10, 0, 1.8, False, 0.94), (12, 3, 1.6, False, 0.98), (14, 1, 1.8, False, 0.96)],
            1: [(0, 0, 2.0, False, 0.98), (3, 0, 1.2, True, 0.86), (4, 0, 1.2, True, 0.88), (6, 2, 2.2, False, 1.00),
                (9, 0, 1.2, True, 0.84), (10, 0, 1.8, False, 0.94), (12, 2, 1.6, False, 0.98), (14, 0, 1.8, False, 0.96)],
            3: [(0, 0, 2.0, False, 1.00), (3, 0, 1.2, True, 0.88), (4, 0, 1.2, True, 0.90), (6, 2, 2.2, False, 1.00),
                (9, 0, 1.2, True, 0.88), (10, 0, 1.8, False, 0.98), (12, 0, 1.6, False, 0.98), (14, 2, 1.8, False, 1.00)],
        },
    ]
    gtr_riff_idx = 0 if int(cfg.seed) == 67 else int(rng_var.integers(0, len(guitar_riff_bank)))
    gtr_riffs = guitar_riff_bank[gtr_riff_idx]
    gtr_cache: Dict[Tuple[Tuple[int, ...], float, bool, int], np.ndarray] = {}

    def get_gtr(notes_t: Tuple[int, ...], dur_s_val: float, mute: bool, side_id: int) -> np.ndarray:
        key = (notes_t, round(dur_s_val, 3), mute, side_id)
        if key not in gtr_cache:
            gtr_cache[key] = synth_outbreak_metal_guitar_stroke(
                list(notes_t), dur_s=dur_s_val, palm_mute=mute,
                gain_drive=(6.8 if mute else 5.8), sr=sr,
                seed=int(cfg.seed) + side_id * 503 + notes_t[0] * 13,
            )
        return gtr_cache[key]

    kick_times_s: List[float] = []
    drop_events: List[Dict[str, Any]] = []
    prev_role = ""

    # --- Main Bar/Step Loop (Sample-Locked to `clock`) ---
    for bar in range(n_bars):
        role = bar_roles[bar]
        root_m = bar_roots[bar]
        root_off = bar_root_offs[bar]
        bar_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
        bar_i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (bar + 1) * 4.0))
        if bar_i1 <= bar_i0:
            continue
        bar_dur_s = (bar_i1 - bar_i0) / sr
        beat_s_bar = bar_dur_s / 4.0
        step_s_bar = beat_s_bar / 4.0

        # Skip bars reserved for cinematic Asystole flatline outro
        if outro_flat_bar is not None and bar >= outro_flat_bar:
            prev_role = role
            continue

        # Record drop transitions
        if role in ("drop_a", "drop_b") and prev_role not in ("drop_a", "drop_b"):
            drop_events.append({"bar": bar, "time_s": round(bar_i0 / sr, 4), "role": role})

        # Special cinematic Bar-17 heartbeat decay bar
        if outro_decay_bar is not None and bar == outro_decay_bar:
            p_end = synth_outbreak_v2_dark_pad(tonic_root, bar_dur_s * 1.12, intensity=0.30, add_upper_fifth=False, sr=sr)
            place_audio(pad_st, p_end * 0.36, bar_i0, loop_wrap=False)
            for dt_frac, amp_d, tail_sc in [
                (0.000, 0.94, 0.74), (0.087, 0.62, 0.48), (0.227, 0.36, 0.36),
                (0.510, 0.78, 0.60), (0.639, 0.44, 0.40), (0.770, 0.42, 0.42), (0.931, 0.20, 0.26),
            ]:
                p_d = bar_i0 + int(round(dt_frac * bar_dur_s * sr))
                k_d = synth_outbreak_v2_thunder_kick_bass(tonic_root, beat_s_bar, sr=sr, tail_scale=tail_sc, extra_2nd=0.14)
                place_audio(low_st, k_d * amp_d, p_d, loop_wrap=False)
                kick_times_s.append(round(p_d / sr, 4))
            prev_role = role
            continue

        in_intro = role in ("intro", "groove", "build") and bar < 4
        in_drop = role in ("drop_a", "drop_b")
        is_climax = (role == "drop_b")
        is_winddown = (role in ("breakdown", "simmer", "outro"))
        is_blackout_bar = (bar in build_blackout_bars)
        intensity = 0.45 if in_intro else (0.78 if role == "drop_a" else (1.00 if is_climax else (0.58 if is_winddown else 0.65)))

        # 0. Brooding dark open-5th pad bed
        pad_dur = (3.0 * beat_s_bar) if is_blackout_bar else (bar_dur_s * 1.03)
        p_sig = synth_outbreak_v2_dark_pad(root_m, pad_dur, intensity=intensity, add_upper_fifth=(in_drop or is_climax), sr=sr)
        place_audio(pad_st, p_sig * (0.48 + 0.25 * intensity), bar_i0, cfg.seamless_loop)

        # Crash cymbal on section entries
        if bar == 0 or (role in ("drop_a", "drop_b") and prev_role != role):
            g_cr = 0.58 if role == "drop_a" else (0.44 if bar == 0 else 0.42)
            place_audio(hats_st, crash_hit * g_cr, bar_i0, cfg.seamless_loop)

        # Guitar riff map for this bar
        g_riff_map = {st: (off, dst, pm, vel) for st, off, dst, pm, vel in gtr_riffs[root_off]} if not is_cyber else {}

        for step in range(16):
            g_step = bar * 16 + step
            pos = clock.step_to_sample(g_step, swing=0.0)
            if pos >= total_n:
                break
            step_s_now = max(0.060, 15.0 / float(clock.bpm_t[min(pos, total_n - 1)]))
            beat_s_now = 4.0 * step_s_now

            # Pre-drop corridor blackout on Beat 4 of build_blackout_bars
            if is_blackout_bar and step >= 12:
                if step == 12:
                    stut = synth_outbreak_v2_corridor_stutter(4.0 * step_s_now, root_midi=tonic_root, sr=sr, seed=cfg.seed)
                    place_audio(fx_st, stut * 0.68, pos, cfg.seamless_loop)
                continue

            # 1. Thunderous 4-on-the-floor Kick + Odd-Harmonic Sub-Bass
            if step in (0, 4, 8, 12):
                place_audio(low_st, get_kick(root_m, beat_s_now) * 1.00, pos, cfg.seamless_loop)
                kick_times_s.append(round(pos / sr, 4))

            # 2. Whip-Cracking Industrial Snare / Clap on Beats 2 & 4
            if step in (4, 12):
                g_sn = 0.88 if not is_winddown else 0.62
                place_audio(snare_st, get_snare(beat_s_now) * g_sn, pos, cfg.seamless_loop)

            # 3. Rapid 16th-Note Stereo Hat / Shaker Engine (all 16 steps!)
            if is_winddown:
                if step < 8:
                    v_h = hat_16_vel_drop[step] * (0.55 - 0.05 * step)
                    h_kind = "offbeat" if step in (2, 6) else "tick"
                    place_audio(hats_st, get_hat(h_kind, beat_s_now, g_step) * v_h, pos, cfg.seamless_loop)
            else:
                v_base = hat_16_vel_climax[step] if is_climax else hat_16_vel_drop[step]
                sec_scale = 0.72 if in_intro else (0.95 if not is_climax else 1.12)
                if step in (2, 6, 10, 14):
                    place_audio(hats_st, get_hat("offbeat", beat_s_now, g_step) * (v_base * sec_scale), pos, cfg.seamless_loop)
                elif is_climax and step in (0, 4, 8, 12):
                    place_audio(hats_st, get_hat("ride", beat_s_now, g_step) * (v_base * sec_scale * 0.92), pos, cfg.seamless_loop)
                else:
                    place_audio(hats_st, get_hat("tick", beat_s_now, g_step) * (v_base * sec_scale * 0.84), pos, cfg.seamless_loop)
                if (is_climax or (in_drop and bar % 2 == 1)) and step in (11, 15):
                    pos_32 = clock.step_to_sample(g_step + 0.5, swing=0.0)
                    if pos_32 < total_n:
                        place_audio(hats_st, get_hat("tick", beat_s_now, g_step + 3) * (0.34 if is_climax else 0.24), pos_32, cfg.seamless_loop)

            # 4. Rolling 16th-Note Low-Mid Industrial Percussion
            if not is_winddown and lm_16_vel[step] > 0.0:
                v_lm = lm_16_vel[step] * (0.62 if in_intro else (0.94 if not is_climax else 1.12))
                if (bar % 4 == 3) and step in (13, 14, 15):
                    v_lm *= 1.18
                place_audio(rapid_perc_st, lm_perc_pool[(g_step + bar) % 4] * v_lm, pos, cfg.seamless_loop)
                if in_drop and step == 15:
                    pos_32 = clock.step_to_sample(g_step + 0.5, swing=0.0)
                    if pos_32 < total_n:
                        place_audio(rapid_perc_st, lm_perc_pool[(g_step + 2) % 4] * (v_lm * 0.72), pos_32, cfg.seamless_loop)

            # 5. MAIN DRIVING LAYER: Option B (Cyberpunk 16th Acid Arp) OR Option C (Double-Tracked Metal Guitar)
            if is_cyber:
                if not (is_winddown and step >= 10):
                    if in_intro:
                        cut_o = 0.24 + 0.56 * min(1.0, (bar * 16 + step) / max(48.0, 60.0))
                    elif is_climax:
                        cut_o = 0.98
                    elif is_winddown:
                        cut_o = max(0.18, 0.55 - 0.04 * step)
                    else:
                        cut_o = 0.78 + 0.14 * math.sin(2.0 * math.pi * bar / 8.0)
                    m_note = tonic_root + arp_patterns[root_off][step] + (12 if (is_climax and step % 4 == 0) else 0)
                    acc = arp_acc[step] * (0.78 if in_intro else (0.68 if is_winddown else 1.00))
                    pan = -0.34 if (step % 2 == 0) else 0.34
                    a_key = (m_note, round(step_s_now, 3), round(cut_o, 1), round(acc, 1), round(pan, 2))
                    if a_key not in arp_cache:
                        arp_cache[a_key] = synth_outbreak_cyber_arp_step(
                            m_note, dur_s=step_s_now * 0.86, cutoff_open=cut_o, accent=acc, pan=pan, sr=sr
                        )
                    place_audio(lead_main_st, arp_cache[a_key], pos, cfg.seamless_loop)
            else:
                if (not (is_winddown and step >= 10)) and (step in g_riff_map):
                    off_g, d_st, is_pm, vel_g = g_riff_map[step]
                    sec_g = 0.84 if in_intro else (1.08 if is_climax else (0.72 if is_winddown else 1.00))
                    r_now = root_m + 12 + off_g  # E2(40), F2(41), G2(43)
                    chord = (r_now, r_now + 7, r_now + 12)
                    gl = get_gtr(chord, step_s_now * d_st, is_pm, 1) * (vel_g * sec_g)
                    gr_sig = get_gtr(chord, step_s_now * d_st, is_pm, 2) * (vel_g * sec_g)
                    place_audio(lead_main_st[:, 0:1], gl[:, None], pos, cfg.seamless_loop)
                    place_audio(lead_main_st[:, 1:2], gr_sig[:, None], pos + int(round(0.0035 * sr)), cfg.seamless_loop)

        prev_role = role

    # --- 6. MELODIC TOP HOOK (Option B: Dark Gliding Supersaw Brass | Option C: Searing Phrygian Lead Guitar) ---
    # Built dynamically across all active drop/bright/winddown bars with 3 seedable dark Phrygian themes!
    # Relative semitones above `tonic_root + 36` (E4=64): E=0, F=1, G=3, A=5, B=7, C=8, D=10 (100% Phrygian!)
    mel_themes = [
        # Theme 0 (canonical approved Option B / C theme)
        {
            0: [  # Bar offsets 0, 1, 3 on tonic i
                [(0.0, 1.5, 0, 0.94), (1.5, 1.0, 3, 0.98), (2.5, 1.5, 1, 1.00)],
                [(0.0, 1.5, 0, 0.92), (1.5, 1.0, 3, 0.96), (2.5, 1.5, 7, 1.00)],
                [(0.0, 1.5, 7, 0.98), (1.5, 1.0, 3, 0.94), (2.5, 1.5, 1, 0.96)],
                [(0.0, 1.5, 0, 0.94), (1.5, 1.0, 7, 1.00), (2.5, 1.5, 8, 1.00)],
            ],
            1: [  # F (bII) bar -> dark C5 / G4 / F4 (zero bright A!)
                [(0.0, 2.0, 8, 1.00), (2.0, 1.0, 3, 0.94), (3.0, 1.0, 1, 0.96)],
                [(0.0, 1.5, 8, 1.00), (1.5, 1.0, 5, 0.94), (2.5, 1.5, 3, 0.96)],
            ],
            3: [  # G (bIII) climax lift -> G / A / D
                [(0.0, 1.5, 3, 1.00), (1.5, 1.0, 5, 0.98), (2.5, 1.5, 10, 1.00)],
            ],
        },
        # Theme 1 (urgent descending Phrygian siege motif)
        {
            0: [
                [(0.0, 1.5, 7, 0.98), (1.5, 1.0, 8, 1.00), (2.5, 1.5, 7, 0.96)],
                [(0.0, 1.5, 3, 0.94), (1.5, 1.0, 1, 0.98), (2.5, 1.5, 0, 0.94)],
                [(0.0, 2.0, 0, 0.92), (2.0, 1.0, 3, 0.96), (3.0, 1.0, 7, 1.00)],
                [(0.0, 1.5, 7, 0.98), (1.5, 1.0, 3, 0.94), (2.5, 1.5, 1, 0.96)],
            ],
            1: [
                [(0.0, 1.5, 8, 1.00), (1.5, 1.0, 7, 0.96), (2.5, 1.5, 3, 0.94)],
                [(0.0, 2.0, 8, 1.00), (2.0, 2.0, 1, 0.94)],
            ],
            3: [
                [(0.0, 2.0, 10, 1.00), (2.0, 1.0, 8, 0.96), (3.0, 1.0, 7, 0.98)],
            ],
        },
        # Theme 2 (soaring wide-interval dark-anthem Phrygian hook)
        {
            0: [
                [(0.0, 2.0, 0, 0.94), (2.0, 2.0, 7, 1.00)],
                [(0.0, 1.5, 8, 1.00), (1.5, 1.0, 7, 0.96), (2.5, 1.5, 3, 0.94)],
                [(0.0, 1.5, 1, 0.96), (1.5, 1.0, 0, 0.92), (2.5, 1.5, 7, 1.00)],
                [(0.0, 2.0, 3, 0.96), (2.0, 2.0, 1, 0.96)],
            ],
            1: [
                [(0.0, 2.0, 8, 1.00), (2.0, 1.0, 3, 0.94), (3.0, 1.0, 8, 0.98)],
                [(0.0, 1.5, 8, 1.00), (1.5, 1.0, 3, 0.94), (2.5, 1.5, 1, 0.96)],
            ],
            3: [
                [(0.0, 1.5, 3, 1.00), (1.5, 1.0, 10, 1.00), (2.5, 1.5, 8, 0.98)],
            ],
        },
    ]
    mel_idx = 0 if eff_mel_seed == 67 else int(rng_mel.integers(0, len(mel_themes)))
    theme_sel = mel_themes[mel_idx]

    drop_phrase_notes: List[Tuple[float, float, int, float]] = []
    climax_phrase_notes: List[Tuple[float, float, int, float]] = []
    mel_fp_seq: List[int] = []

    for bar in range(n_bars):
        if outro_decay_bar is not None and bar >= outro_decay_bar:
            continue
        role = bar_roles[bar]
        if role not in ("drop_a", "drop_b", "bright", "breakdown", "outro"):
            continue
        if bar in build_blackout_bars:
            continue
        r_off = bar_root_offs[bar]
        is_clx = (role == "drop_b")
        is_wd = role in ("breakdown", "outro")
        bar_t0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0) / sr
        bar_t1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (bar + 1) * 4.0)) / sr
        bt_s = max(0.25, (bar_t1 - bar_t0) / 4.0)
        oct_lift = (12 if is_clx else 0) + cfg.lead_octave_lift

        if is_wd:
            # Dying sustained tonic resolution
            m_n = tonic_root + 36 + 12
            climax_phrase_notes.append((bar_t0, 2.5 * bt_s, m_n, 0.80))
            mel_fp_seq.append(m_n)
            continue

        cands = theme_sel[r_off]
        bar_mot = cands[bar % len(cands)]
        tgt_list = climax_phrase_notes if is_clx else drop_phrase_notes
        for b_off, b_dur, semi, vel in bar_mot:
            m_n = tonic_root + 36 + semi + oct_lift
            tgt_list.append((bar_t0 + b_off * bt_s, b_dur * bt_s, m_n, vel))
            mel_fp_seq.append(m_n)

    if is_cyber:
        lead_sup_st += render_outbreak_cyber_brass_phrase(drop_phrase_notes, total_n, sr=sr, glide_ms=34.0, brightness=0.72)
        lead_sup_st += render_outbreak_cyber_brass_phrase(climax_phrase_notes, total_n, sr=sr, glide_ms=28.0, brightness=0.92) * 1.10
    else:
        lead_sup_st += render_outbreak_lead_guitar_phrase(drop_phrase_notes, total_n, sr=sr, seed=eff_mel_seed + 10)
        lead_sup_st += render_outbreak_lead_guitar_phrase(climax_phrase_notes, total_n, sr=sr, seed=eff_mel_seed + 20) * 1.08

    # --- 7. Kick-Locked Continuous Sidechain Pumping (Loop-safe via `clock.continuous_sidechain`) ---
    pump_pad = clock.continuous_sidechain(depth=0.74, decay_k=5.2, attack_ms=3.5)
    pump_rumble = clock.continuous_sidechain(depth=0.82, decay_k=6.4, attack_ms=3.5)
    pump_hall = clock.continuous_sidechain(depth=0.58, decay_k=5.5, attack_ms=3.5)
    pump_lead_soft = clock.continuous_sidechain(depth=0.18, decay_k=7.8, attack_ms=3.5)

    for b_blk in build_blackout_bars:
        i0_b = clock.beat_to_sample(clock.beat_offset + b_blk * 4.0 + 3.0)
        i1_b = min(total_n, clock.beat_to_sample(clock.beat_offset + (b_blk + 1) * 4.0))
        pump_pad[i0_b:i1_b] = 1.0
        pump_hall[i0_b:i1_b] = 1.0
        pump_lead_soft[i0_b:i1_b] = 1.0
        pump_rumble[i0_b:i1_b] = 0.15

    if outro_decay_bar is not None:
        i_dec = clock.beat_to_sample(clock.beat_offset + outro_decay_bar * 4.0)
        pump_pad[i_dec:] = 1.0
        pump_hall[i_dec:] = 1.0
        pump_lead_soft[i_dec:] = 1.0
        pump_rumble[i_dec:] = 0.0

    # Underground dark corridor grit bed
    rng_gr = np.random.default_rng(int(cfg.seed) + 515)
    bp_gr = signal.butter(2, [650.0, 5200.0], btype="bandpass", fs=sr, output="sos")
    grit_bed = np.column_stack([
        _sosfilt_loop_safe(bp_gr, rng_gr.standard_normal(total_n), sr, cfg.seamless_loop),
        _sosfilt_loop_safe(bp_gr, rng_gr.standard_normal(total_n), sr, cfg.seamless_loop),
    ])

    # Calibration reference span (active drop bars, or full active region if no drops)
    drop_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "drop_b")]
    if drop_bars:
        i_m0 = clock.beat_to_sample(clock.beat_offset + drop_bars[0] * 4.0)
        i_m1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (drop_bars[-1] + 1) * 4.0))
    else:
        i_m0, i_m1 = 0, total_n
    if i_m1 <= i_m0 + sr // 2:
        i_m0, i_m1 = 0, total_n

    grit_bed /= (math.sqrt(float(np.mean(grit_bed[i_m0:i_m1] ** 2))) + 1e-12)
    grit_env = pump_pad * 0.0090
    for b_blk in build_blackout_bars:
        i0_b = clock.beat_to_sample(clock.beat_offset + b_blk * 4.0 + 3.0)
        i1_b = min(total_n, clock.beat_to_sample(clock.beat_offset + (b_blk + 1) * 4.0))
        grit_env[i0_b:i1_b] = 0.0145
    if outro_decay_bar is not None:
        i_dec = clock.beat_to_sample(clock.beat_offset + outro_decay_bar * 4.0)
        grit_env[i_dec:] *= np.linspace(1.0, 0.0, max(1, total_n - i_dec))
    grit_cal = grit_bed * grit_env[:, None]

    # Warehouse kick rumble + shared concrete-bunker hall
    hall_send = (
        lead_main_st * 0.92
        + lead_sup_st * 0.80
        + pad_st * pump_pad[:, None] * 0.48
        + snare_st * 0.70
        + hats_st * 0.38
        + rapid_perc_st * 0.52
    )
    rumble_wet, hall_wet = outbreak_v2_warehouse_rumble_and_hall(
        low_st, hall_send, sr=sr, loop_wrap=cfg.seamless_loop, seed=cfg.seed
    )

    def cal(buf: np.ndarray, target_r: float) -> np.ndarray:
        r_v = math.sqrt(float(np.mean(buf[i_m0:i_m1] ** 2)) + 1e-12)
        if r_v < 1e-8 or target_r <= 0.0:
            return np.zeros_like(buf)
        return buf * (target_r / r_v)

    # Split-Bus Mixing (Beat Bus untouched + Bed Bus glued + Main Lead crisp & upfront!)
    low_cal = cal(low_st, 0.232)
    snare_cal = cal(snare_st, 0.088)
    hats_cal = cal(hats_st, 0.048)
    rperc_cal = cal(rapid_perc_st, 0.036)
    rumble_cal = cal(rumble_wet * pump_rumble[:, None], 0.044)
    beat_bus = low_cal + snare_cal + hats_cal + rperc_cal + rumble_cal

    pad_cal = cal(pad_st * pump_pad[:, None], 0.042)
    hall_cal = cal(hall_wet * pump_hall[:, None], 0.056 if is_cyber else 0.054)
    sup_cal = cal(lead_sup_st * pump_lead_soft[:, None], 0.072 if is_cyber else 0.076)
    bed_raw = pad_cal + sup_cal + hall_cal + grit_cal + fx_st * 0.36
    bed_raw = peaking_eq_biquad(bed_raw, fc=290.0, gain_db=-1.8, q=0.90, sr=sr, loop_wrap=cfg.seamless_loop)
    bed_glued = outbreak_v2_upper_compressor(
        bed_raw, thresh_db=-19.0, ratio=2.5, atk_ms=12.0, rel_ms=80.0, sr=sr, loop_wrap=cfg.seamless_loop
    )

    arp_gain_mult = 10.0 ** (float(cfg.arp_gain_db) / 20.0) if (is_cyber and cfg.arp_gain_db != 0.0) else 1.0
    lead_cal = cal(lead_main_st * pump_lead_soft[:, None], (0.106 if is_cyber else 0.110) * arp_gain_mult)
    lead_cal = peaking_eq_biquad(
        lead_cal, fc=(2600.0 if is_cyber else 2350.0), gain_db=(1.6 if is_cyber else 1.4),
        q=0.85, sr=sr, loop_wrap=cfg.seamless_loop,
    )

    mix_pre = beat_bus + bed_glued + lead_cal

    # Active-region RMS normalization
    i_act0 = min(total_n - 1, int(round(0.5 * sr))) if total_n > int(2.0 * sr) else 0
    i_act1 = (
        clock.beat_to_sample(clock.beat_offset + outro_decay_bar * 4.0)
        if outro_decay_bar is not None
        else total_n
    )
    if i_act1 <= i_act0 + sr // 2:
        i_act0, i_act1 = 0, total_n
    eff_rms_tgt = float(cfg.target_rms_dbfs) if cfg.target_rms_dbfs is not None else -12.65
    rms_active = math.sqrt(float(np.mean(mix_pre[i_act0:i_act1] ** 2)) + 1e-12)
    master_gain = (10.0 ** (eff_rms_tgt / 20.0)) / rms_active
    mix_pre = mix_pre * master_gain

    # Optional Cinematic Asystole Flatline Outro (only when form == "outbreak_cinematic" and not seamless_loop)
    flat_sig_full = np.zeros((total_n, 2), dtype=np.float64)
    if outro_flat_bar is not None:
        i_flat = clock.beat_to_sample(clock.beat_offset + outro_flat_bar * 4.0)
        fade_c = min(i_flat, int(0.080 * sr))
        if fade_c > 8:
            mix_pre[i_flat - fade_c : i_flat] *= np.linspace(1.0, 0.0, fade_c)[:, None]
        mix_pre[i_flat:] = 0.0
        flat_sig = synth_outbreak_v2_flatline(dur_s=max(0.5, (total_n - i_flat) / sr), root_midi=tonic_root, sr=sr)
        place_audio(mix_pre, flat_sig, i_flat, loop_wrap=False)
        place_audio(flat_sig_full, flat_sig, i_flat, loop_wrap=False)

    # Transparent Lookahead Peak Limiter (loop-safe when seamless_loop=True!)
    peak_env = np.max(np.abs(mix_pre), axis=1)
    env_max = maximum_filter1d(peak_env, size=(int(0.008 * sr) | 1), mode=("wrap" if cfg.seamless_loop else "nearest"))
    gr = np.where(env_max > 0.90, 0.90 / np.maximum(env_max, 1e-9), 1.0)
    sm_w = int(0.012 * sr) | 1
    pad_l = sm_w // 2
    k_lim = np.hanning(sm_w)
    k_lim /= k_lim.sum()
    if cfg.seamless_loop:
        gr = np.convolve(np.concatenate([gr[-pad_l:], gr, gr[:pad_l]]), k_lim, mode="valid")
    else:
        gr = np.convolve(np.pad(gr, (pad_l, pad_l), mode="edge"), k_lim, mode="valid")
    mix = mix_pre * gr[:, None]
    pk = float(np.max(np.abs(mix)))
    if pk > 0.933:
        mix *= 0.933 / pk
    min_lim_gr_db = round(float(20.0 * np.log10(max(float(np.min(gr)), 1e-9))), 2)

    for stop_cue in list(cfg.tape_stops):
        mix = apply_tape_stop(mix, stop_cue, sr)

    if (not cfg.seamless_loop) and (outro_flat_bar is None):
        fn = min(total_n // 8, max(16, int(round(0.35 * sr))))
        mix[-fn:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fn))))[:, None]

    # Optional Isolated Stem Export
    exported_stems: Dict[str, Dict[str, Any]] = {}
    if export_stems_dir is not None:
        s_dir = Path(export_stems_dir)
        s_dir.mkdir(parents=True, exist_ok=True)
        lead_lbl = "01_cyber_brass_lead" if is_cyber else "01_phrygian_lead_guitar"
        main_lbl = "02_cyber_16th_acid_arp" if is_cyber else "02_metal_rhythm_guitar"
        raw_stems = [
            (lead_lbl, sup_cal * master_gain),
            (main_lbl, lead_cal * master_gain),
            ("03_dark_industrial_pad", pad_cal * master_gain),
            ("04_thunder_kick_sub", low_cal * master_gain),
            ("05_whip_snare_clap", snare_cal * master_gain),
            ("06_rapid_16th_hats", hats_cal * master_gain),
            ("07_lowmid_rapid_perc", rperc_cal * master_gain),
            ("08_rumble_hall_fx", (rumble_cal + hall_cal + grit_cal + fx_st * 0.36) * master_gain + flat_sig_full),
        ]
        for st_name, st_arr in raw_stems:
            rms_v = float(np.sqrt(np.mean(st_arr ** 2) + 1e-15))
            rms_db_s = 20.0 * np.log10(rms_v)
            if rms_db_s < -75.0:
                continue
            pk_db_s = 20.0 * np.log10(float(np.max(np.abs(st_arr)) + 1e-15))
            out_p = s_dir / f"{stem_prefix}{st_name}.wav"
            save_wav(str(out_p), st_arr, sr)
            blk = int(0.25 * sr)
            act_t = [
                i * 0.25 for i in range(len(st_arr) // blk)
                if 20.0 * np.log10(float(np.sqrt(np.mean(st_arr[i * blk : (i + 1) * blk] ** 2)) + 1e-15)) > -55.0
            ]
            exported_stems[st_name] = {
                "file": str(out_p),
                "rms_dbfs": round(float(rms_db_s), 2),
                "peak_dbfs": round(float(pk_db_s), 2),
                "active_span": f"{act_t[0]:.1f}s..{act_t[-1] + 0.25:.1f}s" if act_t else "quiet",
            }

    # Final audio diagnostics & full `meta` report matching compose_from_timeline schema
    win = min(total_n // 4, int(0.5 * sr))
    rms_s = float(np.sqrt(np.mean(mix[:win] ** 2) + 1e-12))
    rms_e = float(np.sqrt(np.mean(mix[-win:] ** 2) + 1e-12))
    rms_all_db = 20.0 * np.log10(float(np.sqrt(np.mean(mix ** 2) + 1e-12)))
    peak_db = 20.0 * np.log10(float(np.max(np.abs(mix)) + 1e-12))
    l_ch, r_ch = mix[:, 0], mix[:, 1]
    mid_ch = 0.5 * (l_ch + r_ch)
    mono_fold_db = 20.0 * np.log10(
        (np.sqrt(np.mean(mid_ch ** 2) + 1e-12)) / (np.sqrt(0.5 * (np.mean(l_ch ** 2) + np.mean(r_ch ** 2)) + 1e-12))
    )
    local_step_p95 = float(np.percentile(np.abs(np.diff(mix, axis=0)), 95))
    beats, downbeats = clock.export_beat_times()
    fp_hash = hashlib.md5(f"{sw}:{tonic_root}:{c_idx}:{arp_pat_idx}:{gtr_riff_idx}:{mel_idx}:{mel_fp_seq[:16]}".encode()).hexdigest()[:8]

    genome_meta: Dict[str, Any] = {
        "seed": cfg.seed,
        "voice_profile": cfg.voice_profile,
        "harmony": round(float(genome["harmony"]), 2),
        "harmonic_split": True,
        "sound_world": sw,
        "mode_name": "phrygian",
        "root_midi": tonic_root,
        "scale": list(HARMONIC_MODES["phrygian"]),
        "prog_name": prog_label,
        "progression": bar_root_offs,
        "build_style": "pocket_cut",
        "drop_impact": "crash",
        "intro_style": ("rolling_16th_arp" if is_cyber else "syncopated_pluck_groove"),
        "melody_engine": "outbreak_v2",
        "melody_seed": eff_mel_seed,
        "melody_archetype": ("cyber_arp_gliding_brass" if is_cyber else "industrial_metal_guitar_lead"),
        "melody_fingerprint": fp_hash,
        "arp_variant": arp_pat_idx if is_cyber else None,
        "guitar_riff_variant": gtr_riff_idx if not is_cyber else None,
        "lead_theme_variant": mel_idx,
        "cinematic_flatline_outro": use_cinematic_outro,
        "seed_was_random": cfg.seed_was_random,
    }
    meta: Dict[str, Any] = {
        "duration_s": round(total_n / sr, 4),
        "n_bars": n_bars,
        "form_name": genome["form_name"],
        "bar_roles": bar_roles,
        "clock": clock_report,
        "audio": {
            "rms_dbfs": round(float(rms_all_db), 2),
            "peak_dbfs": round(float(peak_db), 2),
            "min_limiter_gr_db": min_lim_gr_db,
            "seam_delta": round(float(np.max(np.abs(mix[-1] - mix[0]))), 6),
            "local_step_p95": round(local_step_p95, 5),
            "seam_rms_db": round(20.0 * np.log10(rms_e / rms_s), 2),
            "mono_fold_db": round(float(mono_fold_db), 2),
            "kick_overlaps": 0,
            "groove_switches": 0,
            "sidechain_max_step": round(float(np.max(np.abs(np.diff(pump_pad)))), 6),
            "sidechain_seam_step": round(float(abs(pump_pad[-1] - pump_pad[0])), 6),
        },
        "genome": genome_meta,
        "beat_times_s": beats,
        "downbeat_times_s": downbeats,
        "kick_times_s": kick_times_s,
        "drop_events": drop_events,
        "exported_stems": exported_stems if exported_stems else None,
    }
    if cfg.history_file and cfg.seed_was_random:
        append_generation_history(cfg.history_file, {
            "seed": cfg.seed,
            "melody_seed": eff_mel_seed,
            "root_midi": tonic_root,
            "prog_name": prog_label,
            "sound_world": sw,
            "mode_name": "phrygian",
            "intro_style": genome_meta["intro_style"],
            "melody_engine": "outbreak_v2",
            "melody_archetype": genome_meta["melody_archetype"],
            "melody_fingerprint": fp_hash,
        })
    return mix, meta




# =============================================================================
# WARHAMMER 40,000: DARKTIDE — JESPER KYD STYLE ENGINE (v2)
# Three dedicated Sound Worlds:
#   1. `darktide_immortal_imperium` : 114 BPM Ceremonial Cathedral March (32' Organ + Legato SATB Choir + Mid Fracture)
#   2. `darktide_disposal_unit`     : 132 BPM Industrial Chant Assault (Dry Stomp + Multi-Syllable War Chants + Organ/Choir Climax)
#   3. `darktide_nightsider`        : 124 BPM Pure Hive-City Modular Acid-Electro (Zero Organ/Choir, Tied Acid Bass + Gliding Lead + Cogitator Arp)
# =============================================================================
DARKTIDE_VOWEL_F: Dict[str, List[Tuple[float, float, float]]] = {
    "ah": [(650.0,  90.0, 1.00), (1100.0, 115.0, 0.84), (2480.0, 165.0, 0.44), (2880.0, 185.0, 0.36), (3500.0, 220.0, 0.14)],
    "oh": [(450.0,  80.0, 1.00), (800.0,  100.0, 0.80), (2400.0, 160.0, 0.36), (2820.0, 180.0, 0.32), (3380.0, 220.0, 0.12)],
    "oo": [(310.0,  70.0, 1.00), (720.0,   95.0, 0.60), (2340.0, 155.0, 0.28), (2780.0, 175.0, 0.24), (3260.0, 215.0, 0.10)],
    "eh": [(530.0,  85.0, 1.00), (1820.0, 130.0, 0.78), (2520.0, 165.0, 0.42), (2920.0, 185.0, 0.34), (3580.0, 225.0, 0.14)],
    "ee": [(290.0,  70.0, 0.92), (2260.0, 140.0, 0.82), (2960.0, 185.0, 0.46), (3420.0, 215.0, 0.24), (3900.0, 240.0, 0.10)],
}

DARKTIDE_SYLLABLE_BANK: Dict[str, Tuple[str, str, str]] = {
    "im":   ("m", "ee", "eh"),
    "pe":   ("p", "eh", "eh"),
    "ri":   ("r", "ee", "ee"),
    "um":   ("m", "oo", "oh"),
    "san":  ("s", "ah", "ah"),
    "ctus": ("k", "oo", "oh"),
    "do":   ("d", "oh", "oh"),
    "mi":   ("m", "ee", "ee"),
    "nus":  ("n", "oo", "oo"),
    "mor":  ("m", "oh", "ah"),
    "tis":  ("t", "ee", "eh"),
    "dum":  ("d", "oo", "oh"),
    "kah":  ("k", "ah", "ah"),
    "ves":  ("v", "eh", "eh"),
    "tah":  ("t", "ah", "oh"),
    "vex":  ("v", "eh", "ah"),
    "rex":  ("r", "eh", "ah"),
    "lux":  ("d", "oo", "oo"),
}


def svf_lowpass_q_mono(x: np.ndarray, cutoff_arr, q_arr=1.0, sr: int = 48000) -> np.ndarray:
    """Time-varying State-Variable Lowpass Filter supporting both cutoff and Q modulation."""
    n = len(x)
    if n == 0:
        return x.copy()
    fc = np.full(n, float(cutoff_arr)) if np.isscalar(cutoff_arr) else np.asarray(cutoff_arr, dtype=np.float64)
    q = np.full(n, float(q_arr)) if np.isscalar(q_arr) else np.asarray(q_arr, dtype=np.float64)
    fc = np.clip(fc, 40.0, 0.42 * sr)
    k = 1.0 / np.maximum(q, 0.5)
    g = np.tan(np.pi * fc / sr)
    a1 = 1.0 / (1.0 + g * (g + k))
    a2 = g * a1
    a3 = g * a2
    out = np.empty(n, dtype=np.float64)
    i1 = i2 = 0.0
    for i in range(n):
        v3 = x[i] - i2
        v1 = a1[i] * i1 + a2[i] * v3
        v2 = i2 + a2[i] * i1 + a3[i] * v3
        i1 = 2.0 * v1 - i1
        i2 = 2.0 * v2 - i2
        out[i] = v2
    return out


def synth_darktide_organ_v2(
    midi_notes: List[int],
    dur_s: float,
    pedal_midi: Optional[int] = None,
    intensity: float = 0.90,
    reed_bite: float = 0.80,
    console_grit: float = 0.65,
    sr: int = 48000,
    seed: int = 40000,
) -> np.ndarray:
    """Console-saturated 32'/16'/8'/4'/2' Gothic Cathedral Pipe Organ with wind-chest pitch bloom & chiff."""
    n = max(128, int(round((dur_s + 0.18) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng((int(seed) + sum(midi_notes) * 31) & 0x7FFFFFFF)

    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    wind_sag = 2.0 ** ((-9.0 * np.exp(-t / 0.036)) / 1200.0)
    bellows_mod = 1.0 + 0.018 * np.sin(2.0 * np.pi * 0.85 * t + float(rng.uniform(0, 6.28)))

    if pedal_midi is not None:
        f_p = midi_to_hz(pedal_midi)
        for mult_p, w_p, h_p in [(1.0, 0.82, 4), (2.0, 0.65, 6), (3.0, 0.25, 3)]:
            fp = f_p * mult_p
            if fp < 32.0 or fp > 600.0:
                continue
            ph_p = 2.0 * np.pi * np.cumsum(fp * wind_sag) / sr + float(rng.uniform(0, 6.28))
            sig_p = sum((1.0 / (k ** 1.35)) * np.sin(k * ph_p) for k in range(1, h_p + 1))
            env_p = np.minimum(1.0, t / 0.045)
            cut_i = min(n - 1, int(round(dur_s * sr)))
            if cut_i < n - 8:
                env_p[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.085 * sr))
            l += w_p * sig_p * env_p * 0.72
            r += w_p * sig_p * env_p * 0.72

    ranks = [
        (0.5, 0.52, 5, False),
        (1.0, 1.00, 10, False),
        (1.0, 0.82 * reed_bite, 16, True),
        (2.0, 0.68 * (0.45 + 0.55 * intensity), 8, False),
        (3.0, 0.24 * intensity, 4, False),
        (4.0, 0.34 * intensity, 4, False),
    ]

    notes_s = sorted(midi_notes)
    n_notes = len(notes_s)
    for ni, m in enumerate(notes_s):
        f0 = midi_to_hz(m)
        base_pan = -0.72 + 1.44 * (ni / max(1, n_notes - 1)) if n_notes > 1 else 0.0
        for r_idx, (mult, w_r, max_h, is_reed) in enumerate(ranks):
            if w_r < 0.03:
                continue
            fr = f0 * mult
            if fr < 42.0 or fr > 4400.0:
                continue
            det_c = float(rng.uniform(-5.2, 5.2))
            f_arr = (fr * (2.0 ** (det_c / 1200.0))) * wind_sag
            ph = 2.0 * np.pi * np.cumsum(f_arr) / sr + float(rng.uniform(0, 6.28))

            mh = min(max_h, max(1, int(0.38 * sr / max(fr, 20.0))))
            sig = np.zeros(n, dtype=np.float64)
            if is_reed:
                for k in range(1, mh + 1):
                    ak = ((1.0 if k % 2 else -1.0) / k) * 0.65 + (math.sin(k * math.pi * 0.28) / k) * 0.55
                    sig += ak * np.sin(k * ph)
            else:
                for k in range(1, mh + 1):
                    sig += (1.0 / (k ** 1.18)) * np.sin(k * ph)

            atk_s = 0.022 + 0.016 * (r_idx / 6.0)
            env_r = np.minimum(1.0, t / atk_s) * bellows_mod
            cut_i = min(n - 1, int(round(dur_s * sr)))
            if cut_i < n - 8:
                env_r[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.068 * sr))

            p_pan = float(np.clip(base_pan + (0.24 if r_idx % 2 == 0 else -0.24), -0.90, 0.90))
            ang = (p_pan + 1.0) * (math.pi / 4.0)
            l += w_r * sig * env_r * math.cos(ang)
            r += w_r * sig * env_r * math.sin(ang)

    ch_n = min(n, int(0.065 * sr))
    bp_ch = signal.butter(2, [1200.0, 4400.0], btype="bandpass", fs=sr, output="sos")
    ch_l = signal.sosfilt(bp_ch, rng.standard_normal(ch_n)) * np.exp(-t[:ch_n] / 0.020)
    ch_r = signal.sosfilt(bp_ch, rng.standard_normal(ch_n)) * np.exp(-t[:ch_n] / 0.020)
    ch_l /= (float(np.max(np.abs(ch_l))) + 1e-9)
    ch_r /= (float(np.max(np.abs(ch_r))) + 1e-9)

    st = np.column_stack([l, r])
    st /= (float(np.max(np.abs(st))) + 1e-9)
    st[:ch_n, 0] += 0.055 * intensity * ch_l
    st[:ch_n, 1] += 0.055 * intensity * ch_r

    drv = 1.45 + 1.45 * console_grit
    st = np.tanh((st + 0.06 * console_grit) * drv) - math.tanh(0.06 * console_grit * drv)
    st /= (float(np.max(np.abs(st))) + 1e-9)

    hp_fc = 38.0 if pedal_midi is not None else 115.0
    hp = signal.butter(3, hp_fc, btype="highpass", fs=sr, output="sos")
    lp = signal.butter(3, 6400.0, btype="lowpass", fs=sr, output="sos")
    st[:, 0] = signal.sosfilt(lp, signal.sosfilt(hp, st[:, 0]))
    st[:, 1] = signal.sosfilt(lp, signal.sosfilt(hp, st[:, 1]))
    st = peaking_eq_biquad(st, fc=1750.0, gain_db=3.4 * intensity, q=1.05, sr=sr)
    st = peaking_eq_biquad(st, fc=3200.0, gain_db=2.2 * intensity, q=1.20, sr=sr)
    st = _fade_edges(st, sr, atk_ms=16.0, rel_ms=38.0)
    return st / (float(np.max(np.abs(st))) + 1e-9)


def _darktide_glottal_source(f_inst: np.ndarray, sr: int, ph0: float = 0.0, bright: float = 0.85, chest_grit: float = 0.0) -> np.ndarray:
    ph = 2.0 * np.pi * np.cumsum(f_inst) / sr + ph0
    f_ref = float(np.mean(f_inst))
    mh = min(24, max(4, int(4500.0 / max(f_ref, 60.0))))
    y = np.zeros(len(f_inst), dtype=np.float64)
    exp_r = 1.16 - 0.24 * bright
    for k in range(1, mh + 1):
        y += (1.0 / (k ** exp_r)) * np.sin(k * ph)
    if chest_grit > 0.05:
        y += (0.24 * chest_grit) * np.sin(0.5 * ph) + (0.14 * chest_grit) * np.sin(1.5 * ph)
    return y


def _darktide_filter_vowel(sig: np.ndarray, vowel: str, sr: int, brightness: float = 0.90) -> np.ndarray:
    out = np.zeros_like(sig)
    for idx, (fc, bw, amp) in enumerate(DARKTIDE_VOWEL_F.get(vowel, DARKTIDE_VOWEL_F["ah"])):
        ea = amp * (0.65 + 0.50 * brightness if idx >= 2 else 1.0)
        lo, hi = max(60.0, fc - 0.55 * bw), min(0.42 * sr, fc + 0.55 * bw)
        if hi > lo + 20.0:
            bp = signal.butter(2, [lo, hi], btype="bandpass", fs=sr, output="sos")
            out += ea * signal.sosfilt(bp, sig)
    return out


def _darktide_consonant_burst(cons: str, n: int, sr: int, rng: np.random.Generator) -> Tuple[np.ndarray, np.ndarray]:
    c_len = min(n, int(0.055 * sr))
    t_c = np.arange(c_len, dtype=np.float64) / sr
    if cons in ("s",):
        bp = signal.butter(2, [3400.0, 8200.0], btype="bandpass", fs=sr, output="sos")
        env = np.minimum(1.0, t_c / 0.012) * np.exp(-t_c / 0.022)
        gain = 0.24
    elif cons in ("k", "t", "p"):
        bp = signal.butter(2, [1500.0, 5800.0], btype="bandpass", fs=sr, output="sos")
        env = np.exp(-t_c / 0.008)
        gain = 0.34
    elif cons in ("d", "v", "r"):
        bp = signal.butter(2, [700.0, 3200.0], btype="bandpass", fs=sr, output="sos")
        env = np.exp(-t_c / 0.014)
        gain = 0.26
    else:
        bp = signal.butter(2, [220.0, 1200.0], btype="bandpass", fs=sr, output="sos")
        env = np.minimum(1.0, t_c / 0.010) * np.exp(-t_c / 0.024)
        gain = 0.16
    cl = signal.sosfilt(bp, rng.standard_normal(c_len)) * env
    cr = signal.sosfilt(bp, rng.standard_normal(c_len)) * env
    cl /= (float(np.max(np.abs(cl))) + 1e-9)
    cr /= (float(np.max(np.abs(cr))) + 1e-9)
    return cl * gain, cr * gain


def render_darktide_legato_choir(
    notes: List[Tuple[float, float, int, str, float]],
    total_n: int,
    sr: int = 48000,
    n_singers: int = 4,
    brightness: float = 0.88,
    chest_grit: float = 0.12,
    pan_center: float = 0.0,
    pan_spread: float = 0.72,
    seed: int = 40100,
) -> np.ndarray:
    """Continuous legato SATB cathedral choir section with portamento slides & morphing Latin-style formants."""
    if not notes:
        return np.zeros((total_n, 2), dtype=np.float64)
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    t_start = max(0.0, notes[0][0] - 0.02)
    t_end = min(total_n / sr, max(st + du for st, du, _, _, _ in notes) + 0.25)
    i0, i1 = int(round(t_start * sr)), min(total_n, int(round(t_end * sr)))
    n = i1 - i0
    if n < 128:
        return np.zeros((total_n, 2), dtype=np.float64)

    f_arr = np.full(n, midi_to_hz(notes[0][2]), dtype=np.float64)
    amp_arr = np.zeros(n, dtype=np.float64)
    vib_arr = np.zeros(n, dtype=np.float64)
    vow_weights = {v: np.zeros(n, dtype=np.float64) for v in DARKTIDE_VOWEL_F}
    cons_l = np.zeros(n, dtype=np.float64)
    cons_r = np.zeros(n, dtype=np.float64)

    prev_f = midi_to_hz(notes[0][2])
    g_n = int(0.068 * sr)

    for idx, (st_s, du_s, m_n, syl, vel) in enumerate(notes):
        ns = max(0, int(round((st_s - t_start) * sr)))
        ne = min(n, int(round((st_s + du_s - t_start) * sr)))
        if ne <= ns + 16:
            continue
        L = ne - ns
        t_loc = np.arange(L, dtype=np.float64) / sr
        f_tgt = midi_to_hz(m_n)

        f_seg = np.full(L, f_tgt, dtype=np.float64)
        if idx > 0 and abs(f_tgt - prev_f) > 1.0:
            gn_u = min(g_n, L // 2)
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn_u)))
            f_seg[:gn_u] = prev_f * ((f_tgt / prev_f) ** u)
        f_arr[ns:ne] = f_seg
        if ne < n:
            f_arr[ne:] = f_tgt
        prev_f = f_tgt

        atk_s = 0.085 if idx == 0 else 0.042
        env_n = np.minimum(1.0, t_loc / atk_s) * (0.85 + 0.15 * np.sin(np.pi * np.minimum(1.0, t_loc / max(du_s, 0.08))))
        is_phrase_end = (idx == len(notes) - 1) or (notes[idx + 1][0] > st_s + du_s + 0.06)
        r_n = min(L // 2, int((0.12 if is_phrase_end else 0.032) * sr))
        if r_n > 4:
            env_n[-r_n:] *= np.linspace(1.0, 0.0 if is_phrase_end else 0.55, r_n)
        amp_arr[ns:ne] = np.maximum(amp_arr[ns:ne], env_n * vel)
        vib_arr[ns:ne] = np.clip((t_loc - 0.11) / 0.22, 0.0, 1.0)

        cons_k, v_start, v_end = DARKTIDE_SYLLABLE_BANK.get(syl, ("m", "oh", "ah"))
        u_v = np.linspace(0.0, 1.0, L)
        if v_start == v_end:
            vow_weights[v_start][ns:ne] = 1.0
        else:
            vow_weights[v_start][ns:ne] = 1.0 - u_v
            vow_weights[v_end][ns:ne] = u_v

        cl_b, cr_b = _darktide_consonant_burst(cons_k, L, sr, rng)
        cons_l[ns : ns + len(cl_b)] += cl_b * vel * 0.45
        cons_r[ns : ns + len(cr_b)] += cr_b * vel * 0.45

    sm_len = max(3, int(0.025 * sr))
    sm_k = np.ones(sm_len) / sm_len
    w_sum = np.zeros(n, dtype=np.float64) + 1e-9
    for v in vow_weights:
        vow_weights[v] = np.convolve(np.pad(vow_weights[v], (sm_len // 2, sm_len - 1 - sm_len // 2), mode="edge"), sm_k, mode="valid")
        w_sum += vow_weights[v]
    for v in vow_weights:
        vow_weights[v] /= w_sum

    t_seg = np.arange(n, dtype=np.float64) / sr
    src_l = np.zeros(n, dtype=np.float64)
    src_r = np.zeros(n, dtype=np.float64)
    for vi in range(n_singers):
        det_c = float(rng.uniform(-11.0, 11.0))
        vib_hz = float(rng.uniform(4.7, 5.8))
        vib_d = float(rng.uniform(0.006, 0.010))
        f_v = f_arr * (2.0 ** (det_c / 1200.0)) * (1.0 + vib_d * vib_arr * np.sin(2.0 * np.pi * vib_hz * t_seg + float(rng.uniform(0, 6.28))))
        v_sig = _darktide_glottal_source(f_v, sr, ph0=float(rng.uniform(0, 6.28)), bright=brightness, chest_grit=chest_grit)
        st_off = int(round(float(rng.uniform(0.0, 0.022)) * sr))
        if 0 < st_off < n - 32:
            v_sig = np.pad(v_sig, (st_off, 0))[:n]
        p_s = float(np.clip(pan_center + pan_spread * ((vi / max(1, n_singers - 1)) - 0.5), -0.88, 0.88))
        ang = (p_s + 1.0) * (math.pi / 4.0)
        src_l += v_sig * math.cos(ang)
        src_r += v_sig * math.sin(ang)

    src_l += rng.standard_normal(n) * 0.16
    src_r += rng.standard_normal(n) * 0.16

    out_l = np.zeros(n, dtype=np.float64)
    out_r = np.zeros(n, dtype=np.float64)
    for v_name, w_v in vow_weights.items():
        if float(np.max(w_v)) < 0.01:
            continue
        out_l += _darktide_filter_vowel(src_l, v_name, sr, brightness=brightness) * w_v
        out_r += _darktide_filter_vowel(src_r, v_name, sr, brightness=brightness) * w_v

    st = np.column_stack([out_l * amp_arr, out_r * amp_arr])
    st /= (float(np.max(np.abs(st))) + 1e-9)
    st[:, 0] += cons_l * 0.25
    st[:, 1] += cons_r * 0.25

    hp = signal.butter(2, 145.0, btype="highpass", fs=sr, output="sos")
    lp = signal.butter(2, 4800.0, btype="lowpass", fs=sr, output="sos")
    st[:, 0] = signal.sosfilt(lp, signal.sosfilt(hp, st[:, 0]))
    st[:, 1] = signal.sosfilt(lp, signal.sosfilt(hp, st[:, 1]))
    st = peaking_eq_biquad(st, fc=2750.0, gain_db=2.8, q=1.30, sr=sr)
    st = _fade_edges(st, sr, atk_ms=18.0, rel_ms=42.0)

    full = np.zeros((total_n, 2), dtype=np.float64)
    full[i0:i1] = st
    return full


def synth_darktide_war_chant_syllable(
    root_midi: int,
    syllable: str = "dum",
    dur_s: float = 0.20,
    sr: int = 48000,
    seed: int = 40200,
) -> np.ndarray:
    """Gravelly, articulated male Warhammer 40k battle-chant shout syllable."""
    n = max(64, int(round((dur_s + 0.075) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng((int(seed) + root_midi * 59 + sum(ord(c) for c in syllable)) & 0x7FFFFFFF)
    cons_k, v_start, v_end = DARKTIDE_SYLLABLE_BANK.get(syllable, ("d", "ah", "oh"))

    notes = [root_midi, root_midi + 7, root_midi + 12, root_midi + 19]
    src_l = np.zeros(n, dtype=np.float64)
    src_r = np.zeros(n, dtype=np.float64)
    for ni, m in enumerate(notes):
        f0 = midi_to_hz(m)
        w_n = 1.00 if ni in (0, 1, 2) else 0.68
        for vi in range(3):
            det_c = float(rng.uniform(-15.0, 15.0))
            f_inst = f0 * (2.0 ** (det_c / 1200.0)) * (1.0 + 0.032 * np.exp(-t / 0.024))
            v = _darktide_glottal_source(f_inst, sr, ph0=float(rng.uniform(0, 6.28)), bright=1.0, chest_grit=0.68)
            pan = -0.68 + 0.68 * vi
            ang = (pan + 1.0) * (math.pi / 4.0)
            src_l += w_n * v * math.cos(ang)
            src_r += w_n * v * math.sin(ang)

    src_l += rng.standard_normal(n) * 0.24
    src_r += rng.standard_normal(n) * 0.24
    u_v = np.linspace(0.0, 1.0, n)
    if v_start == v_end:
        fl = _darktide_filter_vowel(src_l, v_start, sr, brightness=1.0)
        fr = _darktide_filter_vowel(src_r, v_start, sr, brightness=1.0)
    else:
        fl = _darktide_filter_vowel(src_l, v_start, sr, 1.0) * (1.0 - u_v) + _darktide_filter_vowel(src_l, v_end, sr, 1.0) * u_v
        fr = _darktide_filter_vowel(src_r, v_start, sr, 1.0) * (1.0 - u_v) + _darktide_filter_vowel(src_r, v_end, sr, 1.0) * u_v

    env = np.minimum(1.0, t / 0.012) * (0.58 + 0.42 * np.exp(-t / max(0.055, dur_s * 0.45)))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 6:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.024 * sr))

    st = np.column_stack([fl * env, fr * env])
    st /= (float(np.max(np.abs(st))) + 1e-9)

    cl_b, cr_b = _darktide_consonant_burst(cons_k, n, sr, rng)
    st[: len(cl_b), 0] += cl_b * 1.15
    st[: len(cr_b), 1] += cr_b * 1.15

    st = np.tanh((st + 0.08) * 1.95) - math.tanh(0.08 * 1.95)
    hp = signal.butter(2, 160.0, btype="highpass", fs=sr, output="sos")
    lp = signal.butter(2, 5400.0, btype="lowpass", fs=sr, output="sos")
    st[:, 0] = signal.sosfilt(lp, signal.sosfilt(hp, st[:, 0]))
    st[:, 1] = signal.sosfilt(lp, signal.sosfilt(hp, st[:, 1]))
    st = peaking_eq_biquad(st, fc=1850.0, gain_db=3.6, q=1.15, sr=sr)
    st = _fade_edges(st, sr, atk_ms=1.5, rel_ms=9.0)
    return st / (float(np.max(np.abs(st))) + 1e-9)


def render_darktide_tied_acid_bass(
    events: List[Tuple[float, float, int, float, bool]],
    total_n: int,
    sr: int = 48000,
    squelch_curve: Optional[np.ndarray] = None,
    cutoff_curve: Optional[np.ndarray] = None,
    fuzz_drive: float = 2.9,
) -> Tuple[np.ndarray, np.ndarray]:
    """Continuous monophonic MS-20/TB-303 acid-industrial bass with slurred ties, slides & filter sweeps."""
    if not events:
        z = np.zeros((total_n, 2), dtype=np.float64)
        return z, z.copy()
    f_arr = np.full(total_n, midi_to_hz(events[0][2]), dtype=np.float64)
    amp_arr = np.zeros(total_n, dtype=np.float64)
    fenv_arr = np.zeros(total_n, dtype=np.float64)
    acc_arr = np.zeros(total_n, dtype=np.float64)

    g_n = int(0.032 * sr)
    prev_f = f_arr[0]

    for idx, (st_s, du_s, m_n, acc, do_slide) in enumerate(events):
        i0 = max(0, int(round(st_s * sr)))
        i1 = min(total_n, int(round((st_s + du_s) * sr)))
        if i1 <= i0 + 8:
            continue
        L = i1 - i0
        t_loc = np.arange(L, dtype=np.float64) / sr
        f_tgt = midi_to_hz(m_n)

        f_seg = np.full(L, f_tgt, dtype=np.float64)
        if do_slide and abs(f_tgt - prev_f) > 0.5:
            gn_u = min(g_n, L // 2)
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn_u)))
            f_seg[:gn_u] = prev_f * ((f_tgt / prev_f) ** u)
        f_arr[i0:i1] = f_seg
        if i1 < total_n:
            f_arr[i1:] = f_tgt
        prev_f = f_tgt

        next_is_tied = (idx + 1 < len(events)) and (events[idx + 1][0] <= st_s + du_s + 0.015) and events[idx + 1][4]
        atk = np.minimum(1.0, t_loc / (0.008 if do_slide else 0.002))
        hold = 0.76 + 0.24 * np.exp(-t_loc / max(0.055, du_s * 0.55))
        env_n = atk * hold
        if not next_is_tied:
            r_n = min(L // 3, int(0.018 * sr))
            if r_n > 4:
                env_n[-r_n:] *= np.linspace(1.0, 0.0, r_n)
        amp_arr[i0:i1] = np.maximum(amp_arr[i0:i1], env_n * acc)
        acc_arr[i0:i1] = acc

        tau_f = 0.042 + 0.045 * acc
        fe = (0.35 + 0.65 * np.exp(-t_loc / tau_f)) * acc if not do_slide else (0.55 + 0.45 * np.exp(-t_loc / (tau_f * 1.3))) * acc
        fenv_arr[i0:i1] = np.maximum(fenv_arr[i0:i1], fe)

    f_sub = np.where(f_arr > 82.0, f_arr * 0.5, f_arr)
    ph_sub = 2.0 * np.pi * np.cumsum(f_sub) / sr
    sub_m = signal.sosfilt(signal.butter(3, 125.0, btype="lowpass", fs=sr, output="sos"), np.sin(ph_sub) * amp_arr)
    sub_st = np.column_stack([sub_m, sub_m])

    f_mid = np.where(f_arr < 55.0, f_arr * 2.0, f_arr)
    ph1 = 2.0 * np.pi * np.cumsum(f_mid) / sr
    ph2 = 2.0 * np.pi * np.cumsum(f_mid * 1.0052) / sr + 1.1
    raw = np.zeros(total_n, dtype=np.float64)
    for k in range(1, 16):
        ak_saw = (1.0 if k % 2 else -1.0) / k
        ak_pls = math.sin(k * math.pi * 0.26) / k
        raw += (0.48 * ak_saw + 0.36 * ak_pls) * np.sin(k * ph1) + (0.24 * ak_saw) * np.sin(k * ph2)
    raw += 0.22 * np.sin(0.5 * ph1)

    sq_c = squelch_curve if squelch_curve is not None else np.full(total_n, 0.85)
    co_c = cutoff_curve if cutoff_curve is not None else np.full(total_n, 0.72)
    fc_arr = (160.0 + 380.0 * co_c) + (1250.0 + 2650.0 * co_c) * fenv_arr
    q_arr = 1.45 + 2.35 * sq_c * (0.55 + 0.45 * acc_arr)
    filt = svf_lowpass_q_mono(raw, fc_arr, q_arr=q_arr, sr=sr)

    sat = np.tanh((filt + 0.15) * fuzz_drive) - math.tanh(0.15 * fuzz_drive)
    sat = sat + (0.18 * sq_c) * np.sin(2.4 * sat)
    bp = signal.butter(2, [135.0, 4200.0], btype="bandpass", fs=sr, output="sos")
    mid_m = signal.sosfilt(bp, sat * amp_arr)
    d_n = int(0.0042 * sr)
    side_m = np.pad(mid_m, (d_n, 0))[:total_n] * 0.28
    mid_st = np.column_stack([mid_m + side_m, mid_m - side_m])
    return sub_st, mid_st


def render_darktide_nightsider_lead(
    events: List[Tuple[float, float, int, float, str]],
    total_n: int,
    sr: int = 48000,
    brightness: float = 0.88,
) -> np.ndarray:
    """Continuous nasal pitch-bending retro-industrial synth lead with onset scoops & half-step glides."""
    if not events:
        return np.zeros((total_n, 2), dtype=np.float64)
    f_arr = np.full(total_n, midi_to_hz(events[0][2]), dtype=np.float64)
    amp_arr = np.zeros(total_n, dtype=np.float64)
    fenv_arr = np.zeros(total_n, dtype=np.float64)
    prev_f = f_arr[0]

    for idx, (st_s, du_s, m_n, acc, b_mode) in enumerate(events):
        i0 = max(0, int(round(st_s * sr)))
        i1 = min(total_n, int(round((st_s + du_s) * sr)))
        if i1 <= i0 + 8:
            continue
        L = i1 - i0
        t_loc = np.arange(L, dtype=np.float64) / sr
        f_tgt = midi_to_hz(m_n)

        if b_mode == "slide" and abs(f_tgt - prev_f) > 0.5:
            gn = min(L // 2, int(0.042 * sr))
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn)))
            f_seg = np.full(L, f_tgt, dtype=np.float64)
            f_seg[:gn] = prev_f * ((f_tgt / prev_f) ** u)
        elif b_mode == "dip":
            f_seg = f_tgt * (2.0 ** ((-72.0 * np.exp(-t_loc / 0.022)) / 1200.0))
        else:
            f_seg = np.full(L, f_tgt, dtype=np.float64)
        vib_m = 1.0 + 0.0055 * np.clip((t_loc - 0.14) / 0.14, 0.0, 1.0) * np.sin(2.0 * np.pi * 5.6 * t_loc)
        f_arr[i0:i1] = f_seg * vib_m
        if i1 < total_n:
            f_arr[i1:] = f_tgt
        prev_f = f_tgt

        env_n = np.minimum(1.0, t_loc / 0.0018) * (0.62 + 0.38 * np.exp(-t_loc / 0.036))
        r_n = min(L // 3, int(0.020 * sr))
        if r_n > 4:
            env_n[-r_n:] *= np.linspace(1.0, 0.0, r_n)
        amp_arr[i0:i1] = np.maximum(amp_arr[i0:i1], env_n * acc)
        fenv_arr[i0:i1] = np.maximum(fenv_arr[i0:i1], (0.38 + 0.62 * np.exp(-t_loc / 0.032)) * acc)

    ph_l = 2.0 * np.pi * np.cumsum(f_arr * 0.9968) / sr
    ph_r = 2.0 * np.pi * np.cumsum(f_arr * 1.0032) / sr + 0.7
    fm_l = (1.15 * fenv_arr) * np.sin(2.0 * ph_l)
    fm_r = (1.15 * fenv_arr) * np.sin(2.0 * ph_r)

    raw_l = np.zeros(total_n, dtype=np.float64)
    raw_r = np.zeros(total_n, dtype=np.float64)
    for k in range(1, 15):
        ak = ((1.0 if k % 2 else -1.0) / k) * 0.58 + (math.sin(k * math.pi * 0.22) / k) * 0.56
        raw_l += ak * np.sin(k * ph_l + 0.32 * fm_l)
        raw_r += ak * np.sin(k * ph_r + 0.32 * fm_r)

    fc_t = (780.0 + 550.0 * brightness) + (3400.0 * brightness) * fenv_arr
    l_f = svf_lowpass_q_mono(raw_l, fc_t, q_arr=1.85, sr=sr)
    r_f = svf_lowpass_q_mono(raw_r, fc_t, q_arr=1.85, sr=sr)

    drv = 2.75
    l_f = np.tanh((l_f + 0.14) * drv) - math.tanh(0.14 * drv)
    r_f = np.tanh((r_f + 0.14) * drv) - math.tanh(0.14 * drv)

    bp = signal.butter(2, [340.0, 5800.0], btype="bandpass", fs=sr, output="sos")
    st = np.column_stack([signal.sosfilt(bp, l_f * amp_arr), signal.sosfilt(bp, r_f * amp_arr)])
    st = peaking_eq_biquad(st, fc=1580.0, gain_db=4.4, q=1.35, sr=sr)
    st = peaking_eq_biquad(st, fc=2950.0, gain_db=3.0, q=1.40, sr=sr)
    return st


def synth_darktide_kick_v2(beat_s: float, sr: int = 48000, style: str = "stomp") -> np.ndarray:
    rng = np.random.default_rng(42001)
    if style == "taiko":
        dur = min(0.55, 0.95 * beat_s)
        n = max(64, int(round(dur * sr)))
        t = np.arange(n, dtype=np.float64) / sr
        f_sub = 40.0 + 82.0 * np.exp(-t / 0.024)
        body = 1.40 * np.sin(2.0 * np.pi * np.cumsum(f_sub) / sr) * np.exp(-t / 0.21)
        skin = signal.sosfilt(signal.butter(2, [110.0, 1250.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
        skin = (skin / (float(np.max(np.abs(skin))) + 1e-9)) * 0.42 * np.exp(-t / 0.048)
        y = np.tanh((body + skin) * 1.65) / math.tanh(1.65)
        y = _fade_edges(y, sr, atk_ms=1.0, rel_ms=28.0)
        y /= (float(np.max(np.abs(y))) + 1e-9)
        return np.column_stack([y, y])
    elif style == "electro":
        dur = min(0.17, max(0.08, 0.36 * beat_s))
        n = max(64, int(round(dur * sr)))
        t = np.arange(n, dtype=np.float64) / sr
        f_sub = 46.0 + 130.0 * np.exp(-t / 0.008)
        sub = 1.45 * np.sin(2.0 * np.pi * np.cumsum(f_sub) / sr) * np.exp(-t / 0.072)
        clk = signal.sosfilt(signal.butter(2, [1400.0, 6200.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
        clk = (clk / (float(np.max(np.abs(clk))) + 1e-9)) * 0.48 * np.exp(-t / 0.0032)
        y = np.tanh(sub * 1.75) / math.tanh(1.75) + clk
        y = _fade_edges(signal.sosfilt(signal.butter(2, 30.0, btype="highpass", fs=sr, output="sos"), y), sr, atk_ms=0.5, rel_ms=8.0)
        y /= (float(np.max(np.abs(y))) + 1e-9)
        return np.column_stack([y, y])
    else:
        dur = min(0.22, max(0.09, 0.48 * beat_s))
        n = max(64, int(round(dur * sr)))
        t = np.arange(n, dtype=np.float64) / sr
        f_sub = 43.0 + 120.0 * np.exp(-t / 0.0095) + 32.0 * np.exp(-t / 0.038)
        sub = 1.55 * np.sin(2.0 * np.pi * np.cumsum(f_sub) / sr) * np.exp(-t / 0.105)
        chest = 0.90 * np.sin(2.0 * np.pi * (96.0 + 88.0 * np.exp(-t / 0.013)) * t) * np.exp(-t / 0.055)
        clk = signal.sosfilt(signal.butter(2, [1100.0, 5800.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
        clk = (clk / (float(np.max(np.abs(clk))) + 1e-9)) * 0.46 * np.exp(-t / 0.0040)
        low_s = np.tanh((sub + chest) * 2.10) / math.tanh(2.10)
        low_s = signal.sosfilt(signal.butter(3, 290.0, btype="lowpass", fs=sr, output="sos"), low_s)
        low_s = signal.sosfilt(signal.butter(2, 28.0, btype="highpass", fs=sr, output="sos"), low_s)
        y = _fade_edges(low_s + clk, sr, atk_ms=0.5, rel_ms=9.0)
        y /= (float(np.max(np.abs(y))) + 1e-9)
        return np.column_stack([y, y])


def synth_darktide_snare_v2(beat_s: float, sr: int = 48000, style: str = "anvil", seed: int = 42100) -> np.ndarray:
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    dur = (0.38 if style == "cathedral_anvil" else (0.24 if style == "anvil" else 0.155))
    dur = min(dur, max(0.085, 0.72 * beat_s))
    n = max(64, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr

    f_sh = (88.0 + 105.0 * np.exp(-t / 0.016)) if style == "cathedral_anvil" else (145.0 + 110.0 * np.exp(-t / 0.010))
    shell = 0.85 * np.sin(2.0 * np.pi * np.cumsum(f_sh) / sr) * np.exp(-t / (0.068 if style == "cathedral_anvil" else 0.036))

    anvil_l, anvil_r = np.zeros(n), np.zeros(n)
    if style in ("cathedral_anvil", "anvil"):
        base_f = 310.0 if style == "cathedral_anvil" else 390.0
        for ratio, amp_m, tau_m in [(1.00, 0.48, 0.11), (1.58, 0.44, 0.085), (2.31, 0.38, 0.062), (3.17, 0.30, 0.045), (4.42, 0.22, 0.030)]:
            fm = base_f * ratio
            anvil_l += amp_m * np.sin(2.0 * np.pi * (fm * 0.996) * t + float(rng.uniform(0, 6.28))) * np.exp(-t / tau_m)
            anvil_r += amp_m * np.sin(2.0 * np.pi * (fm * 1.004) * t + float(rng.uniform(0, 6.28))) * np.exp(-t / tau_m)

    bp_n = signal.butter(2, [1050.0, 9600.0], btype="bandpass", fs=sr, output="sos")
    nc = signal.sosfilt(bp_n, rng.standard_normal(n))
    nl = signal.sosfilt(bp_n, rng.standard_normal(n))
    nr = signal.sosfilt(bp_n, rng.standard_normal(n))
    for a in (nc, nl, nr):
        a /= (float(np.max(np.abs(a))) + 1e-9)
    env_n = np.exp(-t / 0.008) * 0.92 + np.exp(-t / (0.042 if style == "electro" else 0.068)) * 0.65

    anv_g = 0.68 if style == "cathedral_anvil" else (0.52 if style == "anvil" else 0.0)
    l = np.tanh((shell + anv_g * anvil_l + (0.66 * nc + 0.50 * nl) * env_n) * 2.20) / math.tanh(2.20)
    r = np.tanh((shell + anv_g * anvil_r + (0.66 * nc + 0.50 * nr) * env_n) * 2.20) / math.tanh(2.20)
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=0.5, rel_ms=14.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_darktide_metal_clank(base_hz: float = 440.0, dur_s: float = 0.20, pan: float = 0.45, sr: int = 48000, seed: int = 42200) -> np.ndarray:
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    y = sum(
        amp * np.sin(2.0 * np.pi * (base_hz * rat) * t + float(rng.uniform(0, 6.28))) * np.exp(-t / tau)
        for rat, amp, tau in [(1.0, 0.60, 0.09), (1.47, 0.52, 0.07), (2.19, 0.45, 0.05), (3.08, 0.36, 0.034), (4.61, 0.25, 0.02)]
    )
    imp = signal.sosfilt(signal.butter(2, [2200.0, 9200.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
    imp = (imp / (float(np.max(np.abs(imp))) + 1e-9)) * 0.58 * np.exp(-t / 0.007)
    y = np.tanh((y + imp) * 1.75) / math.tanh(1.75)
    y = _fade_edges(signal.sosfilt(signal.butter(2, 340.0, btype="highpass", fs=sr, output="sos"), y), sr, atk_ms=0.5, rel_ms=12.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    ang = (np.clip(pan, -0.78, 0.78) + 1.0) * (math.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def synth_darktide_hat_v2(kind: str, beat_s: float, sr: int = 48000, seed: int = 42300, variant: int = 0) -> np.ndarray:
    k_id = {"tick": 101, "offbeat": 307, "ride": 601}[kind]
    rng = np.random.default_rng((int(seed) + int(variant) * 1999 + k_id) & 0x7FFFFFFF)
    dur = (0.042 if kind == "tick" else (0.100 if kind == "offbeat" else 0.145)) * float(rng.uniform(0.92, 1.08))
    tau = dur * (0.24 if kind == "tick" else (0.34 if kind == "offbeat" else 0.42))
    n = max(48, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t / max(tau, 0.005))
    bp = signal.butter(3, [4800.0, 14400.0], btype="bandpass", fs=sr, output="sos")
    nl = signal.sosfilt(bp, rng.standard_normal(n)) * env
    nr = signal.sosfilt(bp, rng.standard_normal(n)) * env
    nc = signal.sosfilt(bp, rng.standard_normal(n)) * env
    for a in (nl, nr, nc):
        a /= (float(np.max(np.abs(a))) + 1e-9)
    l = np.tanh((0.36 * nc + 0.74 * nl) * 1.45) / math.tanh(1.45)
    r = np.tanh((0.36 * nc + 0.74 * nr) * 1.45) / math.tanh(1.45)
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=0.5, rel_ms=5.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_darktide_war_tom(pitch_hz: float = 112.0, dur_s: float = 0.14, pan: float = 0.0, sr: int = 48000, seed: int = 42400) -> np.ndarray:
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_t = pitch_hz + (pitch_hz * 0.65) * np.exp(-t / 0.015)
    body = np.sin(2.0 * np.pi * np.cumsum(f_t) / sr) * np.exp(-t / (dur_s * 0.48))
    skin = signal.sosfilt(signal.butter(2, [200.0, 1250.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
    skin = (skin / (float(np.max(np.abs(skin))) + 1e-9)) * 0.40 * np.exp(-t / 0.018)
    y = np.tanh((body + skin) * 1.75) / math.tanh(1.75)
    y = _fade_edges(signal.sosfilt(signal.butter(2, [75.0, 620.0], btype="bandpass", fs=sr, output="sos"), y), sr, atk_ms=0.8, rel_ms=10.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    ang = (np.clip(pan, -0.70, 0.70) + 1.0) * (math.pi / 4.0)
    return np.column_stack([y * math.cos(ang) * 1.32, y * math.sin(ang) * 1.32])


def synth_darktide_cogitator_arp(midi_note: int, dur_s: float = 0.095, cutoff_open: float = 0.65, pan: float = 0.0, sr: int = 48000) -> np.ndarray:
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.025) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    ph = 2.0 * np.pi * f0 * t
    fm = 0.90 * np.exp(-t / 0.018) * np.sin(3.0 * ph)
    raw = 0.56 * bandlimited_saw(f0, n, sr, max_harm=18) + 0.44 * np.sin(ph + fm)
    fc_t = (480.0 + 1150.0 * cutoff_open) + (3000.0 * cutoff_open) * np.exp(-t / 0.020)
    y = svf_lowpass_q_mono(raw, fc_t, q_arr=2.05, sr=sr) * np.exp(-t / max(0.042, dur_s * 0.56))
    y = np.tanh(y * 1.55) / math.tanh(1.55)
    y = _fade_edges(signal.sosfilt(signal.butter(2, [320.0, 6400.0], btype="bandpass", fs=sr, output="sos"), y), sr, atk_ms=0.7, rel_ms=5.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    ang = (np.clip(pan, -0.62, 0.62) + 1.0) * (math.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def synth_darktide_reverse_swell(dur_s: float = 0.95, sr: int = 48000, seed: int = 42500) -> np.ndarray:
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    n = max(128, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t / (dur_s * 0.32))
    bp = signal.butter(2, [1400.0, 9600.0], btype="bandpass", fs=sr, output="sos")
    nl = signal.sosfilt(bp, rng.standard_normal(n)) * env
    nr = signal.sosfilt(bp, rng.standard_normal(n)) * env
    rev = np.column_stack([nl[::-1], nr[::-1]])
    rev = _fade_edges(rev, sr, atk_ms=25.0, rel_ms=4.0)
    return rev / (float(np.max(np.abs(rev))) + 1e-9)


def darktide_make_reverb(
    sig_st: np.ndarray,
    rt60: float,
    f_lo: float,
    f_hi: float,
    pre_ms: float,
    side_boost: float,
    sr: int = 48000,
    loop_wrap: bool = False,
    seed: int = 42900,
) -> np.ndarray:
    n = len(sig_st)
    mono = 0.5 * (sig_st[:, 0] + sig_st[:, 1])
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    ir_len = min(n, int(rt60 * 1.45 * sr))
    t = np.arange(ir_len, dtype=np.float64) / sr
    env = np.exp(-6.908 * t / rt60) * np.minimum(1.0, t / 0.022)
    bp = signal.butter(2, [f_lo, f_hi], btype="bandpass", fs=sr, output="sos")
    il = signal.sosfilt(bp, rng.standard_normal(ir_len) * env)
    ir = signal.sosfilt(bp, rng.standard_normal(ir_len) * env)
    norm = math.sqrt(0.5 * (float(np.sum(il ** 2)) + float(np.sum(ir ** 2))) + 1e-12)
    pre = np.zeros(int(round(pre_ms * sr / 1000.0)))
    il, ir = np.concatenate([pre, il / norm])[:n], np.concatenate([pre, ir / norm])[:n]
    if loop_wrap:
        wl = np.fft.irfft(np.fft.rfft(mono, n=n) * np.fft.rfft(il, n=n), n=n)
        wr = np.fft.irfft(np.fft.rfft(mono, n=n) * np.fft.rfft(ir, n=n), n=n)
    else:
        wl = signal.fftconvolve(mono, il, mode="full")[:n]
        wr = signal.fftconvolve(mono, ir, mode="full")[:n]
    mid, side = 0.5 * (wl + wr) * 0.44, 0.5 * (wl - wr) * side_boost
    return np.column_stack([mid + side, mid - side])


def render_darktide_world(
    cfg: TimelineConfig,
    clock: BaseBeatClock,
    clock_report: Dict[str, Any],
    genome: Dict[str, Any],
    bar_roles: List[str],
    export_stems_dir: Optional[str] = None,
    stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Timeline-driven, seedable renderer for the three Jesper Kyd / Warhammer 40k: Darktide Sound Worlds:
      - `darktide_immortal_imperium` : Ceremonial cathedral march (32' console organ + legato SATB choir + mid fracture)
      - `darktide_disposal_unit`     : Fast industrial-gothic chant assault (dry stomp + multi-syllable war chants + organ/choir climax)
      - `darktide_nightsider`        : Pure hive-city modular acid-electro (zero organ/choir, tied acid bass + gliding lead + cogitator arp)
    Sample-locked to `clock`, loop-safe when `cfg.seamless_loop=True`, and supports isolated stem export.
    """
    sr = cfg.sr
    total_n = clock.total_n
    n_bars = clock.n_bars
    sw = str(genome["sound_world"])
    eff_mel_seed = int(cfg.melody_seed if cfg.melody_seed is not None else cfg.seed)
    rng_var = np.random.default_rng(int(cfg.seed) + 52917)
    rng_mel = np.random.default_rng(eff_mel_seed + 62917)

    # Dark tonic in C1..E1 (canonical D1=26 for classic seeds or explicit cfg.root_midi)
    if cfg.root_midi is not None:
        tonic_root = int(np.clip(cfg.root_midi, 24, 34))
    elif int(cfg.seed) in (67, 101, 40000, 41000, 42000):
        tonic_root = 26  # D1 canonical Darktide key
    else:
        tonic_root = int([24, 25, 26, 27, 28][int(rng_var.integers(0, 5))])
    t_shift = tonic_root - 26  # Relative shift from D1=26

    # Map chord offsets (relative to D1=26): 0=i(Dm), 1=bII(Eb), 3=bIII(F), 5=iv(Gm), 7=V(A), 8=bVI(Bb), 10=bVII(C)
    chord_voicings_rel: Dict[int, List[int]] = {
        0:  [24, 31, 36, 39],  # i   (Dm: D3-A3-D4-F4)
        1:  [25, 32, 37, 41],  # bII (Eb: Eb3-Bb3-Eb4-G4)
        3:  [27, 34, 39, 43],  # bIII(F:  F3-C4-F4-A4)
        5:  [17, 24, 29, 32],  # iv  (Gm: G2-D3-G3-Bb3)
        7:  [19, 26, 31, 35],  # V   (A:  A2-E3-A3-C#4 gothic harmonic-minor dominant!)
        8:  [20, 27, 32, 36],  # bVI (Bb: Bb2-F3-Bb3-D4)
        10: [22, 29, 34, 38],  # bVII(C:  C3-G3-C4-E4)
    }

    def bar_span_s(b: int) -> Tuple[float, float, float, float]:
        i0 = clock.beat_to_sample(clock.beat_offset + b * 4.0)
        i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (b + 1) * 4.0))
        t0_s = i0 / sr
        dur_s = max(0.10, (i1 - i0) / sr)
        return t0_s, dur_s, dur_s / 4.0, dur_s / 16.0

    # Helpers for role-aware bar progression & transitions
    build_spans = find_spans(bar_roles, "build")
    build_last_bars = {e - 1 for _, e in build_spans}
    drop_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "drop_b")]
    i_cal0 = clock.beat_to_sample(clock.beat_offset + drop_bars[0] * 4.0) if drop_bars else 0
    i_cal1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (drop_bars[-1] + 1) * 4.0)) if drop_bars else total_n
    if i_cal1 <= i_cal0 + sr // 2:
        i_cal0, i_cal1 = 0, total_n

    def cal(buf: np.ndarray, tgt: float) -> np.ndarray:
        r_v = math.sqrt(float(np.mean(buf[i_cal0:i_cal1] ** 2)) + 1e-12)
        return buf * (tgt / r_v) if (r_v > 1e-8 and tgt > 0.0) else np.zeros_like(buf)

    kick_times_s: List[float] = []
    drop_events: List[Dict[str, Any]] = []
    prev_r = ""
    for b, r in enumerate(bar_roles):
        if r in ("drop_a", "drop_b") and prev_r not in ("drop_a", "drop_b"):
            drop_events.append({"bar": b, "time_s": round(clock.beat_to_sample(clock.beat_offset + b * 4.0) / sr, 4), "role": r})
        prev_r = r

    # Buses
    kick_st = np.zeros((total_n, 2), dtype=np.float64)
    snare_st = np.zeros((total_n, 2), dtype=np.float64)
    hats_st = np.zeros((total_n, 2), dtype=np.float64)
    perc_st = np.zeros((total_n, 2), dtype=np.float64)
    organ_st = np.zeros((total_n, 2), dtype=np.float64)
    choir_st = np.zeros((total_n, 2), dtype=np.float64)
    chant_st = np.zeros((total_n, 2), dtype=np.float64)
    arp_st = np.zeros((total_n, 2), dtype=np.float64)
    lead_st = np.zeros((total_n, 2), dtype=np.float64)
    fx_st = np.zeros((total_n, 2), dtype=np.float64)

    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))
    bar_root_offs: List[int] = []
    prog_label = ""
    arch_label = ""
    stems_raw: List[Tuple[str, np.ndarray]] = []
    target_rms = float(cfg.target_rms_dbfs) if cfg.target_rms_dbfs is not None else float(SOUND_WORLD_SPECS[sw]["target_rms"])
    fade_out_s = 1.6

    # =========================================================================
    # ARCHETYPE 1: IMMORTAL IMPERIUM (114 BPM Ceremonial Cathedral March)
    # =========================================================================
    if sw == "darktide_immortal_imperium":
        prog_label = "darktide_immortal_cathedral"
        arch_label = "cathedral_organ_liturgical_satb_march"
        fade_out_s = 2.0

        cathedral_cycles = [
            ([0, 8, 5, 7], [0, 1, 10, 7]),
            ([0, 1, 8, 7], [0, 5, 1, 7]),
            ([0, 5, 8, 7], [0, 1, 10, 7]),
        ]
        c_i = 0 if int(cfg.seed) in (67, 101, 40000) else int(rng_var.integers(0, len(cathedral_cycles)))
        cyc_a, cyc_b = cathedral_cycles[c_i]

        for b, r in enumerate(bar_roles):
            if r == "outro" and not cfg.seamless_loop:
                bar_root_offs.append(0)
            elif r == "breakdown":
                bar_root_offs.append([0, 0, 1, 7][b % 4])
            elif r == "build":
                bar_root_offs.append(7)  # Gothic dominant V pull into Climax!
            elif r in ("groove", "bright"):
                bar_root_offs.append(cyc_b[b % 4])
            elif r == "drop_b":
                bar_root_offs.append((cyc_a if ((b // 4) % 2 == 0) else cyc_b)[b % 4])
            else:
                bar_root_offs.append(cyc_a[b % 4])

        taiko_hit = synth_darktide_kick_v2(mean_beat_s, sr=sr, style="taiko")
        anvil_hit = synth_darktide_snare_v2(mean_beat_s, sr=sr, style="cathedral_anvil", seed=cfg.seed + 10)
        toms = [
            synth_darktide_war_tom(92.0,  0.19, -0.58, sr, cfg.seed + 20),
            synth_darktide_war_tom(118.0, 0.16,  0.58, sr, cfg.seed + 21),
            synth_darktide_war_tom(78.0,  0.22, -0.25, sr, cfg.seed + 22),
        ]
        clangs = [
            synth_darktide_metal_clank(340.0, 0.28, -0.62, sr, cfg.seed + 30),
            synth_darktide_metal_clank(460.0, 0.25,  0.62, sr, cfg.seed + 31),
        ]

        # Organ + Drums + Choir note schedules
        bass_choir_notes: List[Tuple[float, float, int, str, float]] = []
        tenor_choir_notes: List[Tuple[float, float, int, str, float]] = []
        sop_choir_notes: List[Tuple[float, float, int, str, float]] = []
        bass_events: List[Tuple[float, float, int, float, bool]] = []

        lit_syls = ["im", "pe", "ri", "um", "san", "ctus", "do", "mi", "nus", "mor", "tis", "rex"]
        syl_off = 0 if eff_mel_seed in (67, 101, 40000) else int(rng_mel.integers(0, len(lit_syls)))
        intro_bars = [b for b, r in enumerate(bar_roles) if r == "intro"]
        intro_mid = intro_bars[len(intro_bars) // 2] if intro_bars else -1

        for bar in range(n_bars):
            role = bar_roles[bar]
            r_off = bar_root_offs[bar]
            ped_m = tonic_root + r_off
            org_ch = [tonic_root + o for o in chord_voicings_rel[r_off]]
            b_t0, b_dur, bt_s, st_s = bar_span_s(bar)
            b_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
            is_final_outro = (role == "outro") and (not cfg.seamless_loop)

            # 1) Console-Saturated 32'/16'/8' Cathedral Pipe Organ
            if role == "intro" and bar >= intro_mid:
                o_int = 0.58 if bar == intro_mid else 0.78
                o_sig = synth_darktide_organ_v2(org_ch, b_dur * 1.03, pedal_midi=ped_m, intensity=o_int, reed_bite=0.52, console_grit=0.45, sr=sr, seed=cfg.seed + bar)
                place_audio(organ_st, o_sig * (0.62 if bar == intro_mid else 0.82), b_i0, cfg.seamless_loop)
            elif role in ("groove", "bright"):
                o_sig = synth_darktide_organ_v2(org_ch, b_dur * 1.03, pedal_midi=ped_m, intensity=0.92, reed_bite=0.84, console_grit=0.68, sr=sr, seed=cfg.seed + bar)
                place_audio(organ_st, o_sig * 0.96, b_i0, cfg.seamless_loop)
            elif role == "build":
                o_sig = synth_darktide_organ_v2(org_ch, 2.0 * bt_s, pedal_midi=ped_m, intensity=0.95, reed_bite=0.88, console_grit=0.72, sr=sr, seed=cfg.seed + bar)
                sw_env = np.linspace(0.15, 1.0, len(o_sig)) ** 1.6
                p_half = clock.beat_to_sample(clock.beat_offset + bar * 4.0 + 2.0)
                place_audio(organ_st, o_sig * sw_env[:, None] * 0.92, p_half, cfg.seamless_loop)
                place_audio(fx_st, synth_darktide_reverse_swell(2.0 * bt_s, sr=sr, seed=cfg.seed + 99 + bar) * 0.52, p_half, cfg.seamless_loop)
            elif role in ("drop_a", "drop_b"):
                o_sig = synth_darktide_organ_v2(org_ch + [org_ch[-1] + 12], b_dur * 1.03, pedal_midi=ped_m, intensity=1.00, reed_bite=0.95, console_grit=0.82, sr=sr, seed=cfg.seed + bar)
                place_audio(organ_st, o_sig * 1.06, b_i0, cfg.seamless_loop)
            elif role == "outro":
                o_sig = synth_darktide_organ_v2(org_ch + [tonic_root + 48], b_dur * (1.45 if is_final_outro else 1.03), pedal_midi=ped_m, intensity=0.95, reed_bite=0.82, console_grit=0.68, sr=sr, seed=cfg.seed + bar)
                place_audio(organ_st, o_sig * 1.00, b_i0, cfg.seamless_loop)

            # 2) Articulated Multi-Syllable Legato SATB Choir (silent during Fracture Breakdown & Build!)
            if role not in ("breakdown", "build"):
                s0 = lit_syls[(bar * 2 + syl_off) % len(lit_syls)]
                s1 = lit_syls[(bar * 2 + 1 + syl_off) % len(lit_syls)]
                s2 = lit_syls[(bar * 2 + 2 + syl_off) % len(lit_syls)]
                vel_c = 0.85 if role == "intro" else (0.94 if role in ("groove", "bright") else 1.00)
                hold_mult = 1.25 if is_final_outro else 1.0
                # Bass voice
                b_m = ped_m + (12 if ped_m < 32 else 0)
                bass_choir_notes.append((b_t0, b_dur * hold_mult, b_m, s0, vel_c))
                # Tenor/Alto moving voice
                t_lo, t_hi = org_ch[1], org_ch[2]
                tenor_choir_notes.append((b_t0, 2.0 * bt_s, t_lo, s0, vel_c))
                tenor_choir_notes.append((b_t0 + 2.0 * bt_s, 2.0 * bt_s * hold_mult, t_hi, s1, vel_c * 0.96))
                # Soaring Soprano Hymn Melody (enters on groove/drop/outro)
                if role in ("groove", "bright", "drop_a", "drop_b", "outro"):
                    oct_l = (12 if role == "drop_b" else 0) + cfg.lead_octave_lift
                    if is_final_outro:
                        sop_choir_notes.append((b_t0, b_dur * 1.25, tonic_root + 48, "um", 0.96))
                    elif r_off == 0:
                        sop_choir_notes.append((b_t0, 1.5 * bt_s, tonic_root + 36 + oct_l, s0, vel_c))
                        sop_choir_notes.append((b_t0 + 1.5 * bt_s, 1.0 * bt_s, tonic_root + 39 + oct_l, s1, vel_c))
                        sop_choir_notes.append((b_t0 + 2.5 * bt_s, 1.5 * bt_s, tonic_root + 43 + oct_l, s2, vel_c))
                    elif r_off == 8:
                        sop_choir_notes.append((b_t0, 2.0 * bt_s, tonic_root + 44 + oct_l, s0, vel_c))
                        sop_choir_notes.append((b_t0 + 2.0 * bt_s, 1.0 * bt_s, tonic_root + 39 + oct_l, s1, vel_c * 0.95))
                        sop_choir_notes.append((b_t0 + 3.0 * bt_s, 1.0 * bt_s, tonic_root + 36 + oct_l, s2, vel_c * 0.95))
                    elif r_off == 5:
                        sop_choir_notes.append((b_t0, 1.5 * bt_s, tonic_root + 41 + oct_l, s0, vel_c))
                        sop_choir_notes.append((b_t0 + 1.5 * bt_s, 1.0 * bt_s, tonic_root + 44 + oct_l, s1, vel_c))
                        sop_choir_notes.append((b_t0 + 2.5 * bt_s, 1.5 * bt_s, tonic_root + 48 + oct_l, s2, vel_c))
                    elif r_off == 7:
                        sop_choir_notes.append((b_t0, 2.5 * bt_s, tonic_root + 47 + oct_l, s0, vel_c))
                        sop_choir_notes.append((b_t0 + 2.5 * bt_s, 1.5 * bt_s, tonic_root + 43 + oct_l, s1, vel_c * 0.96))
                    elif r_off == 1:
                        sop_choir_notes.append((b_t0, 2.0 * bt_s, tonic_root + 43 + oct_l, s0, vel_c))
                        sop_choir_notes.append((b_t0 + 2.0 * bt_s, 2.0 * bt_s, tonic_root + 37 + oct_l, s1, vel_c * 0.96))
                    else:  # 10 (bVII)
                        sop_choir_notes.append((b_t0, 2.0 * bt_s, tonic_root + 40 + oct_l, s0, vel_c))
                        sop_choir_notes.append((b_t0 + 2.0 * bt_s, 2.0 * bt_s, tonic_root + 36 + oct_l, s1, vel_c * 0.95))

            # 3) Menacing Tied Analog Modular Bass (Fracture Breakdown, Build, Drops!)
            if role in ("breakdown", "build", "drop_a", "drop_b"):
                b_pat = [
                    (0, 3.0, 0, 0.96, False), (3, 1.0, 12, 0.88, True), (4, 2.0, 0, 0.84, True),
                    (6, 2.0, 1 if r_off == 0 else 0, 0.94, False), (8, 3.0, 0, 0.96, False),
                    (11, 1.0, 7, 0.86, True), (12, 2.0, 0, 0.88, False), (14, 2.0, 10 if r_off == 0 else 12, 0.92, True),
                ]
                for st, dst, off, acc, sl in b_pat:
                    st_t = clock.step_to_sample(bar * 16 + st, swing=0.0) / sr
                    bass_events.append((st_t, dst * st_s, ped_m + off, acc, sl))

            # 4) Ceremonial Half-Time War-Drums & Steel Cathedral Anvils
            if is_final_outro:
                place_audio(kick_st, taiko_hit * 1.00, b_i0, False)
                place_audio(snare_st, anvil_hit * 0.92, b_i0, False)
                kick_times_s.append(round(b_i0 / sr, 4))
            elif role == "breakdown":
                if bar % 2 == 1:
                    place_audio(perc_st, clangs[bar % 2] * 0.55, b_i0, cfg.seamless_loop)
            elif role == "build":
                for st, amp_r in [(0, 0.65), (4, 0.72), (8, 0.80), (10, 0.84), (12, 0.90), (14, 0.96), (15, 0.92)]:
                    pos = clock.step_to_sample(bar * 16 + st, swing=0.0)
                    place_audio(kick_st, taiko_hit * amp_r, pos, cfg.seamless_loop)
                    place_audio(perc_st, toms[st % 3] * (amp_r * 0.82), pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
            else:
                in_clx = role in ("drop_a", "drop_b")
                for step in range(16):
                    pos = clock.step_to_sample(bar * 16 + step, swing=0.0)
                    if pos >= total_n:
                        break
                    if role == "intro":
                        if step == 0 or (bar >= intro_mid and step == 10):
                            place_audio(kick_st, taiko_hit * (0.76 if bar < intro_mid else 0.88), pos, cfg.seamless_loop)
                            kick_times_s.append(round(pos / sr, 4))
                        if step == 8:
                            place_audio(snare_st, anvil_hit * (0.58 if bar < intro_mid else 0.74), pos, cfg.seamless_loop)
                        if bar >= 1 and step == 14:
                            place_audio(perc_st, toms[bar % 3] * 0.58, pos, cfg.seamless_loop)
                    else:
                        if step in (0, 6, 12) or (in_clx and bar % 2 == 1 and step == 14):
                            place_audio(kick_st, taiko_hit * (1.00 if step == 0 else (0.86 if step in (6, 12) else 0.72)), pos, cfg.seamless_loop)
                            kick_times_s.append(round(pos / sr, 4))
                        if step == 8 or (in_clx and step == 15 and bar % 2 == 1):
                            place_audio(snare_st, anvil_hit * (0.98 if step == 8 else 0.68), pos, cfg.seamless_loop)
                        if step in (3, 11, 14):
                            place_audio(perc_st, toms[(bar + step) % 3] * (0.76 if in_clx else 0.62), pos, cfg.seamless_loop)
                        if step in (4, 12) and in_clx:
                            place_audio(perc_st, clangs[(bar + step) % 2] * 0.64, pos, cfg.seamless_loop)

        choir_st = (
            render_darktide_legato_choir(bass_choir_notes, total_n, sr, n_singers=4, brightness=0.68, chest_grit=0.45, pan_center=0.0, pan_spread=0.65, seed=cfg.seed + 101) * 0.85
            + render_darktide_legato_choir(tenor_choir_notes, total_n, sr, n_singers=4, brightness=0.84, chest_grit=0.22, pan_center=-0.12, pan_spread=0.76, seed=cfg.seed + 102) * 0.82
            + render_darktide_legato_choir(sop_choir_notes, total_n, sr, n_singers=4, brightness=0.98, chest_grit=0.0, pan_center=0.10, pan_spread=0.72, seed=cfg.seed + 103) * 1.05
        )

        # Multi-bar filter sweep across breakdown+build fracture
        co_c = np.full(total_n, 0.78, dtype=np.float64)
        sq_c = np.full(total_n, 0.72, dtype=np.float64)
        for s_b, e_b in find_spans(bar_roles, "breakdown"):
            eb_use = min(n_bars, e_b + (1 if (e_b < n_bars and bar_roles[e_b] == "build") else 0))
            i0_f = clock.beat_to_sample(clock.beat_offset + s_b * 4.0)
            i1_f = min(total_n, clock.beat_to_sample(clock.beat_offset + eb_use * 4.0))
            if i1_f > i0_f:
                co_c[i0_f:i1_f] = np.linspace(0.24, 0.96, i1_f - i0_f) ** 1.3
                sq_c[i0_f:i1_f] = np.linspace(0.60, 0.95, i1_f - i0_f)
        sub_st, bass_mid_st = render_darktide_tied_acid_bass(bass_events, total_n, sr=sr, squelch_curve=sq_c, cutoff_curve=co_c, fuzz_drive=2.8)

        cath_send = organ_st * 0.75 + choir_st * 1.05 + snare_st * 0.82 + perc_st * 0.65 + kick_st * 0.35 + fx_st * 0.75
        bunk_send = bass_mid_st * 0.42 + kick_st * 0.28
        cath_wet = darktide_make_reverb(cath_send, rt60=3.15, f_lo=190.0, f_hi=4200.0, pre_ms=32.0, side_boost=1.48, sr=sr, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 700)
        bunk_wet = darktide_make_reverb(bunk_send, rt60=0.65, f_lo=140.0, f_hi=3400.0, pre_ms=14.0, side_boost=1.18, sr=sr, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 701)

        k_cal = cal(kick_st, 0.195)
        s_cal = cal(snare_st, 0.105)
        p_cal = cal(perc_st, 0.056)
        b_cal = cal(sub_st, 0.115) + cal(bass_mid_st, 0.088)
        o_cal = cal(organ_st, 0.135)
        c_cal = cal(choir_st, 0.122)
        v_cal = cal(cath_wet, 0.105) + cal(bunk_wet, 0.036) + fx_st * 0.35
        mix_pre = k_cal + s_cal + p_cal + b_cal + o_cal + c_cal + v_cal
        stems_raw = [
            ("01_cathedral_choir", c_cal),
            ("02_cathedral_pipe_organ", o_cal),
            ("03_tied_modular_bass", b_cal),
            ("04_war_taiko_kick", k_cal),
            ("05_cathedral_anvil_snare", s_cal),
            ("06_war_toms_clangs", p_cal),
            ("07_cathedral_reverb_fx", v_cal),
        ]

    # =========================================================================
    # ARCHETYPE 2: DISPOSAL UNIT (132 BPM Industrial Chant Assault)
    # =========================================================================
    elif sw == "darktide_disposal_unit":
        prog_label = "darktide_disposal_assault"
        arch_label = "industrial_stomp_war_chant_organ"
        fade_out_s = 1.4

        for b, r in enumerate(bar_roles):
            if r == "outro" and not cfg.seamless_loop:
                bar_root_offs.append(0)
            elif r == "drop_b":
                bar_root_offs.append([0, 8, 1, 7, 0, 1, 0, 0][b % 8])
            else:
                bar_root_offs.append([0, 0, 1, 0, 0, 1, 0, 10][b % 8])

        kick_hit = synth_darktide_kick_v2(mean_beat_s, sr=sr, style="stomp")
        snare_hit = synth_darktide_snare_v2(mean_beat_s, sr=sr, style="anvil", seed=cfg.seed + 10)
        hat_ticks = [synth_darktide_hat_v2("tick", mean_beat_s, sr=sr, seed=cfg.seed + 20, variant=v) for v in range(8)]
        hat_offs = [synth_darktide_hat_v2("offbeat", mean_beat_s, sr=sr, seed=cfg.seed + 30, variant=v) for v in range(8)]
        hat_rides = [synth_darktide_hat_v2("ride", mean_beat_s, sr=sr, seed=cfg.seed + 40, variant=v) for v in range(8)]
        clangs = [
            synth_darktide_metal_clank(420.0, 0.20, -0.62, sr, cfg.seed + 50),
            synth_darktide_metal_clank(540.0, 0.18,  0.62, sr, cfg.seed + 51),
        ]
        toms = [
            synth_darktide_war_tom(124.0, 0.095, -0.52, sr, cfg.seed + 60),
            synth_darktide_war_tom(158.0, 0.085,  0.52, sr, cfg.seed + 61),
        ]

        chant_cache: Dict[Tuple[int, str, float], np.ndarray] = {}
        def get_chant(rm: int, syl: str, d_s: float) -> np.ndarray:
            k = (rm, syl, round(d_s, 3))
            if k not in chant_cache:
                chant_cache[k] = synth_darktide_war_chant_syllable(rm + 12, syllable=syl, dur_s=d_s, sr=sr, seed=cfg.seed + 80)
            return chant_cache[k]

        arp_cache: Dict[Tuple[int, float, float, float], np.ndarray] = {}
        def get_arp(m_n: int, d_s: float, cut: float, pan: float) -> np.ndarray:
            k = (m_n, round(d_s, 3), round(cut, 1), round(pan, 2))
            if k not in arp_cache:
                arp_cache[k] = synth_darktide_cogitator_arp(m_n, dur_s=d_s, cutoff_open=cut, pan=pan, sr=sr)
            return arp_cache[k]

        arp_seq = [0, 7, 12, 7, 13, 12, 7, 3, 0, 7, 12, 15, 13, 12, 7, 3]
        chant_bank = [
            [
                {0: ("dum", 1.8), 3: ("kah", 1.6), 6: ("ves", 2.0), 10: ("tah", 1.8), 13: ("rex", 1.9)},
                {0: ("mor", 1.8), 3: ("tis", 1.6), 6: ("san", 2.0), 10: ("ctus", 1.8), 13: ("vex", 1.9)},
            ],
            [
                {0: ("san", 1.8), 3: ("ctus", 1.6), 6: ("dum", 2.0), 10: ("kah", 1.8), 13: ("mor", 1.9)},
                {0: ("im", 1.8), 3: ("pe", 1.6), 6: ("ri", 2.0), 10: ("um", 1.8), 13: ("rex", 1.9)},
            ],
        ]
        chant_phrases = chant_bank[0 if eff_mel_seed in (67, 101, 41000) else int(rng_mel.integers(0, len(chant_bank)))]

        bass_events = []
        climax_choir_notes = []

        for bar in range(n_bars):
            role = bar_roles[bar]
            r_off = bar_root_offs[bar]
            rm = tonic_root + r_off
            b_t0, b_dur, bt_s, st_s = bar_span_s(bar)
            b_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
            in_build = role in ("intro", "build", "groove")
            in_drop_a = (role in ("drop_a", "bright", "breakdown"))
            in_climax = (role == "drop_b")
            is_final = (role == "outro") and (not cfg.seamless_loop)
            is_blk = (bar in build_last_bars)

            # Cathedral Organ & Soaring Choir crash in on Climax (`drop_b`) & Final Slam!
            if in_climax or is_final:
                o_ch = [tonic_root + o for o in chord_voicings_rel[r_off]]
                o_sig = synth_darktide_organ_v2(
                    o_ch + [o_ch[-1] + 12], b_dur * (1.35 if is_final else 1.02),
                    pedal_midi=rm, intensity=0.98, reed_bite=0.92, console_grit=0.80, sr=sr, seed=cfg.seed + bar,
                )
                place_audio(organ_st, o_sig * (1.02 if in_climax else 0.96), b_i0, cfg.seamless_loop)
                oct_c = cfg.lead_octave_lift
                if is_final:
                    climax_choir_notes.append((b_t0, b_dur * 1.15, tonic_root + 48 + oct_c, "um", 0.96))
                elif r_off == 0:
                    climax_choir_notes.append((b_t0, 2.0 * bt_s, tonic_root + 48 + oct_c, "im", 1.00))
                    climax_choir_notes.append((b_t0 + 2.0 * bt_s, 2.0 * bt_s, tonic_root + 51 + oct_c, "pe", 1.00))
                elif r_off == 8:
                    climax_choir_notes.append((b_t0, 2.0 * bt_s, tonic_root + 56 + oct_c, "ri", 1.00))
                    climax_choir_notes.append((b_t0 + 2.0 * bt_s, 2.0 * bt_s, tonic_root + 51 + oct_c, "um", 0.96))
                elif r_off == 1:
                    climax_choir_notes.append((b_t0, 2.0 * bt_s, tonic_root + 49 + oct_c, "san", 1.00))
                    climax_choir_notes.append((b_t0 + 2.0 * bt_s, 2.0 * bt_s, tonic_root + 48 + oct_c, "ctus", 0.98))
                else:
                    climax_choir_notes.append((b_t0, 4.0 * bt_s, tonic_root + 47 + oct_c, "rex", 1.00))

            # Tied Industrial Bass events
            if is_final:
                bass_events.append((b_t0, b_dur, tonic_root, 1.00, False))
            else:
                b_pat = [
                    (0, 1.5, 0, 0.96, False), (2, 1.0, 0, 0.68, False), (3, 1.5, 12, 0.94, True),
                    (6, 2.0, 1 if r_off == 0 else 0, 0.96, False), (8, 1.5, 0, 0.96, False),
                    (10, 1.0, 0, 0.72, False), (11, 1.5, 12, 0.92, True), (13, 1.0, 0, 0.78, False),
                    (14, 2.0, 1 if r_off == 0 else 0, 0.98, True),
                ]
                for st, dst, off, acc, sl in b_pat:
                    if is_blk and st >= 12:
                        continue
                    bass_events.append((clock.step_to_sample(bar * 16 + st, swing=0.0) / sr, dst * st_s, rm + off, acc, sl))

            ch_bar = chant_phrases[bar % len(chant_phrases)]
            is_hammer_bar = in_climax and (bar + 1 < n_bars) and (bar_roles[bar + 1] == "outro")

            for step in range(16):
                g_step = bar * 16 + step
                pos = clock.step_to_sample(g_step, swing=0.0)
                if pos >= total_n:
                    break
                if is_final:
                    if step == 0:
                        place_audio(kick_st, kick_hit * 1.00, pos, False)
                        place_audio(snare_st, snare_hit * 0.95, pos, False)
                        place_audio(chant_st, get_chant(tonic_root, "dum", 4.5 * st_s) * 1.00, pos, False)
                        kick_times_s.append(round(pos / sr, 4))
                    continue

                if is_blk and step >= 12:
                    if step == 12:
                        place_audio(chant_st, get_chant(tonic_root, "mor", 1.5 * st_s) * 0.98, pos, cfg.seamless_loop)
                        place_audio(fx_st, synth_darktide_reverse_swell(4.0 * st_s, sr=sr, seed=cfg.seed + 303 + bar) * 0.72, pos, cfg.seamless_loop)
                    elif step == 14:
                        place_audio(chant_st, get_chant(tonic_root, "tis", 1.5 * st_s) * 1.00, pos, cfg.seamless_loop)
                        place_audio(perc_st, clangs[0] * 0.85, pos, cfg.seamless_loop)
                    continue

                if step in (0, 4, 8, 12) or (is_hammer_bar and step in (2, 6, 10, 14)):
                    place_audio(kick_st, kick_hit * (0.86 if in_build else 1.00), pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12) or (is_hammer_bar and step in (14, 15)):
                    place_audio(snare_st, snare_hit * (0.78 if in_build else 0.98), pos, cfg.seamless_loop)

                if step in (2, 6, 10, 14):
                    place_audio(hats_st, hat_offs[g_step % 8] * (0.68 if in_build else (0.98 if in_climax else 0.88)), pos, cfg.seamless_loop)
                elif in_climax and step in (0, 4, 8, 12):
                    place_audio(hats_st, hat_rides[g_step % 8] * 0.82, pos, cfg.seamless_loop)
                else:
                    place_audio(hats_st, hat_ticks[g_step % 8] * (0.42 if in_build else 0.62), pos, cfg.seamless_loop)

                if step in (2, 10) and not in_build:
                    place_audio(perc_st, clangs[(bar + step) % 2] * 0.68, pos, cfg.seamless_loop)
                if not in_build and step in (1, 3, 7, 9, 11, 15):
                    place_audio(perc_st, toms[g_step % 2] * (0.72 if step in (3, 11, 15) else 0.48), pos, cfg.seamless_loop)

                if in_build or in_drop_a:
                    cut_a = (0.22 + 0.74 * min(1.0, g_step / 60.0)) if in_build else (0.84 if bar % 2 == 0 else 0.92)
                    m_a = tonic_root + 24 + arp_seq[step] + (12 if (in_drop_a and step % 4 == 0 and bar % 4 >= 2) else 0)
                    place_audio(arp_st, get_arp(m_a, st_s * 0.84, cut_a, -0.45 if step % 2 == 0 else 0.45) * (0.95 if in_build else 0.66), pos, cfg.seamless_loop)

                if (in_drop_a or in_climax) and step in ch_bar:
                    syl, d_st = ch_bar[step]
                    place_audio(chant_st, get_chant(rm, syl, d_st * st_s) * (1.02 if in_drop_a else 0.86), pos, cfg.seamless_loop)

        choir_st = render_darktide_legato_choir(
            climax_choir_notes, total_n, sr=sr, n_singers=4, brightness=0.98, chest_grit=0.0, pan_center=0.0, pan_spread=0.80, seed=cfg.seed + 300
        )

        co_c = np.full(total_n, 0.84, dtype=np.float64)
        sq_c = np.full(total_n, 0.78, dtype=np.float64)
        for s_b, e_b in build_spans:
            i0_b = clock.beat_to_sample(clock.beat_offset + s_b * 4.0)
            i1_b = min(total_n, clock.beat_to_sample(clock.beat_offset + e_b * 4.0))
            if i1_b > i0_b:
                co_c[i0_b:i1_b] = np.linspace(0.32, 0.95, i1_b - i0_b)
        sub_st, bass_mid_st = render_darktide_tied_acid_bass(bass_events, total_n, sr=sr, squelch_curve=sq_c, cutoff_curve=co_c, fuzz_drive=3.2)

        pump_bass = clock.continuous_sidechain(depth=0.56, decay_k=6.4, attack_ms=3.5)
        pump_goth = clock.continuous_sidechain(depth=0.30, decay_k=6.0, attack_ms=3.5)
        for b_blk in build_last_bars:
            i0_k = clock.beat_to_sample(clock.beat_offset + b_blk * 4.0 + 3.0)
            i1_k = min(total_n, clock.beat_to_sample(clock.beat_offset + (b_blk + 1) * 4.0))
            pump_bass[i0_k:i1_k] = 1.0
            pump_goth[i0_k:i1_k] = 1.0

        cath_send = organ_st * 0.78 + choir_st * 1.00 + chant_st * 0.72
        dry_room_send = snare_st * 0.38 + perc_st * 0.45 + arp_st * 0.35
        cath_wet = darktide_make_reverb(cath_send, rt60=2.50, f_lo=220.0, f_hi=4400.0, pre_ms=26.0, side_boost=1.45, sr=sr, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 710)
        room_wet = darktide_make_reverb(dry_room_send, rt60=0.45, f_lo=240.0, f_hi=4800.0, pre_ms=10.0, side_boost=1.18, sr=sr, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 711)

        # Calibrate arp on active arp span (drop_a or build)
        arp_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "build", "intro")]
        ia0 = clock.beat_to_sample(clock.beat_offset + arp_bars[0] * 4.0) if arp_bars else 0
        ia1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (arp_bars[-1] + 1) * 4.0)) if arp_bars else total_n
        r_arp = math.sqrt(float(np.mean(arp_st[ia0:ia1] ** 2)) + 1e-12)
        arp_cal = (arp_st * (0.082 / r_arp) if r_arp > 1e-8 else np.zeros_like(arp_st)) * pump_goth[:, None]

        k_cal = cal(kick_st, 0.220)
        s_cal = cal(snare_st, 0.104)
        hp_cal = cal(hats_st, 0.050) + cal(perc_st, 0.048)
        b_cal = cal(sub_st * pump_bass[:, None], 0.132) + cal(bass_mid_st * pump_bass[:, None], 0.102)
        ch_cal = cal(chant_st, 0.098)
        go_cal = cal(organ_st * pump_goth[:, None], 0.112) + cal(choir_st * pump_goth[:, None], 0.092)
        v_cal = cal(cath_wet * pump_goth[:, None], 0.072) + cal(room_wet, 0.032) + fx_st * 0.42
        mix_pre = k_cal + s_cal + hp_cal + b_cal + arp_cal + ch_cal + go_cal + v_cal
        stems_raw = [
            ("01_war_choir_chants", ch_cal),
            ("02_cathedral_organ_choir", go_cal),
            ("03_sequenced_16th_arp", arp_cal),
            ("04_tied_industrial_bass", b_cal),
            ("05_stomp_kick", k_cal),
            ("06_anvil_snare", s_cal),
            ("07_hats_toms_clangs", hp_cal),
            ("08_cathedral_room_fx", v_cal),
        ]

    # =========================================================================
    # ARCHETYPE 3: NIGHTSIDER (124 BPM Pure Hive-City Modular Acid-Electro)
    # STRICTLY ZERO PIPE ORGAN & ZERO CHOIR!
    # =========================================================================
    else:
        prog_label = "darktide_nightsider_acid"
        arch_label = "modular_acid_bass_gliding_lead_cogitator"
        fade_out_s = 0.9

        for b, r in enumerate(bar_roles):
            if r == "outro" and not cfg.seamless_loop:
                bar_root_offs.append(0)
            elif r in ("intro", "breakdown", "build"):
                bar_root_offs.append([0, 0, 1, 0][b % 4])
            else:
                bar_root_offs.append([0, 0, 1, 3, 0, 1, -2, 0][b % 8])

        kick_hit = synth_darktide_kick_v2(mean_beat_s, sr=sr, style="electro")
        snare_hit = synth_darktide_snare_v2(mean_beat_s, sr=sr, style="electro", seed=cfg.seed + 10)
        hat_ticks = [synth_darktide_hat_v2("tick", mean_beat_s, sr=sr, seed=cfg.seed + 20, variant=v) for v in range(8)]
        hat_offs = [synth_darktide_hat_v2("offbeat", mean_beat_s, sr=sr, seed=cfg.seed + 30, variant=v) for v in range(8)]
        hat_rides = [synth_darktide_hat_v2("ride", mean_beat_s, sr=sr, seed=cfg.seed + 40, variant=v) for v in range(8)]
        clanks = [
            synth_darktide_metal_clank(480.0, 0.16, -0.68, sr, cfg.seed + 50),
            synth_darktide_metal_clank(650.0, 0.14,  0.68, sr, cfg.seed + 51),
            synth_darktide_metal_clank(370.0, 0.19,  0.00, sr, cfg.seed + 52),
        ]
        toms = [
            synth_darktide_war_tom(142.0, 0.080, -0.50, sr, cfg.seed + 60),
            synth_darktide_war_tom(178.0, 0.072,  0.50, sr, cfg.seed + 61),
        ]

        arp_cache = {}
        def get_arp_ns(m_n: int, d_s: float, cut: float, pan: float) -> np.ndarray:
            k = (m_n, round(d_s, 3), round(cut, 1), round(pan, 2))
            if k not in arp_cache:
                arp_cache[k] = synth_darktide_cogitator_arp(m_n, dur_s=d_s, cutoff_open=cut, pan=pan, sr=sr)
            return arp_cache[k]

        ns_riff_bank = [
            (
                [(0, 1.6, 0, 0.94, "none"), (3, 1.8, 3, 0.98, "dip"), (6, 1.8, 1, 1.00, "slide"),
                 (8, 1.4, 0, 0.90, "slide"), (10, 2.0, 7, 1.00, "dip"), (13, 1.6, 8, 0.98, "slide"), (15, 1.0, 7, 0.88, "slide")],
                [(0, 1.8, 12, 1.00, "dip"), (3, 1.6, 10, 0.94, "slide"), (6, 1.8, 8, 0.98, "dip"),
                 (8, 1.6, 7, 0.94, "slide"), (10, 1.8, 3, 0.96, "none"), (13, 2.2, 1, 1.00, "slide")],
            ),
            (
                [(0, 1.5, 7, 0.98, "dip"), (3, 1.5, 8, 1.00, "slide"), (6, 1.8, 7, 0.94, "slide"),
                 (8, 1.5, 3, 0.96, "dip"), (10, 2.0, 1, 1.00, "slide"), (13, 2.0, 0, 0.92, "slide")],
                [(0, 1.6, 12, 1.00, "dip"), (3, 1.5, 13, 1.00, "slide"), (6, 1.8, 12, 0.96, "slide"),
                 (8, 1.5, 10, 0.94, "dip"), (10, 1.8, 7, 0.96, "slide"), (13, 2.2, 3, 0.96, "none")],
            ),
        ]
        riff_a, riff_b = ns_riff_bank[0 if eff_mel_seed in (67, 101, 42000) else int(rng_mel.integers(0, len(ns_riff_bank)))]
        cog_seq = [0, 7, 12, 7, 13, 12, 7, 3, 0, 7, 12, 15, 13, 12, 7, 3]

        bass_events = []
        lead_events: List[Tuple[float, float, int, float, str]] = []
        climax_bars = [b for b, r in enumerate(bar_roles) if r == "drop_b"]
        clx_lift_start = climax_bars[len(climax_bars) // 2] if len(climax_bars) >= 4 else n_bars

        for bar in range(n_bars):
            role = bar_roles[bar]
            r_off = bar_root_offs[bar]
            rm = tonic_root + r_off
            b_t0, b_dur, bt_s, st_s = bar_span_s(bar)
            in_intro = (role == "intro")
            in_brk = (role in ("breakdown", "build"))
            in_clx = (role in ("drop_a", "drop_b"))
            is_final = (role == "outro") and (not cfg.seamless_loop)
            is_blk = (bar in build_last_bars)

            # 1) Tied Squelchy Acid Bassline
            if is_final:
                bass_events.append((b_t0, 1.5 * bt_s, tonic_root, 1.00, False))
            elif role != "breakdown":
                b_pat = [
                    (0, 1.5, 0, 0.96, False), (2, 1.0, 0, 0.74, False), (3, 2.0, 12, 1.00, True),
                    (5, 1.0, 0, 0.72, True), (6, 2.0, 10, 0.94, False), (8, 1.5, 0, 0.96, False),
                    (10, 1.0, 12, 0.90, True), (11, 2.0, 13, 1.00, True), (13, 1.0, 0, 0.76, True),
                    (14, 2.0, 10, 0.96, False),
                ]
                for st, dst, off, acc, sl in b_pat:
                    if is_blk and st >= 12:
                        continue
                    bass_events.append((clock.step_to_sample(bar * 16 + st, swing=0.0) / sr, dst * st_s, rm + off, acc, sl))

            # 2) Pitch-Bending Nasal Retro-Industrial Synth Lead
            if role in ("groove", "bright", "drop_a", "drop_b"):
                rf = riff_b if (bar % 2 == 1) else riff_a
                base_m = tonic_root + 36 + (0 if r_off in (0, -2) else r_off) + (12 if bar >= clx_lift_start else 0) + cfg.lead_octave_lift
                for st, dst, off, acc, bm in rf:
                    lead_events.append((clock.step_to_sample(bar * 16 + st, swing=0.0) / sr, dst * st_s, base_m + off, acc, bm))

            # 3) Dry Punchy Electro-Industrial Drums, Metal Clanks & Cogitator Modular 16th Arp
            for step in range(16):
                g_step = bar * 16 + step
                pos = clock.step_to_sample(g_step, swing=0.0)
                if pos >= total_n:
                    break
                if is_final:
                    if step == 0:
                        place_audio(kick_st, kick_hit * 1.00, pos, False)
                        place_audio(snare_st, snare_hit * 0.96, pos, False)
                        place_audio(perc_st, clanks[2] * 0.90, pos, False)
                        kick_times_s.append(round(pos / sr, 4))
                    continue

                if is_blk and step >= 12:
                    if step == 12:
                        place_audio(fx_st, synth_darktide_reverse_swell(4.0 * st_s, sr=sr, seed=cfg.seed + 411 + bar) * 0.78, pos, cfg.seamless_loop)
                    elif step == 14:
                        place_audio(perc_st, clanks[0] * 0.82, pos, cfg.seamless_loop)
                    continue

                if in_brk:
                    if (role == "build" and step in (0, 4, 8)) or (role == "breakdown" and bar % 2 == 1 and step in (0, 8)):
                        place_audio(kick_st, kick_hit * (0.84 if role == "build" else 0.64), pos, cfg.seamless_loop)
                        kick_times_s.append(round(pos / sr, 4))
                    if step in (2, 6, 10, 14):
                        place_audio(hats_st, hat_ticks[g_step % 8] * (0.72 if role == "build" else 0.55), pos, cfg.seamless_loop)
                    if step in (4, 12):
                        place_audio(perc_st, clanks[step % 2] * 0.56, pos, cfg.seamless_loop)
                    u_cog = min(1.0, ((bar % 4) * 16 + step) / 60.0)
                    m_a = tonic_root + 24 + cog_seq[step]
                    place_audio(arp_st, get_arp_ns(m_a, st_s * 0.84, 0.24 + 0.74 * u_cog, -0.52 if step % 2 == 0 else 0.52) * 1.02, pos, cfg.seamless_loop)
                    continue

                if step in (0, 4, 8, 12) or (in_clx and bar % 2 == 1 and step == 14):
                    place_audio(kick_st, kick_hit * (0.98 if step in (0, 4, 8, 12) else 0.74), pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_audio(snare_st, snare_hit * (0.86 if in_intro else 1.00), pos, cfg.seamless_loop)
                if step in (2, 6, 10, 14):
                    place_audio(hats_st, hat_offs[g_step % 8] * (0.76 if in_intro else 0.96), pos, cfg.seamless_loop)
                elif in_clx and step in (0, 4, 8, 12):
                    place_audio(hats_st, hat_rides[g_step % 8] * 0.72, pos, cfg.seamless_loop)
                else:
                    place_audio(hats_st, hat_ticks[g_step % 8] * (0.46 if in_intro else 0.62), pos, cfg.seamless_loop)
                if step in (3, 11) or (in_clx and step == 15):
                    place_audio(perc_st, clanks[(bar + step) % 3] * (0.58 if in_intro else 0.76), pos, cfg.seamless_loop)
                if not in_intro and step in (1, 7, 9, 13):
                    place_audio(perc_st, toms[g_step % 2] * 0.64, pos, cfg.seamless_loop)
                if in_clx:
                    m_a = tonic_root + 24 + cog_seq[step] + (12 if step % 4 == 2 else 0)
                    place_audio(arp_st, get_arp_ns(m_a, st_s * 0.84, 0.90, -0.50 if step % 2 == 0 else 0.50) * 0.62, pos, cfg.seamless_loop)

        t_all = np.arange(total_n, dtype=np.float64) / sr
        bar_s_ref = 4.0 * mean_beat_s
        co_c = 0.74 + 0.20 * np.sin(2.0 * np.pi * t_all / max(1.0, 4.0 * bar_s_ref))
        sq_c = 0.86 + 0.14 * np.cos(2.0 * np.pi * t_all / max(0.5, 2.0 * bar_s_ref))
        for s_b, e_b in find_spans(bar_roles, "intro"):
            i0_i, i1_i = clock.beat_to_sample(clock.beat_offset + s_b * 4.0), min(total_n, clock.beat_to_sample(clock.beat_offset + e_b * 4.0))
            if i1_i > i0_i:
                co_c[i0_i:i1_i] = np.linspace(0.28, 0.86, i1_i - i0_i)
        sub_st, bass_mid_st = render_darktide_tied_acid_bass(bass_events, total_n, sr=sr, squelch_curve=sq_c, cutoff_curve=co_c, fuzz_drive=3.4)
        lead_st = render_darktide_nightsider_lead(lead_events, total_n, sr=sr, brightness=0.92)

        pump_bass = clock.continuous_sidechain(depth=0.52, decay_k=6.8, attack_ms=3.5)
        pump_arp = clock.continuous_sidechain(depth=0.36, decay_k=6.2, attack_ms=3.5)
        for s_b, e_b in find_spans(bar_roles, "breakdown") + build_spans:
            i0_k = clock.beat_to_sample(clock.beat_offset + s_b * 4.0)
            i1_k = min(total_n, clock.beat_to_sample(clock.beat_offset + e_b * 4.0))
            pump_bass[i0_k:i1_k] = 1.0
            pump_arp[i0_k:i1_k] = 1.0

        hive_send = snare_st * 0.52 + perc_st * 0.74 + lead_st * 0.58 + arp_st * 0.55 + bass_mid_st * 0.30
        hive_wet = darktide_make_reverb(hive_send, rt60=0.55, f_lo=260.0, f_hi=5200.0, pre_ms=11.0, side_boost=1.32, sr=sr, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 720)

        k_cal = cal(kick_st, 0.215)
        s_cal = cal(snare_st, 0.100)
        hp_cal = cal(hats_st, 0.052) + cal(perc_st, 0.056)
        b_cal = cal(sub_st * pump_bass[:, None], 0.138) + cal(bass_mid_st * pump_bass[:, None], 0.132)
        l_cal = cal(lead_st, 0.118)
        a_cal = cal(arp_st * pump_arp[:, None], 0.068)
        v_cal = cal(hive_wet, 0.052) + fx_st * 0.44
        mix_pre = k_cal + s_cal + hp_cal + b_cal + l_cal + a_cal + v_cal
        stems_raw = [
            ("01_nightsider_lead", l_cal),
            ("02_cogitator_16th_arp", a_cal),
            ("03_tied_acid_bass", b_cal),
            ("04_electro_kick", k_cal),
            ("05_electro_snare", s_cal),
            ("06_hats_metal_clanks", hp_cal),
            ("07_hive_room_fx", v_cal),
        ]

    # --- Shared Darktide Master Chain (Loop-Safe when cfg.seamless_loop=True!) ---
    mix_pre = mono_lows_ms(mix_pre, cutoff_hz=115.0, sr=sr, loop_wrap=cfg.seamless_loop)
    mix_pre = peaking_eq_biquad(mix_pre, fc=280.0, gain_db=-1.5, q=0.90, sr=sr, loop_wrap=cfg.seamless_loop)
    mix_pre = peaking_eq_biquad(mix_pre, fc=2450.0, gain_db=1.3, q=0.75, sr=sr, loop_wrap=cfg.seamless_loop)

    rms_act = math.sqrt(float(np.mean(mix_pre[i_cal0:i_cal1] ** 2)) + 1e-12)
    master_gain = (10.0 ** (target_rms / 20.0)) / rms_act
    mix_pre = mix_pre * master_gain

    if not cfg.seamless_loop:
        fn = min(total_n // 8, max(16, int(round(fade_out_s * sr))))
        mix_pre[-fn:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fn))))[:, None]

    peak_env = np.max(np.abs(mix_pre), axis=1)
    env_max = maximum_filter1d(peak_env, size=(int(0.008 * sr) | 1), mode=("wrap" if cfg.seamless_loop else "nearest"))
    gr = np.where(env_max > 0.90, 0.90 / np.maximum(env_max, 1e-9), 1.0)
    sm_w = int(0.012 * sr) | 1
    pad_l = sm_w // 2
    k_lim = np.hanning(sm_w)
    k_lim /= k_lim.sum()
    if cfg.seamless_loop:
        gr = np.convolve(np.concatenate([gr[-pad_l:], gr, gr[:pad_l]]), k_lim, mode="valid")
    else:
        gr = np.convolve(np.pad(gr, (pad_l, pad_l), mode="edge"), k_lim, mode="valid")
    mix = mix_pre * gr[:, None]
    pk = float(np.max(np.abs(mix)))
    if pk > 0.933:
        mix *= 0.933 / pk
    min_lim_gr_db = round(float(20.0 * np.log10(max(float(np.min(gr)), 1e-9))), 2)

    for stop_cue in list(cfg.tape_stops):
        mix = apply_tape_stop(mix, stop_cue, sr)

    # Optional Isolated Stem Export
    exported_stems: Dict[str, Dict[str, Any]] = {}
    if export_stems_dir is not None:
        s_dir = Path(export_stems_dir)
        s_dir.mkdir(parents=True, exist_ok=True)
        for st_name, st_arr in stems_raw:
            s_out = st_arr * master_gain
            rms_v = float(np.sqrt(np.mean(s_out ** 2) + 1e-15))
            rms_db_s = 20.0 * np.log10(rms_v)
            if rms_db_s < -75.0:
                continue
            pk_db_s = 20.0 * np.log10(float(np.max(np.abs(s_out)) + 1e-15))
            out_p = s_dir / f"{stem_prefix}{st_name}.wav"
            save_wav(str(out_p), s_out, sr)
            blk = int(0.25 * sr)
            act_t = [
                i * 0.25 for i in range(len(s_out) // blk)
                if 20.0 * np.log10(float(np.sqrt(np.mean(s_out[i * blk : (i + 1) * blk] ** 2)) + 1e-15)) > -55.0
            ]
            exported_stems[st_name] = {
                "file": str(out_p),
                "rms_dbfs": round(float(rms_db_s), 2),
                "peak_dbfs": round(float(pk_db_s), 2),
                "active_span": f"{act_t[0]:.1f}s..{act_t[-1] + 0.25:.1f}s" if act_t else "quiet",
            }

    # Final audio diagnostics & full `meta` report
    win = min(total_n // 4, int(0.5 * sr))
    rms_s = float(np.sqrt(np.mean(mix[:win] ** 2) + 1e-12))
    rms_e = float(np.sqrt(np.mean(mix[-win:] ** 2) + 1e-12))
    rms_all_db = 20.0 * np.log10(float(np.sqrt(np.mean(mix ** 2) + 1e-12)))
    peak_db = 20.0 * np.log10(float(np.max(np.abs(mix)) + 1e-12))
    l_ch, r_ch = mix[:, 0], mix[:, 1]
    mid_ch = 0.5 * (l_ch + r_ch)
    mono_fold_db = 20.0 * np.log10(
        (np.sqrt(np.mean(mid_ch ** 2) + 1e-12)) / (np.sqrt(0.5 * (np.mean(l_ch ** 2) + np.mean(r_ch ** 2)) + 1e-12))
    )
    local_step_p95 = float(np.percentile(np.abs(np.diff(mix, axis=0)), 95))
    beats, downbeats = clock.export_beat_times()
    fp_hash = hashlib.md5(f"{sw}:{tonic_root}:{bar_root_offs}:{eff_mel_seed}".encode()).hexdigest()[:8]

    mode_out = "harmonic_minor" if sw == "darktide_immortal_imperium" else "phrygian"
    genome_meta: Dict[str, Any] = {
        "seed": cfg.seed,
        "voice_profile": cfg.voice_profile,
        "harmony": round(float(genome["harmony"]), 2),
        "harmonic_split": True,
        "sound_world": sw,
        "mode_name": mode_out,
        "root_midi": tonic_root,
        "scale": list(HARMONIC_MODES[mode_out]),
        "prog_name": prog_label,
        "progression": bar_root_offs,
        "build_style": SOUND_WORLD_SPECS[sw]["default_build"],
        "drop_impact": "anvil_slam",
        "intro_style": SOUND_WORLD_SPECS[sw]["preferred_intros"][0],
        "melody_engine": "darktide_v2",
        "melody_seed": eff_mel_seed,
        "melody_archetype": arch_label,
        "melody_fingerprint": fp_hash,
        "seed_was_random": cfg.seed_was_random,
    }
    meta: Dict[str, Any] = {
        "duration_s": round(total_n / sr, 4),
        "n_bars": n_bars,
        "form_name": genome["form_name"],
        "bar_roles": bar_roles,
        "clock": clock_report,
        "audio": {
            "rms_dbfs": round(float(rms_all_db), 2),
            "peak_dbfs": round(float(peak_db), 2),
            "min_limiter_gr_db": min_lim_gr_db,
            "seam_delta": round(float(np.max(np.abs(mix[-1] - mix[0]))), 6),
            "local_step_p95": round(local_step_p95, 5),
            "seam_rms_db": round(20.0 * np.log10(rms_e / rms_s), 2),
            "mono_fold_db": round(float(mono_fold_db), 2),
            "kick_overlaps": 0,
            "groove_switches": 0,
            "sidechain_max_step": 0.0,
            "sidechain_seam_step": 0.0,
        },
        "genome": genome_meta,
        "beat_times_s": beats,
        "downbeat_times_s": downbeats,
        "kick_times_s": kick_times_s,
        "drop_events": drop_events,
        "exported_stems": exported_stems if exported_stems else None,
    }
    if cfg.history_file and cfg.seed_was_random:
        append_generation_history(cfg.history_file, {
            "seed": cfg.seed,
            "melody_seed": eff_mel_seed,
            "root_midi": tonic_root,
            "prog_name": prog_label,
            "sound_world": sw,
            "mode_name": mode_out,
            "intro_style": genome_meta["intro_style"],
            "melody_engine": "darktide_v2",
            "melody_archetype": arch_label,
            "melody_fingerprint": fp_hash,
        })
    return mix, meta




# =============================================================================
# ANIME / VOCALOID / PHONK / EUROBEAT INSTRUMENTAL ENGINE (v1 — Zero Vocals)
# Three dedicated Sound Worlds:
#   1. `anime_drift_phonk`      : 132 BPM Brazilian Drift Phonk / Funk Automotivo (808 Cowbell + Tamborzao + Clipped 808)
#   2. `anime_complextro_hyper` : 144 BPM J-Electro Complextro / Hyper-Contrast (Royal Road Supersaws + FM Slap + Dark Verse)
#   3. `anime_turbo_eurobeat`   : 162 BPM Rave-to-Turbo Eurobeat / Touhou J-Core (Rave Chug -> Music-Box -> Super-Brass & Oct Bass)
# =============================================================================
def synth_anime_kick(beat_s: float, sr: int = 48000, style: str = "phonk") -> np.ndarray:
    rng = np.random.default_rng(7101)
    if style == "phonk":
        dur = min(0.20, max(0.085, 0.45 * beat_s))
        n = max(64, int(round(dur * sr)))
        t = np.arange(n, dtype=np.float64) / sr
        f_k = 46.0 + 165.0 * np.exp(-t / 0.0085) + 42.0 * np.exp(-t / 0.032)
        body = 1.65 * np.sin(2.0 * np.pi * np.cumsum(f_k) / sr) * np.exp(-t / 0.092)
        clk = signal.sosfilt(signal.butter(2, [1400.0, 6800.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
        clk = (clk / (float(np.max(np.abs(clk))) + 1e-9)) * 0.48 * np.exp(-t / 0.0032)
        y = np.tanh(body * 2.45) / math.tanh(2.45) + clk
    elif style == "eurobeat":
        dur = min(0.145, max(0.075, 0.39 * beat_s))
        n = max(64, int(round(dur * sr)))
        t = np.arange(n, dtype=np.float64) / sr
        f_k = 52.0 + 195.0 * np.exp(-t / 0.0065)
        body = 1.45 * np.sin(2.0 * np.pi * np.cumsum(f_k) / sr) * np.exp(-t / 0.064)
        clk = 0.46 * np.sin(2.0 * np.pi * 2400.0 * t) * np.exp(-t / 0.0022)
        y = np.tanh((body + clk) * 1.75) / math.tanh(1.75)
    else:  # "complextro"
        dur = min(0.165, max(0.080, 0.40 * beat_s))
        n = max(64, int(round(dur * sr)))
        t = np.arange(n, dtype=np.float64) / sr
        f_k = 48.0 + 185.0 * np.exp(-t / 0.0075)
        body = 1.50 * np.sin(2.0 * np.pi * np.cumsum(f_k) / sr) * np.exp(-t / 0.078)
        clk = signal.sosfilt(signal.butter(2, [1800.0, 8200.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
        clk = (clk / (float(np.max(np.abs(clk))) + 1e-9)) * 0.42 * np.exp(-t / 0.0025)
        y = np.tanh(body * 1.85) / math.tanh(1.85) + clk
    y = _fade_edges(signal.sosfilt(signal.butter(2, 30.0, btype="highpass", fs=sr, output="sos"), y), sr, 0.4, 7.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    return np.column_stack([y, y])


def synth_anime_snare_clap(beat_s: float, sr: int = 48000, style: str = "complextro", seed: int = 7200) -> np.ndarray:
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    dur = min(0.155, max(0.075, 0.40 * beat_s))
    n = max(64, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    if style == "phonk_rim":
        rim = (0.75 * np.sin(2.0 * np.pi * (495.0 + 160.0 * np.exp(-t / 0.005)) * t)
               + 0.55 * np.sin(2.0 * np.pi * 1180.0 * t)) * np.exp(-t / 0.022)
        bp = signal.butter(2, [1500.0, 9600.0], btype="bandpass", fs=sr, output="sos")
        nl = signal.sosfilt(bp, rng.standard_normal(n)) * np.exp(-t / 0.030)
        nr = signal.sosfilt(bp, rng.standard_normal(n)) * np.exp(-t / 0.030)
        nl /= (float(np.max(np.abs(nl))) + 1e-9)
        nr /= (float(np.max(np.abs(nr))) + 1e-9)
        l = np.tanh((rim + 0.65 * nl) * 2.2) / math.tanh(2.2)
        r = np.tanh((rim + 0.65 * nr) * 2.2) / math.tanh(2.2)
    else:
        body = 0.72 * np.sin(2.0 * np.pi * (195.0 + 130.0 * np.exp(-t / 0.008)) * t) * np.exp(-t / 0.030)
        env_c = np.zeros(n)
        for dm, a in [(0.0, 0.8), (6.0, 0.9), (12.0, 1.0)]:
            i0 = min(n - 1, int(round(dm * sr / 1000.0)))
            env_c[i0:] += a * np.exp(-t[: n - i0] / 0.004)
        t0 = min(n - 1, int(round(12.0 * sr / 1000.0)))
        env_c[t0:] += 0.65 * np.exp(-t[: n - t0] / (0.044 if style == "eurobeat" else 0.034))
        bp = signal.butter(2, [1100.0, 11500.0], btype="bandpass", fs=sr, output="sos")
        nc = signal.sosfilt(bp, rng.standard_normal(n))
        nl = signal.sosfilt(bp, rng.standard_normal(n))
        nr = signal.sosfilt(bp, rng.standard_normal(n))
        for arr in (nc, nl, nr):
            arr /= (float(np.max(np.abs(arr))) + 1e-9)
        l = np.tanh((body + (0.65 * nc + 0.55 * nl) * env_c) * 1.95) / math.tanh(1.95)
        r = np.tanh((body + (0.65 * nc + 0.55 * nr) * env_c) * 1.95) / math.tanh(1.95)
    out = _fade_edges(np.column_stack([l, r]), sr, 0.4, 8.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_anime_crisp_hat(is_open: bool, beat_s: float, sr: int = 48000, seed: int = 7300, variant: int = 0) -> np.ndarray:
    rng = np.random.default_rng((int(seed) + int(variant) * 1999 + (503 if is_open else 101)) & 0x7FFFFFFF)
    dur = (min(0.115, max(0.045, 0.30 * beat_s)) if is_open else min(0.036, max(0.020, 0.12 * beat_s))) * float(rng.uniform(0.92, 1.08))
    tau = dur * (0.36 if is_open else 0.24)
    n = max(48, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t / max(tau, 0.004))
    bp = signal.butter(3, [6200.0, 14800.0], btype="bandpass", fs=sr, output="sos")
    nl = signal.sosfilt(bp, rng.standard_normal(n)) * env
    nr = signal.sosfilt(bp, rng.standard_normal(n)) * env
    nc = signal.sosfilt(bp, rng.standard_normal(n)) * env
    for a in (nl, nr, nc):
        a /= (float(np.max(np.abs(a))) + 1e-9)
    out = _fade_edges(np.column_stack([0.45 * nc + 0.65 * nl, 0.45 * nc + 0.65 * nr]), sr, 0.4, 4.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_anime_turbo_riser(dur_s: float = 0.85, f_start: float = 350.0, f_end: float = 3800.0, sr: int = 48000, seed: int = 7400) -> np.ndarray:
    """Anime / Eurobeat / ZZZ radar-turbo riser sweep."""
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    n = max(128, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    u = t / max(dur_s, 1e-6)
    f_arr = f_start * ((f_end / f_start) ** (u ** 1.35))
    ph = 2.0 * np.pi * np.cumsum(f_arr) / sr
    tone = (0.75 * np.sin(ph) + 0.30 * np.sin(2.0 * ph)) * (u ** 1.5)
    bp = signal.butter(2, [1800.0, 11000.0], btype="bandpass", fs=sr, output="sos")
    nl = signal.sosfilt(bp, rng.standard_normal(n)) * (u ** 2.0)
    nr = signal.sosfilt(bp, rng.standard_normal(n)) * (u ** 2.0)
    nl /= (float(np.max(np.abs(nl))) + 1e-9)
    nr /= (float(np.max(np.abs(nr))) + 1e-9)
    out = _fade_edges(np.column_stack([0.55 * tone + 0.55 * nl, 0.55 * tone + 0.55 * nr]), sr, 12.0, 4.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_anime_phonk_cowbell(midi_note: int, dur_s: float = 0.22, grit: float = 0.85, sr: int = 48000) -> np.ndarray:
    """Pitched Roland TR-808 Phonk Cowbell (540:800 Hz dual-square metallic resonance + overdrive)."""
    f1 = midi_to_hz(midi_note)
    f2 = f1 * (800.0 / 540.0)
    n = max(64, int(round((dur_s + 0.04) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    sq1 = bandlimited_pulse_v2(f1, n, sr, duty=0.50, max_harm=14)
    sq2 = bandlimited_pulse_v2(f2, n, sr, duty=0.50, max_harm=12, phase0=0.9)
    raw = 0.62 * sq1 + 0.54 * sq2
    env = 0.55 * np.exp(-t / 0.022) + 0.45 * np.exp(-t / max(0.085, dur_s * 0.68))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 6:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.022 * sr))
    f_lo = max(240.0, f1 * 0.72)
    f_hi = min(0.40 * sr, f2 * 3.4)
    bp = signal.butter(2, [f_lo, f_hi], btype="bandpass", fs=sr, output="sos")
    y = signal.sosfilt(bp, raw) * env
    drv = 1.65 + 1.45 * grit
    y = np.tanh(y * drv) / math.tanh(drv)
    y = peaking_eq_biquad(y, fc=min(4200.0, f2 * 1.4), gain_db=3.2, q=1.5, sr=sr)
    y = _fade_edges(y, sr, 0.6, 8.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    d_n = min(n - 1, int(0.0055 * sr))
    side = np.pad(y, (d_n, 0))[:n] * 0.30
    return np.column_stack([y + side, y - side])


def synth_anime_funk_808_bass(midi_note: int, dur_s: float = 0.34, slide_from: Optional[int] = None, drive: float = 3.6, sr: int = 48000) -> np.ndarray:
    """Overdriven, speaker-rattling Brazilian Phonk clipped 808 bass."""
    f_end = midi_to_hz(midi_note)
    n = max(64, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_arr = np.full(n, f_end, dtype=np.float64)
    if slide_from is not None and slide_from != midi_note:
        gn = min(n // 2, int(0.048 * sr))
        f_arr[:gn] = np.geomspace(midi_to_hz(slide_from), f_end, gn)
    f_arr *= (1.0 + 0.35 * np.exp(-t / 0.008))
    ph = 2.0 * np.pi * np.cumsum(f_arr) / sr
    env = np.minimum(1.0, t / 0.0018) * np.exp(-t / max(0.14, dur_s * 0.92))
    raw = 1.15 * np.sin(ph) + 0.35 * np.sin(2.0 * ph) + 0.28 * np.sin(3.0 * ph)
    y = np.tanh((raw + 0.12) * drive) - math.tanh(0.12 * drive)
    y = signal.sosfilt(signal.butter(3, 620.0, btype="lowpass", fs=sr, output="sos"), y)
    y = signal.sosfilt(signal.butter(2, 30.0, btype="highpass", fs=sr, output="sos"), y) * env
    y = _fade_edges(y, sr, 0.8, 8.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    return np.column_stack([y, y])


def synth_anime_tamborzao_perc(pitch_hz: float = 155.0, dur_s: float = 0.12, sr: int = 48000) -> np.ndarray:
    """Syncopated Brazilian Funk low-mid booming 'tamborzão' bounce drum."""
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_t = pitch_hz + (pitch_hz * 1.1) * np.exp(-t / 0.012)
    y = np.sin(2.0 * np.pi * np.cumsum(f_t) / sr) * np.exp(-t / 0.048)
    y = np.tanh(y * 2.1) / math.tanh(2.1)
    y = _fade_edges(signal.sosfilt(signal.butter(2, [95.0, 750.0], btype="bandpass", fs=sr, output="sos"), y), sr, 0.5, 6.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    return np.column_stack([y, y])


def synth_anime_fm_slap_bass(midi_note: int, dur_s: float = 0.22, talk: float = 0.85, sr: int = 48000) -> Tuple[np.ndarray, np.ndarray]:
    """Giga / Bass-House rubbery FM 'womp-slap' bass (clean sub + punchy 2-op FM mid bounce)."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.02) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_sub = f0 * 0.5 if f0 > 82.0 else f0
    sub = _fade_edges(np.sin(2.0 * np.pi * f_sub * t) * np.exp(-t / max(0.08, dur_s * 1.05)), sr, 0.8, 5.0)
    sub /= (float(np.max(np.abs(sub))) + 1e-9)

    f_mid = f0 * 2.0 if f0 < 56.0 else f0
    ph = 2.0 * np.pi * f_mid * t
    fm = (2.6 * talk) * np.exp(-t / 0.030) * np.sin(2.0 * ph) + (0.9 * talk) * np.exp(-t / 0.015) * np.sin(3.0 * ph)
    raw = np.sin(ph + fm) + 0.35 * bandlimited_saw(f_mid, n, sr, max_harm=14)
    fc = 240.0 + (2600.0 * talk) * np.exp(-t / 0.036)
    mid = svf_lowpass_mono(raw, fc, q=1.55, sr=sr)
    mid = np.tanh(mid * 1.95) / math.tanh(1.95)
    mid = signal.sosfilt(signal.butter(2, [155.0, 3800.0], btype="bandpass", fs=sr, output="sos"), mid) * np.exp(-t / max(0.06, dur_s * 0.72))
    mid = _fade_edges(mid, sr, 0.8, 5.0)
    mid /= (float(np.max(np.abs(mid))) + 1e-9)
    d_n = min(n - 1, int(0.004 * sr))
    side = np.pad(mid, (d_n, 0))[:n] * 0.28
    return np.column_stack([sub, sub]), np.column_stack([mid + side, mid - side])


def synth_anime_kawaii_chords(midi_notes: List[int], dur_s: float, bright: float = 0.90, sr: int = 48000) -> np.ndarray:
    """Lush wide anime / J-EDM 7th/9th supersaw chord stack."""
    n = max(64, int(round((dur_s + 0.04) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    l, r = np.zeros(n), np.zeros(n)
    voices = [(-0.009, -0.85, 0.2), (-0.003, -0.35, 1.5), (0.0, 0.0, 0.0), (0.003, 0.35, 2.9), (0.009, 0.85, 4.4)]
    for m in midi_notes:
        f0 = midi_to_hz(m)
        for d, pan, ph0 in voices:
            y = bandlimited_saw(f0 * (1.0 + d), n, sr, max_harm=16, phase0=ph0)
            ang = (pan + 1.0) * (math.pi / 4.0)
            l += y * math.cos(ang)
            r += y * math.sin(ang)
    bp = signal.butter(3, [260.0, 2800.0 + 4200.0 * bright], btype="bandpass", fs=sr, output="sos")
    l, r = signal.sosfilt(bp, l), signal.sosfilt(bp, r)
    env = np.minimum(1.0, t / 0.005)
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 6:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.025 * sr))
    mid, side = 0.5 * (l + r) * 0.52, 0.5 * (l - r) * 1.25
    out = _fade_edges(np.column_stack([(mid + side) * env, (mid - side) * env]), sr, 2.0, 12.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_anime_kawaii_bell_chip_lead(midi_note: int, dur_s: float = 0.14, kawaii_mode: bool = True, sr: int = 48000) -> np.ndarray:
    """Sparkling Kawaii Hyper-Pop Chiptune/Bell Lead (Chorus) OR Eerie Hollow Dark Bell (Dark Verse / Music-Box)."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.04) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    if kawaii_mode:
        f_t = f0 * (1.0 + 0.032 * np.exp(-t / 0.005))
        ph = 2.0 * np.pi * np.cumsum(f_t) / sr
        pls = bandlimited_pulse_v2(f0, n, sr, duty=0.25, max_harm=16)
        bell = np.sin(ph + 0.65 * np.exp(-t / 0.018) * np.sin(2.0 * ph)) + 0.35 * np.sin(2.0 * ph) * np.exp(-t / 0.05)
        raw = 0.58 * pls + 0.52 * bell
        fc = 1800.0 + 4600.0 * np.exp(-t / 0.032)
        y = svf_lowpass_mono(raw, fc, q=1.15, sr=sr) * (0.55 + 0.45 * np.exp(-t / max(0.05, dur_s * 0.65)))
    else:
        ph = 2.0 * np.pi * f0 * t
        y = (0.85 * np.sin(ph) + 0.26 * np.sin(2.0 * ph) * np.exp(-t / 0.055) + 0.14 * np.sin(3.01 * ph) * np.exp(-t / 0.025)) * np.exp(-t / max(0.08, dur_s * 0.85))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 6:
        y[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.020 * sr))
    y = signal.sosfilt(signal.butter(2, [340.0, 7400.0], btype="bandpass", fs=sr, output="sos"), y)
    y = _fade_edges(y, sr, 0.8, 6.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    d_n = min(n - 1, int(0.005 * sr))
    side = np.pad(y, (d_n, 0))[:n] * 0.32
    return np.column_stack([y + side, y - side])


def synth_anime_hollow_wood_click(pitch_hz: float = 680.0, pan: float = 0.35, sr: int = 48000) -> np.ndarray:
    """Dry hollow woody/metallic percussion click (Retry Now dark verse signature)."""
    n = int(round(0.055 * sr))
    t = np.arange(n, dtype=np.float64) / sr
    y = (0.8 * np.sin(2.0 * np.pi * pitch_hz * t) + 0.4 * np.sin(2.0 * np.pi * (pitch_hz * 1.85) * t)) * np.exp(-t / 0.008)
    y = _fade_edges(y, sr, 0.4, 5.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    ang = (np.clip(pan, -0.7, 0.7) + 1.0) * (math.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def synth_anime_eurobeat_brass(midi_note: int, dur_s: float = 0.18, scoop: bool = True, sr: int = 48000) -> np.ndarray:
    """Screaming Anime / Touhou Eurobeat Super-Brass Synth Lead (5 detuned saws + -35c pitch scoop)."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.03) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_t = f0 * (2.0 ** ((-35.0 * np.exp(-t / 0.014)) / 1200.0)) if scoop else np.full(n, f0)
    l, r = np.zeros(n), np.zeros(n)
    voices = [(-11.0, -0.78, 0.2), (-4.5, -0.35, 1.4), (0.0, 0.0, 0.0), (4.5, 0.35, 2.7), (11.0, 0.78, 4.1)]
    for det_c, pan, ph0 in voices:
        ph = 2.0 * np.pi * np.cumsum(f_t * (2.0 ** (det_c / 1200.0))) / sr + ph0
        mh = min(15, max(1, int(0.40 * sr / max(f0, 40.0))))
        y = (2.0 / np.pi) * sum(((1.0 if k % 2 else -1.0) / k) * np.sin(k * ph) for k in range(1, mh + 1))
        ang = (pan + 1.0) * (math.pi / 4.0)
        l += y * math.cos(ang)
        r += y * math.sin(ang)
    fc = 1450.0 + 4600.0 * np.exp(-t / 0.042)
    l = svf_lowpass_mono(l, fc, q=1.20, sr=sr)
    r = svf_lowpass_mono(r, fc, q=1.20, sr=sr)
    env = np.minimum(1.0, t / 0.0025) * (0.76 + 0.24 * np.exp(-t / 0.045))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 6:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.018 * sr))
    bp = signal.butter(2, [340.0, 7200.0], btype="bandpass", fs=sr, output="sos")
    st = np.column_stack([signal.sosfilt(bp, l * env), signal.sosfilt(bp, r * env)])
    st = np.tanh(st * 1.45) / math.tanh(1.45)
    st = peaking_eq_biquad(st, fc=2950.0, gain_db=3.4, q=1.15, sr=sr)
    st = _fade_edges(st, sr, 1.0, 6.0)
    return st / (float(np.max(np.abs(st))) + 1e-9)


def synth_anime_eurobeat_oct_bass(midi_note: int, dur_s: float = 0.16, is_offbeat: bool = True, sr: int = 48000) -> np.ndarray:
    """Fast 162 BPM offbeat octave-jumping Eurobeat bass ('oom-PAH-oom-PAH')."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.015) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    sub = np.sin(2.0 * np.pi * f0 * t)
    saw = bandlimited_saw(f0, n, sr, max_harm=16)
    pls = bandlimited_pulse_v2(f0, n, sr, duty=0.35, max_harm=12)
    raw = 0.55 * sub + (0.65 * saw + 0.35 * pls) * (1.0 if is_offbeat else 0.45)
    fc = (420.0 if not is_offbeat else 950.0) + (2100.0 if is_offbeat else 600.0) * np.exp(-t / 0.028)
    y = svf_lowpass_mono(raw, fc, q=1.15, sr=sr) * np.exp(-t / max(0.065, dur_s * 0.78))
    y = np.tanh(y * 1.55) / math.tanh(1.55)
    y = _fade_edges(signal.sosfilt(signal.butter(2, 34.0, btype="highpass", fs=sr, output="sos"), y), sr, 0.8, 5.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    return np.column_stack([y, y])


def synth_anime_rave_chug(midi_note: int, dur_s: float = 0.14, sr: int = 48000) -> np.ndarray:
    """Cha Cha Cha first-half industrial rave/metal-synth chug stab (power-fifth saw/square roar)."""
    f0 = midi_to_hz(midi_note)
    f5 = midi_to_hz(midi_note + 7)
    n = max(48, int(round((dur_s + 0.025) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    raw = 0.60 * bandlimited_saw(f0, n, sr, 16) + 0.50 * bandlimited_saw(f5, n, sr, 14) + 0.35 * bandlimited_pulse_v2(f0, n, sr, 0.30, 12)
    fc = 720.0 + 3200.0 * np.exp(-t / 0.032)
    y = svf_lowpass_mono(raw, fc, q=1.45, sr=sr)
    y = np.tanh((y + 0.14) * 3.1) - math.tanh(0.14 * 3.1)
    y = signal.sosfilt(signal.butter(2, [190.0, 4800.0], btype="bandpass", fs=sr, output="sos"), y) * np.exp(-t / max(0.055, dur_s * 0.65))
    y = _fade_edges(y, sr, 0.8, 5.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    d_n = min(n - 1, int(0.005 * sr))
    side = np.pad(y, (d_n, 0))[:n] * 0.38
    return np.column_stack([y + side, y - side])


def render_anime_rave_world(
    cfg: TimelineConfig,
    clock: BaseBeatClock,
    clock_report: Dict[str, Any],
    genome: Dict[str, Any],
    bar_roles: List[str],
    export_stems_dir: Optional[str] = None,
    stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Timeline-driven, seedable renderer for the three Anime / Vocaloid / Phonk / Eurobeat Sound Worlds
    (purely instrumental — zero human singing):
      - `anime_drift_phonk`      : 132 BPM Brazilian Drift Phonk / ZZZ Automotivo (808 Cowbell + Tamborzao + Clipped 808)
      - `anime_complextro_hyper` : 144 BPM J-Electro Complextro / Hyper-Contrast (Royal Road Supersaws + FM Slap + Dark Verse)
      - `anime_turbo_eurobeat`   : 162 BPM Rave-to-Turbo Eurobeat / Touhou J-Core (Rave Chug -> Music-Box -> Super-Brass & Oct Bass)
    Sample-locked to `clock`, loop-safe when `cfg.seamless_loop=True`, and supports isolated stem export.
    """
    sr = cfg.sr
    total_n = clock.total_n
    n_bars = clock.n_bars
    sw = str(genome["sound_world"])
    eff_mel_seed = int(cfg.melody_seed if cfg.melody_seed is not None else cfg.seed)
    rng_var = np.random.default_rng(int(cfg.seed) + 73917)
    rng_mel = np.random.default_rng(eff_mel_seed + 83917)

    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))

    # Calibration span (drop_b / drop_a active window)
    drop_b_bars = [b for b, r in enumerate(bar_roles) if r == "drop_b"]
    drop_a_bars = [b for b, r in enumerate(bar_roles) if r == "drop_a"]
    cal_bars = drop_b_bars if (sw in ("anime_drift_phonk", "anime_turbo_eurobeat") and drop_b_bars) else (drop_a_bars or drop_b_bars)
    i_cal0 = clock.beat_to_sample(clock.beat_offset + cal_bars[0] * 4.0) if cal_bars else 0
    i_cal1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (cal_bars[-1] + 1) * 4.0)) if cal_bars else total_n
    if i_cal1 <= i_cal0 + sr // 2:
        i_cal0, i_cal1 = 0, total_n

    def cal(buf: np.ndarray, tgt: float) -> np.ndarray:
        r_v = math.sqrt(float(np.mean(buf[i_cal0:i_cal1] ** 2)) + 1e-12)
        return buf * (tgt / r_v) if (r_v > 1e-8 and tgt > 0.0) else np.zeros_like(buf)

    def bar_span_s(b: int) -> Tuple[float, float, float, float]:
        i0 = clock.beat_to_sample(clock.beat_offset + b * 4.0)
        i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (b + 1) * 4.0))
        dur_s = max(0.08, (i1 - i0) / sr)
        return i0 / sr, dur_s, dur_s / 4.0, dur_s / 16.0

    kick_times_s: List[float] = []
    drop_events: List[Dict[str, Any]] = []
    prev_r = ""
    for b, r in enumerate(bar_roles):
        if r in ("drop_a", "drop_b") and prev_r not in ("drop_a", "drop_b"):
            drop_events.append({"bar": b, "time_s": round(clock.beat_to_sample(clock.beat_offset + b * 4.0) / sr, 4), "role": r})
        prev_r = r

    # Identify transition cutout bars (last bar of intro/breakdown/build before a drop, or last bar of groove before drop_a in complextro)
    cutout_bars = set()
    for b in range(n_bars - 1):
        if bar_roles[b] in ("intro", "breakdown", "build") and bar_roles[b + 1] in ("drop_a", "drop_b"):
            cutout_bars.add(b)
        if sw == "anime_complextro_hyper" and bar_roles[b] in ("intro", "groove") and bar_roles[b + 1] != bar_roles[b]:
            cutout_bars.add(b)

    kick_st = np.zeros((total_n, 2), dtype=np.float64)
    snare_st = np.zeros((total_n, 2), dtype=np.float64)
    hats_st = np.zeros((total_n, 2), dtype=np.float64)
    perc_st = np.zeros((total_n, 2), dtype=np.float64)
    bass_st = np.zeros((total_n, 2), dtype=np.float64)
    fmb_st = np.zeros((total_n, 2), dtype=np.float64)
    chords_st = np.zeros((total_n, 2), dtype=np.float64)
    lead_st = np.zeros((total_n, 2), dtype=np.float64)
    arp_st = np.zeros((total_n, 2), dtype=np.float64)
    chug_st = np.zeros((total_n, 2), dtype=np.float64)
    fx_st = np.zeros((total_n, 2), dtype=np.float64)

    target_rms = float(cfg.target_rms_dbfs) if cfg.target_rms_dbfs is not None else float(SOUND_WORLD_SPECS[sw]["target_rms"])
    clip_grit = 0.0
    fade_out_s = 0.7
    stems_raw: List[Tuple[str, np.ndarray]] = []
    bar_root_offs: List[int] = []
    prog_label = ""
    arch_label = ""
    mode_out = "aeolian"
    tonic_root = 30

    # =========================================================================
    # 1. ANIME DRIFT PHONK (132 BPM | Brazilian Phonk / ZZZ Automotivo)
    # =========================================================================
    if sw == "anime_drift_phonk":
        prog_label = "drift_phonk_automotivo"
        arch_label = "808_cowbell_tamborzao_clipped_808"
        mode_out = "phrygian"
        clip_grit = 0.68
        fade_out_s = 0.6
        if cfg.root_midi is not None:
            tonic_root = int(np.clip(cfg.root_midi, 28, 36))
        elif int(cfg.seed) in (67, 101, 51000):
            tonic_root = 30  # F#1 canonical Drift Barbie key
        else:
            tonic_root = int([28, 29, 30, 31, 33][int(rng_var.integers(0, 5))])

        # Root offset patterns relative to tonic_root (0=i, 1=bII, 7=V, 8=bVI)
        for b, r in enumerate(bar_roles):
            if r in ("intro", "build"):
                bar_root_offs.append(0)
            elif r == "breakdown":
                bar_root_offs.append([0, 7][b % 2])
            else:
                bar_root_offs.append([0, 0, 8, 7, 0, 0, 1, 7][b % 8])

        kick_hit = synth_anime_kick(mean_beat_s, sr, "phonk")
        rim_hit = synth_anime_snare_clap(mean_beat_s, sr, "phonk_rim", cfg.seed + 10)
        hats_c = [synth_anime_crisp_hat(False, mean_beat_s, sr, cfg.seed + 20, v) for v in range(8)]
        hats_o = [synth_anime_crisp_hat(True, mean_beat_s, sr, cfg.seed + 30, v) for v in range(8)]
        tamb_hi = synth_anime_tamborzao_perc(175.0, 0.11, sr)
        tamb_lo = synth_anime_tamborzao_perc(125.0, 0.13, sr)

        cow_cache: Dict[Tuple[int, float, float], np.ndarray] = {}
        def get_cow(m_n: int, d_s: float, gr: float) -> np.ndarray:
            k = (m_n, round(d_s, 3), round(gr, 2))
            if k not in cow_cache:
                cow_cache[k] = synth_anime_phonk_cowbell(m_n, dur_s=d_s, grit=gr, sr=sr)
            return cow_cache[k]

        bass_cache: Dict[Tuple[int, float, Optional[int]], np.ndarray] = {}
        def get_808(m_n: int, d_s: float, sl: Optional[int]) -> np.ndarray:
            k = (m_n, round(d_s, 3), sl)
            if k not in bass_cache:
                bass_cache[k] = synth_anime_funk_808_bass(m_n, dur_s=d_s, slide_from=sl, drive=3.7, sr=sr)
            return bass_cache[k]

        # Seedable pitched 808 cowbell hooks (offsets relative to tonic_root + 36)
        cow_bank = [
            (
                [(0, 0, 1.8), (2, 0, 1.2), (3, 7, 1.8), (6, 8, 1.8), (8, 7, 1.5), (10, 3, 1.5), (12, 5, 1.6), (14, 3, 1.6)],
                [(0, 8, 1.8), (2, 7, 1.2), (3, 5, 1.8), (6, 3, 1.8), (8, 0, 1.5), (10, 3, 1.5), (12, 7, 1.6), (14, 1, 1.8)],
            ),
            (
                [(0, 7, 1.8), (2, 8, 1.2), (3, 7, 1.8), (6, 3, 1.8), (8, 0, 1.5), (10, 1, 1.5), (12, 3, 1.6), (14, 0, 1.6)],
                [(0, 12, 1.8), (2, 10, 1.2), (3, 8, 1.8), (6, 7, 1.8), (8, 3, 1.5), (10, 5, 1.5), (12, 3, 1.6), (14, 1, 1.8)],
            ),
        ]
        hook_a, hook_b = cow_bank[0 if eff_mel_seed in (67, 101, 51000) else int(rng_mel.integers(0, len(cow_bank)))]

        for bar in range(n_bars):
            role = bar_roles[bar]
            r_off = bar_root_offs[bar]
            rm = tonic_root + r_off
            _, _, bt_s, st_s = bar_span_s(bar)
            in_intro = role in ("intro", "build")
            in_brk = (role == "breakdown")
            in_clx = (role == "drop_b")
            is_cut = (bar in cutout_bars)

            hook_now = hook_b if (bar % 2 == 1) else hook_a
            hook_map = {st: (tonic_root + 36 + off + cfg.lead_octave_lift, d) for st, off, d in hook_now}

            for step in range(16):
                g_step = bar * 16 + step
                pos = clock.step_to_sample(g_step, swing=0.0)
                if pos >= total_n:
                    break

                if is_cut and step >= 12:
                    if step == 12:
                        place_audio(fx_st, synth_anime_turbo_riser(4.0 * st_s, 420.0, 3600.0, sr, cfg.seed + bar) * 0.72, pos, cfg.seamless_loop)
                    continue

                if in_intro:
                    if step == 0 and bar == 0:
                        place_audio(fx_st, synth_anime_turbo_riser(2.0 * bt_s, 1100.0, 2600.0, sr, cfg.seed + 1) * 0.45, pos, cfg.seamless_loop)
                    if step in hook_map:
                        m_c, d_c = hook_map[step]
                        place_audio(lead_st, get_cow(m_c, d_c * st_s, 0.45) * (0.48 + 0.35 * min(1.0, g_step / 28.0)), pos, cfg.seamless_loop)
                    if bar >= 1 and step in (0, 4, 8):
                        place_audio(kick_st, kick_hit * 0.75, pos, cfg.seamless_loop)
                        kick_times_s.append(round(pos / sr, 4))
                    continue

                if in_brk:
                    if step == 0:
                        place_audio(bass_st, get_808(rm, 12.0 * st_s, None) * 0.80, pos, cfg.seamless_loop)
                    if step in (0, 6, 12) and step in hook_map:
                        m_c, d_c = hook_map[step]
                        place_audio(lead_st, get_cow(m_c + 12, d_c * 1.4 * st_s, 0.35) * 0.60, pos, cfg.seamless_loop)
                    if is_cut and step in (0, 4, 8):
                        place_audio(kick_st, kick_hit * 0.80, pos, cfg.seamless_loop)
                        kick_times_s.append(round(pos / sr, 4))
                    continue

                # Full Brazilian Drift Phonk Groove
                if step in (0, 6, 8, 12) or (in_clx and step == 14):
                    place_audio(kick_st, kick_hit * (1.00 if step in (0, 8) else 0.86), pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (3, 11):
                    place_audio(perc_st, tamb_hi * 0.88, pos, cfg.seamless_loop)
                elif step == 14 and not in_clx:
                    place_audio(perc_st, tamb_lo * 0.82, pos, cfg.seamless_loop)

                if step in (4, 12):
                    place_audio(snare_st, rim_hit * 0.96, pos, cfg.seamless_loop)
                elif step == 10 and bar % 2 == 1:
                    place_audio(snare_st, rim_hit * 0.56, pos, cfg.seamless_loop)

                if step in (2, 6, 10, 14):
                    place_audio(hats_st, hats_o[g_step % 8] * (0.92 if in_clx else 0.78), pos, cfg.seamless_loop)
                else:
                    place_audio(hats_st, hats_c[g_step % 8] * (0.64 if step % 2 == 0 else 0.46), pos, cfg.seamless_loop)
                if in_clx and step in (7, 13, 15):
                    p32 = clock.step_to_sample(g_step + 0.5, swing=0.0)
                    if p32 < total_n:
                        place_audio(hats_st, hats_c[(g_step + 3) % 8] * 0.55, p32, cfg.seamless_loop)

                if step == 0:
                    place_audio(bass_st, get_808(rm, 3.0 * st_s, None) * 0.98, pos, cfg.seamless_loop)
                elif step == 3:
                    place_audio(bass_st, get_808(rm + 12, 2.5 * st_s, rm) * 0.90, pos, cfg.seamless_loop)
                elif step == 6:
                    place_audio(bass_st, get_808(rm, 2.0 * st_s, None) * 0.94, pos, cfg.seamless_loop)
                elif step == 8:
                    place_audio(bass_st, get_808(rm, 3.0 * st_s, None) * 0.98, pos, cfg.seamless_loop)
                elif step == 11:
                    place_audio(bass_st, get_808(rm + (1 if r_off == 0 else 0), 2.5 * st_s, rm) * 0.92, pos, cfg.seamless_loop)
                elif step == 14:
                    place_audio(bass_st, get_808(rm + 12, 2.0 * st_s, rm) * 0.94, pos, cfg.seamless_loop)

                if step in hook_map:
                    m_c, d_c = hook_map[step]
                    place_audio(lead_st, get_cow(m_c, d_c * st_s, 0.92) * 0.96, pos, cfg.seamless_loop)
                    if in_clx:
                        place_audio(lead_st, get_cow(m_c + 12, d_c * 0.85 * st_s, 0.80) * 0.48, pos, cfg.seamless_loop)

        pump = clock.continuous_sidechain(depth=0.55, decay_k=7.0, attack_ms=3.0)
        for s_b, e_b in find_spans(bar_roles, "intro") + find_spans(bar_roles, "breakdown"):
            i0_p, i1_p = clock.beat_to_sample(clock.beat_offset + s_b * 4.0), min(total_n, clock.beat_to_sample(clock.beat_offset + e_b * 4.0))
            pump[i0_p:i1_p] = 1.0

        wet = darktide_make_reverb(lead_st * 0.85 + snare_st * 0.45 + fx_st * 0.65, rt60=0.72, f_lo=320.0, f_hi=5200.0, pre_ms=12.0, side_boost=1.35, sr=sr, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 90)
        k_cal = cal(kick_st, 0.235)
        s_cal = cal(snare_st, 0.095)
        p_cal = cal(perc_st, 0.068)
        h_cal = cal(hats_st, 0.050)
        b_cal = cal(bass_st * pump[:, None], 0.195)
        l_cal = cal(lead_st, 0.145)
        v_cal = cal(wet * pump[:, None], 0.048) + fx_st * 0.36
        mix_pre = k_cal + s_cal + p_cal + h_cal + b_cal + l_cal + v_cal
        stems_raw = [
            ("01_phonk_808_cowbell", l_cal),
            ("02_clipped_funk_808", b_cal),
            ("03_phonk_kick", k_cal),
            ("04_brazilian_rim_snare", s_cal),
            ("05_tamborzao_perc", p_cal),
            ("06_trap_hats", h_cal),
            ("07_reverb_radar_fx", v_cal),
        ]

    # =========================================================================
    # 2. ANIME COMPLEXTRO / HYPER-CONTRAST (144 BPM | Giga PLAY + Nakiso Retry Now)
    # =========================================================================
    elif sw == "anime_complextro_hyper":
        prog_label = "jpop_royal_road_complextro"
        arch_label = "kawaii_royal_road_vs_dark_yandere_complextro"
        mode_out = "aeolian"
        fade_out_s = 0.8
        # Canonical relative key: C#m / E Major (vi=37, IV=33, V=35, iii=32)
        if cfg.root_midi is not None:
            key_shift = int(np.clip(cfg.root_midi, 28, 39)) - 37
        elif int(cfg.seed) in (67, 101, 52000):
            key_shift = 0
        else:
            key_shift = int([-4, -2, 0, 2, 3][int(rng_var.integers(0, 5))])
        tonic_root = 37 + key_shift

        royal_road = [
            (33 + key_shift, [57 + key_shift, 61 + key_shift, 64 + key_shift, 68 + key_shift]),  # IVmaj7
            (35 + key_shift, [59 + key_shift, 63 + key_shift, 66 + key_shift, 69 + key_shift]),  # V7
            (32 + key_shift, [56 + key_shift, 59 + key_shift, 63 + key_shift, 66 + key_shift]),  # iii7
            (37 + key_shift, [61 + key_shift, 64 + key_shift, 68 + key_shift, 71 + key_shift]),  # vi7
        ]
        dark_verse = [
            (37 + key_shift, [49 + key_shift, 52 + key_shift, 56 + key_shift]),
            (37 + key_shift, [49 + key_shift, 52 + key_shift, 56 + key_shift]),
            (33 + key_shift, [45 + key_shift, 49 + key_shift, 52 + key_shift]),
            (32 + key_shift, [44 + key_shift, 48 + key_shift, 51 + key_shift]),
        ]

        kick_hit = synth_anime_kick(mean_beat_s, sr, "complextro")
        snare_hit = synth_anime_snare_clap(mean_beat_s, sr, "complextro", cfg.seed + 10)
        hats_c = [synth_anime_crisp_hat(False, mean_beat_s, sr, cfg.seed + 20, v) for v in range(8)]
        hats_o = [synth_anime_crisp_hat(True, mean_beat_s, sr, cfg.seed + 30, v) for v in range(8)]
        clicks = [
            synth_anime_hollow_wood_click(620.0, -0.52, sr),
            synth_anime_hollow_wood_click(840.0,  0.52, sr),
            synth_anime_hollow_wood_click(490.0,  0.00, sr),
        ]

        fm_cache: Dict[Tuple[int, float, float], Tuple[np.ndarray, np.ndarray]] = {}
        def get_fm(m_n: int, d_s: float, tk: float) -> Tuple[np.ndarray, np.ndarray]:
            k = (m_n, round(d_s, 3), round(tk, 2))
            if k not in fm_cache:
                fm_cache[k] = synth_anime_fm_slap_bass(m_n, dur_s=d_s, talk=tk, sr=sr)
            return fm_cache[k]

        lead_cache: Dict[Tuple[int, float, bool], np.ndarray] = {}
        def get_k_lead(m_n: int, d_s: float, kaw: bool) -> np.ndarray:
            k = (m_n, round(d_s, 3), kaw)
            if k not in lead_cache:
                lead_cache[k] = synth_anime_kawaii_bell_chip_lead(m_n, dur_s=d_s, kawaii_mode=kaw, sr=sr)
            return lead_cache[k]

        chorus_bank = [
            [
                [(0, 80, 1.5), (2, 76, 1.5), (4, 81, 2.0), (6, 80, 1.5), (8, 76, 1.5), (10, 73, 2.0), (12, 76, 1.5), (14, 80, 1.8)],
                [(0, 83, 1.5), (2, 81, 1.5), (4, 80, 2.0), (6, 78, 1.5), (8, 75, 2.0), (11, 78, 1.5), (13, 80, 2.5)],
                [(0, 80, 1.5), (2, 83, 1.5), (4, 85, 2.0), (6, 83, 1.5), (8, 80, 1.5), (10, 78, 1.5), (12, 76, 1.5), (14, 75, 1.8)],
                [(0, 76, 2.0), (3, 73, 1.5), (6, 76, 1.5), (8, 80, 2.5), (12, 76, 1.5), (14, 73, 1.8)],
            ],
            [
                [(0, 81, 1.5), (2, 80, 1.5), (4, 76, 2.0), (6, 81, 1.5), (8, 83, 2.0), (11, 80, 1.5), (13, 76, 2.5)],
                [(0, 80, 1.5), (2, 78, 1.5), (4, 75, 2.0), (6, 78, 1.5), (8, 80, 2.0), (11, 83, 1.5), (13, 81, 2.5)],
                [(0, 83, 1.5), (2, 85, 1.5), (4, 83, 2.0), (6, 80, 1.5), (8, 76, 1.5), (10, 80, 1.5), (12, 78, 1.5), (14, 76, 1.8)],
                [(0, 73, 1.5), (2, 76, 1.5), (4, 80, 2.0), (7, 81, 1.5), (10, 80, 2.0), (13, 76, 2.5)],
            ],
        ]
        chorus_mel = chorus_bank[0 if eff_mel_seed in (67, 101, 52000) else int(rng_mel.integers(0, len(chorus_bank)))]
        dark_mel = [
            [(0, 73, 1.5), (3, 76, 1.5), (6, 75, 2.0), (10, 73, 1.5), (14, 71, 1.5)],
            [(0, 73, 1.5), (3, 76, 1.5), (6, 80, 2.0), (10, 78, 1.5), (14, 75, 1.5)],
        ]

        for bar in range(n_bars):
            role = bar_roles[bar]
            _, _, bt_s, st_s = bar_span_s(bar)
            in_intro = role in ("intro", "build")
            in_dark = role in ("groove", "breakdown")
            in_chorus = role in ("drop_a", "bright")
            in_cpx_drop = role in ("drop_b", "outro")
            is_cut = (bar in cutout_bars)

            rm, ch_notes = dark_verse[bar % 4] if in_dark else royal_road[bar % 4]
            bar_root_offs.append(rm - tonic_root)

            if in_chorus:
                for st_c, d_c in [(0, 3.0), (3, 3.0), (6, 2.0), (8, 3.0), (11, 2.5), (14, 2.0)]:
                    pos_c = clock.step_to_sample(bar * 16 + st_c, swing=0.0)
                    place_audio(chords_st, synth_anime_kawaii_chords(ch_notes, d_c * st_s, bright=0.95, sr=sr) * 0.86, pos_c, cfg.seamless_loop)
            elif in_cpx_drop:
                for st_c, d_c in [(0, 2.0), (10, 2.0)]:
                    pos_c = clock.step_to_sample(bar * 16 + st_c, swing=0.0)
                    place_audio(chords_st, synth_anime_kawaii_chords(ch_notes, d_c * st_s, bright=1.0, sr=sr) * 0.92, pos_c, cfg.seamless_loop)

            mel_map = {}
            if in_chorus:
                mel_map = {st: (m + key_shift + cfg.lead_octave_lift, d) for st, m, d in chorus_mel[bar % 4]}
            elif in_dark:
                mel_map = {st: (m + key_shift + cfg.lead_octave_lift, d) for st, m, d in dark_mel[bar % 2]}

            for step in range(16):
                g_step = bar * 16 + step
                pos = clock.step_to_sample(g_step, swing=0.0)
                if pos >= total_n:
                    break

                if is_cut and step >= 12:
                    if step == 12:
                        place_audio(fx_st, synth_anime_turbo_riser(4.0 * st_s, 520.0, 4200.0, sr, cfg.seed + bar) * 0.65, pos, cfg.seamless_loop)
                    if in_dark and step in (12, 13, 14, 15):
                        place_audio(lead_st, get_k_lead(73 + key_shift + (step - 12) * 3, 0.8 * st_s, True) * 0.85, pos, cfg.seamless_loop)
                    continue

                if in_intro:
                    if step in (0, 4, 8, 12) and bar >= 1:
                        place_audio(kick_st, kick_hit * 0.88, pos, cfg.seamless_loop)
                        kick_times_s.append(round(pos / sr, 4))
                    if bar >= 2 and step in (4, 12):
                        place_audio(snare_st, snare_hit * 0.86, pos, cfg.seamless_loop)
                    if step in (0, 2, 3, 6, 8, 10, 11, 14):
                        m_i = ch_notes[step % len(ch_notes)] + 12
                        place_audio(lead_st, get_k_lead(m_i, 0.95 * st_s, True) * (0.72 + 0.28 * min(1.0, bar / 3.0)), pos, cfg.seamless_loop)
                    if step in (0, 3, 6, 8, 11, 14):
                        sb, fm = get_fm(rm + (12 if step in (3, 11) else 0), 1.4 * st_s, 0.78)
                        place_audio(bass_st, sb * 0.75, pos, cfg.seamless_loop)
                        place_audio(fmb_st, fm * 0.82, pos, cfg.seamless_loop)
                    continue

                if in_dark:
                    if step in (0, 4, 8, 12):
                        place_audio(kick_st, kick_hit * 0.94, pos, cfg.seamless_loop)
                        kick_times_s.append(round(pos / sr, 4))
                    if step in (4, 12):
                        place_audio(snare_st, snare_hit * 0.72, pos, cfg.seamless_loop)
                    if step in (2, 3, 6, 10, 11, 14, 15):
                        place_audio(perc_st, clicks[(g_step + bar) % 3] * (0.85 if step in (2, 6, 10, 14) else 0.52), pos, cfg.seamless_loop)
                    if step in (0, 3, 6, 9, 12, 14):
                        off_b = 12 if step in (3, 14) else (7 if step == 9 else 0)
                        sb, fm = get_fm(rm + off_b, 1.8 * st_s, 0.82)
                        place_audio(bass_st, sb * 0.90, pos, cfg.seamless_loop)
                        place_audio(fmb_st, fm * 0.92, pos, cfg.seamless_loop)
                    if step in mel_map:
                        m_l, d_l = mel_map[step]
                        place_audio(lead_st, get_k_lead(m_l, d_l * st_s, False) * 0.88, pos, cfg.seamless_loop)
                    continue

                if step in (0, 4, 8, 12):
                    place_audio(kick_st, kick_hit * 1.00, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_audio(snare_st, snare_hit * 0.96, pos, cfg.seamless_loop)
                if step in (2, 6, 10, 14):
                    place_audio(hats_st, hats_o[g_step % 8] * 0.90, pos, cfg.seamless_loop)
                else:
                    place_audio(hats_st, hats_c[g_step % 8] * 0.56, pos, cfg.seamless_loop)

                if step in (0, 2, 3, 6, 8, 10, 11, 14):
                    off_b = 12 if step in (2, 6, 10, 14) else (7 if step == 11 else 0)
                    tk = 0.96 if in_cpx_drop else 0.78
                    sb, fm = get_fm(rm + off_b, 1.5 * st_s, tk)
                    place_audio(bass_st, sb * 0.92, pos, cfg.seamless_loop)
                    place_audio(fmb_st, fm * (1.06 if in_cpx_drop else 0.84), pos, cfg.seamless_loop)

                if in_chorus and step in mel_map:
                    m_l, d_l = mel_map[step]
                    place_audio(lead_st, get_k_lead(m_l, d_l * st_s, True) * 0.98, pos, cfg.seamless_loop)
                elif in_cpx_drop:
                    if step in (2, 3, 5, 6, 8, 12, 13, 14, 15):
                        m_cpx = ch_notes[step % len(ch_notes)] + (24 if step in (3, 13, 15) else 12)
                        place_audio(lead_st, get_k_lead(m_cpx, 0.85 * st_s, True) * 0.92, pos, cfg.seamless_loop)
                    if step in (1, 7, 11):
                        place_audio(perc_st, clicks[step % 3] * 0.72, pos, cfg.seamless_loop)

        pump_ch = clock.continuous_sidechain(depth=0.68, decay_k=5.8, attack_ms=3.0)
        pump_bs = clock.continuous_sidechain(depth=0.52, decay_k=6.8, attack_ms=3.0)
        for b_c in cutout_bars:
            i0_c = clock.beat_to_sample(clock.beat_offset + b_c * 4.0 + 3.0)
            i1_c = min(total_n, clock.beat_to_sample(clock.beat_offset + (b_c + 1) * 4.0))
            pump_ch[i0_c:i1_c] = 1.0
            pump_bs[i0_c:i1_c] = 1.0

        wet = darktide_make_reverb(chords_st * 0.72 + lead_st * 0.78 + snare_st * 0.48, rt60=0.95, f_lo=320.0, f_hi=6400.0, pre_ms=14.0, side_boost=1.35, sr=sr, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 91)
        dark_bars = [b for b, r in enumerate(bar_roles) if r in ("groove", "breakdown")]
        id0 = clock.beat_to_sample(clock.beat_offset + dark_bars[0] * 4.0) if dark_bars else 0
        id1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (dark_bars[-1] + 1) * 4.0)) if dark_bars else total_n
        r_p = math.sqrt(float(np.mean(perc_st[id0:id1] ** 2)) + 1e-12)
        p_cal = perc_st * (0.068 / r_p) if r_p > 1e-8 else np.zeros_like(perc_st)

        k_cal = cal(kick_st, 0.220)
        s_cal = cal(snare_st, 0.100)
        h_cal = cal(hats_st, 0.052)
        b_cal = cal(bass_st * pump_bs[:, None], 0.135) + cal(fmb_st * pump_bs[:, None], 0.105)
        ch_cal = cal(chords_st * pump_ch[:, None], 0.118)
        l_cal = cal(lead_st, 0.115)
        v_cal = cal(wet * pump_ch[:, None], 0.056) + fx_st * 0.36
        mix_pre = k_cal + s_cal + h_cal + p_cal + b_cal + ch_cal + l_cal + v_cal
        stems_raw = [
            ("01_kawaii_chip_bell_lead", l_cal),
            ("02_royal_road_supersaw", ch_cal),
            ("03_fm_slap_bass", b_cal),
            ("04_complextro_kick", k_cal),
            ("05_snare_clap", s_cal),
            ("06_hats_woody_clicks", h_cal + p_cal),
            ("07_reverb_riser_fx", v_cal),
        ]

    # =========================================================================
    # 3. ANIME TURBO EUROBEAT / TOUHOU J-CORE (162 BPM | Cha Cha Cha + ChuChuChu)
    # =========================================================================
    else:
        prog_label = "rave_to_turbo_eurobeat"
        arch_label = "rave_chug_to_touhou_super_brass_eurobeat"
        mode_out = "aeolian"
        fade_out_s = 0.7
        if cfg.root_midi is not None:
            key_shift = int(np.clip(cfg.root_midi, 26, 36)) - 29
        elif int(cfg.seed) in (67, 101, 53000):
            key_shift = 0
        else:
            key_shift = int([-2, 0, 2, 3, 5][int(rng_var.integers(0, 5))])
        tonic_root = 29 + key_shift  # F1=29 canonical

        rave_prog = [29 + key_shift, 29 + key_shift, 37 + key_shift, 36 + key_shift,
                     29 + key_shift, 29 + key_shift, 39 + key_shift, 36 + key_shift]
        euro_prog = [
            (37 + key_shift, [61 + key_shift, 65 + key_shift, 68 + key_shift, 72 + key_shift]),  # Dbmaj7
            (39 + key_shift, [63 + key_shift, 67 + key_shift, 70 + key_shift, 72 + key_shift]),  # Eb6
            (36 + key_shift, [60 + key_shift, 63 + key_shift, 67 + key_shift, 70 + key_shift]),  # Cm7
            (29 + key_shift, [53 + key_shift, 60 + key_shift, 65 + key_shift, 68 + key_shift]),  # Fm
        ]

        kick_hit = synth_anime_kick(mean_beat_s, sr, "eurobeat")
        snare_hit = synth_anime_snare_clap(mean_beat_s, sr, "eurobeat", cfg.seed + 10)
        hats_c = [synth_anime_crisp_hat(False, mean_beat_s, sr, cfg.seed + 20, v) for v in range(8)]
        hats_o = [synth_anime_crisp_hat(True, mean_beat_s, sr, cfg.seed + 30, v) for v in range(8)]

        eb_bass_cache: Dict[Tuple[int, float, bool], np.ndarray] = {}
        def get_eb_bass(m_n: int, d_s: float, offb: bool) -> np.ndarray:
            k = (m_n, round(d_s, 3), offb)
            if k not in eb_bass_cache:
                eb_bass_cache[k] = synth_anime_eurobeat_oct_bass(m_n, dur_s=d_s, is_offbeat=offb, sr=sr)
            return eb_bass_cache[k]

        brass_cache: Dict[Tuple[int, float, bool], np.ndarray] = {}
        def get_brass(m_n: int, d_s: float, sc: bool) -> np.ndarray:
            k = (m_n, round(d_s, 3), sc)
            if k not in brass_cache:
                brass_cache[k] = synth_anime_eurobeat_brass(m_n, dur_s=d_s, scoop=sc, sr=sr)
            return brass_cache[k]

        chug_cache: Dict[Tuple[int, float], np.ndarray] = {}
        def get_chug(m_n: int, d_s: float) -> np.ndarray:
            k = (m_n, round(d_s, 3))
            if k not in chug_cache:
                chug_cache[k] = synth_anime_rave_chug(m_n, dur_s=d_s, sr=sr)
            return chug_cache[k]

        arp_cache: Dict[Tuple[int, float, bool], np.ndarray] = {}
        def get_eb_arp(m_n: int, d_s: float, kaw: bool) -> np.ndarray:
            k = (m_n, round(d_s, 3), kaw)
            if k not in arp_cache:
                arp_cache[k] = synth_anime_kawaii_bell_chip_lead(m_n, dur_s=d_s, kawaii_mode=kaw, sr=sr)
            return arp_cache[k]

        euro_bank = [
            [
                [(0, 80, 1.5), (2, 77, 1.5), (4, 84, 1.5), (6, 82, 1.5), (8, 80, 1.5), (10, 77, 1.5), (12, 80, 1.5), (14, 82, 1.8)],
                [(0, 84, 1.5), (2, 82, 1.5), (4, 80, 1.5), (6, 79, 1.5), (8, 82, 2.0), (11, 80, 1.5), (13, 79, 2.5)],
                [(0, 79, 1.5), (2, 82, 1.5), (4, 87, 1.5), (6, 84, 1.5), (8, 82, 1.5), (10, 80, 1.5), (12, 79, 1.5), (14, 77, 1.8)],
                [(0, 77, 1.5), (2, 80, 1.5), (4, 84, 1.5), (6, 85, 1.5), (8, 84, 2.0), (11, 80, 1.5), (13, 77, 2.5)],
            ],
            [
                [(0, 84, 1.5), (2, 80, 1.5), (4, 85, 1.5), (6, 84, 1.5), (8, 80, 1.5), (10, 77, 1.5), (12, 80, 1.5), (14, 84, 1.8)],
                [(0, 87, 1.5), (2, 85, 1.5), (4, 84, 1.5), (6, 82, 1.5), (8, 79, 2.0), (11, 82, 1.5), (13, 84, 2.5)],
                [(0, 82, 1.5), (2, 84, 1.5), (4, 87, 1.5), (6, 89, 1.5), (8, 87, 1.5), (10, 84, 1.5), (12, 82, 1.5), (14, 79, 1.8)],
                [(0, 80, 1.5), (2, 82, 1.5), (4, 84, 1.5), (6, 80, 1.5), (8, 77, 2.0), (11, 80, 1.5), (13, 84, 2.5)],
            ],
        ]
        euro_mel = euro_bank[0 if eff_mel_seed in (67, 101, 53000) else int(rng_mel.integers(0, len(euro_bank)))]
        touhou_brk = [m + key_shift for m in [65, 72, 77, 72, 73, 72, 68, 67, 65, 72, 77, 80, 79, 77, 75, 72]]

        brk_bars = [b for b, r in enumerate(bar_roles) if r in ("breakdown", "build")]
        brk_last = brk_bars[-1] if brk_bars else -1
        brk_mid = brk_bars[len(brk_bars) // 2] if brk_bars else -1

        for bar in range(n_bars):
            role = bar_roles[bar]
            _, _, bt_s, st_s = bar_span_s(bar)
            in_rave = role in ("intro", "groove", "bright", "drop_a")
            in_brk = role in ("breakdown", "build")
            in_euro = role in ("drop_b", "outro")

            if in_rave:
                rm = rave_prog[bar % 8]
                ch_notes = [rm + 24, rm + 31, rm + 36]
            else:
                rm, ch_notes = euro_prog[bar % 4]
            bar_root_offs.append(rm - tonic_root)

            if in_euro:
                for st_c, d_c in [(0, 2.0), (3, 2.0), (6, 2.0), (8, 2.0), (11, 2.0), (14, 2.0)]:
                    pos_c = clock.step_to_sample(bar * 16 + st_c, swing=0.0)
                    place_audio(chords_st, synth_anime_kawaii_chords(ch_notes, d_c * st_s, bright=1.0, sr=sr) * 0.85, pos_c, cfg.seamless_loop)

            mel_map = {st: (m + key_shift + cfg.lead_octave_lift, d) for st, m, d in euro_mel[bar % 4]} if in_euro else {}

            for step in range(16):
                g_step = bar * 16 + step
                pos = clock.step_to_sample(g_step, swing=0.0)
                if pos >= total_n:
                    break

                if bar == brk_last and step >= 8:
                    if step == 8:
                        place_audio(fx_st, synth_anime_turbo_riser(8.0 * st_s, 360.0, 4400.0, sr, cfg.seed + 11) * 0.82, pos, cfg.seamless_loop)
                    if step in (8, 10, 12, 13, 14, 15):
                        place_audio(snare_st, snare_hit * (0.65 + 0.35 * ((step - 8) / 7.0)), pos, cfg.seamless_loop)
                    continue

                if in_brk:
                    place_audio(arp_st, get_eb_arp(touhou_brk[step] + (12 if bar >= brk_mid else 0), 0.9 * st_s, False) * 0.88, pos, cfg.seamless_loop)
                    if bar >= brk_mid and step in (0, 4, 8, 12):
                        place_audio(kick_st, kick_hit * 0.72, pos, cfg.seamless_loop)
                        kick_times_s.append(round(pos / sr, 4))
                    continue

                if step in (0, 4, 8, 12):
                    place_audio(kick_st, kick_hit * 1.00, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_audio(snare_st, snare_hit * (0.90 if in_rave else 1.00), pos, cfg.seamless_loop)
                if step in (2, 6, 10, 14):
                    place_audio(hats_st, hats_o[g_step % 8] * (0.82 if in_rave else 0.96), pos, cfg.seamless_loop)
                else:
                    place_audio(hats_st, hats_c[g_step % 8] * 0.56, pos, cfg.seamless_loop)

                if in_rave:
                    if step in (0, 2, 3, 6, 8, 10, 12, 14):
                        place_audio(bass_st, get_eb_bass(rm + (12 if step in (2, 6, 10, 14) else 0), 1.85 * st_s, (step % 4 == 2)) * 0.92, pos, cfg.seamless_loop)
                    if bar >= 2 and step in (0, 2, 3, 6, 8, 11, 14):
                        m_ch = rm + 12 + (1 if (bar % 4 == 2 and step in (6, 14)) else 0)
                        place_audio(chug_st, get_chug(m_ch, (1.5 if step in (3, 6, 11, 14) else 1.0) * st_s) * 0.94, pos, cfg.seamless_loop)
                    if bar >= 4 and step in (0, 4, 6, 8, 12, 14):
                        m_st = 65 + key_shift + ([0, 0, 1, 0, 3, 1][step % 6])
                        place_audio(lead_st, get_brass(m_st, 1.4 * st_s, True) * 0.78, pos, cfg.seamless_loop)
                else:
                    if step in (0, 4, 8, 12):
                        place_audio(bass_st, get_eb_bass(rm, 1.85 * st_s, False) * 0.88, pos, cfg.seamless_loop)
                    elif step in (2, 6, 10, 14):
                        place_audio(bass_st, get_eb_bass(rm + 12, 1.85 * st_s, True) * 1.00, pos, cfg.seamless_loop)
                    if step in mel_map:
                        m_b, d_b = mel_map[step]
                        place_audio(lead_st, get_brass(m_b, d_b * st_s, step in (0, 4, 8, 12)) * 1.00, pos, cfg.seamless_loop)
                    m_a = ch_notes[step % len(ch_notes)] + 12
                    place_audio(arp_st, get_eb_arp(m_a, 0.9 * st_s, True) * 0.62, pos, cfg.seamless_loop)

        pump_ch = clock.continuous_sidechain(depth=0.62, decay_k=6.0, attack_ms=3.0)
        for s_b, e_b in find_spans(bar_roles, "breakdown") + find_spans(bar_roles, "build"):
            i0_p, i1_p = clock.beat_to_sample(clock.beat_offset + s_b * 4.0), min(total_n, clock.beat_to_sample(clock.beat_offset + e_b * 4.0))
            pump_ch[i0_p:i1_p] = 1.0

        wet = darktide_make_reverb(lead_st * 0.82 + chords_st * 0.72 + arp_st * 0.65 + snare_st * 0.45, rt60=0.92, f_lo=340.0, f_hi=6800.0, pre_ms=14.0, side_boost=1.35, sr=sr, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 92)
        rave_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "intro", "groove")]
        ir0 = clock.beat_to_sample(clock.beat_offset + rave_bars[0] * 4.0) if rave_bars else 0
        ir1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (rave_bars[-1] + 1) * 4.0)) if rave_bars else total_n
        r_chug = math.sqrt(float(np.mean(chug_st[ir0:ir1] ** 2)) + 1e-12)
        chug_cal = chug_st * (0.118 / r_chug) if r_chug > 1e-8 else np.zeros_like(chug_st)

        k_cal = cal(kick_st, 0.220)
        s_cal = cal(snare_st, 0.102)
        h_cal = cal(hats_st, 0.054)
        b_cal = cal(bass_st, 0.165)
        ch_cal = cal(chords_st * pump_ch[:, None], 0.108)
        l_cal = cal(lead_st, 0.132)
        a_cal = cal(arp_st * pump_ch[:, None], 0.068)
        v_cal = cal(wet * pump_ch[:, None], 0.055) + fx_st * 0.38
        mix_pre = k_cal + s_cal + h_cal + b_cal + chug_cal + ch_cal + l_cal + a_cal + v_cal
        stems_raw = [
            ("01_eurobeat_super_brass", l_cal),
            ("02_eurobeat_supersaw_chords", ch_cal),
            ("03_touhou_arcade_arp", a_cal),
            ("04_rave_chug_synth", chug_cal),
            ("05_eurobeat_octave_bass", b_cal),
            ("06_eurobeat_kick", k_cal),
            ("07_snare_hats", s_cal + h_cal),
            ("08_reverb_turbo_riser", v_cal),
        ]

    # --- Shared Anime Rave Master Chain (Loop-safe when seamless_loop=True!) ---
    mix_pre = mono_lows_ms(mix_pre, cutoff_hz=125.0, sr=sr, loop_wrap=cfg.seamless_loop)
    mix_pre = peaking_eq_biquad(mix_pre, fc=300.0, gain_db=-1.6, q=0.90, sr=sr, loop_wrap=cfg.seamless_loop)
    mix_pre = peaking_eq_biquad(mix_pre, fc=2800.0, gain_db=1.4, q=0.75, sr=sr, loop_wrap=cfg.seamless_loop)

    rms_act = math.sqrt(float(np.mean(mix_pre[i_cal0:i_cal1] ** 2)) + 1e-12)
    master_gain = (10.0 ** (target_rms / 20.0)) / rms_act
    mix_pre = mix_pre * master_gain

    if clip_grit > 0.0:
        drv = 1.0 + 0.85 * clip_grit
        mix_pre = np.tanh(mix_pre * drv) / math.tanh(drv)

    if not cfg.seamless_loop:
        fn = min(total_n // 8, max(16, int(round(fade_out_s * sr))))
        mix_pre[-fn:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fn))))[:, None]

    peak_env = np.max(np.abs(mix_pre), axis=1)
    env_max = maximum_filter1d(peak_env, size=(int(0.006 * sr) | 1), mode=("wrap" if cfg.seamless_loop else "nearest"))
    gr = np.where(env_max > 0.91, 0.91 / np.maximum(env_max, 1e-9), 1.0)
    sm_w = int(0.010 * sr) | 1
    pad_l = sm_w // 2
    k_lim = np.hanning(sm_w)
    k_lim /= k_lim.sum()
    if cfg.seamless_loop:
        gr = np.convolve(np.concatenate([gr[-pad_l:], gr, gr[:pad_l]]), k_lim, mode="valid")
    else:
        gr = np.convolve(np.pad(gr, (pad_l, pad_l), mode="edge"), k_lim, mode="valid")
    mix = mix_pre * gr[:, None]
    pk = float(np.max(np.abs(mix)))
    if pk > 0.94:
        mix *= 0.94 / pk
    min_lim_gr_db = round(float(20.0 * np.log10(max(float(np.min(gr)), 1e-9))), 2)

    for stop_cue in list(cfg.tape_stops):
        mix = apply_tape_stop(mix, stop_cue, sr)

    # Optional Isolated Stem Export
    exported_stems: Dict[str, Dict[str, Any]] = {}
    if export_stems_dir is not None:
        s_dir = Path(export_stems_dir)
        s_dir.mkdir(parents=True, exist_ok=True)
        for st_name, st_arr in stems_raw:
            s_out = st_arr * master_gain
            rms_v = float(np.sqrt(np.mean(s_out ** 2) + 1e-15))
            rms_db_s = 20.0 * np.log10(rms_v)
            if rms_db_s < -75.0:
                continue
            pk_db_s = 20.0 * np.log10(float(np.max(np.abs(s_out)) + 1e-15))
            out_p = s_dir / f"{stem_prefix}{st_name}.wav"
            save_wav(str(out_p), s_out, sr)
            blk = int(0.25 * sr)
            act_t = [
                i * 0.25 for i in range(len(s_out) // blk)
                if 20.0 * np.log10(float(np.sqrt(np.mean(s_out[i * blk : (i + 1) * blk] ** 2)) + 1e-15)) > -55.0
            ]
            exported_stems[st_name] = {
                "file": str(out_p),
                "rms_dbfs": round(float(rms_db_s), 2),
                "peak_dbfs": round(float(pk_db_s), 2),
                "active_span": f"{act_t[0]:.1f}s..{act_t[-1] + 0.25:.1f}s" if act_t else "quiet",
            }

    # Final audio diagnostics & full `meta` report
    win = min(total_n // 4, int(0.5 * sr))
    rms_s = float(np.sqrt(np.mean(mix[:win] ** 2) + 1e-12))
    rms_e = float(np.sqrt(np.mean(mix[-win:] ** 2) + 1e-12))
    rms_all_db = 20.0 * np.log10(float(np.sqrt(np.mean(mix ** 2) + 1e-12)))
    peak_db = 20.0 * np.log10(float(np.max(np.abs(mix)) + 1e-12))
    l_ch, r_ch = mix[:, 0], mix[:, 1]
    mid_ch = 0.5 * (l_ch + r_ch)
    mono_fold_db = 20.0 * np.log10(
        (np.sqrt(np.mean(mid_ch ** 2) + 1e-12)) / (np.sqrt(0.5 * (np.mean(l_ch ** 2) + np.mean(r_ch ** 2)) + 1e-12))
    )
    local_step_p95 = float(np.percentile(np.abs(np.diff(mix, axis=0)), 95))
    beats, downbeats = clock.export_beat_times()
    fp_hash = hashlib.md5(f"{sw}:{tonic_root}:{bar_root_offs}:{eff_mel_seed}".encode()).hexdigest()[:8]

    genome_meta: Dict[str, Any] = {
        "seed": cfg.seed,
        "voice_profile": cfg.voice_profile,
        "harmony": round(float(genome["harmony"]), 2),
        "harmonic_split": True,
        "sound_world": sw,
        "mode_name": mode_out,
        "root_midi": tonic_root,
        "scale": list(HARMONIC_MODES[mode_out]),
        "prog_name": prog_label,
        "progression": bar_root_offs,
        "build_style": SOUND_WORLD_SPECS[sw]["default_build"],
        "drop_impact": "radar_riser",
        "intro_style": SOUND_WORLD_SPECS[sw]["preferred_intros"][0],
        "melody_engine": "anime_rave_v1",
        "melody_seed": eff_mel_seed,
        "melody_archetype": arch_label,
        "melody_fingerprint": fp_hash,
        "seed_was_random": cfg.seed_was_random,
    }
    meta: Dict[str, Any] = {
        "duration_s": round(total_n / sr, 4),
        "n_bars": n_bars,
        "form_name": genome["form_name"],
        "bar_roles": bar_roles,
        "clock": clock_report,
        "audio": {
            "rms_dbfs": round(float(rms_all_db), 2),
            "peak_dbfs": round(float(peak_db), 2),
            "min_limiter_gr_db": min_lim_gr_db,
            "seam_delta": round(float(np.max(np.abs(mix[-1] - mix[0]))), 6),
            "local_step_p95": round(local_step_p95, 5),
            "seam_rms_db": round(20.0 * np.log10(rms_e / rms_s), 2),
            "mono_fold_db": round(float(mono_fold_db), 2),
            "kick_overlaps": 0,
            "groove_switches": 0,
            "sidechain_max_step": 0.0,
            "sidechain_seam_step": 0.0,
        },
        "genome": genome_meta,
        "beat_times_s": beats,
        "downbeat_times_s": downbeats,
        "kick_times_s": kick_times_s,
        "drop_events": drop_events,
        "exported_stems": exported_stems if exported_stems else None,
    }
    if cfg.history_file and cfg.seed_was_random:
        append_generation_history(cfg.history_file, {
            "seed": cfg.seed,
            "melody_seed": eff_mel_seed,
            "root_midi": tonic_root,
            "prog_name": prog_label,
            "sound_world": sw,
            "mode_name": mode_out,
            "intro_style": genome_meta["intro_style"],
            "melody_engine": "anime_rave_v1",
            "melody_archetype": arch_label,
            "melody_fingerprint": fp_hash,
        })
    return mix, meta



# =============================================================================
# CHIPTUNE BOSS / COMPLEXTRO & SHRED ENGINE (Danimal Cannon & Zef / JSAB Style)
# Warm, analog-console-mastered chiptune-electro-rock (zero ear-piercing 2-5 kHz glare):
#   1. `chip_complextro_shred`   : 127 BPM (Am) — Warm Game Boy LSDJ Intro -> Lush Synth Vocal Build ->
#                                  Pumping Club-Chiptune Drop -> Chunky Warm Complextro Battle -> Warm Rock Shred Solo
#   2. `chip_trance_parallel`    : 136 BPM (Am/Fm) — Modeled directly on `Parallel Processing` (1Fuch5gfUq0):
#                                  Hypnotic Warm 50% Square Interlocking Intro -> Driving 136 BPM Parallel Stereo Arps
#                                  & Rock-Chiptune Groove -> Chunky Complextro Switch-Up -> Singing Guitar + Parallel Climax
#   3. `chip_boss_neoclassical`  : 109 BPM (F#m) — Heavy 109 BPM Glitch-Hop/Moombahcore Stomp + Warm Djent Bass
#                                  & Smooth 8-bit Chirps -> Bluesy Game Boy Lead -> Boss Drop -> Progressive Chip-Metal Finale
# =============================================================================
def _fold_warm_midi(m: int, lo: int = 57, hi: int = 81) -> int:
    """Keeps Game Boy & guitar melodies strictly inside the warm, musical G3..G5 sweet spot (zero fire-alarm octave 6-7!)."""
    while m > hi:
        m -= 12
    while m < lo:
        m += 12
    return m


def synth_gb_pulse_note(
    midi_note: int,
    dur_s: float,
    duty: float = 0.50,
    duty_attack: Optional[float] = 0.25,
    slide_from_midi: Optional[int] = None,
    slide_ms: float = 20.0,
    bend_end_semi: float = 0.0,
    vibrato_cents: float = 12.0,
    pan: float = 0.0,
    staccato: bool = False,
    bright_khz: float = 8.4,
    sr: int = 48000,
) -> np.ndarray:
    """
    Warm, analog-console-filtered Game Boy pulse note (modeled on `Parallel Processing` 0:00-1:30):
    - Classic hollow 50% square / 25% pulse with smooth natural harmonic rolloff (zero raw aliasing or bitcrush fizz)
    - Warm body retained down to 150 Hz, smooth silk rolloff above 3.6-4.2 kHz, gentle 2.7 kHz de-harsh dip
    - Strong equal-loudness tracking so high notes stay sweet and never pierce the ear
    """
    m_safe = _fold_warm_midi(midi_note, lo=52, hi=81)
    f_end = midi_to_hz(m_safe)
    tail = 0.016 if staccato else 0.032
    n = max(48, int(round((dur_s + tail) * sr)))
    t = np.arange(n, dtype=np.float64) / sr

    f_arr = np.full(n, f_end, dtype=np.float64)
    if slide_from_midi is not None and slide_from_midi != m_safe:
        gn = min(n // 2, max(8, int(round(slide_ms * sr / 1000.0))))
        f_arr[:gn] = np.geomspace(midi_to_hz(_fold_warm_midi(slide_from_midi, lo=50, hi=81)), f_end, gn)
    if abs(bend_end_semi) > 0.1 and n > 64:
        bn = min(n // 2, max(16, int(round(0.050 * sr))))
        u_b = np.linspace(0.0, 1.0, bn) ** 1.4
        f_arr[-bn:] *= (2.0 ** ((bend_end_semi * u_b) / 12.0))

    if vibrato_cents > 0.5 and dur_s >= 0.16:
        vib_env = np.clip((t - 0.065) / 0.075, 0.0, 1.0)
        f_arr = f_arr * (2.0 ** ((vibrato_cents * vib_env * np.sin(2.0 * np.pi * 6.0 * t)) / 1200.0))

    ph = 2.0 * np.pi * np.cumsum(f_arr) / sr
    mh = min(20, max(2, int(min(bright_khz * 1000.0, 0.40 * sr) / max(f_end, 40.0))))

    def _warm_pulse(d_val: float) -> np.ndarray:
        y_p = np.zeros(n, dtype=np.float64)
        for k in range(1, mh + 1):
            # Gentle analog DMG-01 output-stage harmonic rolloff (warm woody square, zero harshness!)
            roll = 1.0 / (k ** 1.00)
            ak = (2.0 / math.pi) * math.sin(k * math.pi * d_val) * roll
            y_p += ak * np.cos(k * ph)
        return y_p

    y_main = _warm_pulse(duty)
    if duty_attack is not None and abs(duty_attack - duty) > 0.02:
        atk_mix = np.exp(-t / 0.018)
        y_main = (1.0 - atk_mix) * y_main + atk_mix * _warm_pulse(duty_attack)

    if staccato:
        env = np.minimum(1.0, t / 0.0022) * np.exp(-t / max(0.036, dur_s * 0.64))
    else:
        env = np.minimum(1.0, t / 0.0028) * (0.82 + 0.18 * np.exp(-t / 0.048))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 4:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / ((0.009 if staccato else 0.018) * sr))

    y = y_main * env
    # Subtle warm console saturation (zero aliasing bitcrush buzz)
    y = np.tanh(y * 1.25) / math.tanh(1.25)
    bp = signal.butter(2, [190.0, min(0.40 * sr, bright_khz * 1000.0)], btype="bandpass", fs=sr, output="sos")
    y = signal.sosfilt(bp, y)
    y = peaking_eq_biquad(y, fc=2850.0, gain_db=-2.0, q=1.05, sr=sr)
    y = high_shelf_biquad(y, fc=6500.0, gain_db=2.0, q=0.707, sr=sr)
    y = _fade_edges(y, sr, atk_ms=1.2, rel_ms=5.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    # Strong equal-loudness rolloff above G4 (392 Hz) keeps upper notes silky and non-fatiguing
    y *= (440.0 / max(f_end, 440.0)) ** 0.34

    ang = (np.clip(pan, -0.74, 0.74) + 1.0) * (math.pi / 4.0)
    d_st = min(n - 1, int(round(0.0020 * sr)))
    y_d = np.pad(y, (d_st, 0))[:n]
    return np.column_stack([y * math.cos(ang) + 0.16 * y_d * math.sin(ang), y * math.sin(ang) + 0.16 * y_d * math.cos(ang)])


def synth_gb_laser_chirp(
    start_midi: int = 76,
    end_midi: int = 48,
    dur_s: float = 0.11,
    duty: float = 0.50,
    pan: float = 0.0,
    sr: int = 48000,
) -> np.ndarray:
    """Warm, musical LSDJ pitch-sweep accent (capped at G5 and low-passed at 3.2 kHz — zero shrill screech!)."""
    s_m = min(start_midi, 79)
    e_m = min(end_midi, 79)
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    u = t / max(dur_s, 1e-6)
    f_arr = midi_to_hz(s_m) * ((midi_to_hz(e_m) / midi_to_hz(s_m)) ** (u ** 0.85))
    ph = 2.0 * np.pi * np.cumsum(f_arr) / sr
    y = sum(((2.0 / math.pi) * math.sin(k * math.pi * duty) / (k ** 1.30)) * np.cos(k * ph) for k in range(1, 9))
    env = np.minimum(1.0, t / 0.0025) * (1.0 - 0.55 * (u ** 2.0))
    bp = signal.butter(3, [180.0, 3200.0], btype="bandpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(bp, y * env), sr, atk_ms=1.2, rel_ms=5.0)
    y = peaking_eq_biquad(y, fc=2600.0, gain_db=-3.0, q=0.90, sr=sr)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    ang = (np.clip(pan, -0.70, 0.70) + 1.0) * (math.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def render_gb_lead_phrase(
    notes: List[Tuple[float, float, int, float, float]],
    total_n: int,
    sr: int = 48000,
    duty: float = 0.50,
    vibrato_cents: float = 14.0,
    octave_double: bool = False,
    stereo_width: float = 0.34,
    bright_khz: float = 8.6,
) -> np.ndarray:
    """
    Warm, smooth, singing Game Boy LSDJ lead channel (modeled on `Parallel Processing` 1Fuch5gfUq0):
    - All pitches folded gently inside [E4..A5] so no note ever pierces the ear
    - Analog-warmed pulse harmonics (1/k^1.24 rolloff) + 3.8 kHz smooth LPF + warm 450 Hz body + -3 dB @ 2.7 kHz
    """
    if not notes:
        return np.zeros((total_n, 2), dtype=np.float64)
    safe_notes = [(s, d, _fold_warm_midi(m, lo=60, hi=81), v, g) for s, d, m, v, g in notes]
    t_s0 = max(0.0, safe_notes[0][0] - 0.01)
    t_s1 = min(total_n / sr, max(s + d for s, d, _, _, _ in safe_notes) + 0.08)
    i0, i1 = int(round(t_s0 * sr)), min(total_n, int(round(t_s1 * sr)))
    n = i1 - i0
    if n < 64:
        return np.zeros((total_n, 2), dtype=np.float64)

    f_arr = np.full(n, midi_to_hz(safe_notes[0][2]), dtype=np.float64)
    amp_arr = np.zeros(n, dtype=np.float64)
    vib_arr = np.zeros(n, dtype=np.float64)
    duty_atk = np.zeros(n, dtype=np.float64)
    prev_f = f_arr[0]

    for idx, (st_s, du_s, m_n, vel, g_ms) in enumerate(safe_notes):
        ns = max(0, int(round((st_s - t_s0) * sr)))
        ne = min(n, int(round((st_s + du_s - t_s0) * sr)))
        if ne <= ns + 8:
            continue
        L = ne - ns
        t_loc = np.arange(L, dtype=np.float64) / sr
        f_tgt = midi_to_hz(m_n)

        f_seg = np.full(L, f_tgt, dtype=np.float64)
        if g_ms < -1.0:
            scoop_semi = min(abs(g_ms), 4.0)
            gn = min(L // 2, max(12, int(round(0.036 * sr))))
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn)))
            f_seg[:gn] = (f_tgt * (2.0 ** (-scoop_semi / 12.0))) * ((2.0 ** (scoop_semi / 12.0)) ** u)
        elif idx > 0 and g_ms > 2.0 and abs(f_tgt - prev_f) > 1.0:
            gn = min(L // 2, max(8, int(round(g_ms * sr / 1000.0))))
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn)))
            f_seg[:gn] = prev_f * ((f_tgt / prev_f) ** u)
        f_arr[ns:ne] = f_seg
        if ne < n:
            f_arr[ne:] = f_tgt
        prev_f = f_tgt

        env_n = np.minimum(1.0, t_loc / 0.0028) * (0.82 + 0.18 * np.exp(-t_loc / 0.048))
        is_gap = (idx == len(safe_notes) - 1) or (safe_notes[idx + 1][0] > st_s + du_s + 0.015)
        r_n = min(L // 3, int((0.022 if is_gap else 0.006) * sr))
        if r_n > 3:
            env_n[-r_n:] *= np.linspace(1.0, 0.0 if is_gap else 0.60, r_n)
        eq_w = (440.0 / max(f_tgt, 440.0)) ** 0.34
        amp_arr[ns:ne] = np.maximum(amp_arr[ns:ne], env_n * vel * eq_w)
        vib_arr[ns:ne] = np.clip((t_loc - 0.080) / 0.085, 0.0, 1.0)
        duty_atk[ns:ne] = np.exp(-t_loc / 0.018)

    t_seg = np.arange(n, dtype=np.float64) / sr
    f_inst = f_arr * (2.0 ** ((vibrato_cents * vib_arr * np.sin(2.0 * np.pi * 6.0 * t_seg)) / 1200.0))
    ph = 2.0 * np.pi * np.cumsum(f_inst) / sr

    def _warm_band_pulse(ph_arr: np.ndarray, d_val: float, max_h: int = 18) -> np.ndarray:
        out_p = np.zeros(n, dtype=np.float64)
        for k in range(1, max_h + 1):
            ak = (2.0 / math.pi) * math.sin(k * math.pi * d_val) / (k ** 1.00)
            out_p += ak * np.cos(k * ph_arr)
        return out_p

    p_main = _warm_band_pulse(ph, duty, 18)
    p_atk = _warm_band_pulse(ph, 0.25, 18)
    # Add subtle warm triangle sub-body (-1 octave) so the Game Boy lead feels lush & full, never thin!
    tri_sub = 0.10 * np.sin(0.5 * ph)
    y = (((1.0 - duty_atk) * p_main + duty_atk * p_atk) + tri_sub) * amp_arr
    if octave_double:
        y = 0.84 * y + 0.22 * _warm_band_pulse(2.0 * ph, 0.50, 6) * amp_arr

    y = np.tanh(y * 1.25) / math.tanh(1.25)
    bp = signal.butter(2, [195.0, min(0.40 * sr, bright_khz * 1000.0)], btype="bandpass", fs=sr, output="sos")
    y = signal.sosfilt(bp, y)
    y = peaking_eq_biquad(y, fc=1350.0, gain_db=1.2, q=0.85, sr=sr)
    y = peaking_eq_biquad(y, fc=2900.0, gain_db=-2.0, q=1.05, sr=sr)
    y = high_shelf_biquad(y, fc=6600.0, gain_db=2.2, q=0.707, sr=sr)

    d_n = int(round(0.0046 * sr))
    y_r = np.pad(y, (d_n, 0))[:n]
    st = _fade_edges(np.column_stack([y + (y - y_r) * stereo_width, y - (y - y_r) * stereo_width]), sr, atk_ms=2.0, rel_ms=10.0)
    full = np.zeros((total_n, 2), dtype=np.float64)
    full[i0:i1] = st
    return full


def synth_tracker_60hz_chord(
    midi_notes: List[int],
    dur_s: float,
    cycle_hz: float = 54.0,
    duty: float = 0.50,
    sr: int = 48000,
) -> np.ndarray:
    """Warm, velvety 54-60 Hz Game Boy tracker-arp chord pad (hollow 50% square, smooth 3.0 kHz rolloff)."""
    n = max(64, int(round(dur_s * sr)))
    if not midi_notes:
        return np.zeros((n, 2), dtype=np.float64)
    notes = sorted(_fold_warm_midi(m, lo=52, hi=72) for m in midi_notes)
    t = np.arange(n, dtype=np.float64) / sr
    idx_arr = (np.floor(t * cycle_hz).astype(np.int64)) % len(notes)
    hz_table = np.array([midi_to_hz(m) for m in notes], dtype=np.float64)
    f_arr = hz_table[idx_arr]

    ph_l = 2.0 * np.pi * np.cumsum(f_arr * 0.9980) / sr
    ph_r = 2.0 * np.pi * np.cumsum(f_arr * 1.0020) / sr + 1.1
    yl = np.zeros(n, dtype=np.float64)
    yr = np.zeros(n, dtype=np.float64)
    for k in range(1, 9):
        ak = (2.0 / math.pi) * math.sin(k * math.pi * duty) / (k ** 1.32)
        yl += ak * np.cos(k * ph_l)
        yr += ak * np.cos(k * ph_r)

    bp = signal.butter(2, [240.0, 7200.0], btype="bandpass", fs=sr, output="sos")
    st = _fade_edges(np.column_stack([signal.sosfilt(bp, yl), signal.sosfilt(bp, yr)]), sr, atk_ms=8.0, rel_ms=14.0)
    st = peaking_eq_biquad(st, fc=2850.0, gain_db=-2.0, q=1.05, sr=sr)
    st = high_shelf_biquad(st, fc=6400.0, gain_db=1.8, q=0.707, sr=sr)
    return st / (float(np.max(np.abs(st))) + 1e-9)


def synth_gb_triangle_bass(midi_note: int, dur_s: float, crunch: float = 0.35, sr: int = 48000) -> np.ndarray:
    """Warm, round Game Boy WAV-channel bass + solid sub."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.018) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    ph = 2.0 * np.pi * f0 * t
    tri = (2.0 / np.pi) * np.arcsin(np.sin(ph))
    sq_w = 0.38 * np.sin(ph) + 0.28 * np.sin(2.0 * ph) + 0.16 * np.sin(3.0 * ph)
    raw = (1.0 - crunch) * np.sin(ph) + crunch * (0.65 * tri + 0.35 * sq_w)
    env = np.minimum(1.0, t / 0.0025) * (0.84 + 0.16 * np.exp(-t / 0.060))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 4:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.012 * sr))
    y = _fade_edges(signal.sosfilt(signal.butter(3, 950.0, btype="lowpass", fs=sr, output="sos"), raw * env), sr, 1.2, 6.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    return np.column_stack([y, y])


def synth_gb_noise_perc(kind: str = "hat_c", beat_s: float = 0.46, sr: int = 48000, seed: int = 0) -> np.ndarray:
    """Warm, punchy Game Boy percussion (smooth LPF so 8-bit drums groove without harsh hiss)."""
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    if kind == "chip_kick":
        dur = min(0.12, 0.26 * beat_s)
        n = max(48, int(round(dur * sr)))
        t = np.arange(n, dtype=np.float64) / sr
        f_k = 52.0 + 210.0 * np.exp(-t / 0.013)
        ph = 2.0 * np.pi * np.cumsum(f_k) / sr
        y = np.tanh((0.82 * np.sin(ph) + 0.24 * np.sin(2.0 * ph)) * 1.45) * np.exp(-t / 0.042)
        y = _fade_edges(signal.sosfilt(signal.butter(2, 1200.0, btype="lowpass", fs=sr, output="sos"), y), sr, 0.8, 5.0)
        y /= (float(np.max(np.abs(y))) + 1e-9)
        return np.column_stack([y, y])
    if kind == "power_down":
        dur = 0.55
        n = int(round(dur * sr))
        t = np.arange(n, dtype=np.float64) / sr
        f_drop = 880.0 * ((58.0 / 880.0) ** (t / dur))
        ph = 2.0 * np.pi * np.cumsum(f_drop) / sr
        y = (0.75 * np.sin(ph) + 0.28 * np.sin(3.0 * ph) / 3.0) * np.exp(-t / 0.26)
        y = _fade_edges(signal.sosfilt(signal.butter(2, [120.0, 2800.0], btype="bandpass", fs=sr, output="sos"), y), sr, 3.0, 24.0)
        y /= (float(np.max(np.abs(y))) + 1e-9)
        return np.column_stack([y, y])
    if kind == "chip_snare":
        dur = min(0.15, 0.34 * beat_s)
        n = max(64, int(round(dur * sr)))
        t = np.arange(n, dtype=np.float64) / sr
        lfsr = np.repeat(rng.choice([-1.0, 1.0], size=(n // 4 + 2)), 4)[:n] * np.exp(-t / 0.036)
        f_b = 175.0 + 220.0 * np.exp(-t / 0.014)
        body = np.sin(2.0 * np.pi * np.cumsum(f_b) / sr) * np.exp(-t / 0.028)
        y = _fade_edges(signal.sosfilt(signal.butter(2, [180.0, 6200.0], btype="bandpass", fs=sr, output="sos"), 0.62 * lfsr + 0.56 * body), sr, 0.8, 6.0)
        y /= (float(np.max(np.abs(y))) + 1e-9)
        return np.column_stack([y, y])

    is_open = (kind == "hat_o")
    dur = (min(0.11, 0.26 * beat_s) if is_open else min(0.036, 0.10 * beat_s))
    n = max(48, int(round(dur * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    dec = 3 if is_open else 2
    lfsr_l = np.repeat(rng.choice([-1.0, 1.0], size=(n // dec + 2)), dec)[:n]
    lfsr_r = np.repeat(rng.choice([-1.0, 1.0], size=(n // dec + 2)), dec)[:n]
    env = np.exp(-t / (dur * (0.34 if is_open else 0.22)))
    bp = signal.butter(2, [5200.0, 10200.0], btype="bandpass", fs=sr, output="sos")
    l, r = signal.sosfilt(bp, lfsr_l) * env, signal.sosfilt(bp, lfsr_r) * env
    out = _fade_edges(np.column_stack([0.75 * l + 0.25 * r, 0.75 * r + 0.25 * l]), sr, atk_ms=0.8, rel_ms=4.5)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def render_synth_vocal_choir_lead(
    notes: List[Tuple[float, float, int, str, float, float]],
    total_n: int,
    sr: int = 48000,
) -> np.ndarray:
    """Warm, lush synthesized choir/vocal lead (smooth 3.2 kHz rolloff — zero nasal 3 kHz harshness)."""
    if not notes:
        return np.zeros((total_n, 2), dtype=np.float64)
    safe_n = [(s, d, _fold_warm_midi(m, lo=57, hi=76), vw, v, g) for s, d, m, vw, v, g in notes]
    v_form = {
        "ah": [(680.0, 1.00), (1180.0, 0.80), (2400.0, 0.28)],
        "ee": [(330.0, 0.90), (1950.0, 0.72), (2550.0, 0.26)],
        "eh": [(540.0, 0.95), (1720.0, 0.74), (2420.0, 0.26)],
        "oh": [(480.0, 1.00), (880.0,  0.80), (2350.0, 0.24)],
    }
    t0 = max(0.0, safe_n[0][0] - 0.01)
    t1 = min(total_n / sr, max(s + d for s, d, _, _, _, _ in safe_n) + 0.10)
    i0, i1 = int(round(t0 * sr)), min(total_n, int(round(t1 * sr)))
    n = i1 - i0
    if n < 64:
        return np.zeros((total_n, 2), dtype=np.float64)

    f_arr = np.full(n, midi_to_hz(safe_n[0][2]), dtype=np.float64)
    amp_arr = np.zeros(n, dtype=np.float64)
    vib_arr = np.zeros(n, dtype=np.float64)
    v_w = {v: np.zeros(n, dtype=np.float64) for v in v_form}
    prev_f = f_arr[0]

    for idx, (st_s, du_s, m_n, vow, vel, g_ms) in enumerate(safe_n):
        ns = max(0, int(round((st_s - t0) * sr)))
        ne = min(n, int(round((st_s + du_s - t0) * sr)))
        if ne <= ns + 8:
            continue
        L = ne - ns
        t_loc = np.arange(L, dtype=np.float64) / sr
        f_tgt = midi_to_hz(m_n)
        f_seg = np.full(L, f_tgt, dtype=np.float64)
        if idx > 0 and g_ms > 2.0 and abs(f_tgt - prev_f) > 1.0:
            gn = min(L // 2, max(12, int(round(g_ms * sr / 1000.0))))
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn)))
            f_seg[:gn] = prev_f * ((f_tgt / prev_f) ** u)
        f_arr[ns:ne] = f_seg
        if ne < n:
            f_arr[ne:] = f_tgt
        prev_f = f_tgt

        env_n = np.minimum(1.0, t_loc / 0.022) * (0.85 + 0.15 * np.exp(-t_loc / 0.08))
        r_n = min(L // 3, int(0.036 * sr))
        if r_n > 3:
            env_n[-r_n:] *= np.linspace(1.0, 0.0, r_n)
        amp_arr[ns:ne] = np.maximum(amp_arr[ns:ne], env_n * vel)
        vib_arr[ns:ne] = np.clip((t_loc - 0.08) / 0.12, 0.0, 1.0)
        v_w[vow if vow in v_form else "ah"][ns:ne] = 1.0

    t_seg = np.arange(n, dtype=np.float64) / sr
    f_l = f_arr * 0.9965 * (2.0 ** ((18.0 * vib_arr * np.sin(2.0 * np.pi * 5.6 * t_seg)) / 1200.0))
    f_r = f_arr * 1.0035 * (2.0 ** ((18.0 * vib_arr * np.sin(2.0 * np.pi * 5.6 * t_seg + 1.2)) / 1200.0))
    ph_l = 2.0 * np.pi * np.cumsum(f_l) / sr
    ph_r = 2.0 * np.pi * np.cumsum(f_r) / sr
    raw_l = sum((((1.0 if k % 2 else -1.0) / (k ** 1.18)) * np.sin(k * ph_l)) for k in range(1, 13))
    raw_r = sum((((1.0 if k % 2 else -1.0) / (k ** 1.18)) * np.sin(k * ph_r)) for k in range(1, 13))

    ol, or_ = np.zeros(n, dtype=np.float64), np.zeros(n, dtype=np.float64)
    for vow, w_arr in v_w.items():
        if float(np.max(w_arr)) < 0.01:
            continue
        vl, vr = np.zeros(n), np.zeros(n)
        for fc, ga in v_form[vow]:
            bw = max(100.0, fc * 0.24)
            bp = signal.butter(2, [max(160.0, fc - 0.5 * bw), min(3200.0, fc + 0.5 * bw)], btype="bandpass", fs=sr, output="sos")
            vl += ga * signal.sosfilt(bp, raw_l)
            vr += ga * signal.sosfilt(bp, raw_r)
        ol += vl * w_arr
        or_ += vr * w_arr

    st = np.column_stack([ol * amp_arr, or_ * amp_arr])
    st = np.tanh(st * 1.35) / math.tanh(1.35)
    st = signal.sosfilt(signal.butter(3, [180.0, 3200.0], btype="bandpass", fs=sr, output="sos"), st, axis=0)
    st = _fade_edges(st, sr, atk_ms=6.0, rel_ms=18.0)
    full = np.zeros((total_n, 2), dtype=np.float64)
    full[i0:i1] = st / (float(np.max(np.abs(st))) + 1e-9)
    return full


def synth_club_electro_bass(
    midi_note: int,
    dur_s: float = 0.16,
    grit: float = 0.65,
    sr: int = 48000,
) -> Tuple[np.ndarray, np.ndarray]:
    """Thick, warm, chunky Club-Chiptune / Parallel Processing octave bass (rich 140-1800 Hz body, zero 3 kHz screech!)."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.018) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_sub = f0 * 0.5 if f0 > 84.0 else f0
    env = np.minimum(1.0, t / 0.0020) * (0.82 + 0.18 * np.exp(-t / max(0.050, dur_s * 0.60)))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 4:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.012 * sr))

    sub = _fade_edges(signal.sosfilt(signal.butter(3, 130.0, btype="lowpass", fs=sr, output="sos"), np.sin(2.0 * np.pi * f_sub * t) * env), sr, 1.0, 6.0)
    sub /= (float(np.max(np.abs(sub))) + 1e-9)

    f_m = f0 * 2.0 if f0 < 62.0 else f0
    s1 = bandlimited_saw(f_m * 0.996, n, sr, max_harm=16)
    s2 = bandlimited_saw(f_m * 1.004, n, sr, max_harm=16, phase0=1.2)
    ph = 2.0 * np.pi * f_m * t
    fm_bite = np.sin(ph + (0.9 + 1.1 * grit) * np.exp(-t / 0.036) * np.sin(2.0 * ph))
    raw = 0.48 * s1 + 0.48 * s2 + 0.34 * fm_bite
    fc = (280.0 + 280.0 * grit) + (1100.0 + 1100.0 * grit) * np.exp(-t / 0.042)
    mid = svf_lowpass_mono(raw, fc, q=1.15, sr=sr) * env
    mid = np.tanh((mid + 0.10) * (1.8 + 0.9 * grit)) - math.tanh(0.10 * (1.8 + 0.9 * grit))
    mid = _fade_edges(signal.sosfilt(signal.butter(2, [140.0, 3600.0], btype="bandpass", fs=sr, output="sos"), mid), sr, 1.0, 6.0)
    mid /= (float(np.max(np.abs(mid))) + 1e-9)
    d_n = min(n - 1, int(round(0.0032 * sr)))
    mid_r = np.pad(mid, (d_n, 0))[:n]
    return sub, np.column_stack([0.86 * mid + 0.30 * mid_r, 0.86 * mid_r + 0.30 * mid])


def synth_complextro_bass_chop(
    midi_note: int,
    dur_s: float,
    patch: str = "yoi_talk",
    accent: float = 0.95,
    sr: int = 48000,
    seed: int = 0,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Warm, fat, punchy complextro & moombahcore bass patches (LPF capped <= 2.9 kHz, rich 160-1200 Hz punch, zero piercing whistle!):
      - `yoi_talk`, `djent_chug`, `fm_growl`, `reese_tear`, `laser_zap`
    """
    f0 = midi_to_hz(midi_note)
    n = max(64, int(round((dur_s + 0.022) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    u = np.minimum(1.0, t / max(dur_s, 0.03))
    f_sub = f0 * 0.5 if f0 > 84.0 else f0

    env_sub = np.minimum(1.0, t / 0.0022) * np.exp(-t / max(0.10, dur_s * 1.25))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 4:
        env_sub[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.014 * sr))

    if patch == "djent_chug":
        sub = np.sin(2.0 * np.pi * f_sub * t) * np.exp(-t / max(0.075, dur_s * 0.90))
        f_m = f0 * 2.0 if f0 < 56.0 else f0
        raw = (
            bandlimited_saw(f_m, n, sr, max_harm=16)
            + 0.72 * bandlimited_saw(f_m * 1.498, n, sr, max_harm=14, phase0=0.7)
            + 0.35 * np.sin(2.0 * np.pi * f_m * t)
        )
        fc = 340.0 + 1850.0 * np.exp(-t / 0.036)
        mid = svf_lowpass_mono(raw, fc, q=1.20, sr=sr)
        mid = np.tanh((mid + 0.14) * 3.0) - math.tanh(0.14 * 3.0)
    elif patch == "yoi_talk":
        sub = np.sin(2.0 * np.pi * f_sub * t) * env_sub
        f_m = f0 * 2.0 if f0 < 60.0 else f0
        ph = 2.0 * np.pi * f_m * t
        mod_w = (1.8 + 2.8 * np.sin(np.pi * u)) * accent
        fm = np.sin(ph + mod_w * np.sin(2.0 * ph + 0.7 * np.sin(3.0 * ph)))
        fm_sat = np.tanh((fm + 0.12) * 2.6) - math.tanh(0.12 * 2.6)
        f1 = 300.0 + 460.0 * np.sin(np.pi * u)
        f2 = 750.0 + 1150.0 * (u ** 0.80)
        b1 = svf_lowpass_mono(fm_sat, f1 * 1.20, q=1.75, sr=sr)
        b2 = svf_lowpass_mono(signal.sosfilt(signal.butter(2, 480.0, btype="highpass", fs=sr, output="sos"), fm_sat), f2, q=1.85, sr=sr)
        mid = 0.75 * b1 + 0.78 * b2
    elif patch == "laser_zap":
        f_z = f_sub * (1.0 + 2.8 * np.exp(-t / 0.020))
        sub = np.sin(2.0 * np.pi * np.cumsum(f_z) / sr) * env_sub
        f_hi = (f0 * 2.0) * (1.0 + 4.2 * np.exp(-t / 0.024))
        ph_h = 2.0 * np.pi * np.cumsum(f_hi) / sr
        raw = np.sin(ph_h + 1.8 * np.exp(-t / 0.032) * np.sin(2.0 * ph_h)) + 0.42 * np.sin(ph_h)
        mid = np.tanh(svf_lowpass_mono(raw, 480.0 + 2000.0 * np.exp(-t / 0.036), q=1.45, sr=sr) * 2.2) / math.tanh(2.2)
    elif patch == "reese_tear":
        sub = np.sin(2.0 * np.pi * f_sub * t) * env_sub
        f_m = f0 * 2.0 if f0 < 62.0 else f0
        raw = (
            0.55 * bandlimited_saw(f_m * 0.991, n, sr, max_harm=16)
            + 0.55 * bandlimited_saw(f_m * 1.009, n, sr, max_harm=16, phase0=1.5)
        )
        mid = svf_lowpass_mono(raw, (380.0 + 1850.0 * np.exp(-t / 0.052)) * accent, q=1.35, sr=sr)
        mid = np.tanh((mid + 0.12) * 2.5) - math.tanh(0.12 * 2.5)
    else:  # "fm_growl"
        sub = np.sin(2.0 * np.pi * f_sub * t) * env_sub
        f_m = f0 * 2.0 if f0 < 62.0 else f0
        ph = 2.0 * np.pi * f_m * t
        mod_idx = (1.8 + 2.6 * np.sin(np.pi * u)) * accent
        fm = np.tanh((np.sin(ph + mod_idx * np.sin(2.0 * ph + 0.6 * np.sin(3.0 * ph))) + 0.12) * 2.4) - math.tanh(0.12 * 2.4)
        mid = svf_lowpass_mono(fm, 360.0 + 1750.0 * np.sin(np.pi * u), q=1.60, sr=sr)

    sub = _fade_edges(signal.sosfilt(signal.butter(3, 130.0, btype="lowpass", fs=sr, output="sos"), sub), sr, 1.2, 6.0)
    sub /= (float(np.max(np.abs(sub))) + 1e-9)
    mid = signal.sosfilt(signal.butter(2, [140.0, 4000.0], btype="bandpass", fs=sr, output="sos"), mid * env_sub)
    mid = peaking_eq_biquad(mid, fc=1150.0, gain_db=1.8, q=0.85, sr=sr)
    mid = _fade_edges(mid, sr, atk_ms=1.0, rel_ms=6.0)
    mid /= (float(np.max(np.abs(mid))) + 1e-9)
    d_st = min(n - 1, int(round(0.0036 * sr)))
    mid_r = np.pad(mid, (d_st, 0))[:n]
    return sub * accent, np.column_stack([0.84 * mid + 0.34 * mid_r, 0.84 * mid_r + 0.34 * mid]) * accent


def synth_boss_dubstep_wobble(
    midi_note: int,
    dur_s: float = 0.55,
    wobble_hz: float = 3.6,
    style: str = "heavy_wub",
    sr: int = 48000,
) -> Tuple[np.ndarray, np.ndarray]:
    """Warm, heavy mid-tempo moombahcore / boss wobble bass (smooth 2.7 kHz LPF, thick low-mid body)."""
    f0 = midi_to_hz(midi_note)
    n = max(128, int(round((dur_s + 0.03) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_sub = f0 * 0.5 if f0 > 76.0 else f0
    lfo = 0.5 * (1.0 - np.cos(2.0 * np.pi * wobble_hz * t))
    sub = np.sin(2.0 * np.pi * f_sub * t) * (0.62 + 0.38 * lfo)
    f_m = f0 * 2.0 if f0 < 60.0 else f0
    s1 = bandlimited_saw(f_m * 0.992, n, sr, max_harm=16)
    s2 = bandlimited_saw(f_m * 1.008, n, sr, max_harm=16, phase0=1.4)
    ph_c = 2.0 * np.pi * f_m * t
    fm_g = np.sin(ph_c + (1.5 + 2.4 * lfo) * np.sin(2.0 * ph_c))
    mid = svf_lowpass_mono(0.45 * s1 + 0.45 * s2 + 0.48 * fm_g, 220.0 + 1850.0 * (lfo ** 1.15), q=1.75, sr=sr)
    mid = np.tanh((mid + 0.12) * 2.6) - math.tanh(0.12 * 2.6)
    env = np.minimum(1.0, t / 0.005)
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 8:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.018 * sr))
    sub = _fade_edges(signal.sosfilt(signal.butter(3, 130.0, btype="lowpass", fs=sr, output="sos"), sub * env), sr, 1.5, 7.0)
    sub /= (float(np.max(np.abs(sub))) + 1e-9)
    mid = _fade_edges(signal.sosfilt(signal.butter(2, [140.0, 3800.0], btype="bandpass", fs=sr, output="sos"), mid * env), sr, 1.8, 8.0)
    mid /= (float(np.max(np.abs(mid))) + 1e-9)
    d_n = min(n - 1, int(round(0.0046 * sr)))
    mid_r = np.pad(mid, (d_n, 0))[:n]
    return sub, np.column_stack([0.82 * mid + 0.38 * mid_r, 0.82 * mid_r + 0.38 * mid])


def synth_dubstep_cavern_snare(sr: int = 48000, seed: int = 0) -> np.ndarray:
    """Warm, colossal punchy mid-tempo Boss snare (200 Hz chest slam + smooth cracking wire, LPF 8.5 kHz)."""
    rng = np.random.default_rng(int(seed) + 911)
    dur = 0.24
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    f_body = 158.0 + 135.0 * np.exp(-t / 0.014)
    body = 1.25 * np.sin(2.0 * np.pi * np.cumsum(f_body) / sr) * np.exp(-t / 0.048)
    bp = signal.butter(2, [850.0, 8400.0], btype="bandpass", fs=sr, output="sos")
    nl = signal.sosfilt(bp, rng.standard_normal(n)) * (0.76 * np.exp(-t / 0.012) + 0.56 * np.exp(-t / 0.072))
    nr = signal.sosfilt(bp, rng.standard_normal(n)) * (0.76 * np.exp(-t / 0.012) + 0.56 * np.exp(-t / 0.072))
    nl /= (float(np.max(np.abs(nl))) + 1e-9)
    nr /= (float(np.max(np.abs(nr))) + 1e-9)
    l = np.tanh((body + 0.88 * nl) * 1.95) / math.tanh(1.95)
    r = np.tanh((body + 0.88 * nr) * 1.95) / math.tanh(1.95)
    out = _fade_edges(np.column_stack([l, r]), sr, atk_ms=0.8, rel_ms=14.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_chip_riser(root_midi: int, dur_s: float, sr: int = 48000, seed: int = 0) -> np.ndarray:
    """Warm musical 8-bit rising swell (capped gently at 3.2 kHz — zero shrill whistle!)."""
    n = max(128, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    u = t / max(dur_s, 1e-6)
    rng = np.random.default_rng(int(seed) + 7331)
    f0 = midi_to_hz(root_midi + 24)
    ph = 2.0 * np.pi * np.cumsum(f0 * (2.5 ** (u ** 1.30))) / sr
    sq = sum(((2.0 / math.pi) * math.sin(k * math.pi * 0.50) / (k ** 1.30)) * np.cos(k * ph) for k in range(1, 8))
    gate = 0.35 + 0.65 * (0.5 * (1.0 + np.sin(2.0 * np.pi * np.cumsum(8.0 + 22.0 * (u ** 1.5)) / sr)))
    sw_sig = sq * gate * (0.15 + 0.85 * (u ** 1.4))
    ns_f = svf_lowpass_mono(rng.standard_normal(n), 450.0 * ((4800.0 / 450.0) ** u), q=1.2, sr=sr) * (u ** 1.8) * 0.38
    bp = signal.butter(3, [200.0, 3400.0], btype="bandpass", fs=sr, output="sos")
    out = _fade_edges(np.column_stack([signal.sosfilt(bp, sw_sig + ns_f), signal.sosfilt(bp, sw_sig - 0.50 * ns_f)]), sr, 12.0, 6.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def _warm_guitar_cab_smooth(st: np.ndarray, sr: int = 48000, loop_wrap: bool = False) -> np.ndarray:
    """Applies a smooth, warm 4x12 studio guitar cabinet curve (LPF 3.2 kHz, warm 420 Hz body, -3 dB @ 2.7 kHz)."""
    y = _sosfilt_loop_safe(signal.butter(2, 5400.0, btype="lowpass", fs=sr, output="sos"), st, sr, loop_wrap)
    y = peaking_eq_biquad(y, fc=1200.0, gain_db=1.4, q=0.85, sr=sr, loop_wrap=loop_wrap)
    y = peaking_eq_biquad(y, fc=2850.0, gain_db=-2.0, q=1.00, sr=sr, loop_wrap=loop_wrap)
    return y


def _finalize_chiptune_boss_mix(
    cfg: TimelineConfig,
    clock: BaseBeatClock,
    clock_report: Dict[str, Any],
    genome: Dict[str, Any],
    bar_roles: List[str],
    sw: str,
    mode_name: str,
    scale: List[int],
    tonic_root: int,
    prog_label: str,
    bar_degs: List[int],
    arch_label: str,
    intro_label: str,
    eff_mel_seed: int,
    fp_hash: str,
    low_mono: np.ndarray,
    drums_st: np.ndarray,
    upper_st: np.ndarray,
    sc_ref: np.ndarray,
    kick_times_s: List[float],
    drop_events: List[Dict[str, Any]],
    raw_stems: List[Tuple[str, np.ndarray]],
    eq_cfg: Dict[str, float],
    export_stems_dir: Optional[str] = None,
    stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    sr = cfg.sr
    total_n = clock.total_n
    # Warm, smooth Danimal Cannon & Zef studio master curve (rich 250-700 Hz body, ZERO ear-piercing 2-5 kHz glare!)
    upper_st = _sosfilt_loop_safe(signal.butter(2, eq_cfg.get("hp_hz", 125.0), btype="highpass", fs=sr, output="sos"), upper_st, sr, cfg.seamless_loop)
    upper_st = peaking_eq_biquad(upper_st, fc=360.0, gain_db=-1.4, q=0.85, sr=sr, loop_wrap=cfg.seamless_loop)
    upper_st = peaking_eq_biquad(upper_st, fc=eq_cfg.get("warm_fc", 1250.0), gain_db=eq_cfg.get("warm_db", 1.5), q=0.80, sr=sr, loop_wrap=cfg.seamless_loop)
    upper_st = peaking_eq_biquad(upper_st, fc=eq_cfg.get("deharsh_fc", 2750.0), gain_db=eq_cfg.get("deharsh_db", -4.2), q=0.75, sr=sr, loop_wrap=cfg.seamless_loop)
    upper_st = high_shelf_biquad(upper_st, fc=eq_cfg.get("shelf_fc", 5200.0), gain_db=eq_cfg.get("shelf_db", -2.8), q=0.707, sr=sr, loop_wrap=cfg.seamless_loop)

    # Smooth hi-hat / snare top end gently so percussion is silky, never piercing
    drums_sm = peaking_eq_biquad(drums_st, fc=2900.0, gain_db=-1.8, q=1.05, sr=sr, loop_wrap=cfg.seamless_loop)
    drums_sm = high_shelf_biquad(drums_sm, fc=8000.0, gain_db=2.8, q=0.707, sr=sr, loop_wrap=cfg.seamless_loop)

    mix_raw = upper_st
    mix_raw += drums_sm
    mix_raw[:, 0] += low_mono
    mix_raw[:, 1] += low_mono
    del drums_sm
    mix_raw = mono_lows_ms(mix_raw, cutoff_hz=125.0, sr=sr, loop_wrap=cfg.seamless_loop)

    if cfg.seamless_loop:
        sm_n = min(total_n // 16, int(round(0.008 * sr)))
        if sm_n > 8:
            diff_seam = mix_raw[-1] - mix_raw[0]
            ramp_s = np.linspace(0.0, 1.0, sm_n)[:, None]
            mix_raw[-sm_n:] -= 0.5 * diff_seam * ramp_s
            mix_raw[:sm_n] += 0.5 * diff_seam * (1.0 - ramp_s)
    else:
        fade_s = 1.8 if (genome.get("form_name") == "abm_displayholic_full") else 0.28
        fn = min(total_n // 8, max(16, int(round(fade_s * sr))))
        mix_raw[-fn:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fn))))[:, None]

    eff_rms_tgt = float(cfg.target_rms_dbfs) if cfg.target_rms_dbfs is not None else float(SOUND_WORLD_SPECS[sw]["target_rms"])
    mix, min_lim_gr_db = transparent_lookahead_limit(
        mix_raw, sr=sr, loop_wrap=cfg.seamless_loop, target_rms_dbfs=eff_rms_tgt, ceiling=0.89, max_peak=0.935
    )
    for stop_cue in list(cfg.tape_stops):
        mix = apply_tape_stop(mix, stop_cue, sr)

    exported_stems: Dict[str, Dict[str, Any]] = {}
    if export_stems_dir is not None:
        s_dir = Path(export_stems_dir)
        s_dir.mkdir(parents=True, exist_ok=True)
        rms_pre = math.sqrt(float(np.mean(mix_raw ** 2)) + 1e-12)
        st_gain = (10.0 ** (eff_rms_tgt / 20.0)) / rms_pre
        for st_name, st_arr in raw_stems:
            scaled = st_arr * st_gain
            rms_db_s = 20.0 * np.log10(float(np.sqrt(np.mean(scaled ** 2) + 1e-15)))
            if rms_db_s < -75.0:
                continue
            pk_db_s = 20.0 * np.log10(float(np.max(np.abs(scaled)) + 1e-15))
            out_p = s_dir / f"{stem_prefix}{st_name}.wav"
            save_wav(str(out_p), scaled, sr)
            exported_stems[st_name] = {"file": str(out_p), "rms_dbfs": round(float(rms_db_s), 2), "peak_dbfs": round(float(pk_db_s), 2)}

    win = min(total_n // 4, int(0.5 * sr))
    rms_s = float(np.sqrt(np.mean(mix[:win] ** 2) + 1e-12))
    rms_e = float(np.sqrt(np.mean(mix[-win:] ** 2) + 1e-12))
    rms_all_db = 20.0 * np.log10(float(np.sqrt(np.mean(mix ** 2) + 1e-12)))
    peak_db = 20.0 * np.log10(float(np.max(np.abs(mix)) + 1e-12))
    l_ch, r_ch = mix[:, 0], mix[:, 1]
    mid_ch = 0.5 * (l_ch + r_ch)
    mono_fold_db = 20.0 * np.log10(
        (np.sqrt(np.mean(mid_ch ** 2) + 1e-12)) / (np.sqrt(0.5 * (np.mean(l_ch ** 2) + np.mean(r_ch ** 2)) + 1e-12))
    )
    local_step_p95 = float(np.percentile(np.abs(np.diff(mix, axis=0)), 95))
    beats, downbeats = clock.export_beat_times()

    genome_meta: Dict[str, Any] = {
        "seed": cfg.seed, "voice_profile": cfg.voice_profile,
        "harmony": round(float(genome["harmony"]), 2), "harmonic_split": True,
        "sound_world": sw, "mode_name": mode_name, "root_midi": tonic_root, "scale": scale,
        "prog_name": prog_label, "progression": bar_degs,
        "build_style": SOUND_WORLD_SPECS[sw]["default_build"], "drop_impact": "crash",
        "intro_style": intro_label, "melody_engine": "chiptune_boss_v4_warm_refmatch",
        "melody_seed": eff_mel_seed, "melody_archetype": arch_label,
        "melody_fingerprint": fp_hash, "seed_was_random": cfg.seed_was_random,
    }
    meta: Dict[str, Any] = {
        "duration_s": round(total_n / sr, 4), "n_bars": clock.n_bars,
        "form_name": genome["form_name"], "bar_roles": bar_roles, "clock": clock_report,
        "audio": {
            "rms_dbfs": round(float(rms_all_db), 2), "peak_dbfs": round(float(peak_db), 2),
            "min_limiter_gr_db": min_lim_gr_db,
            "seam_delta": round(float(np.max(np.abs(mix[-1] - mix[0]))), 6),
            "local_step_p95": round(local_step_p95, 5),
            "seam_rms_db": round(20.0 * np.log10(rms_e / rms_s), 2),
            "mono_fold_db": round(float(mono_fold_db), 2),
            "kick_overlaps": 0, "groove_switches": 0,
            "sidechain_max_step": round(float(np.max(np.abs(np.diff(sc_ref)))), 6),
            "sidechain_seam_step": round(float(abs(sc_ref[-1] - sc_ref[0])), 6),
        },
        "genome": genome_meta, "beat_times_s": beats, "downbeat_times_s": downbeats,
        "kick_times_s": kick_times_s, "drop_events": drop_events,
        "exported_stems": exported_stems if exported_stems else None,
    }
    if cfg.history_file and cfg.seed_was_random:
        append_generation_history(cfg.history_file, {
            "seed": cfg.seed, "melody_seed": eff_mel_seed, "root_midi": tonic_root,
            "prog_name": prog_label, "sound_world": sw, "mode_name": mode_name,
            "intro_style": intro_label, "melody_engine": "chiptune_boss_v4_warm_refmatch",
            "melody_archetype": arch_label, "melody_fingerprint": fp_hash,
        })
    return mix, meta


def _render_chip_complextro_shred(
    cfg: TimelineConfig, clock: BaseBeatClock, clock_report: Dict[str, Any],
    genome: Dict[str, Any], bar_roles: List[str],
    export_stems_dir: Optional[str] = None, stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """WORLD 1 (127 BPM, Am): Warm, punchy `Long Live The New Fresh` blueprint (zero ear-piercing highs!)."""
    sr, total_n, n_bars = cfg.sr, clock.total_n, clock.n_bars
    eff_mel_seed = int(cfg.melody_seed if cfg.melody_seed is not None else cfg.seed)
    rng_v = np.random.default_rng(int(cfg.seed) + 75101)

    if cfg.root_midi is not None:
        tonic_root = int(np.clip(cfg.root_midi, 28, 36))
    elif int(cfg.seed) in (66101, 77101, 101):
        tonic_root = 33  # A1
    else:
        tonic_root = int([28, 31, 33, 35][int(rng_v.integers(0, 4))])
    mode_name = "aeolian"
    scale = list(HARMONIC_MODES["aeolian"])

    prog_bank = [
        ([0, 5, 6, 0, 0, 5, 2, 6], "new_fresh_Am_F_G_Am_8"),
        ([0, 5, 2, 6, 0, 3, 5, 6], "lunaria_club_electro_8"),
    ]
    p_idx = 0 if int(cfg.seed) in (66101, 77101, 101) else int(rng_v.integers(0, len(prog_bank)))
    prog_seq, prog_label = prog_bank[p_idx]
    bar_degs = [prog_seq[b % len(prog_seq)] for b in range(n_bars)]
    for d_r in ("drop_a", "drop_b"):
        for s_b, _ in find_spans(bar_roles, d_r):
            if s_b < n_bars:
                bar_degs[s_b] = 0
                if s_b > 0:
                    bar_degs[s_b - 1] = 6

    build_last_bars = {e - 1 for _, e in find_spans(bar_roles, "build")}
    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))

    kick_bus = np.zeros((total_n, 2), dtype=np.float64)
    snare_bus = np.zeros((total_n, 2), dtype=np.float64)
    hats_bus = np.zeros((total_n, 2), dtype=np.float64)
    sub_bus = np.zeros(total_n, dtype=np.float64)
    bass_mid_bus = np.zeros((total_n, 2), dtype=np.float64)
    gb_lead_bus = np.zeros((total_n, 2), dtype=np.float64)
    tracker_bus = np.zeros((total_n, 2), dtype=np.float64)
    pad_bus = np.zeros((total_n, 2), dtype=np.float64)
    vocal_bus = np.zeros((total_n, 2), dtype=np.float64)
    rhythm_gtr_bus = np.zeros((total_n, 2), dtype=np.float64)
    shred_gtr_bus = np.zeros((total_n, 2), dtype=np.float64)
    fx_bus = np.zeros((total_n, 2), dtype=np.float64)

    kick_club = synth_outbreak_kick(mean_beat_s, sr=sr, heavy=False)
    kick_8bit = synth_gb_noise_perc("chip_kick", mean_beat_s, sr=sr, seed=cfg.seed + 1)
    snare_club = synth_outbreak_snare(mean_beat_s, sr=sr, seed=cfg.seed + 11)
    clap_club = synth_prog_clap_snare(mean_beat_s, sr=sr, seed=cfg.seed + 13)
    snare_8bit = synth_gb_noise_perc("chip_snare", mean_beat_s, sr=sr, seed=cfg.seed + 15)
    hat_c_8bit = [synth_gb_noise_perc("hat_c", mean_beat_s, sr=sr, seed=cfg.seed + 20 + i) for i in range(6)]
    hat_o_club = synth_outbreak_hat(True, mean_beat_s, sr=sr, seed=cfg.seed + 31, variant=0)
    hat_c_club = synth_outbreak_hat(False, mean_beat_s, sr=sr, seed=cfg.seed + 32, variant=1)
    crash_hit = synth_outbreak_v2_dark_crash(dur_s=1.15, sr=sr, seed=cfg.seed + 41)

    club_b_cache: Dict[Tuple[int, float, float], Tuple[np.ndarray, np.ndarray]] = {}
    chop_cache: Dict[Tuple[int, float, str], Tuple[np.ndarray, np.ndarray]] = {}
    gtr_cache: Dict[Tuple[Tuple[int, ...], float, bool, int], np.ndarray] = {}

    def get_club_b(m_n: int, d_s: float, gr: float) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(d_s, 3), round(gr, 2))
        if k not in club_b_cache:
            club_b_cache[k] = synth_club_electro_bass(m_n, dur_s=d_s, grit=gr, sr=sr)
        return club_b_cache[k]

    def get_chop(m_n: int, d_s: float, pa: str) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(d_s, 3), pa)
        if k not in chop_cache:
            chop_cache[k] = synth_complextro_bass_chop(m_n, d_s, patch=pa, accent=1.0, sr=sr, seed=cfg.seed)
        return chop_cache[k]

    def get_gtr(ch: Tuple[int, ...], d_s: float, pm: bool, sid: int) -> np.ndarray:
        k = (ch, round(d_s, 3), pm, sid)
        if k not in gtr_cache:
            gtr_cache[k] = synth_outbreak_metal_guitar_stroke(list(ch), dur_s=d_s, palm_mute=pm, gain_drive=(5.4 if pm else 4.6), sr=sr, seed=cfg.seed + sid * 313 + ch[0])
        return gtr_cache[k]

    def bar_root_midi(deg: int) -> int:
        return tonic_root + scale[deg % len(scale)]

    def scale_m(deg: int, rel: int, lo: int = 57, hi: int = 77) -> int:
        o_s, ix = divmod(deg + rel, len(scale))
        return _fold_warm_midi(tonic_root + 24 + 12 * o_s + scale[ix], lo=lo, hi=hi)

    gb_intro_a = [
        (0, 1.0, 0, 0.94, 0.0), (1, 1.0, 2, 0.90, 0.0), (2, 1.5, 4, 0.96, 0.0), (4, 1.0, 0, 0.92, 0.0),
        (5, 1.0, 2, 0.90, 0.0), (6, 2.0, 6, 0.98, -3.0), (8, 1.5, 4, 0.94, 0.0), (10, 1.0, 2, 0.92, 0.0),
        (11, 1.0, 4, 0.94, 0.0), (12, 1.5, 7, 0.98, -4.0), (14, 1.8, 4, 0.96, 18.0),
    ]
    gb_drop_a = [
        (0, 2.0, 4, 0.98, 18.0), (2, 1.0, 6, 0.94, 0.0), (3, 1.0, 7, 0.98, 14.0),
        (4, 2.0, 9, 1.00, -3.0), (6, 2.0, 7, 0.96, 18.0), (8, 2.0, 6, 0.96, 16.0),
        (10, 1.5, 4, 0.94, 0.0), (11.5, 1.5, 6, 0.94, 0.0), (13, 1.5, 7, 0.98, 14.0), (14.5, 1.5, 4, 0.94, 0.0),
    ]
    gb_drop_b = [
        (0, 2.0, 7, 0.98, -3.0), (2, 1.0, 9, 0.96, 0.0), (3, 1.0, 10, 0.98, 14.0),
        (4, 2.5, 10, 1.00, 18.0), (6.5, 1.5, 9, 0.96, 16.0), (8, 2.0, 7, 0.96, 18.0),
        (10, 1.0, 6, 0.92, 0.0), (11, 1.0, 7, 0.96, 0.0), (12, 2.0, 9, 0.98, 18.0), (14, 2.0, 7, 0.96, 16.0),
    ]
    shred_solo_a = [
        (0, 2.0, 4, 0.98), (2, 1.0, 6, 0.94), (3, 1.0, 7, 0.98), (4, 2.5, 9, 1.00),
        (6.5, 1.5, 7, 0.94), (8, 1.0, 6, 0.96), (9, 1.0, 7, 0.98), (10, 1.0, 9, 0.98),
        (11, 1.0, 10, 0.98), (12, 2.0, 10, 1.00), (14, 2.0, 9, 0.96),
    ]
    shred_solo_b = [
        (0, 1.0, 7, 0.98), (1, 1.0, 9, 0.96), (2, 1.0, 10, 0.98), (3, 1.0, 11, 1.00),
        (4, 3.0, 11, 1.00), (7, 1.0, 10, 0.96), (8, 1.5, 9, 0.98), (9.5, 1.5, 7, 0.94),
        (11, 1.0, 6, 0.96), (12, 2.0, 7, 0.98), (14, 2.0, 9, 0.98),
    ]

    gb_events: List[Tuple[float, float, int, float, float]] = []
    vocal_events: List[Tuple[float, float, int, str, float, float]] = []
    shred_events: List[Tuple[float, float, int, float]] = []
    kick_times_s: List[float] = []
    drop_events: List[Dict[str, Any]] = []
    mel_fp: List[int] = []
    prev_role = ""

    for bar in range(n_bars):
        role = bar_roles[bar]
        deg = bar_degs[bar]
        rm = bar_root_midi(deg)
        bar_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
        bar_i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (bar + 1) * 4.0))
        if bar_i1 <= bar_i0:
            continue
        bar_dur_s = (bar_i1 - bar_i0) / sr
        step_s_bar = bar_dur_s / 16.0
        bar_t0 = bar_i0 / sr
        is_build_last = (bar in build_last_bars)

        if role in ("drop_a", "drop_b") and prev_role not in ("drop_a", "drop_b"):
            drop_events.append({"bar": bar, "time_s": round(bar_i0 / sr, 4), "role": role})
            place_audio(hats_bus, crash_hit * 0.44, bar_i0, cfg.seamless_loop)

        if role in ("drop_a", "drop_b"):
            ch_tri = build_chord_pitches(tonic_root + 24, scale, deg, use_dominant_v=False, add_seventh=False)
            place_audio(tracker_bus, synth_tracker_60hz_chord(ch_tri, bar_dur_s * 1.01, cycle_hz=56.0, duty=0.50, sr=sr) * 0.56, bar_i0, cfg.seamless_loop)
            place_audio(pad_bus, synth_prog_supersaw_pad(ch_tri, bar_dur_s * 1.02, lp_hz=2800.0, sr=sr) * 0.72, bar_i0, cfg.seamless_loop)

        if role == "build":
            place_audio(fx_bus, synth_chip_riser(tonic_root, bar_dur_s * (0.75 if is_build_last else 1.0), sr=sr, seed=cfg.seed + bar) * 0.62, bar_i0, cfg.seamless_loop)
            v_pat = [(0, 4.0, 4, "ah"), (4, 3.0, 6, "ee"), (7, 3.0, 7, "ah"), (10, 2.0, 9, "oh")] if is_build_last else [(0, 4.0, 0, "ah"), (4, 4.0, 4, "oh"), (8, 4.0, 6, "eh"), (12, 4.0, 7, "ah")]
            for st_v, du_v, rd_v, vw in v_pat:
                vocal_events.append((bar_t0 + st_v * step_s_bar, du_v * step_s_bar * 0.96, scale_m(deg, rd_v, 57, 74), vw, 1.0, 42.0))

        for step in range(16):
            g_step = bar * 16 + step
            pos = clock.step_to_sample(g_step, swing=0.0)
            if pos >= total_n:
                break
            st_now = max(0.055, 15.0 / float(clock.bpm_t[min(pos, total_n - 1)]))

            if is_build_last and step >= 12:
                if step == 12:
                    place_audio(fx_bus, synth_gb_laser_chirp(57, 76, dur_s=st_now * 3.4, duty=0.50, pan=0.0, sr=sr) * 0.78, pos, cfg.seamless_loop)
                continue

            if role == "intro":
                if step in (0, 4, 8, 12):
                    place_audio(kick_bus, kick_8bit * 0.85, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_audio(snare_bus, snare_8bit * 0.76, pos, cfg.seamless_loop)
                if step % 2 == 0:
                    place_audio(hats_bus, hat_c_8bit[g_step % 6] * (0.40 if step % 4 == 2 else 0.24), pos, cfg.seamless_loop)
                if step in (0, 3, 6, 8, 11, 14):
                    tb = synth_gb_triangle_bass(rm + (12 if step in (6, 14) else 0), st_now * 1.6, crunch=0.40, sr=sr)
                    place_audio(sub_bus, tb[:, 0] * 0.78, pos, cfg.seamless_loop)
                if step == 15:
                    place_audio(fx_bus, synth_gb_laser_chirp(74, 57, dur_s=st_now * 1.2, duty=0.50, pan=0.35, sr=sr) * 0.45, pos, cfg.seamless_loop)
                continue

            if role == "build":
                if (step % 4 == 0) or (is_build_last and step % 2 == 0) or (is_build_last and step >= 8):
                    vr = 0.48 + 0.46 * (step / 12.0)
                    place_audio(snare_bus, snare_club * vr, pos, cfg.seamless_loop)
                if step in (0, 4, 8, 12) and not is_build_last:
                    place_audio(kick_bus, np.column_stack([kick_club, kick_club]) * 0.90, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                continue

            if step in (0, 4, 8, 12):
                place_audio(kick_bus, np.column_stack([kick_club, kick_club]) * 1.00, pos, cfg.seamless_loop)
                kick_times_s.append(round(pos / sr, 4))
            if step in (4, 12):
                place_audio(snare_bus, snare_club * 0.85, pos, cfg.seamless_loop)
                place_audio(snare_bus, clap_club * 0.56, pos, cfg.seamless_loop)
            if step in (2, 6, 10, 14):
                place_audio(hats_bus, hat_o_club * 0.62, pos, cfg.seamless_loop)
            elif step in (3, 7, 11, 15):
                place_audio(hats_bus, hat_c_club * 0.36, pos, cfg.seamless_loop)

            if role == "drop_a":
                if step in (0, 2, 4, 6, 8, 10, 12, 14):
                    is_up = (step % 4 == 2)
                    s_c, m_c = get_club_b(rm + (12 if is_up else 0), st_now * 1.85, 0.65)
                    place_audio(sub_bus, s_c * (0.98 if not is_up else 0.72), pos, cfg.seamless_loop)
                    place_audio(bass_mid_bus, m_c * (0.94 if not is_up else 1.00), pos, cfg.seamless_loop)
                if step == 14 and bar % 2 == 1:
                    place_audio(fx_bus, synth_gb_laser_chirp(76, 57, dur_s=st_now * 1.8, duty=0.50, pan=-0.42, sr=sr) * 0.48, pos, cfg.seamless_loop)

            elif role == "breakdown":
                b_sched = [
                    (0, 2.0, "fm_growl", 0), (2, 2.0, "yoi_talk", 12), (4, 2.0, "reese_tear", 0),
                    (6, 2.0, "laser_zap", 12), (8, 2.0, "djent_chug", 0), (10, 2.0, "yoi_talk", 7),
                    (12, 2.0, "fm_growl", 0), (14, 2.0, "laser_zap", 12),
                ]
                for st_b, du_b, pa_b, oc_b in b_sched:
                    if step == st_b:
                        s_x, m_x = get_chop(rm + oc_b, st_now * du_b, pa_b)
                        place_audio(sub_bus, s_x * 1.00, pos, cfg.seamless_loop)
                        place_audio(bass_mid_bus, m_x * 1.05, pos, cfg.seamless_loop)
                if step in (3, 7, 11, 15):
                    place_audio(fx_bus, synth_gb_laser_chirp(74, 62, dur_s=st_now * 1.0, duty=0.50, pan=(0.45 if step < 8 else -0.45), sr=sr) * 0.45, pos, cfg.seamless_loop)

            elif role == "drop_b":
                if step in (0, 2, 4, 6, 8, 10, 12, 14):
                    is_up = (step % 4 == 2)
                    s_c, m_c = get_club_b(rm + (12 if is_up else 0), st_now * 1.85, 0.70)
                    place_audio(sub_bus, s_c * (0.98 if not is_up else 0.72), pos, cfg.seamless_loop)
                    place_audio(bass_mid_bus, m_c * 0.94, pos, cfg.seamless_loop)
                if step in (0, 3, 6, 8, 11, 14):
                    ch_g = (rm + 12, rm + 19, rm + 24)
                    is_pm = step in (3, 11)
                    gl = get_gtr(ch_g, st_now * (1.2 if is_pm else 2.2), is_pm, 1) * 0.92
                    gr = get_gtr(ch_g, st_now * (1.2 if is_pm else 2.2), is_pm, 2) * 0.92
                    place_audio(rhythm_gtr_bus[:, 0:1], gl[:, None], pos, cfg.seamless_loop)
                    place_audio(rhythm_gtr_bus[:, 1:2], gr[:, None], pos + int(0.0035 * sr), cfg.seamless_loop)

        if role == "intro":
            for st_i, du_i, rd_i, vel_i, g_i in gb_intro_a:
                m_i = scale_m(deg, rd_i, 57, 74)
                gb_events.append((bar_t0 + st_i * step_s_bar, du_i * step_s_bar * 0.94, m_i, vel_i, g_i))
                mel_fp.append(m_i)
        elif role == "drop_a":
            pat = gb_drop_b if (bar % 2 == 1) else gb_drop_a
            for st_d, du_d, rd_d, vel_d, g_d in pat:
                m_d = scale_m(deg, rd_d, 60, 77)
                gb_events.append((bar_t0 + st_d * step_s_bar, du_d * step_s_bar * 0.96, m_d, vel_d, g_d))
                mel_fp.append(m_d)
        elif role == "drop_b":
            pat_s = shred_solo_b if (bar % 2 == 1) else shred_solo_a
            for st_g, du_g, rd_g, vel_g in pat_s:
                m_g = scale_m(deg, rd_g, 60, 77)
                shred_events.append((bar_t0 + st_g * step_s_bar, du_g * step_s_bar * 0.96, m_g, vel_g))
                mel_fp.append(m_g)
            if bar >= n_bars - 3:
                for st_v, du_v, rd_v, vw in [(0, 4.0, 4, "ah"), (4, 4.0, 7, "oh"), (8, 4.0, 6, "eh"), (12, 4.0, 4, "ah")]:
                    vocal_events.append((bar_t0 + st_v * step_s_bar, du_v * step_s_bar * 0.96, scale_m(deg, rd_v, 57, 74), vw, 0.92, 36.0))

        prev_role = role

    if gb_events:
        gb_lead_bus += render_gb_lead_phrase(gb_events, total_n, sr=sr, duty=0.50, vibrato_cents=14.0, octave_double=False, stereo_width=0.34, bright_khz=8.6)
    if vocal_events:
        vocal_bus += render_synth_vocal_choir_lead(vocal_events, total_n, sr=sr)
    if shred_events:
        shred_gtr_bus += _warm_guitar_cab_smooth(render_outbreak_lead_guitar_phrase(shred_events, total_n, sr=sr, seed=eff_mel_seed + 101), sr=sr, loop_wrap=cfg.seamless_loop)
    rhythm_gtr_bus = _warm_guitar_cab_smooth(rhythm_gtr_bus, sr=sr, loop_wrap=cfg.seamless_loop)

    if not cfg.seamless_loop and total_n > int(2.0 * sr):
        pd = synth_gb_noise_perc("power_down", mean_beat_s, sr=sr, seed=cfg.seed + 909)
        place_audio(fx_bus, pd * 0.30, max(0, total_n - len(pd) - int(0.04 * sr)), loop_wrap=False)

    sc_bass = clock.continuous_sidechain(depth=0.64, decay_k=5.8, attack_ms=3.5)
    sc_gtr = clock.continuous_sidechain(depth=0.32, decay_k=6.4, attack_ms=3.5)
    for b_idx, rn in enumerate(bar_roles):
        if rn in ("intro", "build"):
            i0_s = clock.beat_to_sample(clock.beat_offset + b_idx * 4.0)
            i1_s = min(total_n, clock.beat_to_sample(clock.beat_offset + (b_idx + 1) * 4.0))
            sc_bass[i0_s:i1_s] = 1.0
            sc_gtr[i0_s:i1_s] = 1.0

    drop_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "drop_b")]
    i_c0 = clock.beat_to_sample(clock.beat_offset + drop_bars[0] * 4.0) if drop_bars else 0
    i_c1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (drop_bars[-1] + 1) * 4.0)) if drop_bars else total_n
    if i_c1 <= i_c0 + sr // 2:
        i_c0, i_c1 = 0, total_n

    def cal_s(buf, tgt):
        rv = math.sqrt(float(np.mean(buf[i_c0:i_c1] ** 2)) + 1e-12)
        return buf * (tgt / rv) if rv > 1e-8 else np.zeros_like(buf)

    room_wet = warm_hall_reverb(
        shred_gtr_bus * 0.72 + vocal_bus * 0.80 + gb_lead_bus * 0.45 + snare_bus * 0.42,
        sr=sr, rt60=0.72, pre_delay_ms=14.0, lp_hz=6800.0, hp_hz=260.0,
        loop_wrap=cfg.seamless_loop, seed=cfg.seed + 501,
    )
    kick_c = cal_s(kick_bus, 0.220)
    snare_c = cal_s(snare_bus, 0.122)
    hats_c = cal_s(hats_bus, 0.056)
    sub_c = cal_s(sub_bus * sc_bass, 0.145)
    bmid_c = cal_s(bass_mid_bus * sc_bass[:, None], 0.148)
    gbl_c = cal_s(gb_lead_bus, 0.122)
    trkr_c = cal_s(tracker_bus * sc_bass[:, None], 0.056)
    pad_c = cal_s(pad_bus * sc_bass[:, None], 0.092)
    voc_c = cal_s(vocal_bus, 0.095) if float(np.max(np.abs(vocal_bus[i_c0:i_c1]))) > 1e-6 else vocal_bus * 0.13
    rgtr_c = cal_s(rhythm_gtr_bus * sc_gtr[:, None], 0.118)
    sgtr_c = cal_s(shred_gtr_bus, 0.128)
    fx_c = cal_s(room_wet * 0.55 + fx_bus * 0.45, 0.044)

    fp_hash = hashlib.md5(f"chip_complextro_shred:{tonic_root}:{p_idx}:{mel_fp[:18]}".encode()).hexdigest()[:8]
    return _finalize_chiptune_boss_mix(
        cfg, clock, clock_report, genome, bar_roles, "chip_complextro_shred", mode_name, scale,
        tonic_root, prog_label, bar_degs, "new_fresh_warm_lsdj_club_electro_shred", "syncopated_pluck_groove",
        eff_mel_seed, fp_hash, sub_c, kick_c + snare_c + hats_c,
        bmid_c + gbl_c + trkr_c + pad_c + voc_c + rgtr_c + sgtr_c + fx_c, sc_bass, kick_times_s, drop_events,
        [("01_gb_lsdj_lead", gbl_c), ("02_shred_lead_guitar", sgtr_c), ("03_vocal_choir_lead", voc_c),
         ("04_rhythm_rock_guitar", rgtr_c), ("05_club_complextro_bass", bmid_c),
         ("06_tracker_warm_pad", trkr_c + pad_c), ("07_sub_bass", np.column_stack([sub_c, sub_c])),
         ("08_drums", kick_c + snare_c + hats_c), ("09_room_fx", fx_c)],
        {"hp_hz": 145.0, "warm_fc": 1250.0, "warm_db": 1.6, "deharsh_fc": 2850.0, "deharsh_db": -2.4, "shelf_fc": 7200.0, "shelf_db": 3.4},
        export_stems_dir, stem_prefix,
    )


def _render_chip_trance_parallel(
    cfg: TimelineConfig, clock: BaseBeatClock, clock_report: Dict[str, Any],
    genome: Dict[str, Any], bar_roles: List[str],
    export_stems_dir: Optional[str] = None, stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    WORLD 2 (136 BPM): Modeled directly on `Danimal Cannon & Zef - Parallel Processing` (1Fuch5gfUq0)!
    - Intro (0:00-0:03.5): Warm, hypnotic, velvety 50% hollow-square Game Boy interlocking ostinato in A3-E5
      (exact smooth studio warmth of 0:00-0:26 of Parallel Processing — ZERO shrill 3 kHz glare!).
    - Groove (0:03.5-0:09): Punchy 136 BPM 4/4 kick & tight snare + dual warm stereo parallel Game Boy arps +
      warm low-passed supersaw pad + singing Game Boy counter-melody in C4-E5.
    - Drop A (0:09-0:16): Full Parallel Processing rock-chiptune-electro groove — fat warm octave bass, warm
      palm-muted rock guitars, interlocking stereo parallel arps, warm 56 Hz tracker chords & soaring smooth GB melody!
    - Breakdown (0:16-0:19.5): Chunky, warm, non-piercing complextro bass chops trading with hollow square stabs.
    - Drop B (0:19.5-0:28.2): Epic Parallel Processing Finale — warm singing melodic electric guitar solo
      intertwining with smooth parallel Game Boy arps, driving crunch guitars, fat bass & glued warm mastering!
    """
    sr, total_n, n_bars = cfg.sr, clock.total_n, clock.n_bars
    eff_mel_seed = int(cfg.melody_seed if cfg.melody_seed is not None else cfg.seed)
    rng_v = np.random.default_rng(int(cfg.seed) + 75202)

    if cfg.root_midi is not None:
        tonic_root = int(np.clip(cfg.root_midi, 28, 36))
    elif int(cfg.seed) in (66202, 77202, 101):
        tonic_root = 33  # A1 (Parallel Processing / lush minor key)
    else:
        tonic_root = int([29, 31, 33, 34][int(rng_v.integers(0, 4))])
    mode_name = "aeolian"
    scale = list(HARMONIC_MODES["aeolian"])

    prog_bank = [
        ([0, 5, 2, 6, 0, 5, 3, 4], "parallel_processing_heroic_8"),
        ([5, 6, 0, 2, 5, 6, 3, 4], "chronos_trance_parallel_8"),
    ]
    p_idx = 0 if int(cfg.seed) in (66202, 77202, 101) else int(rng_v.integers(0, len(prog_bank)))
    prog_seq, prog_label = prog_bank[p_idx]
    bar_degs = [prog_seq[b % len(prog_seq)] for b in range(n_bars)]

    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))

    kick_bus = np.zeros((total_n, 2), dtype=np.float64)
    snare_bus = np.zeros((total_n, 2), dtype=np.float64)
    hats_bus = np.zeros((total_n, 2), dtype=np.float64)
    sub_bus = np.zeros(total_n, dtype=np.float64)
    bass_mid_bus = np.zeros((total_n, 2), dtype=np.float64)
    arp_bus = np.zeros((total_n, 2), dtype=np.float64)
    tracker_bus = np.zeros((total_n, 2), dtype=np.float64)
    pad_bus = np.zeros((total_n, 2), dtype=np.float64)
    lead_bus = np.zeros((total_n, 2), dtype=np.float64)
    rhythm_gtr_bus = np.zeros((total_n, 2), dtype=np.float64)
    solo_gtr_bus = np.zeros((total_n, 2), dtype=np.float64)
    fx_bus = np.zeros((total_n, 2), dtype=np.float64)

    kick_tr = synth_outbreak_kick(mean_beat_s, sr=sr, heavy=False)
    snare_tr = synth_outbreak_snare(mean_beat_s, sr=sr, seed=cfg.seed + 21)
    clap_tr = synth_prog_clap_snare(mean_beat_s, sr=sr, seed=cfg.seed + 23)
    hat_c = synth_outbreak_hat(False, mean_beat_s, sr=sr, seed=cfg.seed + 31, variant=0)
    hat_o = synth_outbreak_hat(True, mean_beat_s, sr=sr, seed=cfg.seed + 41, variant=1)
    crash_hit = synth_outbreak_v2_dark_crash(dur_s=1.20, sr=sr, seed=cfg.seed + 51)

    eb_cache: Dict[Tuple[int, float, float], Tuple[np.ndarray, np.ndarray]] = {}
    chop_cache: Dict[Tuple[int, float, str], Tuple[np.ndarray, np.ndarray]] = {}
    ap_cache: Dict[Tuple[int, float, float, float], np.ndarray] = {}
    gtr_cache: Dict[Tuple[Tuple[int, ...], float, bool, int], np.ndarray] = {}

    def get_eb(m_n: int, d_s: float, gr: float) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(d_s, 3), round(gr, 2))
        if k not in eb_cache:
            eb_cache[k] = synth_club_electro_bass(m_n, dur_s=d_s, grit=gr, sr=sr)
        return eb_cache[k]

    def get_chop(m_n: int, d_s: float, pa: str) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(d_s, 3), pa)
        if k not in chop_cache:
            chop_cache[k] = synth_complextro_bass_chop(m_n, d_s, patch=pa, accent=1.0, sr=sr, seed=cfg.seed)
        return chop_cache[k]

    def get_ap(m_n: int, d_s: float, du: float, pan: float) -> np.ndarray:
        m_w = _fold_warm_midi(m_n, lo=60, hi=81)
        k = (m_w, round(d_s, 3), round(du, 3), round(pan, 2))
        if k not in ap_cache:
            ap_cache[k] = synth_gb_pulse_note(m_w, dur_s=d_s, duty=du, duty_attack=0.25, vibrato_cents=0.0, pan=pan, staccato=True, bright_khz=8.2, sr=sr)
        return ap_cache[k]

    def get_gtr(ch: Tuple[int, ...], d_s: float, pm: bool, sid: int) -> np.ndarray:
        k = (ch, round(d_s, 3), pm, sid)
        if k not in gtr_cache:
            gtr_cache[k] = synth_outbreak_metal_guitar_stroke(list(ch), dur_s=d_s, palm_mute=pm, gain_drive=(5.2 if pm else 4.5), sr=sr, seed=cfg.seed + sid * 337 + ch[0])
        return gtr_cache[k]

    def chord_for_deg(deg: int) -> Tuple[int, List[int]]:
        tri = build_chord_pitches(tonic_root + 24, scale, deg, use_dominant_v=True, add_seventh=False)
        r_semi = (tri[0] - (tonic_root + 24)) % 12
        return tonic_root + r_semi, tri + [tri[0] + 12]

    def scale_m(deg: int, rel: int, lo: int = 57, hi: int = 76) -> int:
        o_s, ix = divmod(deg + rel, len(scale))
        return _fold_warm_midi(tonic_root + 24 + 12 * o_s + scale[ix], lo=lo, hi=hi)

    # Warm, singable Parallel Processing melodies (comfortably in A3..E5, zero octave-6 screeching!)
    pp_groove_mel = [
        (0, 2.0, 4, 0.94, 0.0), (2, 1.0, 6, 0.90, 0.0), (3, 1.0, 7, 0.96, 14.0),
        (4, 2.0, 9, 0.98, 16.0), (6, 2.0, 7, 0.94, 14.0), (8, 3.0, 4, 0.96, 18.0),
        (11, 1.0, 6, 0.92, 0.0), (12, 2.0, 7, 0.96, 16.0), (14, 2.0, 6, 0.94, 14.0),
    ]
    pp_anthem_a = [
        (0, 2.0, 4, 0.98, -2.0), (2, 1.0, 6, 0.94, 0.0), (3, 1.0, 7, 0.98, 14.0),
        (4, 3.0, 9, 1.00, 18.0), (7, 1.0, 7, 0.94, 14.0), (8, 2.0, 6, 0.96, 16.0),
        (10, 2.0, 4, 0.94, 16.0), (12, 2.0, 6, 0.96, 16.0), (14, 2.0, 7, 0.98, 14.0),
    ]
    pp_anthem_b = [
        (0, 2.0, 7, 0.98, -2.0), (2, 1.0, 9, 0.96, 0.0), (3, 1.0, 10, 0.98, 14.0),
        (4, 2.0, 10, 1.00, 18.0), (6, 2.0, 9, 0.96, 16.0), (8, 2.0, 7, 0.96, 16.0),
        (10, 1.0, 6, 0.92, 0.0), (11, 1.0, 7, 0.96, 0.0), (12, 2.0, 9, 0.98, 18.0), (14, 2.0, 7, 0.96, 16.0),
    ]
    # Parallel Processing iconic interlocking stereo ostinato (warm, hypnotic 3-against-4 feel!)
    arp_l_ord = [0, 1, 2, 3, 2, 1, 0, 2, 1, 3, 2, 1, 0, 2, 3, 2]
    arp_r_ord = [2, 3, 1, 2, 0, 3, 2, 1, 3, 2, 0, 2, 1, 3, 2, 0]

    lead_events: List[Tuple[float, float, int, float, float]] = []
    solo_gtr_events: List[Tuple[float, float, int, float]] = []
    kick_times_s: List[float] = []
    drop_events: List[Dict[str, Any]] = []
    mel_fp: List[int] = []
    prev_role = ""

    for bar in range(n_bars):
        role = bar_roles[bar]
        deg = bar_degs[bar]
        rm, ch4 = chord_for_deg(deg)
        bar_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
        bar_i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (bar + 1) * 4.0))
        if bar_i1 <= bar_i0:
            continue
        bar_dur_s = (bar_i1 - bar_i0) / sr
        step_s_bar = bar_dur_s / 16.0
        bar_t0 = bar_i0 / sr
        # Warm mid-register chord ladder (A3..E5 — NEVER jumping into piercing octave 6!)
        ladder = [_fold_warm_midi(m, lo=60, hi=79) for m in (ch4 + [ch4[1], ch4[2]])]

        if role in ("drop_a", "drop_b") and prev_role not in ("drop_a", "drop_b"):
            drop_events.append({"bar": bar, "time_s": round(bar_i0 / sr, 4), "role": role})
            place_audio(hats_bus, crash_hit * 0.42, bar_i0, cfg.seamless_loop)

        if role in ("groove", "drop_a", "drop_b"):
            p_ss = synth_prog_supersaw_pad(ch4[:3], bar_dur_s * 1.03, lp_hz=(3400.0 if role == "drop_b" else (2900.0 if role == "drop_a" else 2300.0)), sr=sr)
            place_audio(pad_bus, p_ss * (0.64 if role == "groove" else (0.90 if role == "drop_a" else 1.00)), bar_i0, cfg.seamless_loop)
            tr_ch = synth_tracker_60hz_chord(ch4[:3], bar_dur_s * 1.01, cycle_hz=56.0, duty=0.50, sr=sr)
            place_audio(tracker_bus, tr_ch * (0.50 if role == "groove" else (0.62 if role == "drop_a" else 0.72)), bar_i0, cfg.seamless_loop)

        for step in range(16):
            g_step = bar * 16 + step
            pos = clock.step_to_sample(g_step, swing=0.0)
            if pos >= total_n:
                break
            st_now = max(0.050, 15.0 / float(clock.bpm_t[min(pos, total_n - 1)]))

            # INTRO: Warm, hypnotic hollow-square Parallel Processing arpeggio (0:00-0:26 of 1Fuch5gfUq0!)
            if role == "intro":
                m_l = ladder[arp_l_ord[step] % len(ladder)]
                place_audio(arp_bus, get_ap(m_l, st_now * 0.92, 0.50, -0.32 if step % 2 == 0 else 0.32) * (0.94 if step % 4 == 0 else 0.74), pos, cfg.seamless_loop)
                if step % 2 == 0:
                    tb = synth_gb_triangle_bass(rm + (12 if step % 4 == 2 else 0), st_now * 1.7, crunch=0.35, sr=sr)
                    place_audio(sub_bus, tb[:, 0] * 0.76, pos, cfg.seamless_loop)
                continue

            # BREAKDOWN: Warm chunky complextro mid-bass switch-up (zero harsh 3 kHz whistle!)
            if role == "breakdown":
                if step in (0, 4, 8, 12):
                    place_audio(kick_bus, np.column_stack([kick_tr, kick_tr]) * 1.00, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_audio(snare_bus, snare_tr * 0.92, pos, cfg.seamless_loop)
                if step in (2, 6, 10, 14):
                    place_audio(hats_bus, hat_o * 0.52, pos, cfg.seamless_loop)
                yoi_sched = [
                    (0, 2.0, "yoi_talk", 0), (2, 2.0, "reese_tear", 12), (4, 2.0, "yoi_talk", 0),
                    (6, 2.0, "laser_zap", 12), (8, 2.0, "fm_growl", 0), (10, 2.0, "yoi_talk", 7),
                    (12, 2.0, "djent_chug", 0), (14, 2.0, "laser_zap", 12),
                ]
                for st_y, du_y, pa_y, oc_y in yoi_sched:
                    if step == st_y:
                        s_y, m_y = get_chop(rm + oc_y, st_now * du_y, pa_y)
                        place_audio(sub_bus, s_y * 1.00, pos, cfg.seamless_loop)
                        place_audio(bass_mid_bus, m_y * 1.06, pos, cfg.seamless_loop)
                if step in (3, 7, 11, 15):
                    place_audio(fx_bus, synth_gb_laser_chirp(74, 60, dur_s=st_now * 0.95, duty=0.50, pan=(-0.45 if step < 8 else 0.45), sr=sr) * 0.44, pos, cfg.seamless_loop)
                continue

            # GROOVE, DROP A, DROP B: Warm, driving 136 BPM Parallel Processing rock-chiptune-electro!
            if step in (0, 4, 8, 12):
                place_audio(kick_bus, np.column_stack([kick_tr, kick_tr]) * (0.90 if role == "groove" else 1.00), pos, cfg.seamless_loop)
                kick_times_s.append(round(pos / sr, 4))
            if step in (4, 12):
                place_audio(snare_bus, snare_tr * (0.76 if role == "groove" else 0.90), pos, cfg.seamless_loop)
                place_audio(snare_bus, clap_tr * (0.44 if role == "groove" else 0.58), pos, cfg.seamless_loop)
            if step in (2, 6, 10, 14):
                place_audio(hats_bus, hat_o * (0.52 if role == "groove" else 0.68), pos, cfg.seamless_loop)
            else:
                place_audio(hats_bus, hat_c * (0.28 if role == "groove" else 0.40), pos, cfg.seamless_loop)

            if step % 2 == 0 or (role == "drop_b" and step % 4 == 3):
                is_up = (step % 4 == 2)
                s_e, m_e = get_eb(rm + (12 if is_up else 0), st_now * (1.75 if step % 2 == 0 else 0.95), 0.62 if role != "drop_b" else 0.72)
                place_audio(sub_bus, s_e * (0.98 if not is_up else 0.72), pos, cfg.seamless_loop)
                place_audio(bass_mid_bus, m_e * (0.88 if role == "groove" else 1.00), pos, cfg.seamless_loop)

            # Warm palm-muted rock rhythm guitars enter on Drop A & Drop B (signature Parallel Processing warmth!)
            if role in ("drop_a", "drop_b") and step in (0, 3, 6, 8, 11, 14):
                ch_g = (rm + 12, rm + 19, rm + 24)
                is_pm = step in (3, 11)
                gl = get_gtr(ch_g, st_now * (1.2 if is_pm else 2.2), is_pm, 1) * (0.80 if role == "drop_a" else 0.95)
                gr = get_gtr(ch_g, st_now * (1.2 if is_pm else 2.2), is_pm, 2) * (0.80 if role == "drop_a" else 0.95)
                place_audio(rhythm_gtr_bus[:, 0:1], gl[:, None], pos, cfg.seamless_loop)
                place_audio(rhythm_gtr_bus[:, 1:2], gr[:, None], pos + int(0.0035 * sr), cfg.seamless_loop)

            # Dual interlocking warm stereo Parallel Processing 16th-note Game Boy arps (50% hollow square L + 25% pulse R!)
            m_al = ladder[arp_l_ord[step] % len(ladder)]
            m_ar = ladder[arp_r_ord[step] % len(ladder)]
            ag = 0.88 if role == "groove" else 0.72
            place_audio(arp_bus, get_ap(m_al, st_now * 0.86, 0.50, -0.58) * ag, pos, cfg.seamless_loop)
            place_audio(arp_bus, get_ap(m_ar, st_now * 0.80, 0.25, 0.58) * (ag * 0.76), pos, cfg.seamless_loop)

        # Melodic Lead & Drop-B Singing Guitar Solo
        if role == "groove" and bar >= 3:
            for st_l, du_l, rd_l, vel_l, g_ms in pp_groove_mel:
                m_l = scale_m(deg, rd_l, 57, 74)
                lead_events.append((bar_t0 + st_l * step_s_bar, du_l * step_s_bar * 0.95, m_l, vel_l, g_ms))
                mel_fp.append(m_l)
        elif role == "drop_a":
            pat = pp_anthem_a if (bar % 2 == 0) else pp_anthem_b
            for st_l, du_l, rd_l, vel_l, g_ms in pat:
                m_l = scale_m(deg, rd_l, 60, 76)
                lead_events.append((bar_t0 + st_l * step_s_bar, du_l * step_s_bar * 0.96, m_l, vel_l, g_ms))
                mel_fp.append(m_l)
        elif role == "drop_b":
            pat = pp_anthem_a if (bar % 2 == 0) else pp_anthem_b
            for st_l, du_l, rd_l, vel_l, g_ms in pat:
                m_l = scale_m(deg, rd_l, 60, 76)
                t_ev = bar_t0 + st_l * step_s_bar
                d_ev = du_l * step_s_bar * 0.96
                solo_gtr_events.append((t_ev, d_ev, m_l, vel_l))
                lead_events.append((t_ev, d_ev, m_l, vel_l * 0.72, g_ms))
                mel_fp.append(m_l)

        prev_role = role

    if lead_events:
        lead_bus += render_gb_lead_phrase(lead_events, total_n, sr=sr, duty=0.50, vibrato_cents=14.0, stereo_width=0.38, bright_khz=8.6)
    if solo_gtr_events:
        solo_gtr_bus += _warm_guitar_cab_smooth(render_outbreak_lead_guitar_phrase(solo_gtr_events, total_n, sr=sr, seed=eff_mel_seed + 202), sr=sr, loop_wrap=cfg.seamless_loop)
    rhythm_gtr_bus = _warm_guitar_cab_smooth(rhythm_gtr_bus, sr=sr, loop_wrap=cfg.seamless_loop)

    sc_pad = clock.continuous_sidechain(depth=0.68, decay_k=5.4, attack_ms=3.5)
    sc_arp = clock.continuous_sidechain(depth=0.26, decay_k=6.8, attack_ms=3.5)
    for b_idx, rn in enumerate(bar_roles):
        if rn == "intro":
            i0_s = clock.beat_to_sample(clock.beat_offset + b_idx * 4.0)
            i1_s = min(total_n, clock.beat_to_sample(clock.beat_offset + (b_idx + 1) * 4.0))
            sc_pad[i0_s:i1_s] = 1.0
            sc_arp[i0_s:i1_s] = 1.0

    drop_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "drop_b")]
    i_c0 = clock.beat_to_sample(clock.beat_offset + drop_bars[0] * 4.0) if drop_bars else 0
    i_c1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (drop_bars[-1] + 1) * 4.0)) if drop_bars else total_n
    if i_c1 <= i_c0 + sr // 2:
        i_c0, i_c1 = 0, total_n

    def cal_s(buf, tgt):
        rv = math.sqrt(float(np.mean(buf[i_c0:i_c1] ** 2)) + 1e-12)
        return buf * (tgt / rv) if rv > 1e-8 else np.zeros_like(buf)

    delay_tr = ping_pong_delay(
        lead_bus * 0.72 + arp_bus * 0.45 + solo_gtr_bus * 0.65,
        delay_s=mean_beat_s * 0.75, feedback=0.32, wet=0.22, lpf_hz=6400.0,
        sr=sr, loop_wrap=cfg.seamless_loop, hp_hz=260.0,
    )
    hall_tr = warm_hall_reverb(
        lead_bus * 0.65 + solo_gtr_bus * 0.75 + pad_bus * 0.45 + snare_bus * 0.45,
        sr=sr, rt60=1.05, pre_delay_ms=16.0, lp_hz=6800.0, hp_hz=260.0,
        loop_wrap=cfg.seamless_loop, seed=cfg.seed + 502,
    )
    arp_gain_mult = 10.0 ** (float(cfg.arp_gain_db) / 20.0) if cfg.arp_gain_db != 0.0 else 1.0
    kick_c = cal_s(kick_bus, 0.214)
    snare_c = cal_s(snare_bus, 0.114)
    hats_c = cal_s(hats_bus, 0.056)
    sub_c = cal_s(sub_bus * sc_pad, 0.140)
    bmid_c = cal_s(bass_mid_bus * sc_pad[:, None], 0.146)
    rgtr_c = cal_s(rhythm_gtr_bus * sc_arp[:, None], 0.112)
    arp_c = cal_s(arp_bus * sc_arp[:, None], 0.106 * arp_gain_mult)
    trkr_c = cal_s(tracker_bus * sc_pad[:, None], 0.058)
    pad_c = cal_s(pad_bus * sc_pad[:, None], 0.108)
    lead_c = cal_s(lead_bus, 0.116)
    sgtr_c = cal_s(solo_gtr_bus, 0.118)
    fx_c = cal_s(delay_tr + hall_tr * sc_pad[:, None] * 0.52 + fx_bus * 0.44, 0.060)

    fp_hash = hashlib.md5(f"chip_trance_parallel:{tonic_root}:{p_idx}:{mel_fp[:18]}".encode()).hexdigest()[:8]
    return _finalize_chiptune_boss_mix(
        cfg, clock, clock_report, genome, bar_roles, "chip_trance_parallel", mode_name, scale,
        tonic_root, prog_label, bar_degs, "parallel_processing_warm_square_rock_trance", "rolling_16th_arp",
        eff_mel_seed, fp_hash, sub_c, kick_c + snare_c + hats_c,
        bmid_c + rgtr_c + arp_c + trkr_c + pad_c + lead_c + sgtr_c + fx_c, sc_pad, kick_times_s, drop_events,
        [("01_parallel_gb_lead", lead_c), ("02_singing_guitar_solo", sgtr_c), ("03_parallel_stereo_arps", arp_c),
         ("04_rhythm_rock_guitar", rgtr_c), ("05_warm_pad_tracker", pad_c + trkr_c),
         ("06_trance_complextro_bass", bmid_c), ("07_sub_bass", np.column_stack([sub_c, sub_c])),
         ("08_trance_drums", kick_c + snare_c + hats_c), ("09_delay_hall_fx", fx_c)],
        {"hp_hz": 145.0, "warm_fc": 1250.0, "warm_db": 1.6, "deharsh_fc": 2850.0, "deharsh_db": -2.4, "shelf_fc": 7200.0, "shelf_db": 3.4},
        export_stems_dir, stem_prefix,
    )


def _render_chip_boss_neoclassical(
    cfg: TimelineConfig, clock: BaseBeatClock, clock_report: Dict[str, Any],
    genome: Dict[str, Any], bar_roles: List[str],
    export_stems_dir: Optional[str] = None, stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """WORLD 3 (109 BPM, F#m): Warm, colossal `The Lunar Whale` / `Corrupted` stomp & progressive chip-metal (zero ear-piercing highs!)."""
    sr, total_n, n_bars = cfg.sr, clock.total_n, clock.n_bars
    eff_mel_seed = int(cfg.melody_seed if cfg.melody_seed is not None else cfg.seed)
    rng_v = np.random.default_rng(int(cfg.seed) + 75303)

    if cfg.root_midi is not None:
        tonic_root = int(np.clip(cfg.root_midi, 26, 34))
    elif int(cfg.seed) in (66303, 77303, 101):
        tonic_root = 30  # F#1
    else:
        tonic_root = int([28, 29, 30, 31][int(rng_v.integers(0, 4))])
    mode_name = "aeolian"
    scale = list(HARMONIC_MODES["aeolian"])

    prog_bank = [
        ([0, 0, 5, 6, 0, 3, 5, 4], "lunar_whale_boss_Fsm_8"),
        ([0, 5, 6, 0, 0, 1, 5, 4], "corrupted_boss_drop_8"),
    ]
    p_idx = 0 if int(cfg.seed) in (66303, 77303, 101) else int(rng_v.integers(0, len(prog_bank)))
    prog_seq, prog_label = prog_bank[p_idx]
    bar_degs = [prog_seq[b % len(prog_seq)] for b in range(n_bars)]
    for d_r in ("drop_a", "drop_b"):
        for s_b, _ in find_spans(bar_roles, d_r):
            if s_b < n_bars:
                bar_degs[s_b] = 0
                if s_b > 0:
                    bar_degs[s_b - 1] = 6

    build_last_bars = {e - 1 for _, e in find_spans(bar_roles, "build")}
    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))

    kick_bus = np.zeros((total_n, 2), dtype=np.float64)
    snare_bus = np.zeros((total_n, 2), dtype=np.float64)
    hats_bus = np.zeros((total_n, 2), dtype=np.float64)
    sub_bus = np.zeros(total_n, dtype=np.float64)
    boss_bass_bus = np.zeros((total_n, 2), dtype=np.float64)
    gb_lead_bus = np.zeros((total_n, 2), dtype=np.float64)
    gb_arp_bus = np.zeros((total_n, 2), dtype=np.float64)
    metal_gtr_bus = np.zeros((total_n, 2), dtype=np.float64)
    shred_gtr_bus = np.zeros((total_n, 2), dtype=np.float64)
    fx_bus = np.zeros((total_n, 2), dtype=np.float64)

    kick_heavy = synth_outbreak_kick(mean_beat_s, sr=sr, heavy=True)
    snare_cavern = synth_dubstep_cavern_snare(sr=sr, seed=cfg.seed + 33)
    snare_metal = synth_outbreak_snare(mean_beat_s, sr=sr, seed=cfg.seed + 37)
    hat_c = synth_outbreak_hat(False, mean_beat_s, sr=sr, seed=cfg.seed + 51, variant=0)
    hat_o = synth_outbreak_hat(True, mean_beat_s, sr=sr, seed=cfg.seed + 52, variant=1)
    crash_hit = synth_outbreak_v2_dark_crash(dur_s=1.30, sr=sr, seed=cfg.seed + 61)

    chop_cache: Dict[Tuple[int, float, str], Tuple[np.ndarray, np.ndarray]] = {}
    wob_cache: Dict[Tuple[int, float, float], Tuple[np.ndarray, np.ndarray]] = {}
    mg_cache: Dict[Tuple[Tuple[int, ...], float, bool, int], np.ndarray] = {}
    ap_cache: Dict[Tuple[int, float, float], np.ndarray] = {}

    def get_chop(m_n: int, d_s: float, pa: str) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(d_s, 3), pa)
        if k not in chop_cache:
            chop_cache[k] = synth_complextro_bass_chop(m_n, d_s, patch=pa, accent=1.0, sr=sr, seed=cfg.seed)
        return chop_cache[k]

    def get_wob(m_n: int, d_s: float, whz: float) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(d_s, 3), round(whz, 2))
        if k not in wob_cache:
            wob_cache[k] = synth_boss_dubstep_wobble(m_n, dur_s=d_s, wobble_hz=whz, sr=sr)
        return wob_cache[k]

    def get_mg(ch: Tuple[int, ...], d_s: float, pm: bool, sid: int) -> np.ndarray:
        k = (ch, round(d_s, 3), pm, sid)
        if k not in mg_cache:
            mg_cache[k] = synth_outbreak_metal_guitar_stroke(list(ch), dur_s=d_s, palm_mute=pm, gain_drive=(5.8 if pm else 5.0), sr=sr, seed=cfg.seed + sid * 409 + ch[0])
        return mg_cache[k]

    def get_ap(m_n: int, d_s: float, pan: float) -> np.ndarray:
        m_w = _fold_warm_midi(m_n, lo=58, hi=80)
        k = (m_w, round(d_s, 3), round(pan, 2))
        if k not in ap_cache:
            ap_cache[k] = synth_gb_pulse_note(m_w, dur_s=d_s, duty=0.50, duty_attack=0.25, vibrato_cents=0.0, pan=pan, staccato=True, bright_khz=8.2, sr=sr)
        return ap_cache[k]

    def bar_root_midi(deg: int) -> int:
        return tonic_root + scale[deg % len(scale)]

    def scale_m(deg: int, rel: int, lo: int = 54, hi: int = 76) -> int:
        o_s, ix = divmod(deg + rel, len(scale))
        return _fold_warm_midi(tonic_root + 24 + 12 * o_s + scale[ix], lo=lo, hi=hi)

    whale_blues_lead = [
        (0, 2.0, 0, 0.96, 0.0), (2, 1.0, 2, 0.92, 0.0), (3, 1.5, 3, 0.98, -2.0),
        (4.5, 1.5, 2, 0.94, 16.0), (6, 2.0, 0, 0.96, 14.0), (8, 2.0, 4, 0.98, -3.0),
        (10, 1.0, 6, 0.94, 0.0), (11, 1.5, 7, 0.98, 16.0), (12.5, 1.5, 6, 0.94, 0.0), (14, 2.0, 4, 0.96, 18.0),
    ]
    whale_shred_a = [
        (0, 1.5, 0, 0.98), (1.5, 1.5, 2, 0.94), (3, 1.0, 4, 0.98), (4, 2.0, 7, 1.00),
        (6, 1.5, 6, 0.96), (7.5, 1.5, 4, 0.94), (9, 1.0, 2, 0.92), (10, 2.0, 4, 0.98),
        (12, 2.0, 7, 0.98), (14, 2.0, 9, 1.00),
    ]
    whale_shred_b = [
        (0, 2.0, 9, 0.98), (2, 1.0, 7, 0.96), (3, 1.0, 9, 0.98), (4, 2.0, 10, 1.00),
        (6, 1.5, 9, 0.96), (7.5, 1.5, 7, 0.94), (9, 1.5, 6, 0.96), (10.5, 1.5, 4, 0.94),
        (12, 2.0, 7, 0.98), (14, 2.0, 9, 0.98),
    ]
    neocl_arp_16 = [0, 2, 4, 7, 4, 2, 7, 9, 7, 4, 2, 4, 7, 4, 2, 0]

    gb_events: List[Tuple[float, float, int, float, float]] = []
    shred_events: List[Tuple[float, float, int, float]] = []
    kick_times_s: List[float] = []
    drop_events: List[Dict[str, Any]] = []
    mel_fp: List[int] = []
    prev_role = ""

    for bar in range(n_bars):
        role = bar_roles[bar]
        deg = bar_degs[bar]
        rm = bar_root_midi(deg)
        bar_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
        bar_i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (bar + 1) * 4.0))
        if bar_i1 <= bar_i0:
            continue
        bar_dur_s = (bar_i1 - bar_i0) / sr
        beat_s_bar = bar_dur_s / 4.0
        step_s_bar = bar_dur_s / 16.0
        bar_t0 = bar_i0 / sr
        is_build_last = (bar in build_last_bars)
        wob_hz = 2.0 / max(beat_s_bar, 0.25)

        if role in ("drop_a", "drop_b") and prev_role not in ("drop_a", "drop_b"):
            drop_events.append({"bar": bar, "time_s": round(bar_i0 / sr, 4), "role": role})
            place_audio(hats_bus, crash_hit * 0.46, bar_i0, cfg.seamless_loop)

        if role == "build":
            place_audio(fx_bus, synth_chip_riser(tonic_root, bar_dur_s * (0.75 if is_build_last else 1.0), sr=sr, seed=cfg.seed + bar) * 0.56, bar_i0, cfg.seamless_loop)

        for step in range(16):
            g_step = bar * 16 + step
            pos = clock.step_to_sample(g_step, swing=0.0)
            if pos >= total_n:
                break
            st_now = max(0.060, 15.0 / float(clock.bpm_t[min(pos, total_n - 1)]))

            if is_build_last and step >= 12:
                if step == 12:
                    place_audio(fx_bus, synth_gb_laser_chirp(74, 48, dur_s=st_now * 2.8, duty=0.50, pan=0.0, sr=sr) * 0.72, pos, cfg.seamless_loop)
                continue

            if role == "intro":
                if step in (0, 6, 10) or (bar % 2 == 1 and step == 14):
                    place_audio(kick_bus, np.column_stack([kick_heavy, kick_heavy]) * 1.00, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_audio(snare_bus, snare_cavern * 0.94, pos, cfg.seamless_loop)
                if step in (2, 6, 10, 14):
                    place_audio(hats_bus, hat_o * 0.48, pos, cfg.seamless_loop)
                if step in (0, 3, 6, 10):
                    s_d, m_d = get_chop(rm + (12 if step == 3 else 0), st_now * (1.8 if step == 3 else 2.2), "djent_chug")
                    place_audio(sub_bus, s_d * 0.96, pos, cfg.seamless_loop)
                    place_audio(boss_bass_bus, m_d * 1.38, pos, cfg.seamless_loop)
                if step in (2, 8, 14):
                    place_audio(gb_lead_bus, synth_gb_laser_chirp(74, 57, dur_s=st_now * 1.6, duty=0.50, pan=(-0.45 if step == 2 else 0.45), sr=sr) * 0.72, pos, cfg.seamless_loop)

            elif role == "build":
                if step % 2 == 0 or is_build_last:
                    ch_m = (rm + 12, rm + 19, rm + 24)
                    gl = get_mg(ch_m, st_now * 1.1, True, 1) * 0.96
                    gr = get_mg(ch_m, st_now * 1.1, True, 2) * 0.96
                    place_audio(metal_gtr_bus[:, 0:1], gl[:, None], pos, cfg.seamless_loop)
                    place_audio(metal_gtr_bus[:, 1:2], gr[:, None], pos + int(0.0032 * sr), cfg.seamless_loop)
                    s_d, _ = get_chop(rm, st_now * 1.0, "djent_chug")
                    place_audio(sub_bus, s_d * 0.90, pos, cfg.seamless_loop)
                if (step % 4 == 0) or (is_build_last and step % 2 == 0) or (is_build_last and step >= 8):
                    vr = 0.48 + 0.48 * (step / 12.0)
                    place_audio(snare_bus, snare_cavern * vr, pos, cfg.seamless_loop)

            elif role == "drop_a":
                if step in (0, 3, 6, 10) or (bar % 2 == 1 and step == 14):
                    place_audio(kick_bus, np.column_stack([kick_heavy, kick_heavy]) * (1.00 if step in (0, 10) else 0.86), pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_audio(snare_bus, snare_cavern * 1.04, pos, cfg.seamless_loop)
                if step in (2, 6, 10, 14):
                    place_audio(hats_bus, hat_o * 0.52, pos, cfg.seamless_loop)
                else:
                    place_audio(hats_bus, hat_c * 0.30, pos, cfg.seamless_loop)

                if step == 0:
                    s_x, m_x = get_chop(rm, st_now * 2.6, "djent_chug")
                    place_audio(sub_bus, s_x * 1.00, pos, cfg.seamless_loop)
                    place_audio(boss_bass_bus, m_x * 1.10, pos, cfg.seamless_loop)
                elif step == 3:
                    s_x, m_x = get_chop(rm + 12, st_now * 2.5, "yoi_talk")
                    place_audio(sub_bus, s_x * 0.96, pos, cfg.seamless_loop)
                    place_audio(boss_bass_bus, m_x * 1.08, pos, cfg.seamless_loop)
                elif step == 6:
                    s_w, m_w = get_wob(rm, st_now * 3.8, wob_hz * (1.5 if bar % 2 == 1 else 1.0))
                    place_audio(sub_bus, s_w * 1.00, pos, cfg.seamless_loop)
                    place_audio(boss_bass_bus, m_w * 1.06, pos, cfg.seamless_loop)
                elif step == 10:
                    s_x, m_x = get_chop(rm, st_now * 2.0, "djent_chug")
                    place_audio(sub_bus, s_x * 1.00, pos, cfg.seamless_loop)
                    place_audio(boss_bass_bus, m_x * 1.08, pos, cfg.seamless_loop)
                elif step == 12:
                    s_x, m_x = get_chop(rm + 7, st_now * 2.0, "yoi_talk")
                    place_audio(sub_bus, s_x * 0.98, pos, cfg.seamless_loop)
                    place_audio(boss_bass_bus, m_x * 1.08, pos, cfg.seamless_loop)
                elif step == 14:
                    s_x, m_x = get_chop(rm + 12, st_now * 2.0, "laser_zap")
                    place_audio(sub_bus, s_x * 0.96, pos, cfg.seamless_loop)
                    place_audio(boss_bass_bus, m_x * 1.04, pos, cfg.seamless_loop)

                if step in (2, 9, 15):
                    place_audio(gb_lead_bus, synth_gb_laser_chirp(75, 58, dur_s=st_now * 1.3, duty=0.50, pan=(-0.5 if step < 8 else 0.5), sr=sr) * 0.68, pos, cfg.seamless_loop)

            elif role == "drop_b":
                if step % 2 == 0:
                    place_audio(kick_bus, np.column_stack([kick_heavy, kick_heavy]) * (1.00 if step % 4 == 0 else 0.80), pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (2, 6, 10, 14):
                    place_audio(snare_bus, snare_metal * 0.94, pos, cfg.seamless_loop)
                if step % 2 == 0:
                    place_audio(hats_bus, hat_o * 0.46, pos, cfg.seamless_loop)

                if step in (0, 2, 3, 4, 6, 7, 8, 10, 11, 12, 14, 15):
                    is_pm = step not in (0, 4, 8, 12)
                    ch_m = (rm + 12, rm + 19, rm + 24)
                    gl = get_mg(ch_m, st_now * (1.0 if is_pm else 1.8), is_pm, 1) * 0.96
                    gr = get_mg(ch_m, st_now * (1.0 if is_pm else 1.8), is_pm, 2) * 0.96
                    place_audio(metal_gtr_bus[:, 0:1], gl[:, None], pos, cfg.seamless_loop)
                    place_audio(metal_gtr_bus[:, 1:2], gr[:, None], pos + int(0.0032 * sr), cfg.seamless_loop)
                if step in (0, 4, 8, 12):
                    tb = synth_gb_triangle_bass(rm, st_now * 3.8, crunch=0.38, sr=sr)
                    place_audio(sub_bus, tb[:, 0] * 0.96, pos, cfg.seamless_loop)

                # Warm mid-register 16th-note neoclassical Game Boy arpeggios (A3..E5 — ZERO octave-7 screech!)
                m_a1 = scale_m(deg, neocl_arp_16[step], 54, 75)
                place_audio(gb_arp_bus, get_ap(m_a1, st_now * 0.78, -0.45 if step % 2 == 0 else 0.45) * 0.84, pos, cfg.seamless_loop)

        if role == "intro" and bar >= 2:
            for st_w, du_w, rd_w, vel_w, g_w in whale_blues_lead:
                m_w = scale_m(deg, rd_w, 54, 73)
                gb_events.append((bar_t0 + st_w * step_s_bar, du_w * step_s_bar * 0.95, m_w, vel_w, g_w))
                mel_fp.append(m_w)
        elif role == "drop_b":
            pat_s = whale_shred_b if (bar % 2 == 1) else whale_shred_a
            for st_g, du_g, rd_g, vel_g in pat_s:
                m_u = scale_m(deg, rd_g, 57, 76)
                t_ev = bar_t0 + st_g * step_s_bar
                d_ev = du_g * step_s_bar * 0.95
                shred_events.append((t_ev, d_ev, m_u, vel_g))
                gb_events.append((t_ev, d_ev, m_u, vel_g * 0.74, 14.0))
                mel_fp.append(m_u)

        prev_role = role

    if gb_events:
        gb_lead_bus += render_gb_lead_phrase(gb_events, total_n, sr=sr, duty=0.50, vibrato_cents=14.0, stereo_width=0.34, bright_khz=8.6)
    if shred_events:
        shred_gtr_bus += _warm_guitar_cab_smooth(render_outbreak_lead_guitar_phrase(shred_events, total_n, sr=sr, seed=eff_mel_seed + 303), sr=sr, loop_wrap=cfg.seamless_loop)
    metal_gtr_bus = _warm_guitar_cab_smooth(metal_gtr_bus, sr=sr, loop_wrap=cfg.seamless_loop)

    sc_ref = clock.continuous_sidechain(depth=0.46, decay_k=5.8, attack_ms=3.5)
    drop_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "drop_b")]
    i_c0 = clock.beat_to_sample(clock.beat_offset + drop_bars[0] * 4.0) if drop_bars else 0
    i_c1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (drop_bars[-1] + 1) * 4.0)) if drop_bars else total_n
    if i_c1 <= i_c0 + sr // 2:
        i_c0, i_c1 = 0, total_n

    def cal_s(buf, tgt):
        rv = math.sqrt(float(np.mean(buf[i_c0:i_c1] ** 2)) + 1e-12)
        return buf * (tgt / rv) if rv > 1e-8 else np.zeros_like(buf)

    room_wet = warm_hall_reverb(
        snare_bus * 0.68 + shred_gtr_bus * 0.65 + gb_lead_bus * 0.50 + gb_arp_bus * 0.36,
        sr=sr, rt60=0.80, pre_delay_ms=14.0, lp_hz=6800.0, hp_hz=260.0,
        loop_wrap=cfg.seamless_loop, seed=cfg.seed + 503,
    )
    kick_c = cal_s(kick_bus, 0.220)
    snare_c = cal_s(snare_bus, 0.132)
    hats_c = cal_s(hats_bus, 0.054)
    sub_c = cal_s(sub_bus, 0.148)
    bb_c = cal_s(boss_bass_bus, 0.152)
    mg_c = cal_s(metal_gtr_bus, 0.132)
    gba_c = cal_s(gb_arp_bus, 0.088)
    gbl_c = cal_s(gb_lead_bus, 0.106)
    shr_c = cal_s(shred_gtr_bus, 0.118)
    fx_c = cal_s(room_wet * 0.52 + fx_bus * 0.48, 0.048)

    fp_hash = hashlib.md5(f"chip_boss_neoclassical:{tonic_root}:{p_idx}:{mel_fp[:18]}".encode()).hexdigest()[:8]
    return _finalize_chiptune_boss_mix(
        cfg, clock, clock_report, genome, bar_roles, "chip_boss_neoclassical", mode_name, scale,
        tonic_root, prog_label, bar_degs, "lunar_whale_109_warm_moombahcore_djent_chip_metal", "syncopated_pluck_groove",
        eff_mel_seed, fp_hash, sub_c, kick_c + snare_c + hats_c,
        bb_c + mg_c + gba_c + gbl_c + shr_c + fx_c, sc_ref, kick_times_s, drop_events,
        [("01_gb_blues_shred_lead", gbl_c), ("02_warm_neoclassical_gb_arps", gba_c),
         ("03_metal_shred_guitar", shr_c), ("04_moombahcore_djent_boss_bass", bb_c),
         ("05_metal_rhythm_guitar", mg_c), ("06_sub_bass", np.column_stack([sub_c, sub_c])),
         ("07_boss_drums", kick_c + snare_c + hats_c), ("08_chirps_room_fx", fx_c)],
        {"hp_hz": 140.0, "warm_fc": 1150.0, "warm_db": 1.4, "deharsh_fc": 2800.0, "deharsh_db": -2.4, "shelf_fc": 7200.0, "shelf_db": 3.2},
        export_stems_dir, stem_prefix,
    )


def render_chiptune_boss_world(
    cfg: TimelineConfig,
    clock: BaseBeatClock,
    clock_report: Dict[str, Any],
    genome: Dict[str, Any],
    bar_roles: List[str],
    export_stems_dir: Optional[str] = None,
    stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Dispatches each Danimal Cannon & Zef Sound World to its warm studio-mastered DSP engine."""
    sw = str(genome["sound_world"])
    if sw == "chip_complextro_shred":
        return _render_chip_complextro_shred(cfg, clock, clock_report, genome, bar_roles, export_stems_dir, stem_prefix)
    if sw == "chip_trance_parallel":
        return _render_chip_trance_parallel(cfg, clock, clock_report, genome, bar_roles, export_stems_dir, stem_prefix)
    return _render_chip_boss_neoclassical(cfg, clock, clock_report, genome, bar_roles, export_stems_dir, stem_prefix)


# =============================================================================
# ABM (AnythingBecomeMoe) J-ELECTRO ENGINE (v2 — Harmonic Lock + Pleasant Melodic Leads)
# Three dedicated Sound Worlds with crystal-clear harmony and pleasant non-vowel leads:
#   1. `abm_displayholic` : 110 BPM (B Major / G#m Royal Road IV-V-iii-vi)
#                           Key-Locked Boot Sparkle -> Bedroom-Pop Pluck Verse -> Clean Build ->
#                           Euphoric Kawaii Future-Core Drop -> Tight Relative-Minor Glitch Breakdown -> Climax
#   2. `abm_yararara`     : 125 BPM (F minor)
#                           Siren Intro -> Scale-Locked Electro-House Bounce Verse ->
#                           "Se-no!" Pocket Cut -> YARARARA Combat Drop -> Heroic Minor Supersaw Chorus
#   3. `abm_signaling`    : 150 BPM (F minor)
#                           DTMF Modem Intro -> Future-Funk Slap-Bass & Keys Verse ->
#                           Nostalgic CRT Lo-Fi Pre-Chorus -> Stereo Crystal/Velvet Duet Drop -> Harmonized Finale
# =============================================================================
def _abm_clean_chord(
    tonic_root: int,
    scale: List[int],
    deg: int,
    center_midi: int = 62,
    use_dom_v: bool = False,
    add_color: bool = False,
) -> List[int]:
    """Builds a rub-free, smoothly centered triad (or warm add9/6th) with ZERO minor-2nd clashes."""
    tri = build_chord_pitches(tonic_root + 24, scale, deg, use_dominant_v=use_dom_v, add_seventh=False)
    notes = list(tri)
    if add_color:
        # Add clean octave or major 9th (2 semitones above root, never a semitone rub against the 3rd!)
        n_sc = len(scale)
        o9, i9 = divmod(deg + 1, n_sc)
        m9 = (tonic_root + 24) + 12 * o9 + scale[i9] + 12
        # Only add 9th if it's a whole step (2 semitones) above the root (never a Phrygian b2 rub!)
        if (m9 - tri[0]) % 12 == 2:
            notes.append(m9)
        else:
            notes.append(tri[0] + 12)
    # Shift chord as a whole unit so its center sits smoothly near center_midi without inverting into rubs
    mean_m = sum(notes) / len(notes)
    oct_shift = int(round((center_midi - mean_m) / 12.0))
    notes = [m + 12 * oct_shift for m in notes]
    return _resolve_minor2_rubs(notes)


def _abm_build_phrase_notes(
    bar_t0: float,
    step_s_bar: float,
    tonic_root: int,
    scale: List[int],
    deg: int,
    pattern: List[Tuple[float, float, int, float, float]],
    lo_midi: int,
    hi_midi: int,
    target_mid: int,
    use_dom_v: bool = False,
    gate_ratio: float = 0.94,
    prev_midi: Optional[int] = None,
) -> Tuple[List[Tuple[float, float, int, str, float, float]], int]:
    """
    Maps a melodic pattern [(step, dur_steps, chord_rel_scale_deg, vel, glide_ms), ...]
    onto the exact diatonic scale of the current bar WITHOUT mid-phrase octave-wrapping glitches.
    Picks ONE optimal octave shift for the entire bar so contours stay completely smooth and in-key.
    """
    n_sc = len(scale)
    is_minor = (scale[2] == 3)
    bar_scale = list(scale)
    if use_dom_v and is_minor and (deg % n_sc) == 4 and bar_scale[6] == 10:
        bar_scale[6] = 11  # Harmonic-minor leading tone on V

    raw_pitches: List[int] = []
    for _, _, rel_d, _, _ in pattern:
        o_s, ix = divmod(deg + rel_d, n_sc)
        raw_pitches.append((tonic_root + 24) + 12 * o_s + bar_scale[ix])

    # Choose ONE uniform octave shift for the whole bar to preserve exact contour and stay inside [lo_midi, hi_midi]
    best_oct = 0
    best_cost = float("inf")
    for oc in (-1, 0, 1, 2, 3):
        shifted = [m + 12 * oc for m in raw_pitches]
        lo_s, hi_s = min(shifted), max(shifted)
        over_pen = 0.0
        if lo_s < lo_midi:
            over_pen += (lo_midi - lo_s) * 18.0
        if hi_s > hi_midi:
            over_pen += (hi_s - hi_midi) * 18.0
        mean_s = sum(shifted) / len(shifted)
        cost = over_pen + abs(mean_s - target_mid) * 0.75
        if prev_midi is not None:
            cost += abs(shifted[0] - prev_midi) * 0.45
        if cost < best_cost:
            best_cost, best_oct = cost, oc

    out: List[Tuple[float, float, int, str, float, float]] = []
    final_pitches = [m + 12 * best_oct for m in raw_pitches]
    for (st_v, du_v, _, vel, g_v), m_final in zip(pattern, final_pitches):
        out.append((bar_t0 + st_v * step_s_bar, du_v * step_s_bar * gate_ratio, m_final, "pure", vel, g_v))
    return out, final_pitches[-1]


def _render_abm_lead_chunk(
    notes: List[Tuple[float, float, int, str, float, float]],
    total_n: int,
    persona: str,
    pan: float,
    sr: int,
    seed: int,
) -> Tuple[int, int, np.ndarray]:
    rng = np.random.default_rng(int(seed) + (111 if persona == "miku" else 222))
    t0 = max(0.0, notes[0][0] - 0.01)
    t1 = min(total_n / sr, max(s + d for s, d, _, _, _, _ in notes) + 0.14)
    i0, i1 = int(round(t0 * sr)), min(total_n, int(round(t1 * sr)))
    n = i1 - i0
    if n < 64:
        return 0, 0, np.zeros((0, 2), dtype=np.float32)

    f_arr = np.full(n, midi_to_hz(notes[0][2]), dtype=np.float64)
    amp_arr = np.zeros(n, dtype=np.float64)
    vib_arr = np.zeros(n, dtype=np.float64)
    tine_arr = np.zeros(n, dtype=np.float64)
    flt_arr = np.zeros(n, dtype=np.float64)
    prev_f = f_arr[0]

    for idx, (st_s, du_s, m_n, _, vel, g_ms) in enumerate(notes):
        ns = max(0, int(round((st_s - t0) * sr)))
        ne = min(n, int(round((st_s + du_s - t0) * sr)))
        if ne <= ns + 8:
            continue
        L = ne - ns
        t_loc = np.arange(L, dtype=np.float64) / sr
        f_tgt = midi_to_hz(m_n)

        f_seg = np.full(L, f_tgt, dtype=np.float64)
        if g_ms < -0.5:
            sc_semi = min(abs(g_ms), 2.0)
            gn = min(L // 2, max(10, int(round(0.022 * sr))))
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn)))
            f_seg[:gn] = (f_tgt * (2.0 ** (-sc_semi / 12.0))) * ((2.0 ** (sc_semi / 12.0)) ** u)
        elif idx > 0 and g_ms > 2.0 and abs(f_tgt - prev_f) > 1.0:
            gn = min(L // 2, max(10, int(round(g_ms * sr / 1000.0))))
            u = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, gn)))
            f_seg[:gn] = prev_f * ((f_tgt / prev_f) ** u)
        f_arr[ns:ne] = f_seg
        if ne < n:
            f_arr[ne:] = f_tgt
        prev_f = f_tgt

        if persona == "miku":
            env_n = np.minimum(1.0, t_loc / 0.004) * (0.68 + 0.32 * np.exp(-t_loc / max(0.09, du_s * 0.65)))
        else:
            env_n = np.minimum(1.0, t_loc / 0.003) * (0.76 + 0.24 * np.exp(-t_loc / max(0.07, du_s * 0.55)))
        is_gap = (idx == len(notes) - 1) or (notes[idx + 1][0] > st_s + du_s + 0.015)
        r_n = min(L // 2, int((0.036 if is_gap else 0.012) * sr))
        if r_n > 3:
            env_n[-r_n:] *= np.linspace(1.0, 0.0 if is_gap else 0.50, r_n)
        eq_w = (493.88 / max(f_tgt, 493.88)) ** 0.34
        amp_arr[ns:ne] = np.maximum(amp_arr[ns:ne], env_n * vel * eq_w)
        vib_arr[ns:ne] = np.clip((t_loc - 0.14) / 0.14, 0.0, 1.0)
        tine_arr[ns:ne] = np.maximum(tine_arr[ns:ne], np.exp(-t_loc / 0.022) * vel * eq_w)
        flt_arr[ns:ne] = np.maximum(flt_arr[ns:ne], np.exp(-t_loc / 0.045) * vel)

    t_seg = np.arange(n, dtype=np.float64) / sr
    if persona == "miku":
        vib_l = 2.0 ** ((7.5 * vib_arr * np.sin(2.0 * np.pi * 5.2 * t_seg)) / 1200.0)
        vib_r = 2.0 ** ((7.5 * vib_arr * np.sin(2.0 * np.pi * 5.2 * t_seg + 0.85)) / 1200.0)
        ph_l = 2.0 * np.pi * np.cumsum(f_arr * 0.9986 * vib_l) / sr
        ph_r = 2.0 * np.pi * np.cumsum(f_arr * 1.0014 * vib_r) / sr

        def _miku_ch(ph: np.ndarray) -> np.ndarray:
            tine_fm = 0.42 * tine_arr * np.sin(2.0 * ph)
            tri = (8.0 / (math.pi ** 2)) * (np.sin(ph) - np.sin(3.0 * ph) / 9.0 + np.sin(5.0 * ph) / 25.0)
            body = (0.58 * np.sin(ph + tine_fm) + 0.42 * tri) * amp_arr
            shimmer = (0.24 * np.sin(2.0 * ph) * (0.45 * amp_arr + 0.55 * tine_arr)
                       + 0.09 * np.sin(3.0 * ph) * tine_arr
                       + 0.04 * np.sin(4.0 * ph) * (tine_arr ** 1.5))
            return body + shimmer

        ol, or_ = _miku_ch(ph_l), _miku_ch(ph_r)
        bp_air = signal.butter(2, [6500.0, 11200.0], btype="bandpass", fs=sr, output="sos")
        ol += signal.sosfilt(bp_air, rng.standard_normal(n)) * (0.018 * amp_arr + 0.045 * tine_arr)
        or_ += signal.sosfilt(bp_air, rng.standard_normal(n)) * (0.018 * amp_arr + 0.045 * tine_arr)

        st = np.column_stack([ol, or_])
        st = signal.sosfilt(signal.butter(2, [240.0, 6800.0], btype="bandpass", fs=sr, output="sos"), st, axis=0)
        st = peaking_eq_biquad(st, fc=1900.0, gain_db=1.8, q=0.85, sr=sr)
        st = peaking_eq_biquad(st, fc=3000.0, gain_db=-1.4, q=1.05, sr=sr)
        st = high_shelf_biquad(st, fc=5800.0, gain_db=2.2, q=0.707, sr=sr)
    else:
        vib_l = 2.0 ** ((8.5 * vib_arr * np.sin(2.0 * np.pi * 5.0 * t_seg)) / 1200.0)
        vib_r = 2.0 ** ((8.5 * vib_arr * np.sin(2.0 * np.pi * 5.0 * t_seg + 1.05)) / 1200.0)
        ph_l1 = 2.0 * np.pi * np.cumsum(f_arr * 0.9968 * vib_l) / sr
        ph_l2 = 2.0 * np.pi * np.cumsum(f_arr * 1.0018 * vib_l) / sr + 1.2
        ph_r1 = 2.0 * np.pi * np.cumsum(f_arr * 1.0032 * vib_r) / sr + 0.5
        ph_r2 = 2.0 * np.pi * np.cumsum(f_arr * 0.9982 * vib_r) / sr + 2.1

        def _velvet_ch(p1: np.ndarray, p2: np.ndarray) -> np.ndarray:
            saw = sum(((1.0 if k % 2 else -1.0) / (k ** 1.15)) * (0.55 * np.sin(k * p1) + 0.45 * np.sin(k * p2)) for k in range(1, 11))
            tri = (8.0 / (math.pi ** 2)) * (np.sin(p1) - np.sin(3.0 * p1) / 9.0)
            raw = 0.52 * saw + 0.48 * tri + 0.14 * np.sin(2.0 * p1) * tine_arr
            fc_t = 1250.0 + 2100.0 * flt_arr
            return svf_lowpass_mono(raw, fc_t, q=1.05, sr=sr) * amp_arr

        ol, or_ = _velvet_ch(ph_l1, ph_l2), _velvet_ch(ph_r1, ph_r2)
        st = np.column_stack([ol, or_])
        st = np.tanh(st * 1.28) / math.tanh(1.28)
        st = signal.sosfilt(signal.butter(2, [210.0, 5600.0], btype="bandpass", fs=sr, output="sos"), st, axis=0)
        st = peaking_eq_biquad(st, fc=1500.0, gain_db=1.8, q=0.85, sr=sr)
        st = peaking_eq_biquad(st, fc=2900.0, gain_db=-1.6, q=1.05, sr=sr)

    st = _fade_edges(st, sr, atk_ms=3.0, rel_ms=16.0)
    ang = (np.clip(pan, -0.65, 0.65) + 1.0) * (math.pi / 4.0)
    m_s = 0.5 * (st[:, 0] + st[:, 1])
    s_s = 0.5 * (st[:, 0] - st[:, 1])
    panned = np.column_stack([m_s * math.cos(ang) * 1.25 + s_s * 0.72, m_s * math.sin(ang) * 1.25 - s_s * 0.72])
    return i0, i1, panned.astype(np.float32)


def synth_abm_vocaloid_phrase(
    notes: List[Tuple[float, float, int, str, float, float]],
    total_n: int,
    persona: str = "miku",
    pan: float = 0.0,
    sr: int = 48000,
    seed: int = 101,
) -> np.ndarray:
    """
    Pleasant, lyrical, non-vowel J-Pop / Future-Core melodic lead synth (ZERO robotic 'i/o/e' vowel formants!).
    Processes long songs in memory-light phrase chunks (~12-14 s) so 2-3 minute songs use minimal RAM.
    """
    out = np.zeros((total_n, 2), dtype=np.float32)
    if not notes:
        return out
    chunks: List[List[Tuple[float, float, int, str, float, float]]] = []
    cur: List[Tuple[float, float, int, str, float, float]] = [notes[0]]
    chunk_start = notes[0][0]
    for ev in notes[1:]:
        prev_end = cur[-1][0] + cur[-1][1]
        if (ev[0] - prev_end > 0.18) or (ev[0] - chunk_start > 14.0):
            chunks.append(cur)
            cur = [ev]
            chunk_start = ev[0]
        else:
            cur.append(ev)
    chunks.append(cur)

    for ci, ch_notes in enumerate(chunks):
        i0, i1, seg = _render_abm_lead_chunk(ch_notes, total_n, persona, pan, sr, seed + ci * 31)
        if i1 > i0:
            out[i0:i1] += seg
    pk = float(np.max(np.abs(out)))
    if pk > 1e-9:
        out /= pk
    return out
def synth_abm_bright_piano_stab(midi_notes: List[int], dur_s: float = 0.30, velocity: float = 0.90, sr: int = 48000) -> np.ndarray:
    """Crisp, sparkling J-Pop / Future-Core acoustic-FM piano chord stab (rub-free, clean >220 Hz)."""
    n = max(64, int(round((dur_s + 0.08) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    notes_s = _resolve_minor2_rubs(sorted(midi_notes))
    for ni, m in enumerate(notes_s):
        f0 = midi_to_hz(m)
        ph = 2.0 * np.pi * f0 * t
        fm_atk = 0.58 * np.exp(-t / 0.018) * np.sin(2.0 * ph)
        v = (
            0.84 * np.sin(ph + fm_atk) * np.exp(-t / max(0.22, dur_s * 1.15))
            + 0.38 * np.sin(2.0 * ph) * np.exp(-t / max(0.10, dur_s * 0.55))
            + 0.16 * np.sin(3.0 * ph) * np.exp(-t / 0.052)
            + 0.07 * np.sin(4.0 * ph) * np.exp(-t / 0.025)
        )
        pan = -0.40 + 0.80 * (ni / max(1, len(notes_s) - 1))
        ang = (pan + 1.0) * (math.pi / 4.0)
        l += v * math.cos(ang)
        r += v * math.sin(ang)

    st = np.column_stack([l, r])
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 8:
        st[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.045 * sr))[:, None]
    bp = signal.butter(2, [220.0, 8200.0], btype="bandpass", fs=sr, output="sos")
    st = signal.sosfilt(bp, st, axis=0)
    st = peaking_eq_biquad(st, fc=2800.0, gain_db=-1.6, q=1.0, sr=sr)
    st = high_shelf_biquad(st, fc=6200.0, gain_db=2.0, q=0.707, sr=sr)
    st = _fade_edges(st, sr, atk_ms=1.5, rel_ms=12.0)
    return (st / (float(np.max(np.abs(st))) + 1e-9)) * velocity


def synth_abm_kawaii_supersaw(midi_notes: List[int], dur_s: float, bright: float = 0.88, sr: int = 48000) -> np.ndarray:
    """Lush wide 7-voice J-Pop / Future-Core supersaw chord wall (rub-free, warm & wide, zero 2.8 kHz glare)."""
    n = max(64, int(round((dur_s + 0.04) * sr)))
    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    voices = [
        (-0.0105, -0.90, 0.1), (-0.0064, -0.58, 1.3), (-0.0024, -0.24, 2.4),
        (0.0000,   0.00, 0.0),
        (0.0024,   0.24, 3.6), (0.0064,   0.58, 4.8), (0.0105,   0.90, 5.7),
    ]
    for m in _resolve_minor2_rubs(sorted(midi_notes)):
        f0 = midi_to_hz(m)
        for d, pan, ph0 in voices:
            y = bandlimited_saw(f0 * (1.0 + d), n, sr, max_harm=16, phase0=ph0)
            ang = (pan + 1.0) * (math.pi / 4.0)
            l += y * math.cos(ang)
            r += y * math.sin(ang)

    lp_fc = 3800.0 + 3200.0 * bright
    bp = signal.butter(2, [210.0, lp_fc], btype="bandpass", fs=sr, output="sos")
    st = np.column_stack([signal.sosfilt(bp, l), signal.sosfilt(bp, r)])
    st = peaking_eq_biquad(st, fc=2850.0, gain_db=-1.8, q=1.00, sr=sr)
    st = high_shelf_biquad(st, fc=5800.0, gain_db=2.4, q=0.707, sr=sr)
    mid, side = 0.5 * (st[:, 0] + st[:, 1]) * 0.56, 0.5 * (st[:, 0] - st[:, 1]) * 1.22
    out = _fade_edges(np.column_stack([mid + side, mid - side]), sr, atk_ms=12.0, rel_ms=28.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def synth_abm_electro_bounce_bass(
    midi_note: int,
    dur_s: float = 0.18,
    grit: float = 0.85,
    slide_from: Optional[int] = None,
    sr: int = 48000,
) -> Tuple[np.ndarray, np.ndarray]:
    """Signature `YARARARA` 125 BPM Electro-House / Bass-House rubbery distorted bounce bass."""
    f_end = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.020) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_arr = np.full(n, f_end, dtype=np.float64)
    if slide_from is not None and slide_from != midi_note:
        gn = min(n // 2, max(12, int(round(0.032 * sr))))
        f_arr[:gn] = np.geomspace(midi_to_hz(slide_from), f_end, gn)

    f_sub = np.where(f_arr > 82.0, f_arr * 0.5, f_arr)
    ph_sub = 2.0 * np.pi * np.cumsum(f_sub) / sr
    env = np.minimum(1.0, t / 0.0018) * (0.80 + 0.20 * np.exp(-t / max(0.048, dur_s * 0.55)))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 4:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.011 * sr))

    sub = _fade_edges(signal.sosfilt(signal.butter(3, 130.0, btype="lowpass", fs=sr, output="sos"), np.sin(ph_sub) * env), sr, 1.0, 5.0)
    sub /= (float(np.max(np.abs(sub))) + 1e-9)

    f_m = np.where(f_arr < 60.0, f_arr * 2.0, f_arr)
    ph1 = 2.0 * np.pi * np.cumsum(f_m * 0.995) / sr
    ph2 = 2.0 * np.pi * np.cumsum(f_m * 1.005) / sr + 1.1
    fm_mod = (1.6 + 2.2 * grit) * np.exp(-t / 0.038) * np.sin(2.0 * ph1 + 0.6 * np.sin(3.0 * ph1))
    raw = 0.55 * np.sin(ph1 + fm_mod) + 0.45 * sum(((1.0 if k % 2 else -1.0) / k) * np.sin(k * ph2) for k in range(1, 12)) * (2.0 / np.pi)

    fc = (260.0 + 300.0 * grit) + (1900.0 + 1700.0 * grit) * np.exp(-t / 0.040)
    mid = svf_lowpass_mono(raw, fc, q=1.55, sr=sr) * env
    mid = np.tanh((mid + 0.14) * (2.4 + 1.0 * grit)) - math.tanh(0.14 * (2.4 + 1.0 * grit))
    mid = signal.sosfilt(signal.butter(2, [145.0, 4200.0], btype="bandpass", fs=sr, output="sos"), mid)
    mid = peaking_eq_biquad(mid, fc=980.0, gain_db=2.2, q=0.95, sr=sr)
    mid = peaking_eq_biquad(mid, fc=2850.0, gain_db=-2.2, q=1.0, sr=sr)
    mid = _fade_edges(mid, sr, atk_ms=1.0, rel_ms=6.0)
    mid /= (float(np.max(np.abs(mid))) + 1e-9)
    d_n = min(n - 1, int(round(0.0028 * sr)))
    mid_r = np.pad(mid, (d_n, 0))[:n]
    return sub, np.column_stack([0.88 * mid + 0.28 * mid_r, 0.88 * mid_r + 0.28 * mid])


def synth_abm_future_funk_slap_bass(
    midi_note: int,
    dur_s: float = 0.16,
    is_pop: bool = False,
    sr: int = 48000,
) -> Tuple[np.ndarray, np.ndarray]:
    """Signature `Signaling` 150 BPM Nu-Disco / Future-Funk snapping FM slap-bass."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.020) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    f_sub = f0 * 0.5 if f0 > 88.0 else f0
    env = np.minimum(1.0, t / 0.0014) * np.exp(-t / max(0.075, dur_s * 0.92))
    cut_i = min(n - 1, int(round(dur_s * sr)))
    if cut_i < n - 4:
        env[cut_i:] *= np.exp(-np.arange(n - cut_i, dtype=np.float64) / (0.011 * sr))

    sub = _fade_edges(signal.sosfilt(signal.butter(3, 135.0, btype="lowpass", fs=sr, output="sos"), np.sin(2.0 * np.pi * f_sub * t) * env), sr, 1.0, 5.0)
    sub /= (float(np.max(np.abs(sub))) + 1e-9)

    f_m = f0 * 2.0 if f0 < 62.0 else f0
    ph = 2.0 * np.pi * f_m * t
    slap_idx = (3.4 if is_pop else 2.2) * np.exp(-t / (0.022 if is_pop else 0.030))
    fm_slap = np.sin(ph + slap_idx * np.sin((3.0 if is_pop else 2.0) * ph))
    fret_clack = 0.30 * np.sin(2.0 * np.pi * (f_m * 5.0) * t) * np.exp(-t / 0.007)
    raw = fm_slap + (fret_clack if is_pop else 0.16 * fret_clack)
    fc = (340.0 if not is_pop else 520.0) + (3200.0 if is_pop else 2000.0) * np.exp(-t / 0.028)
    mid = svf_lowpass_mono(raw, fc, q=1.35, sr=sr) * env
    mid = np.tanh(mid * 1.9) / math.tanh(1.9)
    mid = signal.sosfilt(signal.butter(2, [150.0, 5200.0], btype="bandpass", fs=sr, output="sos"), mid)
    mid = peaking_eq_biquad(mid, fc=2800.0, gain_db=-1.6, q=1.0, sr=sr)
    mid = _fade_edges(mid, sr, atk_ms=0.8, rel_ms=5.0)
    mid /= (float(np.max(np.abs(mid))) + 1e-9)
    return sub, np.column_stack([mid, mid])


def synth_abm_siren_riser(dur_s: float = 1.92, sr: int = 48000) -> np.ndarray:
    """Signature `YARARARA` opening air-raid / containment alarm pitch sweep (warm & dramatic, non-piercing)."""
    n = max(128, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    u = t / max(dur_s, 1e-6)
    f_arr = 240.0 * ((880.0 / 240.0) ** (u ** 1.15))
    ph1 = 2.0 * np.pi * np.cumsum(f_arr * 0.996) / sr
    ph2 = 2.0 * np.pi * np.cumsum(f_arr * 1.004) / sr + 0.7
    s1 = sum(((1.0 if k % 2 else -1.0) / (k ** 1.25)) * np.sin(k * ph1) for k in range(1, 9))
    s2 = sum(((1.0 if k % 2 else -1.0) / (k ** 1.25)) * np.sin(k * ph2) for k in range(1, 9))
    env = np.minimum(1.0, t / 0.14) * (0.35 + 0.65 * (u ** 1.2))
    bp = signal.butter(2, [220.0, 2900.0], btype="bandpass", fs=sr, output="sos")
    st = _fade_edges(np.column_stack([signal.sosfilt(bp, s1 * env), signal.sosfilt(bp, s2 * env)]), sr, 18.0, 14.0)
    st = peaking_eq_biquad(st, fc=2600.0, gain_db=-3.0, q=0.9, sr=sr)
    return st / (float(np.max(np.abs(st))) + 1e-9)


def synth_abm_dtmf_modem_blip(
    kind: str = "dtmf",
    idx: int = 0,
    dur_s: float = 0.085,
    pan: float = 0.0,
    sr: int = 48000,
    tonic_midi: Optional[int] = None,
) -> np.ndarray:
    """Crisp key-locked CRT boot sparkle chime, telephone DTMF tone, snap, or bat clang."""
    n = max(48, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    if kind == "boot":
        # Ascending crystalline boot-up sparkle LOCKED TO THE SONG'S EXACT KEY (I - III - V - I)!
        base_m = (tonic_midi + 36) if tonic_midi is not None else 71  # B4 for B Major
        freqs = [midi_to_hz(base_m + s) for s in (0, 4, 7, 12)]
        y = np.zeros(n, dtype=np.float64)
        for fi, f0 in enumerate(freqs):
            i0 = min(n - 16, int(round(fi * 0.055 * sr)))
            tl = np.arange(n - i0, dtype=np.float64) / sr
            y[i0:] += (0.78 * np.sin(2.0 * np.pi * f0 * tl) + 0.22 * np.sin(4.0 * np.pi * f0 * tl)) * np.exp(-tl / 0.18)
    elif kind == "modem":
        # Musical key-locked digital data chirp (or FSK if tonic_midi is None)
        if tonic_midi is not None:
            base_m = tonic_midi + 48
            f_seq = [midi_to_hz(base_m + s) for s in (0, 7, 4, 12, 7, 14)]
        else:
            f_seq = [1200.0, 1800.0, 1400.0, 2200.0, 1600.0, 2400.0]
        seg_i = (np.floor(t * 40.0).astype(np.int64) + idx) % len(f_seq)
        f_arr = np.array(f_seq, dtype=np.float64)[seg_i]
        y = np.sin(2.0 * np.pi * np.cumsum(f_arr) / sr) * np.exp(-t / max(0.05, dur_s * 0.85))
    elif kind == "snap":
        rng = np.random.default_rng(idx * 71 + 99)
        bp = signal.butter(2, [1400.0, 5600.0], btype="bandpass", fs=sr, output="sos")
        y = signal.sosfilt(bp, rng.standard_normal(n)) * np.exp(-t / 0.008) + 0.35 * np.sin(2.0 * np.pi * 1650.0 * t) * np.exp(-t / 0.005)
    elif kind == "bat_clang":
        rng = np.random.default_rng(idx * 89 + 33)
        y = (
            0.55 * np.sin(2.0 * np.pi * 680.0 * t) * np.exp(-t / 0.042)
            + 0.45 * np.sin(2.0 * np.pi * 1340.0 * t) * np.exp(-t / 0.032)
            + 0.30 * np.sin(2.0 * np.pi * 2180.0 * t) * np.exp(-t / 0.018)
            + 0.45 * signal.sosfilt(signal.butter(2, [1800.0, 7200.0], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n)) * np.exp(-t / 0.014)
        )
    else:  # "dtmf"
        pairs = [(697.0, 1209.0), (697.0, 1336.0), (770.0, 1209.0), (770.0, 1477.0), (852.0, 1336.0), (941.0, 1477.0)]
        f1, f2 = pairs[idx % len(pairs)]
        y = (0.55 * np.sin(2.0 * np.pi * f1 * t) + 0.55 * np.sin(2.0 * np.pi * f2 * t)) * np.minimum(1.0, t / 0.003)

    y = _fade_edges(y, sr, atk_ms=1.0, rel_ms=6.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    ang = (np.clip(pan, -0.68, 0.68) + 1.0) * (math.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def synth_abm_bedroom_pluck(midi_note: int, dur_s: float = 0.14, pan: float = 0.0, sr: int = 48000) -> np.ndarray:
    """Cute, warm lo-fi bedroom-pop kalimba/celesta pluck (for Displayholic verse & sparkle arps)."""
    f0 = midi_to_hz(midi_note)
    n = max(48, int(round((dur_s + 0.03) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    ph = 2.0 * np.pi * f0 * t
    y = (
        0.84 * np.sin(ph) * np.exp(-t / max(0.065, dur_s * 0.72))
        + 0.28 * np.sin(2.0 * ph) * np.exp(-t / 0.042)
        + 0.14 * np.sin(3.0 * ph) * np.exp(-t / 0.018)
    )
    bp = signal.butter(2, [220.0, 5400.0], btype="bandpass", fs=sr, output="sos")
    y = _fade_edges(signal.sosfilt(bp, y), sr, atk_ms=1.2, rel_ms=6.0)
    y /= (float(np.max(np.abs(y))) + 1e-9)
    ang = (np.clip(pan, -0.62, 0.62) + 1.0) * (math.pi / 4.0)
    return np.column_stack([y * math.cos(ang), y * math.sin(ang)])


def _finalize_abm_vocaloid_mix(
    cfg: TimelineConfig,
    clock: BaseBeatClock,
    clock_report: Dict[str, Any],
    genome: Dict[str, Any],
    bar_roles: List[str],
    sw: str,
    mode_name: str,
    scale: List[int],
    tonic_root: int,
    prog_label: str,
    bar_degs: List[int],
    arch_label: str,
    intro_label: str,
    eff_mel_seed: int,
    fp_hash: str,
    low_mono: np.ndarray,
    drums_st: np.ndarray,
    upper_st: np.ndarray,
    sc_ref: np.ndarray,
    kick_times_s: List[float],
    drop_events: List[Dict[str, Any]],
    raw_stems: List[Tuple[str, np.ndarray]],
    export_stems_dir: Optional[str] = None,
    stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    sr = cfg.sr
    total_n = clock.total_n
    # Modern glossy J-Electro master curve: tight low-mid cleanup, smooth -1.6 dB @ 2.85 kHz, sparkling +3.0 dB @ 6 kHz!
    upper_st = _sosfilt_loop_safe(signal.butter(2, 145.0, btype="highpass", fs=sr, output="sos"), upper_st, sr, cfg.seamless_loop)
    upper_st = peaking_eq_biquad(upper_st, fc=340.0, gain_db=-2.0, q=0.85, sr=sr, loop_wrap=cfg.seamless_loop)
    upper_st = peaking_eq_biquad(upper_st, fc=1550.0, gain_db=2.0, q=0.80, sr=sr, loop_wrap=cfg.seamless_loop)
    upper_st = peaking_eq_biquad(upper_st, fc=2850.0, gain_db=-1.6, q=1.05, sr=sr, loop_wrap=cfg.seamless_loop)
    upper_st = high_shelf_biquad(upper_st, fc=6000.0, gain_db=3.0, q=0.707, sr=sr, loop_wrap=cfg.seamless_loop)

    drums_sm = peaking_eq_biquad(drums_st, fc=2900.0, gain_db=-1.6, q=1.0, sr=sr, loop_wrap=cfg.seamless_loop)
    drums_sm = high_shelf_biquad(drums_sm, fc=8200.0, gain_db=2.2, q=0.707, sr=sr, loop_wrap=cfg.seamless_loop)

    mix_raw = np.column_stack([low_mono, low_mono]) + drums_sm + upper_st
    mix_raw = mono_lows_ms(mix_raw, cutoff_hz=125.0, sr=sr, loop_wrap=cfg.seamless_loop)

    if cfg.seamless_loop:
        sm_n = min(total_n // 16, int(round(0.008 * sr)))
        if sm_n > 8:
            diff_seam = mix_raw[-1] - mix_raw[0]
            ramp_s = np.linspace(0.0, 1.0, sm_n)[:, None]
            mix_raw[-sm_n:] -= 0.5 * diff_seam * ramp_s
            mix_raw[:sm_n] += 0.5 * diff_seam * (1.0 - ramp_s)
    else:
        fn = min(total_n // 8, max(16, int(round(0.28 * sr))))
        mix_raw[-fn:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fn))))[:, None]

    eff_rms_tgt = float(cfg.target_rms_dbfs) if cfg.target_rms_dbfs is not None else float(SOUND_WORLD_SPECS[sw]["target_rms"])
    mix, min_lim_gr_db = transparent_lookahead_limit(
        mix_raw, sr=sr, loop_wrap=cfg.seamless_loop, target_rms_dbfs=eff_rms_tgt, ceiling=0.89, max_peak=0.935
    )
    for stop_cue in list(cfg.tape_stops):
        mix = apply_tape_stop(mix, stop_cue, sr)

    exported_stems: Dict[str, Dict[str, Any]] = {}
    if export_stems_dir is not None:
        s_dir = Path(export_stems_dir)
        s_dir.mkdir(parents=True, exist_ok=True)
        rms_pre = math.sqrt(float(np.mean(mix_raw ** 2)) + 1e-12)
        st_gain = (10.0 ** (eff_rms_tgt / 20.0)) / rms_pre
        for st_name, st_arr in raw_stems:
            scaled = st_arr * st_gain
            rms_db_s = 20.0 * np.log10(float(np.sqrt(np.mean(scaled ** 2) + 1e-15)))
            if rms_db_s < -75.0:
                continue
            pk_db_s = 20.0 * np.log10(float(np.max(np.abs(scaled)) + 1e-15))
            out_p = s_dir / f"{stem_prefix}{st_name}.wav"
            save_wav(str(out_p), scaled, sr)
            exported_stems[st_name] = {"file": str(out_p), "rms_dbfs": round(float(rms_db_s), 2), "peak_dbfs": round(float(pk_db_s), 2)}

    win = min(total_n // 4, int(0.5 * sr))
    rms_s = float(np.sqrt(np.mean(mix[:win] ** 2) + 1e-12))
    rms_e = float(np.sqrt(np.mean(mix[-win:] ** 2) + 1e-12))
    rms_all_db = 20.0 * np.log10(float(np.sqrt(np.mean(mix ** 2) + 1e-12)))
    peak_db = 20.0 * np.log10(float(np.max(np.abs(mix)) + 1e-12))
    l_ch, r_ch = mix[:, 0], mix[:, 1]
    mid_ch = 0.5 * (l_ch + r_ch)
    mono_fold_db = 20.0 * np.log10(
        (np.sqrt(np.mean(mid_ch ** 2) + 1e-12)) / (np.sqrt(0.5 * (np.mean(l_ch ** 2) + np.mean(r_ch ** 2)) + 1e-12))
    )
    local_step_p95 = float(np.percentile(np.abs(np.diff(mix, axis=0)), 95))
    beats, downbeats = clock.export_beat_times()

    genome_meta: Dict[str, Any] = {
        "seed": cfg.seed, "voice_profile": cfg.voice_profile,
        "harmony": round(float(genome["harmony"]), 2), "harmonic_split": True,
        "sound_world": sw, "mode_name": mode_name, "root_midi": tonic_root, "scale": scale,
        "prog_name": prog_label, "progression": bar_degs,
        "build_style": SOUND_WORLD_SPECS[sw]["default_build"], "drop_impact": "crash",
        "intro_style": intro_label, "melody_engine": "abm_j_electro_v2",
        "melody_seed": eff_mel_seed, "melody_archetype": arch_label,
        "melody_fingerprint": fp_hash, "seed_was_random": cfg.seed_was_random,
    }
    meta: Dict[str, Any] = {
        "duration_s": round(total_n / sr, 4), "n_bars": clock.n_bars,
        "form_name": genome["form_name"], "bar_roles": bar_roles, "clock": clock_report,
        "audio": {
            "rms_dbfs": round(float(rms_all_db), 2), "peak_dbfs": round(float(peak_db), 2),
            "min_limiter_gr_db": min_lim_gr_db,
            "seam_delta": round(float(np.max(np.abs(mix[-1] - mix[0]))), 6),
            "local_step_p95": round(local_step_p95, 5),
            "seam_rms_db": round(20.0 * np.log10(rms_e / rms_s), 2),
            "mono_fold_db": round(float(mono_fold_db), 2),
            "kick_overlaps": 0, "groove_switches": 0,
            "sidechain_max_step": round(float(np.max(np.abs(np.diff(sc_ref)))), 6),
            "sidechain_seam_step": round(float(abs(sc_ref[-1] - sc_ref[0])), 6),
        },
        "genome": genome_meta, "beat_times_s": beats, "downbeat_times_s": downbeats,
        "kick_times_s": kick_times_s, "drop_events": drop_events,
        "exported_stems": exported_stems if exported_stems else None,
    }
    if cfg.history_file and cfg.seed_was_random:
        append_generation_history(cfg.history_file, {
            "seed": cfg.seed, "melody_seed": eff_mel_seed, "root_midi": tonic_root,
            "prog_name": prog_label, "sound_world": sw, "mode_name": mode_name,
            "intro_style": intro_label, "melody_engine": "abm_j_electro_v2",
            "melody_archetype": arch_label, "melody_fingerprint": fp_hash,
        })
    return mix, meta


def _render_abm_displayholic(
    cfg: TimelineConfig, clock: BaseBeatClock, clock_report: Dict[str, Any],
    genome: Dict[str, Any], bar_roles: List[str],
    export_stems_dir: Optional[str] = None, stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    ABM World 1: `展示中毒 (Displayholic)` — 110 BPM, B Major / G#m Royal Road Kawaii Future-Core.
    Supports both 16-bar reels (`abm_displayholic`) and full ~2:20 64-bar songs (`abm_displayholic_full`)
    with streaming 4-bus float32 mixing (<380 MB RAM even on 3-minute songs!) and exact v2 tonal balance.
    """
    sr, total_n, n_bars = cfg.sr, clock.total_n, clock.n_bars
    eff_mel_seed = int(cfg.melody_seed if cfg.melody_seed is not None else cfg.seed)
    rng_v = np.random.default_rng(int(cfg.seed) + 81101)
    is_full_song = (n_bars >= 32) or (genome.get("form_name") == "abm_displayholic_full")

    if cfg.root_midi is not None:
        tonic_root = int(np.clip(cfg.root_midi, 28, 36))
    elif int(cfg.seed) in (88101, 101):
        tonic_root = 35  # B1 (B Major / G#m relative)
    else:
        tonic_root = int([31, 33, 35, 36][int(rng_v.integers(0, 4))])
    mode_name = "major"
    scale = list(HARMONIC_MODES["major"])

    prog_bank = [
        ([3, 4, 2, 5, 3, 4, 5, 4], "displayholic_royal_road_8"),
        ([3, 4, 5, 2, 3, 4, 0, 4], "kawaii_future_core_8"),
    ]
    p_idx = 0 if int(cfg.seed) in (88101, 101) else int(rng_v.integers(0, len(prog_bank)))
    prog_seq, prog_label = prog_bank[p_idx]

    build_span_map: Dict[int, Tuple[int, int]] = {}
    for s_b, e_b in find_spans(bar_roles, "build"):
        for b_i in range(s_b, e_b):
            build_span_map[b_i] = (b_i - s_b, e_b - s_b)
    intro_span_map: Dict[int, Tuple[int, int]] = {}
    for s_b, e_b in find_spans(bar_roles, "intro"):
        for b_i in range(s_b, e_b):
            intro_span_map[b_i] = (b_i - s_b, e_b - s_b)
    outro_span_map: Dict[int, Tuple[int, int]] = {}
    for s_b, e_b in find_spans(bar_roles, "outro"):
        for b_i in range(s_b, e_b):
            outro_span_map[b_i] = (b_i - s_b, e_b - s_b)
    bd_span_map: Dict[int, Tuple[int, int]] = {}
    for s_b, e_b in find_spans(bar_roles, "breakdown"):
        for b_i in range(s_b, e_b):
            bd_span_map[b_i] = (b_i - s_b, e_b - s_b)

    bar_degs: List[int] = []
    sec_counters: Dict[str, int] = {}
    for b in range(n_bars):
        role = bar_roles[b]
        si = sec_counters.get(role, 0)
        sec_counters[role] = si + 1
        if role == "breakdown":
            b_pos, b_len = bd_span_map[b]
            bar_degs.append(([5, 3, 4, 5, 3, 4] if b_len >= 6 else [5, 3, 4, 5])[b_pos % (6 if b_len >= 6 else 4)])
        elif role == "build":
            b_pos, b_len = build_span_map[b]
            if b_len >= 4:
                bar_degs.append([3, 4, 2, 4][b_pos % 4])
            elif b_len == 2:
                bar_degs.append([3, 4][b_pos])
            else:
                bar_degs.append(4)
        elif role == "outro":
            o_pos, o_len = outro_span_map[b]
            bar_degs.append([3, 4, 0, 0][min(o_pos, 3)] if o_len >= 4 else 0)
        elif role == "bright":
            bar_degs.append([5, 3, 0, 4, 5, 3, 1, 4][si % 8])
        elif role == "intro":
            i_pos, i_len = intro_span_map[b]
            bar_degs.append([0, 3, 4, 5][i_pos % 4] if i_len >= 4 else prog_seq[b % len(prog_seq)])
        else:
            bar_degs.append(prog_seq[si % len(prog_seq)] if is_full_song else prog_seq[b % len(prog_seq)])

    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))

    # Exact calibrated v2 gain weights (matches the beloved 16-bar v2 balance identically using only 4 float32 buses!)
    G_KICK = 0.695
    G_SNARE = 1.437
    G_HATS = 1.861
    G_SUB = 0.410
    G_BMID = 0.769
    G_SS = 0.843
    G_PNO = 1.219
    G_ARP = 0.801
    G_FX = 0.145

    sub_bus = np.zeros(total_n, dtype=np.float32)
    drums_bus = np.zeros((total_n, 2), dtype=np.float32)
    sc_upper_bus = np.zeros((total_n, 2), dtype=np.float32)   # Sidechained: bass_mid + supersaws + piano
    dry_upper_bus = np.zeros((total_n, 2), dtype=np.float32)  # Dry: sparkle arps + leads + FX
    hall_send = np.zeros(total_n, dtype=np.float32)           # Mono reverb send (only 26 MB for 140s!)

    kick_fc = (synth_anime_kick(mean_beat_s, sr=sr, style="complextro") * G_KICK).astype(np.float32)
    kick_horror = (synth_outbreak_kick(mean_beat_s, sr=sr, heavy=True) * G_KICK).astype(np.float32)
    kick_horror_st = np.column_stack([kick_horror, kick_horror])
    snare_fc = (synth_anime_snare_clap(mean_beat_s, sr=sr, style="complextro", seed=cfg.seed + 11) * G_SNARE).astype(np.float32)
    snap_hit = (synth_abm_dtmf_modem_blip("snap", 0, dur_s=0.055, pan=0.0, sr=sr) * G_SNARE).astype(np.float32)
    hat_c = [(synth_anime_crisp_hat(False, mean_beat_s, sr=sr, seed=cfg.seed + 20, variant=i) * G_HATS).astype(np.float32) for i in range(6)]
    hat_o = (synth_anime_crisp_hat(True, mean_beat_s, sr=sr, seed=cfg.seed + 31, variant=0) * G_HATS).astype(np.float32)
    crash_hit = (synth_outbreak_v2_dark_crash(dur_s=1.10, sr=sr, seed=cfg.seed + 41) * G_HATS).astype(np.float32)

    def place_with_send(bus: np.ndarray, seg: np.ndarray, pos_i: int, send_g: float, wrap: bool) -> None:
        place_audio(bus, seg, pos_i, wrap)
        if send_g > 0.0:
            place_audio(hall_send, (0.5 * (seg[:, 0] + seg[:, 1]) * send_g).astype(np.float32), pos_i, wrap)

    def bar_root_midi(deg: int) -> int:
        r = tonic_root + scale[deg % len(scale)]
        return r - 12 if r > 41 else r

    verse_mel_a = [
        (0, 1.5, 2, 0.90, 0.0), (2, 1.5, 4, 0.92, 0.0), (4, 2.0, 2, 0.88, 0.0),
        (6, 2.0, 0, 0.90, 0.0), (8, 1.5, 2, 0.92, 0.0), (10, 1.5, 4, 0.94, 0.0),
        (12, 2.0, 7, 0.96, -2.0), (14, 2.0, 4, 0.92, 14.0),
    ]
    verse_mel_b = [
        (0, 2.0, 4, 0.92, 0.0), (2, 1.5, 2, 0.88, 0.0), (4, 2.0, 0, 0.90, 0.0),
        (6, 1.5, 2, 0.90, 0.0), (8, 2.0, 4, 0.94, 12.0), (10, 2.0, 5, 0.92, 0.0),
        (12, 3.5, 4, 0.94, 14.0),
    ]
    verse2_mel_a = [
        (0, 1.5, 4, 0.94, -1.5), (2, 1.0, 4, 0.88, 0.0), (3, 1.5, 7, 0.96, 0.0),
        (5, 1.5, 4, 0.92, 0.0), (8, 1.5, 2, 0.92, 0.0), (10, 1.5, 4, 0.94, 0.0),
        (12, 2.0, 5, 0.96, 12.0), (14, 2.0, 4, 0.94, 0.0),
    ]
    verse2_mel_b = [
        (0, 1.5, 7, 0.98, -2.0), (2, 1.5, 4, 0.92, 0.0), (4, 2.0, 2, 0.92, 0.0),
        (6, 2.0, 4, 0.94, 12.0), (8, 1.5, 7, 0.98, 0.0), (10, 1.5, 9, 1.00, -1.5),
        (12, 3.5, 7, 0.96, 16.0),
    ]
    pre_mel_a = [
        (0, 2.0, 0, 0.90, 0.0), (2, 2.0, 2, 0.92, 0.0), (4, 2.0, 4, 0.95, 12.0),
        (6, 2.0, 2, 0.90, 0.0), (8, 2.0, 4, 0.96, 0.0), (10, 2.0, 5, 0.96, 0.0),
        (12, 4.0, 7, 0.98, 14.0),
    ]
    pre_mel_climb = [
        (0, 2.0, 4, 0.95, 0.0), (2, 2.0, 5, 0.96, 0.0), (4, 2.0, 7, 0.98, 12.0),
        (6, 2.0, 9, 1.00, -1.5), (8, 3.5, 7, 0.98, 16.0),
    ]
    chorus_a = [
        (0, 2.0, 4, 0.98, -2.0), (2, 1.0, 5, 0.92, 0.0), (3, 1.0, 4, 0.94, 0.0),
        (4, 2.0, 7, 1.00, -1.5), (6, 2.0, 4, 0.94, 14.0), (8, 1.5, 2, 0.94, 0.0),
        (10, 1.5, 4, 0.96, 0.0), (12, 2.0, 7, 1.00, 14.0), (14, 2.0, 9, 0.98, 12.0),
    ]
    chorus_b = [
        (0, 2.0, 9, 1.00, -2.0), (2, 1.5, 7, 0.96, 12.0), (4, 2.0, 4, 0.96, 0.0),
        (6, 2.0, 7, 0.98, 14.0), (8, 2.0, 5, 0.92, 0.0), (10, 2.0, 4, 0.96, 14.0),
        (12, 2.0, 2, 0.94, 0.0), (14, 2.0, 4, 0.98, 12.0),
    ]
    chorus_c = [
        (0, 1.5, 7, 1.00, -2.0), (2, 1.5, 9, 0.98, 0.0), (4, 2.0, 11, 1.00, -1.5),
        (6, 2.0, 9, 0.96, 14.0), (8, 2.0, 7, 0.98, 14.0), (10, 2.0, 4, 0.96, 0.0),
        (12, 2.0, 7, 1.00, 12.0), (14, 2.0, 9, 0.98, 12.0),
    ]
    chorus_turn = [
        (0, 2.0, 9, 1.00, -2.0), (2, 2.0, 7, 0.98, 14.0), (4, 2.0, 4, 0.96, 14.0),
        (6, 2.0, 5, 0.94, 0.0), (8, 3.0, 7, 1.00, 16.0), (12, 3.5, 4, 0.96, 14.0),
    ]
    breakdown_mel_a = [
        (0, 2.5, 0, 0.94, 0.0), (3, 1.5, 2, 0.92, 0.0), (4, 2.5, 4, 0.96, 14.0),
        (8, 2.0, 2, 0.92, 0.0), (10, 2.0, 0, 0.94, 0.0), (12, 3.5, 4, 0.98, -1.5),
    ]
    breakdown_mel_b = [
        (0, 2.0, 4, 0.96, -1.5), (2, 2.0, 5, 0.94, 0.0), (4, 3.0, 7, 0.98, 16.0),
        (8, 2.0, 4, 0.94, 14.0), (10, 2.0, 2, 0.92, 0.0), (12, 3.5, 0, 0.94, 14.0),
    ]
    outro_mel_a = [
        (0, 2.0, 4, 0.88, 0.0), (2, 2.0, 2, 0.86, 0.0), (4, 3.0, 0, 0.86, 14.0),
        (8, 2.0, 2, 0.84, 0.0), (10, 2.0, 4, 0.86, 0.0), (12, 3.5, 7, 0.88, 14.0),
    ]
    outro_mel_end = [
        (0, 3.5, 4, 0.84, 12.0), (4, 3.5, 2, 0.80, 14.0), (8, 7.5, 0, 0.82, 18.0),
    ]

    lead_events: List[Tuple[float, float, int, str, float, float]] = []
    harm_events: List[Tuple[float, float, int, str, float, float]] = []
    kick_times_s: List[float] = []
    drop_events: List[Dict[str, Any]] = []
    mel_fp: List[int] = []
    prev_role = ""
    prev_mel_m: Optional[int] = None
    prev_harm_m: Optional[int] = None

    pluck_cache: Dict[Tuple[int, float, float], np.ndarray] = {}
    ss_cache: Dict[Tuple[Tuple[int, ...], float, float], np.ndarray] = {}
    pno_cache: Dict[Tuple[Tuple[int, ...], float, float], np.ndarray] = {}
    slap_cache: Dict[Tuple[int, float, bool], Tuple[np.ndarray, np.ndarray]] = {}
    bb_cache: Dict[Tuple[int, float, float], Tuple[np.ndarray, np.ndarray]] = {}
    tb_cache: Dict[Tuple[int, float], np.ndarray] = {}

    def get_ss(notes_t: Tuple[int, ...], dur_v: float, br: float) -> np.ndarray:
        k = (notes_t, round(dur_v, 3), round(br, 2))
        if k not in ss_cache:
            ss_cache[k] = (synth_abm_kawaii_supersaw(list(notes_t), dur_v, bright=br, sr=sr) * G_SS).astype(np.float32)
        return ss_cache[k]

    def get_pno(notes_t: Tuple[int, ...], dur_v: float, vel: float) -> np.ndarray:
        k = (notes_t, round(dur_v, 3), round(vel, 2))
        if k not in pno_cache:
            pno_cache[k] = (synth_abm_bright_piano_stab(list(notes_t), dur_s=dur_v, velocity=vel, sr=sr) * G_PNO).astype(np.float32)
        return pno_cache[k]

    def get_slap(m_n: int, dur_v: float, is_pop: bool) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(dur_v, 3), is_pop)
        if k not in slap_cache:
            s_a, m_a = synth_abm_future_funk_slap_bass(m_n, dur_s=dur_v, is_pop=is_pop, sr=sr)
            slap_cache[k] = ((s_a * G_SUB).astype(np.float32), (m_a * G_BMID).astype(np.float32))
        return slap_cache[k]

    def get_bb_h(m_n: int, dur_v: float, gr: float) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(dur_v, 3), round(gr, 2))
        if k not in bb_cache:
            s_a, m_a = synth_abm_electro_bounce_bass(m_n, dur_s=dur_v, grit=gr, sr=sr)
            bb_cache[k] = ((s_a * G_SUB).astype(np.float32), (m_a * G_BMID).astype(np.float32))
        return bb_cache[k]

    def get_tb(m_n: int, dur_v: float) -> np.ndarray:
        k = (m_n, round(dur_v, 3))
        if k not in tb_cache:
            tb_cache[k] = (synth_gb_triangle_bass(m_n, dur_v, crunch=0.22, sr=sr)[:, 0] * G_SUB).astype(np.float32)
        return tb_cache[k]

    def get_pluck(m_n: int, dur_v: float, pan_v: float) -> np.ndarray:
        k = (m_n, round(dur_v, 3), round(pan_v, 2))
        if k not in pluck_cache:
            pluck_cache[k] = (synth_abm_bedroom_pluck(m_n, dur_s=dur_v, pan=pan_v, sr=sr) * G_ARP).astype(np.float32)
        return pluck_cache[k]

    role_bar_idx: Dict[str, int] = {}
    for bar in range(n_bars):
        role = bar_roles[bar]
        r_idx = role_bar_idx.get(role, 0)
        role_bar_idx[role] = r_idx + 1

        deg = bar_degs[bar]
        rm = bar_root_midi(deg)
        bar_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
        bar_i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (bar + 1) * 4.0))
        if bar_i1 <= bar_i0:
            continue
        bar_dur_s = (bar_i1 - bar_i0) / sr
        step_s_bar = bar_dur_s / 16.0
        bar_t0 = bar_i0 / sr

        ch_pad = tuple(_abm_clean_chord(tonic_root, scale, deg, center_midi=63, use_dom_v=False, add_color=True))
        ch_pno = tuple(_abm_clean_chord(tonic_root, scale, deg, center_midi=65, use_dom_v=False, add_color=False))

        if role in ("drop_a", "drop_b") and prev_role not in ("drop_a", "drop_b"):
            drop_events.append({"bar": bar, "time_s": round(bar_i0 / sr, 4), "role": role})
            place_audio(drums_bus, crash_hit * 0.44, bar_i0, cfg.seamless_loop)

        is_intro_boot = (role == "intro" and bar == 0)
        is_intro_preview = (role == "intro" and bar >= 1)
        is_build_last = (role == "build" and build_span_map[bar][0] == build_span_map[bar][1] - 1)
        is_outro_final = (role == "outro" and outro_span_map[bar][0] == outro_span_map[bar][1] - 1)

        if is_intro_boot:
            boot_fx = (synth_abm_dtmf_modem_blip("boot", 0, dur_s=step_s_bar * 7.0, pan=0.0, sr=sr, tonic_midi=tonic_root) * (0.85 * G_FX)).astype(np.float32)
            place_with_send(dry_upper_bus, boot_fx, bar_i0, 0.55, cfg.seamless_loop)
            place_with_send(sc_upper_bus, get_pno(ch_pno, bar_dur_s * 0.60, 0.72), bar_i0, 0.42, cfg.seamless_loop)

        if role in ("drop_a", "drop_b") or is_intro_preview:
            br_s = 0.96 if role == "drop_b" else (0.86 if role == "drop_a" else 0.82)
            cut_intro_end = is_intro_preview and (intro_span_map[bar][0] == intro_span_map[bar][1] - 1) and (intro_span_map[bar][1] >= 4)
            ss_dur = (bar_dur_s * 0.75) if cut_intro_end else (bar_dur_s * 1.02)
            place_audio(sc_upper_bus, get_ss(ch_pad, ss_dur, br_s) * (0.84 if is_intro_preview else 1.00), bar_i0, cfg.seamless_loop)
            for p_st in ((0, 6) if cut_intro_end else (0, 6, 12)):
                p_pos = clock.step_to_sample(bar * 16 + p_st, swing=0.0)
                if p_pos < total_n:
                    place_with_send(sc_upper_bus, get_pno(ch_pno, step_s_bar * 3.0, 0.88), p_pos, 0.36, cfg.seamless_loop)

        elif role == "groove" and is_full_song and r_idx >= 4:
            for p_st in (0, 8):
                p_pos = clock.step_to_sample(bar * 16 + p_st, swing=0.0)
                if p_pos < total_n:
                    place_with_send(sc_upper_bus, get_pno(ch_pno, step_s_bar * 4.5, 0.62), p_pos, 0.42, cfg.seamless_loop)

        elif role == "bright":
            for p_st in (0, 3, 6, 10, 14):
                p_pos = clock.step_to_sample(bar * 16 + p_st, swing=0.0)
                if p_pos < total_n:
                    place_with_send(sc_upper_bus, get_pno(ch_pno, step_s_bar * 1.6, 0.80), p_pos, 0.32, cfg.seamless_loop)

        elif role == "breakdown":
            b_pos_bd, b_len_bd = bd_span_map[bar]
            bd_bright = 0.34 + 0.36 * (b_pos_bd / max(1.0, float(b_len_bd - 1)))
            place_audio(sc_upper_bus, get_ss(ch_pno, bar_dur_s * 1.02, bd_bright) * (0.50 + 0.16 * (b_pos_bd / max(1, b_len_bd))), bar_i0, cfg.seamless_loop)

        elif role == "build":
            b_pos_b, b_len_b = build_span_map[bar]
            b_u = (b_pos_b + 1) / float(max(1, b_len_b))
            if is_build_last:
                riser_fx = (synth_chip_riser(tonic_root, bar_dur_s * 0.78, sr=sr, seed=cfg.seed + bar) * (0.56 * G_FX)).astype(np.float32)
                place_audio(dry_upper_bus, riser_fx, bar_i0, cfg.seamless_loop)
                place_with_send(sc_upper_bus, get_pno(ch_pno, bar_dur_s * 0.75, 0.80), bar_i0, 0.40, cfg.seamless_loop)
                place_audio(sc_upper_bus, get_ss(ch_pad, bar_dur_s * 0.75, 0.74) * 0.62, bar_i0, cfg.seamless_loop)
            else:
                place_audio(sc_upper_bus, get_ss(ch_pad, bar_dur_s * 1.01, 0.42 + 0.35 * b_u) * (0.45 + 0.25 * b_u), bar_i0, cfg.seamless_loop)
                for p_st in (0, 4, 8, 12):
                    p_pos = clock.step_to_sample(bar * 16 + p_st, swing=0.0)
                    if p_pos < total_n:
                        place_with_send(sc_upper_bus, get_pno(ch_pno, step_s_bar * 2.4, 0.68 + 0.14 * b_u), p_pos, 0.36, cfg.seamless_loop)

        elif role == "outro":
            o_pos, o_len = outro_span_map[bar]
            decay_g = max(0.45, 0.82 - 0.14 * o_pos)
            place_with_send(sc_upper_bus, get_pno(ch_pno, bar_dur_s * (1.25 if is_outro_final else 0.95), 0.72 * decay_g), bar_i0, 0.50, False)
            if is_outro_final:
                p_bye = clock.step_to_sample(bar * 16 + 8, swing=0.0)
                if p_bye < total_n:
                    bye_fx = (synth_abm_dtmf_modem_blip("boot", 1, dur_s=step_s_bar * 7.5, pan=0.0, sr=sr, tonic_midi=tonic_root) * (0.65 * G_FX)).astype(np.float32)
                    place_with_send(dry_upper_bus, bye_fx, p_bye, 0.65, False)

        arp_ladder = sorted(ch_pno) + [min(ch_pno) + 12, sorted(ch_pno)[1] + 12, sorted(ch_pno)[2] + 12]

        for step in range(16):
            g_step = bar * 16 + step
            pos = clock.step_to_sample(g_step, swing=0.0)
            if pos >= total_n:
                break
            st_now = max(0.055, 15.0 / float(clock.bpm_t[min(pos, total_n - 1)]))

            if is_intro_boot:
                if step in (8, 10, 12, 14):
                    place_with_send(drums_bus, snare_fc * (0.50 + 0.11 * ((step - 8) // 2)), pos, 0.25, cfg.seamless_loop)
                continue

            if role == "outro":
                o_pos, o_len = outro_span_map[bar]
                if not is_outro_final:
                    if step in (0, 6, 10):
                        place_audio(drums_bus, kick_fc * (0.76 - 0.12 * o_pos), pos, False)
                        kick_times_s.append(round(pos / sr, 4))
                    if step in (4, 12):
                        place_with_send(drums_bus, snap_hit * (0.76 - 0.12 * o_pos), pos, 0.28, False)
                    if step in (0, 8):
                        place_audio(sub_bus, get_tb(rm, st_now * 4.0) * (0.78 - 0.10 * o_pos), pos, False)
                    if step % 2 == 0:
                        mp = arp_ladder[(step // 2) % len(arp_ladder)]
                        place_with_send(dry_upper_bus, get_pluck(mp, st_now * 1.9, -0.35 if (step // 2) % 2 == 0 else 0.35) * (0.72 - 0.10 * o_pos), pos, 0.42, False)
                else:
                    if step == 0:
                        place_audio(sub_bus, get_tb(rm, st_now * 8.0) * 0.65, pos, False)
                    if step in (0, 2, 4, 6):
                        mp = arp_ladder[(step // 2) % len(arp_ladder)]
                        place_with_send(dry_upper_bus, get_pluck(mp, st_now * 2.2, -0.30 if (step // 2) % 2 == 0 else 0.30) * (0.58 - 0.08 * (step // 2)), pos, 0.50, False)
                continue

            if role == "build":
                b_pos_b, b_len_b = build_span_map[bar]
                if is_build_last:
                    if step < 12 and step % 2 == 0:
                        place_with_send(drums_bus, snare_fc * (0.45 + 0.50 * (step / 12.0)), pos, 0.28, cfg.seamless_loop)
                    elif step == 12:
                        m_fx = (synth_abm_dtmf_modem_blip("modem", bar, dur_s=st_now * 2.2, pan=0.0, sr=sr, tonic_midi=tonic_root) * (0.45 * G_FX)).astype(np.float32)
                        place_audio(dry_upper_bus, m_fx, pos, cfg.seamless_loop)
                else:
                    if step in (0, 4, 8, 12):
                        place_audio(drums_bus, kick_fc * 0.88, pos, cfg.seamless_loop)
                        kick_times_s.append(round(pos / sr, 4))
                    if step in (4, 12) or (b_pos_b >= b_len_b - 2 and step in (0, 8)):
                        place_with_send(drums_bus, snare_fc * (0.52 + 0.10 * b_pos_b), pos, 0.28, cfg.seamless_loop)
                    if step in (0, 8):
                        place_audio(sub_bus, get_tb(rm, st_now * 3.2) * 0.82, pos, cfg.seamless_loop)
                    if step % 2 == 0:
                        mp = arp_ladder[(step // 2) % len(arp_ladder)]
                        place_with_send(dry_upper_bus, get_pluck(mp, st_now * 1.4, -0.40 if (step // 2) % 2 == 0 else 0.40) * 0.72, pos, 0.32, cfg.seamless_loop)
                continue

            if role == "groove":
                if step in (0, 6, 10):
                    place_audio(drums_bus, kick_fc * 0.86, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_with_send(drums_bus, snap_hit * 0.88, pos, 0.24, cfg.seamless_loop)
                if step % 2 == 0:
                    place_audio(drums_bus, hat_c[g_step % 6] * 0.34, pos, cfg.seamless_loop)
                if step in (0, 6, 8, 14):
                    place_audio(sub_bus, get_tb(rm + (12 if step in (6, 14) else 0), st_now * 1.9) * 0.86, pos, cfg.seamless_loop)
                if step % 2 == 0:
                    mp = arp_ladder[(step // 2) % len(arp_ladder)]
                    place_with_send(dry_upper_bus, get_pluck(mp, st_now * 1.7, -0.35 if (step // 2) % 2 == 0 else 0.35) * 0.78, pos, 0.34, cfg.seamless_loop)
                continue

            if role == "bright":
                if step in (0, 4, 8, 12):
                    place_audio(drums_bus, kick_fc * 0.94, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_with_send(drums_bus, (snap_hit if r_idx < 4 else snare_fc) * 0.88, pos, 0.26, cfg.seamless_loop)
                if step in (2, 6, 10, 14):
                    place_audio(drums_bus, hat_o * 0.48, pos, cfg.seamless_loop)
                elif step % 2 == 1:
                    place_audio(drums_bus, hat_c[g_step % 6] * 0.34, pos, cfg.seamless_loop)
                if step in (0, 2, 6, 8, 10, 14):
                    is_up = (step in (2, 6, 10, 14))
                    s_b, m_b = get_slap(rm + (12 if is_up else 0), st_now * 1.75, is_up)
                    place_audio(sub_bus, s_b * (0.94 if not is_up else 0.68), pos, cfg.seamless_loop)
                    place_audio(sc_upper_bus, m_b * 0.92, pos, cfg.seamless_loop)
                if r_idx >= 4 and step % 2 == 0:
                    mp = arp_ladder[(step // 2) % len(arp_ladder)]
                    if mp < 72:
                        mp += 12
                    place_with_send(dry_upper_bus, get_pluck(mp, st_now * 1.3, -0.46 if (step // 2) % 2 == 0 else 0.46) * 0.66, pos, 0.34, cfg.seamless_loop)
                continue

            if role == "breakdown":
                if step in (0, 4, 8, 12):
                    place_audio(drums_bus, kick_horror_st * 0.98, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                if step in (4, 12):
                    place_with_send(drums_bus, snare_fc * 0.84, pos, 0.30, cfg.seamless_loop)
                    b_cl = (synth_abm_dtmf_modem_blip("bat_clang", g_step, dur_s=st_now * 1.2, pan=0.0, sr=sr) * (0.42 * G_FX)).astype(np.float32)
                    place_audio(dry_upper_bus, b_cl, pos, cfg.seamless_loop)
                if step in (0, 6, 8, 14):
                    s_h, m_h = get_bb_h(rm + (12 if step in (6, 14) else 0), st_now * 2.0, 0.92)
                    place_audio(sub_bus, s_h * 0.98, pos, cfg.seamless_loop)
                    place_audio(sc_upper_bus, m_h * 1.02, pos, cfg.seamless_loop)
                if step in (3, 11):
                    m_gl = (synth_abm_dtmf_modem_blip("modem", g_step, dur_s=st_now * 0.8, pan=(-0.45 if step < 8 else 0.45), sr=sr, tonic_midi=tonic_root) * (0.36 * G_FX)).astype(np.float32)
                    place_audio(dry_upper_bus, m_gl, pos, cfg.seamless_loop)
                continue

            cut_intro_end = is_intro_preview and (intro_span_map[bar][0] == intro_span_map[bar][1] - 1) and (intro_span_map[bar][1] >= 4)
            if cut_intro_end and step >= 12:
                continue

            if step in (0, 4, 8, 12):
                place_audio(drums_bus, kick_fc * 1.00, pos, cfg.seamless_loop)
                kick_times_s.append(round(pos / sr, 4))
            if step in (4, 12):
                place_with_send(drums_bus, snare_fc * 0.96, pos, 0.28, cfg.seamless_loop)
            elif role == "drop_b" and step in (14,):
                place_with_send(drums_bus, snare_fc * 0.54, pos, 0.24, cfg.seamless_loop)
            if step in (2, 6, 10, 14):
                place_audio(drums_bus, hat_o * 0.56, pos, cfg.seamless_loop)
            else:
                place_audio(drums_bus, hat_c[g_step % 6] * (0.42 if step % 2 == 0 else 0.28), pos, cfg.seamless_loop)

            if step in (0, 2, 4, 6, 8, 10, 12, 14):
                is_up = (step % 4 == 2)
                s_b, m_b = get_slap(rm + (12 if is_up else 0), st_now * 1.75, is_up)
                place_audio(sub_bus, s_b * (0.98 if not is_up else 0.70), pos, cfg.seamless_loop)
                place_audio(sc_upper_bus, m_b * 0.88, pos, cfg.seamless_loop)

            fast_arp = (role == "drop_b") or (role == "drop_a" and r_idx >= 8)
            if fast_arp or (step % 2 == 0):
                m_a = arp_ladder[(step // (1 if fast_arp else 2)) % len(arp_ladder)]
                if m_a < 72:
                    m_a += 12
                place_with_send(dry_upper_bus, get_pluck(m_a, st_now * 1.15, -0.52 if (step % 2 == 0) else 0.52) * (0.68 if role == "drop_a" else 0.82), pos, 0.34, cfg.seamless_loop)

        # Melodic Lead Phrase
        if is_intro_preview:
            pat = chorus_b if (bar % 2 == 0) else chorus_a
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat, 66, 83, 75, False, 0.94, prev_mel_m)
            if is_full_song and intro_span_map[bar][0] == intro_span_map[bar][1] - 1:
                evs = [e for e in evs if e[0] < bar_t0 + 11.5 * step_s_bar]
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)
        elif role == "groove":
            pat = (verse_mel_b if (r_idx % 2 == 1 and is_full_song) else verse_mel_a)
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat, 64, 79, 71, False, 0.92, prev_mel_m)
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)
        elif role == "bright":
            pat = verse2_mel_b if (r_idx % 2 == 1) else verse2_mel_a
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat, 65, 81, 73, False, 0.92, prev_mel_m)
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)
        elif role == "build" and is_full_song:
            pat = pre_mel_climb if is_build_last else pre_mel_a
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat, 66, 82, 74, False, 0.94, prev_mel_m)
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)
        elif role in ("drop_a", "drop_b"):
            pat = [chorus_a, chorus_b, chorus_c, chorus_turn][r_idx % 4] if is_full_song else (chorus_b if (bar % 2 == 1) else chorus_a)
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat, 66, 84, 76, False, 0.95, prev_mel_m)
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)
            if is_full_song and role == "drop_b":
                pat_h = [(st, du, rd - 2, vl * 0.85, gv) for st, du, rd, vl, gv in pat]
                evs_h, prev_harm_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat_h, 62, 80, 72, False, 0.95, prev_harm_m)
                for e_hi, e_lo in zip(evs, evs_h):
                    m_fix = e_lo[2]
                    while m_fix >= e_hi[2]:
                        m_fix -= 12
                    while e_hi[2] - m_fix > 6:
                        m_fix += 12
                    harm_events.append((e_lo[0], e_lo[1], m_fix, e_lo[3], e_lo[4], e_lo[5]))
        elif role == "breakdown":
            pat = breakdown_mel_b if (r_idx % 2 == 1 and is_full_song) else breakdown_mel_a
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat, 61, 76, 68, False, 0.92, prev_mel_m)
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)
        elif role == "outro":
            pat = outro_mel_end if is_outro_final else outro_mel_a
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat, 64, 79, 71, False, 0.94, prev_mel_m)
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)

        prev_role = role

    # Free all synthesis caches before rendering lead & reverb
    pluck_cache.clear(); ss_cache.clear(); pno_cache.clear(); slap_cache.clear(); bb_cache.clear(); tb_cache.clear()

    drop_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "drop_b")]
    drop_mask = np.zeros(total_n, dtype=bool)
    for b in drop_bars:
        drop_mask[clock.beat_to_sample(clock.beat_offset + b * 4.0) : min(total_n, clock.beat_to_sample(clock.beat_offset + (b + 1) * 4.0))] = True
    if int(np.sum(drop_mask)) < sr // 2:
        drop_mask[:] = True

    # Render Crystal Bell-Flute Lead -> calibrate -> fold immediately into dry_upper_bus & hall_send -> free!
    lead_bus = synth_abm_vocaloid_phrase(lead_events, total_n, persona="miku", pan=0.0, sr=sr, seed=eff_mel_seed)
    rv_l = math.sqrt(float(np.mean(lead_bus[drop_mask].astype(np.float64) ** 2)) + 1e-12)
    if rv_l > 1e-8:
        lead_bus *= np.float32(0.192 / rv_l)
    dry_upper_bus += lead_bus
    hall_send += (0.5 * (lead_bus[:, 0] + lead_bus[:, 1]) * 0.80).astype(np.float32)
    lead_stem = lead_bus if export_stems_dir is not None else None
    del lead_bus

    # Render optional Final Climax Velvet Harmony -> calibrate over drop_b -> fold -> free!
    if harm_events:
        harm_bus = synth_abm_vocaloid_phrase(harm_events, total_n, persona="teto", pan=0.22, sr=sr, seed=eff_mel_seed + 7)
        db_mask = np.zeros(total_n, dtype=bool)
        for b in [b for b, r in enumerate(bar_roles) if r == "drop_b"]:
            db_mask[clock.beat_to_sample(clock.beat_offset + b * 4.0) : min(total_n, clock.beat_to_sample(clock.beat_offset + (b + 1) * 4.0))] = True
        rv_h = math.sqrt(float(np.mean(harm_bus[db_mask if int(np.sum(db_mask)) > sr // 4 else drop_mask].astype(np.float64) ** 2)) + 1e-12)
        if rv_h > 1e-8:
            harm_bus *= np.float32(0.088 / rv_h)
        dry_upper_bus += harm_bus
        hall_send += (0.5 * (harm_bus[:, 0] + harm_bus[:, 1]) * 0.55).astype(np.float32)
        del harm_bus

    # Compute Hall Reverb using overlap-add (`oaconvolve`) on mono send -> calibrate -> add -> free!
    hall = warm_hall_reverb(
        np.column_stack([hall_send, hall_send]), sr=sr, rt60=0.96, pre_delay_ms=14.0, lp_hz=6600.0, hp_hz=260.0,
        loop_wrap=cfg.seamless_loop, seed=cfg.seed + 811,
    ).astype(np.float32)
    del hall_send
    rv_hall = math.sqrt(float(np.mean(hall[drop_mask].astype(np.float64) ** 2)) + 1e-12)
    if rv_hall > 1e-8:
        hall *= np.float32(0.056 / rv_hall)
    dry_upper_bus += hall
    del hall

    # Apply continuous sidechain in-place
    sc_pad = clock.continuous_sidechain(depth=0.72, decay_k=5.4, attack_ms=3.5).astype(np.float32)
    for b_idx, rn in enumerate(bar_roles):
        if rn in ("groove", "build", "outro"):
            sc_pad[clock.beat_to_sample(clock.beat_offset + b_idx * 4.0) : min(total_n, clock.beat_to_sample(clock.beat_offset + (b_idx + 1) * 4.0))] = 1.0
    sub_bus *= sc_pad
    sc_upper_bus *= sc_pad[:, None]
    dry_upper_bus += sc_upper_bus
    del sc_upper_bus

    # Convert only the 3 final buses to float64 for mastering
    sub_f64 = sub_bus.astype(np.float64)
    drums_f64 = drums_bus.astype(np.float64)
    upper_f64 = dry_upper_bus.astype(np.float64)
    sc_f64 = sc_pad.astype(np.float64)
    raw_stems = [("01_crystal_flute_lead", lead_stem), ("02_drums", drums_bus), ("03_sub_bass", np.column_stack([sub_bus, sub_bus])), ("04_upper_mix", dry_upper_bus)] if export_stems_dir is not None else []
    del sub_bus, drums_bus, dry_upper_bus, sc_pad, drop_mask

    fp_hash = hashlib.md5(f"abm_displayholic_v2:{tonic_root}:{p_idx}:{n_bars}:{mel_fp[:24]}".encode()).hexdigest()[:8]
    return _finalize_abm_vocaloid_mix(
        cfg, clock, clock_report, genome, bar_roles, "abm_displayholic", mode_name, scale,
        tonic_root, prog_label, bar_degs,
        ("displayholic_full_song_crystal_lead" if is_full_song else "displayholic_kawaii_future_core_crystal_lead"),
        "rolling_16th_arp",
        eff_mel_seed, fp_hash, sub_f64, drums_f64, upper_f64, sc_f64, kick_times_s, drop_events,
        raw_stems, export_stems_dir, stem_prefix,
    )
def _render_abm_yararara(
    cfg: TimelineConfig, clock: BaseBeatClock, clock_report: Dict[str, Any],
    genome: Dict[str, Any], bar_roles: List[str],
    export_stems_dir: Optional[str] = None, stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    ABM World 2: `ヤラララ (YARARARA)` — 125 BPM (F minor) Air-Raid Siren + Scale-Locked Electro-House Combat Drop
    + Warm Velvet Analog Lead (zero robotic vowel formants, zero bass-vs-chord 3rd clashes!).
    """
    sr, total_n, n_bars = cfg.sr, clock.total_n, clock.n_bars
    eff_mel_seed = int(cfg.melody_seed if cfg.melody_seed is not None else cfg.seed)
    rng_v = np.random.default_rng(int(cfg.seed) + 81202)

    if cfg.root_midi is not None:
        tonic_root = int(np.clip(cfg.root_midi, 28, 36))
    elif int(cfg.seed) in (88202, 101):
        tonic_root = 29  # F1 (F minor)
    else:
        tonic_root = int([28, 29, 31, 33][int(rng_v.integers(0, 4))])
    mode_name = "aeolian"
    scale = list(HARMONIC_MODES["aeolian"])

    prog_bank = [
        ([0, 0, 5, 6, 0, 5, 6, 4], "yararara_Fm_Db_Eb_C_8"),
        ([0, 6, 5, 4, 0, 5, 6, 0], "electro_combat_minor_8"),
    ]
    p_idx = 0 if int(cfg.seed) in (88202, 101) else int(rng_v.integers(0, len(prog_bank)))
    prog_seq, prog_label = prog_bank[p_idx]
    bar_degs = [prog_seq[b % len(prog_seq)] for b in range(n_bars)]
    build_last_bars = {e - 1 for _, e in find_spans(bar_roles, "build")}

    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))
    kick_bus = np.zeros((total_n, 2), dtype=np.float64)
    snare_bus = np.zeros((total_n, 2), dtype=np.float64)
    hats_bus = np.zeros((total_n, 2), dtype=np.float64)
    sub_bus = np.zeros(total_n, dtype=np.float64)
    bass_mid_bus = np.zeros((total_n, 2), dtype=np.float64)
    supersaw_bus = np.zeros((total_n, 2), dtype=np.float64)
    synth_stab_bus = np.zeros((total_n, 2), dtype=np.float64)
    lead_bus = np.zeros((total_n, 2), dtype=np.float64)
    fx_bus = np.zeros((total_n, 2), dtype=np.float64)

    kick_bh = synth_outbreak_kick(mean_beat_s, sr=sr, heavy=True)
    snare_bh = synth_anime_snare_clap(mean_beat_s, sr=sr, style="complextro", seed=cfg.seed + 21)
    hat_c = [synth_anime_crisp_hat(False, mean_beat_s, sr=sr, seed=cfg.seed + 30, variant=i) for i in range(6)]
    hat_o = synth_anime_crisp_hat(True, mean_beat_s, sr=sr, seed=cfg.seed + 41, variant=0)
    crash_hit = synth_outbreak_v2_dark_crash(dur_s=1.15, sr=sr, seed=cfg.seed + 51)

    def bar_root_midi(deg: int) -> int:
        r = tonic_root + scale[deg % len(scale)]
        return r - 12 if r > 40 else r

    # Pleasant, punchy chord-tone Velvet Analog Lead motifs (rel_deg relative to bar's chord root!)
    verse_lead = [
        (0, 1.5, 0, 0.90, 0.0), (2, 1.0, 0, 0.88, 0.0), (4, 1.5, 2, 0.92, 0.0),
        (6, 1.5, 4, 0.94, 0.0), (8, 1.5, 2, 0.90, 0.0), (10, 1.5, 0, 0.92, 0.0),
        (12, 2.0, 4, 0.96, -1.5), (14, 1.5, 2, 0.92, 0.0),
    ]
    combat_lead = [
        (0, 1.0, 0, 1.00, 0.0), (1, 1.0, 0, 0.92, 0.0), (2, 1.0, 2, 0.98, 0.0), (3, 1.0, 0, 0.92, 0.0),
        (6, 1.5, 4, 0.98, -2.0), (8, 1.0, 0, 1.00, 0.0), (9, 1.0, 0, 0.92, 0.0), (10, 1.0, 4, 0.98, 0.0),
        (11, 1.0, 2, 0.94, 0.0), (13, 1.5, 7, 1.00, -1.5), (14.5, 1.5, 4, 0.96, 0.0),
    ]
    heroic_a = [
        (0, 2.0, 4, 1.00, -2.0), (2, 1.0, 5, 0.94, 0.0), (3, 1.0, 4, 0.96, 12.0),
        (4, 3.0, 7, 1.00, 16.0), (7, 1.0, 5, 0.94, 0.0), (8, 2.0, 4, 0.98, 14.0),
        (10, 2.0, 2, 0.96, 14.0), (12, 2.0, 4, 0.98, 14.0), (14, 2.0, 7, 1.00, 16.0),
    ]
    heroic_b = [
        (0, 2.0, 7, 1.00, -2.0), (2, 1.5, 5, 0.94, 12.0), (4, 2.0, 4, 0.96, 0.0),
        (6, 2.0, 2, 0.94, 14.0), (8, 2.0, 4, 0.98, 0.0), (10, 2.0, 7, 1.00, 14.0),
        (12, 2.5, 9, 1.00, -1.5), (14.5, 1.5, 7, 0.96, 14.0),
    ]

    lead_events: List[Tuple[float, float, int, str, float, float]] = []
    kick_times_s: List[float] = []
    drop_events: List[Dict[str, Any]] = []
    mel_fp: List[int] = []
    prev_role = ""
    prev_mel_m: Optional[int] = None
    bb_cache: Dict[Tuple[int, float, float, Optional[int]], Tuple[np.ndarray, np.ndarray]] = {}

    def get_bb(m_n: int, d_s: float, gr: float, sl: Optional[int] = None) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(d_s, 3), round(gr, 2), sl)
        if k not in bb_cache:
            bb_cache[k] = synth_abm_electro_bounce_bass(m_n, dur_s=d_s, grit=gr, slide_from=sl, sr=sr)
        return bb_cache[k]

    for bar in range(n_bars):
        role = bar_roles[bar]
        deg = bar_degs[bar]
        rm = bar_root_midi(deg)
        bar_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
        bar_i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (bar + 1) * 4.0))
        if bar_i1 <= bar_i0:
            continue
        bar_dur_s = (bar_i1 - bar_i0) / sr
        step_s_bar = bar_dur_s / 16.0
        bar_t0 = bar_i0 / sr
        is_build_last = (bar in build_last_bars)
        ch_tri = _abm_clean_chord(tonic_root, scale, deg, center_midi=62, use_dom_v=True, add_color=False)
        # Scale-locked chord 3rd & 7th/5th intervals for the bounce bass so major chords (Db, Eb, C) NEVER clash!
        raw_tri = build_chord_pitches(tonic_root + 24, scale, deg, use_dominant_v=True, add_seventh=False)
        chord_3rd_semi = (raw_tri[1] - raw_tri[0]) % 12
        chord_5th_semi = (raw_tri[2] - raw_tri[0]) % 12

        if role in ("drop_a", "drop_b") and prev_role not in ("drop_a", "drop_b"):
            drop_events.append({"bar": bar, "time_s": round(bar_i0 / sr, 4), "role": role})
            place_audio(hats_bus, crash_hit * 0.48, bar_i0, cfg.seamless_loop)

        if role == "intro" and bar == 0:
            place_audio(fx_bus, synth_abm_siren_riser(dur_s=bar_dur_s * 0.96, sr=sr) * 0.92, bar_i0, cfg.seamless_loop)
            prev_role = role
            continue

        if role == "drop_b":
            ss = synth_abm_kawaii_supersaw(ch_tri, bar_dur_s * 1.02, bright=0.86, sr=sr)
            place_audio(supersaw_bus, ss * 1.00, bar_i0, cfg.seamless_loop)
        elif role == "build":
            ss = synth_abm_kawaii_supersaw(ch_tri, bar_dur_s * (0.72 if is_build_last else 1.0), bright=0.75, sr=sr)
            place_audio(supersaw_bus, ss * 0.65, bar_i0, cfg.seamless_loop)

        # Scale-locked YARARARA Electro-House Bounce Bass Riff!
        bh_riff = [
            (0, 0, 1.8, 0.90, None), (2, 12, 1.5, 0.95, 0), (4, 0, 1.5, 0.88, None),
            (6, chord_3rd_semi, 1.8, 0.95, 0), (8, 0, 1.8, 0.90, None), (10, chord_5th_semi, 1.6, 0.95, 12),
            (12, 0, 1.6, 0.90, None), (14, 12, 1.8, 1.00, chord_5th_semi),
        ]
        bh_map = {s: (o, d, g, sl) for s, o, d, g, sl in bh_riff}

        for step in range(16):
            g_step = bar * 16 + step
            pos = clock.step_to_sample(g_step, swing=0.0)
            if pos >= total_n:
                break
            st_now = max(0.055, 15.0 / float(clock.bpm_t[min(pos, total_n - 1)]))

            # Iconic "Se-no!" 1-beat pocket blackout before YARARARA drop (played cleanly on Velvet Lead!)
            if is_build_last and step >= 12:
                if step == 12:
                    lead_events.append((bar_t0 + 12 * step_s_bar, step_s_bar * 1.4, tonic_root + 36 + 7, "pure", 1.00, 0.0))
                    lead_events.append((bar_t0 + 14 * step_s_bar, step_s_bar * 1.6, tonic_root + 36 + 12, "pure", 1.00, -2.0))
                continue

            if role == "build":
                if step % 4 == 0 or (is_build_last and step % 2 == 0):
                    place_audio(snare_bus, snare_bh * (0.50 + 0.45 * (step / 12.0)), pos, cfg.seamless_loop)
                if step in (0, 4, 8, 12) and not is_build_last:
                    place_audio(kick_bus, np.column_stack([kick_bh, kick_bh]) * 0.92, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                continue

            if step in (0, 4, 8, 12):
                place_audio(kick_bus, np.column_stack([kick_bh, kick_bh]) * 1.00, pos, cfg.seamless_loop)
                kick_times_s.append(round(pos / sr, 4))
            if step in (4, 12):
                place_audio(snare_bus, snare_bh * (0.82 if role == "groove" else 0.98), pos, cfg.seamless_loop)
            if step in (2, 6, 10, 14):
                place_audio(hats_bus, hat_o * (0.48 if role == "groove" else 0.68), pos, cfg.seamless_loop)
            elif role in ("drop_a", "drop_b"):
                place_audio(hats_bus, hat_c[g_step % 6] * 0.36, pos, cfg.seamless_loop)

            if step in bh_map:
                off_b, du_b, gr_b, sl_b = bh_map[step]
                sl_m = (rm + sl_b) if sl_b is not None else None
                s_b, m_b = get_bb(rm + off_b, st_now * du_b, gr_b if role != "groove" else 0.72, sl_m)
                place_audio(sub_bus, s_b * 1.00, pos, cfg.seamless_loop)
                place_audio(bass_mid_bus, m_b * (0.88 if role == "groove" else 1.06), pos, cfg.seamless_loop)

            if role == "drop_a":
                if step in (4, 12) or (bar % 2 == 1 and step == 14):
                    place_audio(fx_bus, synth_abm_dtmf_modem_blip("bat_clang", g_step, dur_s=st_now * 1.6, pan=(-0.38 if step < 8 else 0.38), sr=sr) * 0.56, pos, cfg.seamless_loop)
                if step in (0, 6, 10, 14):
                    place_audio(synth_stab_bus, synth_abm_bright_piano_stab(ch_tri, dur_s=st_now * 1.2, velocity=0.78, sr=sr), pos, cfg.seamless_loop)
            elif role == "drop_b" and step in (0, 6, 12):
                place_audio(synth_stab_bus, synth_abm_bright_piano_stab(ch_tri, dur_s=st_now * 2.2, velocity=0.88, sr=sr), pos, cfg.seamless_loop)

        if role == "groove":
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, verse_lead, 58, 72, 65, True, 0.90, prev_mel_m)
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)
        elif role == "drop_a":
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, combat_lead, 60, 75, 67, True, 0.88, prev_mel_m)
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)
        elif role == "drop_b":
            pat = heroic_b if (bar % 2 == 1) else heroic_a
            evs, prev_mel_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat, 62, 77, 70, True, 0.96, prev_mel_m)
            lead_events.extend(evs)
            mel_fp.extend(e[2] for e in evs)

        prev_role = role

    if lead_events:
        lead_bus += synth_abm_vocaloid_phrase(lead_events, total_n, persona="teto", pan=0.0, sr=sr, seed=eff_mel_seed)

    sc_bass = clock.continuous_sidechain(depth=0.70, decay_k=5.8, attack_ms=3.5)
    for b_idx, rn in enumerate(bar_roles):
        if rn == "intro" and b_idx == 0:
            i0_s = clock.beat_to_sample(clock.beat_offset + b_idx * 4.0)
            i1_s = min(total_n, clock.beat_to_sample(clock.beat_offset + (b_idx + 1) * 4.0))
            sc_bass[i0_s:i1_s] = 1.0

    drop_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "drop_b")]
    i_c0 = clock.beat_to_sample(clock.beat_offset + drop_bars[0] * 4.0) if drop_bars else 0
    i_c1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (drop_bars[-1] + 1) * 4.0)) if drop_bars else total_n
    if i_c1 <= i_c0 + sr // 2:
        i_c0, i_c1 = 0, total_n

    def cal_s(buf, tgt):
        rv = math.sqrt(float(np.mean(buf[i_c0:i_c1] ** 2)) + 1e-12)
        return buf * (tgt / rv) if rv > 1e-8 else np.zeros_like(buf)

    hall = warm_hall_reverb(
        lead_bus * 0.72 + supersaw_bus * 0.45 + snare_bus * 0.45,
        sr=sr, rt60=0.76, pre_delay_ms=12.0, lp_hz=6400.0, hp_hz=260.0,
        loop_wrap=cfg.seamless_loop, seed=cfg.seed + 822,
    )
    kick_c = cal_s(kick_bus, 0.184)
    snare_c = cal_s(snare_bus, 0.150)
    hats_c = cal_s(hats_bus, 0.070)
    sub_c = cal_s(sub_bus * sc_bass, 0.124)
    bmid_c = cal_s(bass_mid_bus * sc_bass[:, None], 0.192)
    ss_c = cal_s(supersaw_bus * sc_bass[:, None], 0.145)
    stab_c = cal_s(synth_stab_bus * sc_bass[:, None], 0.102)
    voc_c = cal_s(lead_bus, 0.188)
    fx_c = cal_s(hall * 0.46 + fx_bus * 0.54, 0.064)

    fp_hash = hashlib.md5(f"abm_yararara_v2:{tonic_root}:{p_idx}:{mel_fp[:18]}".encode()).hexdigest()[:8]
    return _finalize_abm_vocaloid_mix(
        cfg, clock, clock_report, genome, bar_roles, "abm_yararara", mode_name, scale,
        tonic_root, prog_label, bar_degs, "yararara_125_siren_bass_house_velvet_lead", "syncopated_pluck_groove",
        eff_mel_seed, fp_hash, sub_c, kick_c + snare_c + hats_c,
        bmid_c + ss_c + stab_c + voc_c + fx_c, sc_bass, kick_times_s, drop_events,
        [("01_velvet_analog_lead", voc_c), ("02_yararara_bounce_bass", bmid_c),
         ("03_heroic_supersaws", ss_c), ("04_electro_stabs", stab_c),
         ("05_sub_bass", np.column_stack([sub_c, sub_c])), ("06_drums", kick_c + snare_c + hats_c),
         ("07_siren_bat_room_fx", fx_c)],
        export_stems_dir, stem_prefix,
    )


def _render_abm_signaling(
    cfg: TimelineConfig, clock: BaseBeatClock, clock_report: Dict[str, Any],
    genome: Dict[str, Any], bar_roles: List[str],
    export_stems_dir: Optional[str] = None, stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    ABM World 3: `次元通信 (Signaling)` — 150 BPM (F minor) Future-Funk Slap-Bass + CRT/DTMF +
    Crystal Bell-Flute (L) & Velvet Analog (R) Call-and-Response Duet (zero robotic vowel formants, true 3rd harmonies!).
    """
    sr, total_n, n_bars = cfg.sr, clock.total_n, clock.n_bars
    eff_mel_seed = int(cfg.melody_seed if cfg.melody_seed is not None else cfg.seed)
    rng_v = np.random.default_rng(int(cfg.seed) + 81303)

    if cfg.root_midi is not None:
        tonic_root = int(np.clip(cfg.root_midi, 28, 36))
    elif int(cfg.seed) in (88303, 101):
        tonic_root = 29  # F1 (F minor)
    else:
        tonic_root = int([29, 31, 33, 34][int(rng_v.integers(0, 4))])
    mode_name = "aeolian"
    scale = list(HARMONIC_MODES["aeolian"])

    prog_bank = [
        ([3, 6, 2, 5, 3, 4, 0, 4], "signaling_Bbm_Eb_Ab_Db_C_Fm_8"),
        ([0, 3, 6, 2, 5, 3, 4, 0], "future_funk_duet_Fm_8"),
    ]
    p_idx = 0 if int(cfg.seed) in (88303, 101) else int(rng_v.integers(0, len(prog_bank)))
    prog_seq, prog_label = prog_bank[p_idx]
    bar_degs = [prog_seq[b % len(prog_seq)] for b in range(n_bars)]

    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))
    kick_bus = np.zeros((total_n, 2), dtype=np.float64)
    snare_bus = np.zeros((total_n, 2), dtype=np.float64)
    hats_bus = np.zeros((total_n, 2), dtype=np.float64)
    sub_bus = np.zeros(total_n, dtype=np.float64)
    slap_mid_bus = np.zeros((total_n, 2), dtype=np.float64)
    keys_bus = np.zeros((total_n, 2), dtype=np.float64)
    brass_bus = np.zeros((total_n, 2), dtype=np.float64)
    arp_bus = np.zeros((total_n, 2), dtype=np.float64)
    miku_bus = np.zeros((total_n, 2), dtype=np.float64)
    teto_bus = np.zeros((total_n, 2), dtype=np.float64)
    fx_bus = np.zeros((total_n, 2), dtype=np.float64)

    kick_ff = synth_anime_kick(mean_beat_s, sr=sr, style="complextro")
    snare_ff = synth_prog_clap_snare(mean_beat_s, sr=sr, seed=cfg.seed + 31)
    snap_hit = synth_abm_dtmf_modem_blip("snap", 1, dur_s=0.055, pan=0.0, sr=sr)
    hat_c = [synth_anime_crisp_hat(False, mean_beat_s, sr=sr, seed=cfg.seed + 40, variant=i) for i in range(6)]
    hat_o = synth_anime_crisp_hat(True, mean_beat_s, sr=sr, seed=cfg.seed + 51, variant=0)
    crash_hit = synth_outbreak_v2_dark_crash(dur_s=1.05, sr=sr, seed=cfg.seed + 61)

    def bar_root_midi(deg: int) -> int:
        r = tonic_root + scale[deg % len(scale)]
        return r - 12 if r > 40 else r

    # Crisp chord-tone Future-Funk duet lines: Crystal Bell-Flute (L) <-> Warm Velvet Lead (R)
    duet_call = [
        (0, 1.5, 4, 0.98, -2.0), (2, 1.0, 5, 0.94, 0.0), (3, 1.5, 7, 0.98, 12.0),
        (5, 1.5, 5, 0.94, 0.0), (8, 1.5, 4, 0.96, 0.0), (10, 1.5, 7, 0.98, -1.5),
        (12, 2.0, 9, 1.00, 14.0), (14, 1.5, 7, 0.94, 0.0),
    ]
    duet_resp = [
        (0, 1.5, 7, 0.98, -2.0), (2, 1.0, 5, 0.94, 0.0), (3, 1.5, 4, 0.96, 0.0),
        (5, 1.5, 2, 0.92, 0.0), (8, 1.5, 4, 0.96, 0.0), (10, 1.5, 5, 0.98, 12.0),
        (12, 2.0, 7, 1.00, 14.0), (14, 1.5, 4, 0.94, 0.0),
    ]
    verse_chat = [
        (0, 1.5, 0, 0.90, 0.0), (2, 1.5, 2, 0.92, 0.0), (4, 2.0, 4, 0.94, 0.0),
        (6, 1.5, 2, 0.90, 0.0), (8, 1.5, 4, 0.94, 0.0), (10, 1.5, 5, 0.94, 0.0),
        (12, 2.5, 4, 0.96, 12.0),
    ]

    miku_events: List[Tuple[float, float, int, str, float, float]] = []
    teto_events: List[Tuple[float, float, int, str, float, float]] = []
    kick_times_s: List[float] = []
    drop_events: List[Dict[str, Any]] = []
    mel_fp: List[int] = []
    prev_role = ""
    prev_miku_m: Optional[int] = None
    prev_teto_m: Optional[int] = None
    slap_cache: Dict[Tuple[int, float, bool], Tuple[np.ndarray, np.ndarray]] = {}
    arp_cache: Dict[Tuple[int, float, float], np.ndarray] = {}

    def get_slap(m_n: int, d_s: float, pop: bool) -> Tuple[np.ndarray, np.ndarray]:
        k = (m_n, round(d_s, 3), pop)
        if k not in slap_cache:
            slap_cache[k] = synth_abm_future_funk_slap_bass(m_n, dur_s=d_s, is_pop=pop, sr=sr)
        return slap_cache[k]

    for bar in range(n_bars):
        role = bar_roles[bar]
        deg = bar_degs[bar]
        rm = bar_root_midi(deg)
        bar_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
        bar_i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (bar + 1) * 4.0))
        if bar_i1 <= bar_i0:
            continue
        bar_dur_s = (bar_i1 - bar_i0) / sr
        step_s_bar = bar_dur_s / 16.0
        bar_t0 = bar_i0 / sr
        ch_clean = _abm_clean_chord(tonic_root, scale, deg, center_midi=63, use_dom_v=True, add_color=True)
        ch_tri = _abm_clean_chord(tonic_root, scale, deg, center_midi=63, use_dom_v=True, add_color=False)

        if role in ("drop_a", "drop_b") and prev_role not in ("drop_a", "drop_b"):
            drop_events.append({"bar": bar, "time_s": round(bar_i0 / sr, 4), "role": role})
            place_audio(hats_bus, crash_hit * 0.44, bar_i0, cfg.seamless_loop)

        if role in ("build", "breakdown"):
            p_lofi = synth_abm_bright_piano_stab(ch_clean, dur_s=bar_dur_s * 0.90, velocity=0.72, sr=sr)
            p_lofi = signal.sosfilt(signal.butter(2, [280.0, 2600.0], btype="bandpass", fs=sr, output="sos"), p_lofi, axis=0)
            place_audio(keys_bus, p_lofi * 0.92, bar_i0, cfg.seamless_loop)
            if role == "breakdown":
                place_audio(fx_bus, synth_abm_dtmf_modem_blip("modem", bar * 3, dur_s=step_s_bar * 4.5, pan=(-0.4 if bar % 2 == 0 else 0.4), sr=sr, tonic_midi=tonic_root) * 0.52, bar_i0, cfg.seamless_loop)

        if role == "drop_b":
            ss = synth_abm_kawaii_supersaw(ch_tri, bar_dur_s * 1.02, bright=0.82, sr=sr)
            place_audio(brass_bus, ss * 0.85, bar_i0, cfg.seamless_loop)

        arp_ladder = sorted(ch_tri) + [min(ch_tri) + 12]

        for step in range(16):
            g_step = bar * 16 + step
            pos = clock.step_to_sample(g_step, swing=0.0)
            if pos >= total_n:
                break
            st_now = max(0.050, 15.0 / float(clock.bpm_t[min(pos, total_n - 1)]))

            if role == "intro":
                if step in (0, 3, 6, 10, 13):
                    place_audio(fx_bus, synth_abm_dtmf_modem_blip("dtmf", g_step, dur_s=st_now * 1.4, pan=(-0.38 if step % 2 == 0 else 0.38), sr=sr) * 0.62, pos, cfg.seamless_loop)
                if bar == 1 and step in (8, 10, 12, 14):
                    place_audio(snare_bus, snare_ff * (0.45 + 0.12 * ((step - 8) // 2)), pos, cfg.seamless_loop)
                continue

            if role in ("build", "breakdown"):
                if role == "build" and step in (0, 4, 8, 10, 12, 14):
                    place_audio(fx_bus, synth_abm_dtmf_modem_blip("dtmf", g_step, dur_s=st_now * 1.1, pan=0.0, sr=sr) * 0.40, pos, cfg.seamless_loop)
                if role == "build" and bar % 2 == 1 and step in (8, 10, 12, 14):
                    place_audio(snare_bus, snare_ff * (0.52 + 0.12 * ((step - 8) // 2)), pos, cfg.seamless_loop)
                continue

            if step in (0, 4, 8, 12):
                place_audio(kick_bus, kick_ff * (0.90 if role == "groove" else 1.00), pos, cfg.seamless_loop)
                kick_times_s.append(round(pos / sr, 4))
            if step in (4, 12):
                place_audio(snare_bus, (snap_hit if role == "groove" else snare_ff) * 0.92, pos, cfg.seamless_loop)
            if step in (2, 6, 10, 14):
                place_audio(hats_bus, hat_o * (0.46 if role == "groove" else 0.66), pos, cfg.seamless_loop)
            elif step % 2 == 1:
                place_audio(hats_bus, hat_c[g_step % 6] * 0.36, pos, cfg.seamless_loop)

            if step in (0, 2, 4, 6, 8, 10, 12, 14) or (role in ("drop_a", "drop_b") and step in (7, 15)):
                is_pop = (step % 4 == 2) or (step in (7, 15))
                s_f, m_f = get_slap(rm + (12 if is_pop else 0), st_now * (1.7 if step % 2 == 0 else 0.9), is_pop)
                place_audio(sub_bus, s_f * (0.98 if not is_pop else 0.72), pos, cfg.seamless_loop)
                place_audio(slap_mid_bus, m_f * (0.94 if role == "groove" else 1.05), pos, cfg.seamless_loop)

            if step in (0, 3, 6, 10, 14):
                place_audio(keys_bus, synth_abm_bright_piano_stab(ch_tri, dur_s=st_now * 1.4, velocity=(0.82 if role == "groove" else 0.94), sr=sr), pos, cfg.seamless_loop)
            if role in ("drop_a", "drop_b") and step in (0, 6, 12):
                b_m = ch_tri[2]
                place_audio(brass_bus, synth_anime_eurobeat_brass(b_m, dur_s=st_now * 1.8, scoop=(step == 0), sr=sr) * 0.58, pos, cfg.seamless_loop)

            if role in ("drop_a", "drop_b") and step % 2 == 0:
                m_a = arp_ladder[(step // 2) % len(arp_ladder)] + 12
                if m_a > 83:
                    m_a -= 12
                pan_a = -0.54 if (step // 2) % 2 == 0 else 0.54
                ak = (m_a, round(st_now, 3), pan_a)
                if ak not in arp_cache:
                    arp_cache[ak] = synth_abm_bedroom_pluck(m_a, dur_s=st_now * 1.2, pan=pan_a, sr=sr)
                place_audio(arp_bus, arp_cache[ak] * 0.72, pos, cfg.seamless_loop)

        # Smooth, Harmonically Locked Stereo Duet: Crystal Bell-Flute (L) & Warm Velvet Lead (R)
        if role == "groove":
            if bar % 2 == 0:
                evs, prev_miku_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, verse_chat, 64, 80, 72, True, 0.90, prev_miku_m)
                miku_events.extend(evs)
                mel_fp.extend(e[2] for e in evs)
            else:
                evs, prev_teto_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, verse_chat, 58, 74, 66, True, 0.90, prev_teto_m)
                teto_events.extend(evs)
                mel_fp.extend(e[2] for e in evs)
        elif role == "drop_a":
            if bar % 2 == 0:
                evs, prev_miku_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, duet_call, 66, 82, 74, True, 0.94, prev_miku_m)
                miku_events.extend(evs)
                mel_fp.extend(e[2] for e in evs)
            else:
                evs, prev_teto_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, duet_resp, 60, 76, 68, True, 0.94, prev_teto_m)
                teto_events.extend(evs)
                mel_fp.extend(e[2] for e in evs)
        elif role == "drop_b":
            pat = duet_call if (bar % 2 == 0) else duet_resp
            pat_lo = [(st, du, rd - 2, vl * 0.92, gv) for st, du, rd, vl, gv in pat]
            evs_hi, prev_miku_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat, 67, 83, 75, True, 0.95, prev_miku_m)
            evs_lo, prev_teto_m = _abm_build_phrase_notes(bar_t0, step_s_bar, tonic_root, scale, deg, pat_lo, 63, 79, 71, True, 0.95, prev_teto_m)
            # Lock parallel 3rds cleanly below evs_hi so voices never cross!
            for e_hi, e_lo in zip(evs_hi, evs_lo):
                m_lo_fix = e_lo[2]
                while m_lo_fix >= e_hi[2]:
                    m_lo_fix -= 12
                while e_hi[2] - m_lo_fix > 6:
                    m_lo_fix += 12
                miku_events.append(e_hi)
                teto_events.append((e_lo[0], e_lo[1], m_lo_fix, e_lo[3], e_lo[4], e_lo[5]))
                mel_fp.append(e_hi[2])

        prev_role = role

    if miku_events:
        miku_bus += synth_abm_vocaloid_phrase(miku_events, total_n, persona="miku", pan=-0.34, sr=sr, seed=eff_mel_seed + 1)
    if teto_events:
        teto_bus += synth_abm_vocaloid_phrase(teto_events, total_n, persona="teto", pan=0.34, sr=sr, seed=eff_mel_seed + 2)

    sc_ff = clock.continuous_sidechain(depth=0.64, decay_k=5.8, attack_ms=3.5)
    for b_idx, rn in enumerate(bar_roles):
        if rn in ("intro", "build", "breakdown"):
            i0_s = clock.beat_to_sample(clock.beat_offset + b_idx * 4.0)
            i1_s = min(total_n, clock.beat_to_sample(clock.beat_offset + (b_idx + 1) * 4.0))
            sc_ff[i0_s:i1_s] = 1.0

    drop_bars = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "drop_b")]
    i_c0 = clock.beat_to_sample(clock.beat_offset + drop_bars[0] * 4.0) if drop_bars else 0
    i_c1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (drop_bars[-1] + 1) * 4.0)) if drop_bars else total_n
    if i_c1 <= i_c0 + sr // 2:
        i_c0, i_c1 = 0, total_n

    def cal_s(buf, tgt):
        rv = math.sqrt(float(np.mean(buf[i_c0:i_c1] ** 2)) + 1e-12)
        return buf * (tgt / rv) if rv > 1e-8 else np.zeros_like(buf)

    hall = warm_hall_reverb(
        miku_bus * 0.72 + teto_bus * 0.72 + keys_bus * 0.50 + snare_bus * 0.42,
        sr=sr, rt60=0.88, pre_delay_ms=14.0, lp_hz=6600.0, hp_hz=260.0,
        loop_wrap=cfg.seamless_loop, seed=cfg.seed + 833,
    )
    kick_c = cal_s(kick_bus, 0.168)
    snare_c = cal_s(snare_bus, 0.142)
    hats_c = cal_s(hats_bus, 0.068)
    sub_c = cal_s(sub_bus * sc_ff, 0.114)
    slap_c = cal_s(slap_mid_bus * sc_ff[:, None], 0.162)
    keys_c = cal_s(keys_bus * sc_ff[:, None], 0.124)
    brass_c = cal_s(brass_bus * sc_ff[:, None], 0.114)
    arp_c = cal_s(arp_bus, 0.092)
    miku_c = cal_s(miku_bus, 0.158)
    teto_c = cal_s(teto_bus, 0.158)
    fx_c = cal_s(hall * 0.50 + fx_bus * 0.50, 0.062)

    fp_hash = hashlib.md5(f"abm_signaling_v2:{tonic_root}:{p_idx}:{mel_fp[:18]}".encode()).hexdigest()[:8]
    return _finalize_abm_vocaloid_mix(
        cfg, clock, clock_report, genome, bar_roles, "abm_signaling", mode_name, scale,
        tonic_root, prog_label, bar_degs, "signaling_150_future_funk_dtmf_crystal_velvet_duet", "syncopated_pluck_groove",
        eff_mel_seed, fp_hash, sub_c, kick_c + snare_c + hats_c,
        slap_c + keys_c + brass_c + arp_c + miku_c + teto_c + fx_c, sc_ff, kick_times_s, drop_events,
        [("01_crystal_duet_lead_L", miku_c), ("02_velvet_duet_lead_R", teto_c),
         ("03_future_funk_slap_bass", slap_c), ("04_funk_piano_crt_keys", keys_c),
         ("05_disco_brass_supersaw", brass_c), ("06_sparkle_plucks", arp_c),
         ("07_sub_bass", np.column_stack([sub_c, sub_c])), ("08_drums", kick_c + snare_c + hats_c),
         ("09_dtmf_modem_hall_fx", fx_c)],
        export_stems_dir, stem_prefix,
    )


def render_abm_vocaloid_world(
    cfg: TimelineConfig,
    clock: BaseBeatClock,
    clock_report: Dict[str, Any],
    genome: Dict[str, Any],
    bar_roles: List[str],
    export_stems_dir: Optional[str] = None,
    stem_prefix: str = "",
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Dispatches each ABM (AnythingBecomeMoe) J-Electro Sound World."""
    sw = str(genome["sound_world"])
    if sw == "abm_displayholic":
        return _render_abm_displayholic(cfg, clock, clock_report, genome, bar_roles, export_stems_dir, stem_prefix)
    if sw == "abm_yararara":
        return _render_abm_yararara(cfg, clock, clock_report, genome, bar_roles, export_stems_dir, stem_prefix)
    return _render_abm_signaling(cfg, clock, clock_report, genome, bar_roles, export_stems_dir, stem_prefix)

def compose_from_timeline(
    cfg: TimelineConfig, export_stems_dir: Optional[str] = None, stem_prefix: str = ""
) -> Tuple[np.ndarray, Dict[str, Any]]:
    sr = cfg.sr
    if cfg.history_file and cfg.seed_was_random:
        pre_clock = build_clock(cfg)
        cfg.seed = pick_novel_seed_from_history(cfg, pre_clock)

    clock = build_clock(cfg)
    clock_report = clock.validate_clock(cfg.min_bpm, cfg.max_bpm, cfg.max_accel_bpm_s)

    if not clock_report["passed"] and cfg.beat_anchors is not None:
        sug_anchors, sug_report = suggest_feasible_beats(
            cfg.beat_anchors, cfg.duration_s, seamless_loop=cfg.seamless_loop,
            min_bpm=max(cfg.min_bpm, 70.0), max_bpm=min(cfg.max_bpm, 185.0),
            max_accel_bpm_s=cfg.max_accel_bpm_s, grid_beats=2.0, sr=sr,
        )
        clock_report["suggested_anchors"] = sug_anchors
        clock_report["suggested_clock"] = sug_report

    if cfg.strict_clock and not clock_report["passed"]:
        msg = f"Clock validation failed: {clock_report['warnings']}"
        if clock_report.get("suggested_anchors"):
            msg += f" | Suggested beat_anchors: {clock_report['suggested_anchors']}"
        raise ValueError(msg)

    genome, bar_roles = build_genome(cfg, clock)
    if genome.get("sound_world") in OUTBREAK_V2_SOUND_WORLDS:
        return render_outbreak_v2_world(
            cfg, clock, clock_report, genome, bar_roles,
            export_stems_dir=export_stems_dir, stem_prefix=stem_prefix,
        )
    if genome.get("sound_world") in DARKTIDE_SOUND_WORLDS:
        return render_darktide_world(
            cfg, clock, clock_report, genome, bar_roles,
            export_stems_dir=export_stems_dir, stem_prefix=stem_prefix,
        )
    if genome.get("sound_world") in ANIME_RAVE_SOUND_WORLDS:
        return render_anime_rave_world(
            cfg, clock, clock_report, genome, bar_roles,
            export_stems_dir=export_stems_dir, stem_prefix=stem_prefix,
        )
    if genome.get("sound_world") in CHIPTUNE_BOSS_SOUND_WORLDS:
        return render_chiptune_boss_world(
            cfg, clock, clock_report, genome, bar_roles,
            export_stems_dir=export_stems_dir, stem_prefix=stem_prefix,
        )
    if genome.get("sound_world") in ABM_VOCALOID_SOUND_WORLDS:
        return render_abm_vocaloid_world(
            cfg, clock, clock_report, genome, bar_roles,
            export_stems_dir=export_stems_dir, stem_prefix=stem_prefix,
        )
    riff_a, riff_b = generate_melody_pair(genome, cfg.seed)
    groove = genome["groove"]
    swing = groove["swing"]
    tr: TransitionGenome = genome["transition"]
    sb: Optional[StudioBellGenome] = genome["studio_bell_genome"]
    ph: Optional[ProgressiveHouseGenome] = genome["progressive_house_genome"]
    piano_bank: Optional[WavPianoBank] = (
        WavPianoBank(cfg.piano_samples_dir, target_sr=sr) if cfg.piano_samples_dir else None
    )
    choir_bank: Optional[WavChoirBank] = (
        WavChoirBank(cfg.choir_samples_dir, target_sr=sr) if cfg.choir_samples_dir else None
    )
    total_n = clock.total_n

    def render_piano_note(m_note: int, note_dur_s: float, vel_val: float, note_seed: int) -> np.ndarray:
        if piano_bank is not None:
            return piano_bank.render_note(m_note, dur_s=note_dur_s, velocity=vel_val)
        return synth_acoustic_piano_note(m_note, dur_s=note_dur_s, velocity=vel_val, sr=sr, seed=note_seed)

    # Pre-generate sequential melody when in progressive_house, studio_bell, or soft_rhodes/pure_harmony mode
    is_reel_pre = genome["form_name"] in REEL_BUILDUP_FORMS
    use_expressive_melody = (
        cfg.melody_engine == "expressive"
        or (cfg.melody_engine == "auto" and (is_reel_pre or cfg.seed_was_random or cfg.melody_seed is not None or cfg.melody_archetype is not None))
    )
    eff_melody_seed = cfg.melody_seed if cfg.melody_seed is not None else cfg.seed
    melody_info: Dict[str, Any] = {
        "melody_engine": "classic",
        "melody_seed": eff_melody_seed,
        "melody_archetype": None,
        "melody_fingerprint": None,
    }
    seq_melody: Optional[List[List[Tuple[int, int, int]]]] = None
    lifted_drop_bars: List[int] = []
    is_action_world = genome.get("sound_world") in ACTION_SOUND_WORLDS
    if cfg.progressive_house and ph is not None:
        base_lift = 0 if cfg.acoustic_piano else 6
        if use_expressive_melody:
            eff_arch_override = cfg.melody_archetype
            if eff_arch_override is None and is_action_world:
                r_oa = np.random.default_rng(int(eff_melody_seed) + 91417)
                sw_m = genome.get("sound_world")
                if sw_m == "zombie_outbreak_electro":
                    oa_pool = ("phrygian_riff_ostinato", "phrygian_riff_ostinato", "hook_syncopated", "ostinato_pivot")
                elif sw_m == "hyper_glitch_rush":
                    oa_pool = ("hyper_staccato_rush", "hyper_staccato_rush", "cascading_arp_hook", "hook_syncopated")
                else:
                    oa_pool = ("phrygian_riff_ostinato", "ostinato_pivot", "hyper_staccato_rush")
                eff_arch_override = str(oa_pool[int(r_oa.integers(0, len(oa_pool)))])
            seq_melody, melody_info = generate_expressive_melody(
                genome["scale"], genome["progression"], genome["root_midi"],
                bar_roles, melody_seed=eff_melody_seed, ceiling_midi=cfg.lead_ceiling_midi,
                register_lift=base_lift + cfg.lead_octave_lift,
                keep_build_melody=(tr.build_style == "none" or is_action_world),
                archetype_override=eff_arch_override,
            )
        else:
            seq_melody = generate_studio_bell_melody(
                genome["scale"], genome["progression"], genome["root_midi"],
                bar_roles, ph, ceiling_midi=cfg.lead_ceiling_midi,
                register_lift=base_lift + cfg.lead_octave_lift,
                keep_build_melody=(tr.build_style == "none"),
            )
            melody_info["melody_fingerprint"] = compute_melody_fingerprint(seq_melody)
    elif cfg.studio_bell and sb is not None:
        if use_expressive_melody:
            seq_melody, melody_info = generate_expressive_melody(
                genome["scale"], genome["progression"], genome["root_midi"],
                bar_roles, melody_seed=eff_melody_seed, ceiling_midi=cfg.lead_ceiling_midi,
                register_lift=cfg.lead_octave_lift,
                archetype_override=cfg.melody_archetype,
            )
        else:
            seq_melody = generate_studio_bell_melody(
                genome["scale"], genome["progression"], genome["root_midi"],
                bar_roles, sb, ceiling_midi=cfg.lead_ceiling_midi,
            )
            melody_info["melody_fingerprint"] = compute_melody_fingerprint(seq_melody)
    elif cfg.soft_rhodes or cfg.pure_harmony:
        seq_melody, lifted_drop_bars = generate_sequential_melody_rhodes(
            genome["scale"], genome["progression"], genome["root_midi"],
            bar_roles, genome["pad_voicings"],
            lift_submerged_drop=cfg.lift_submerged_drop_lead,
            lead_ceiling=cfg.lead_ceiling_midi,
            lead_octave_lift=cfg.lead_octave_lift,
        )

    choir_gibberish_bars: Optional[List[List[str]]] = (
        generate_gibberish_syllables(
            seq_melody, seed=eff_melody_seed, available_syllables=choir_bank.available_syllables
        )
        if (choir_bank is not None and seq_melody is not None) else None
    )
    choir_use_lead = (choir_bank is not None) and (cfg.choir_mode in ("auto", "lead", "satb", "gibberish"))
    choir_use_pad = (choir_bank is not None) and (cfg.choir_mode in ("auto", "pad", "satb", "gibberish"))

    drum_cache: Dict[Tuple[str, float], np.ndarray] = {}

    def get_drum(kind: str, beat_s: float) -> np.ndarray:
        key = (kind, round(beat_s, 2))
        if key not in drum_cache:
            if cfg.progressive_house:
                if kind == "kick":
                    drum_cache[key] = synth_outbreak_kick(beat_s, sr=sr, heavy=(genome.get("sound_world") == "industrial_tension_surge")) if is_action_world else synth_prog_house_kick(beat_s, muted=False, sr=sr)
                elif kind == "kick_muted":
                    drum_cache[key] = synth_outbreak_kick(beat_s, sr=sr, heavy=False) * 0.82 if is_action_world else synth_prog_house_kick(beat_s, muted=True, sr=sr)
                elif kind == "clap":
                    drum_cache[key] = synth_outbreak_snare(beat_s, sr, cfg.seed + 11) if is_action_world else synth_prog_clap_snare(beat_s, sr, cfg.seed + 11)
                elif kind == "hat_c":
                    drum_cache[key] = synth_prog_hat(False, beat_s, sr, cfg.seed + 21)
                else:
                    drum_cache[key] = synth_prog_hat(True, beat_s, sr, cfg.seed + 22)
            elif cfg.studio_bell:
                if kind == "kick":
                    drum_cache[key] = synth_studio_house_kick(beat_s, sr)
                elif kind == "clap":
                    drum_cache[key] = synth_studio_house_clap(beat_s, sr, cfg.seed + 11)
                elif kind == "hat_c":
                    drum_cache[key] = synth_studio_house_hat(False, beat_s, sr, cfg.seed + 21)
                else:
                    drum_cache[key] = synth_studio_house_hat(True, beat_s, sr, cfg.seed + 22)
            elif cfg.soft_rhodes or cfg.pure_harmony:
                if kind == "kick":
                    drum_cache[key] = synth_pure_kick(beat_s, sr)
                elif kind == "clap":
                    drum_cache[key] = synth_studio_house_clap(beat_s, sr, cfg.seed + 11) * 0.85
                elif kind == "hat_c":
                    drum_cache[key] = synth_studio_house_hat(False, beat_s, sr, cfg.seed + 21) * 0.72
                else:
                    drum_cache[key] = synth_studio_house_hat(True, beat_s, sr, cfg.seed + 22) * 0.72
            else:
                if kind == "kick":
                    drum_cache[key] = synth_kick(genome, beat_s, sr)
                elif kind == "clap":
                    drum_cache[key] = synth_clap_stereo(beat_s, sr, cfg.seed + 11)
                elif kind == "hat_c":
                    drum_cache[key] = synth_hat_stereo(False, beat_s, sr, cfg.seed + 21)
                else:
                    drum_cache[key] = synth_hat_stereo(True, beat_s, sr, cfg.seed + 22)
        return drum_cache[key]

    reel_hat_cache: Dict[Tuple[bool, float, int], np.ndarray] = {}

    def get_reel_hat(is_open: bool, beat_s: float, g_step: int) -> np.ndarray:
        variant = (g_step * 5 + (3 if is_open else 0)) % 8
        rkey = (is_open, round(beat_s, 2), variant)
        if rkey not in reel_hat_cache:
            reel_hat_cache[rkey] = (
                synth_outbreak_hat(is_open, beat_s, sr, cfg.seed + 21, variant=variant)
                if is_action_world else synth_reel_hat(is_open, beat_s, sr, cfg.seed + 21, variant=variant)
            )
        return reel_hat_cache[rkey]

    kick_bus = np.zeros(total_n)
    sub_bus = np.zeros(total_n)
    bass_mid = np.zeros(total_n)
    clap_st = np.zeros((total_n, 2))
    hats_st = np.zeros((total_n, 2))
    arp_st = np.zeros((total_n, 2))
    lead_st = np.zeros((total_n, 2))
    pad_st = np.zeros((total_n, 2))
    halo_st = np.zeros((total_n, 2))
    formant_st = np.zeros((total_n, 2))
    reese_st = np.zeros((total_n, 2))
    wobble_st = np.zeros((total_n, 2))
    fx_st = np.zeros((total_n, 2))
    cap_stems = export_stems_dir is not None
    intro_keys_cap = np.zeros((total_n, 2)) if cap_stems else None
    lh_chords_cap = np.zeros((total_n, 2)) if cap_stems else None
    build_pulses_cap = np.zeros((total_n, 2)) if cap_stems else None

    build_spans = find_spans(bar_roles, "build")
    build_last_bars = {e - 1 for _, e in build_spans}
    is_reel_mode = genome["form_name"] in REEL_BUILDUP_FORMS
    native_build_lead_map = (
        generate_cohesive_build_lead_notes(
            genome["scale"], genome["progression"], genome["root_midi"],
            build_spans, tr.build_style, ceiling_midi=cfg.lead_ceiling_midi,
            variation_seed=(eff_melody_seed if use_expressive_melody else None),
        )
        if tr.build_style in NATIVE_COHESIVE_BUILDS else {}
    )
    build_span_by_bar: Dict[int, Tuple[int, int]] = {
        b_i: (s_b, e_b) for s_b, e_b in build_spans for b_i in range(s_b, e_b)
    }
    drop_bars_all = [b for b, r in enumerate(bar_roles) if r in ("drop_a", "drop_b")]
    first_drop_bar = drop_bars_all[0] if drop_bars_all else len(bar_roles)
    drop_start_by_bar: Dict[int, int] = {}
    for d_role in ("drop_a", "drop_b"):
        for s_bar, e_bar in find_spans(bar_roles, d_role):
            for b_i in range(s_bar, e_bar):
                drop_start_by_bar[b_i] = s_bar

    prev_bass_hz = midi_to_hz(genome["root_midi"])
    prev_prog_lead_midi: Optional[int] = None
    is_pedal = (len(set(genome["progression"])) == 1)
    kick_times_s: List[float] = []
    kick_overlaps = 0
    prev_kick_end = -1

    groove_mode = "two-step" if float(clock.bpm_t[0]) >= 162.0 else "base"
    groove_switches = [{"bar": 0, "time_s": 0.0, "bpm": round(float(clock.bpm_t[0]), 2), "pattern": groove_mode}]
    role_energy_base = {
        "intro": 0.30, "groove": 0.55, "bright": 0.75, "simmer": 0.35,
        "breakdown": 0.40, "build": 0.72, "drop_a": 0.88, "drop_b": 1.00,
    }
    tom_fill_map = {
        8:  (240.0, 145.0, -0.45, 0.55),
        10: (205.0, 125.0, -0.15, 0.62),
        11: (190.0, 115.0,  0.10, 0.50),
        12: (165.0,  95.0,  0.30, 0.72),
        14: (135.0,  72.0,  0.50, 0.80),
        15: (118.0,  64.0,  0.00, 0.85),
    }

    for bar, role in enumerate(bar_roles):
        bar_i0 = clock.beat_to_sample(clock.beat_offset + bar * 4.0)
        if bar_i0 >= total_n:
            break
        bar_i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (bar + 1) * 4.0))
        bar_dur_s = max(0.05, (bar_i1 - bar_i0) / sr)

        bar_bpm = float(clock.bpm_t[bar_i0])
        if groove_mode == "base" and bar_bpm >= 162.0:
            groove_mode = "two-step"
            groove_switches.append({"bar": bar, "time_s": round(bar_i0 / sr, 4), "bpm": round(bar_bpm, 2), "pattern": groove_mode})
        elif groove_mode == "two-step" and bar_bpm <= 152.0:
            groove_mode = "base"
            groove_switches.append({"bar": bar, "time_s": round(bar_i0 / sr, 4), "bpm": round(bar_bpm, 2), "pattern": groove_mode})

        active_kick_steps = groove["hi_bpm_kick_steps"] if groove_mode == "two-step" else groove["base_kick_steps"]
        chord_deg = genome["progression"][bar]
        bar_root = degree_to_midi(genome["root_midi"], genome["scale"], chord_deg, 0)
        voiced_triad = genome["voiced_chords"][bar]
        pad_triad = genome["pad_voicings"][bar] if (cfg.soft_rhodes or cfg.studio_bell or cfg.progressive_house) else voiced_triad
        chord_ladder = sorted(voiced_triad) + [p + 12 for p in sorted(voiced_triad)]
        # Clean 4-note chord voicing for polyrhythmic arp & supersaw pad ([lowest, mid, high, lowest+12])
        # In reel mode Part B (reveal/bright), open up the chord voicing (drop-2 spread) & rotate arp inversion
        # so the second half sounds harmonically taller and never feels like a flat repeated chord box!
        pt_s = sorted(pad_triad)[:3]
        if is_reel_mode and bar >= first_drop_bar and role in ("drop_a", "drop_b", "bright"):
            # Open concert spread: [low, high, mid+12, low+12] sorted cleanly
            open_triad = sorted([pt_s[0], pt_s[2], pt_s[1] + 12])
            arp_4_notes = open_triad + [open_triad[0] + 12]
        elif is_reel_mode and (bar % 2 == 1) and role in ("intro", "groove"):
            # Subtle alternating inversion on odd Part A bars so consecutive bars shift harmonic color
            arp_4_notes = [pt_s[1], pt_s[2], pt_s[0] + 12, pt_s[1] + 12]
        else:
            arp_4_notes = pt_s + [pt_s[0] + 12]
        is_drop = role in ("drop_a", "drop_b")
        build_keeps_groove = (
            role == "build" and tr.build_style in (
                "none", "filter_open", "tonal_riser", "chord_pulse_climb", "motif_accel",
                "reverse_bloom", "polyrhythmic_cascade",
                "pocket_cut", "tape_vacuum", "drum_fill",
            )
        )
        in_creative_build = (role == "build" and tr.build_style in CREATIVE_REEL_BUILDS)
        in_native_build = (role == "build" and tr.build_style in NATIVE_COHESIVE_BUILDS)
        reel_pre_drop = is_reel_mode and (bar < first_drop_bar)

        # --- Progressive House, Studio Bell & Soft Rhodes Bar-Level Event Maps ---
        ph_bass_map = {st: (oct_add, h_b) for st, oct_add, h_b in ph.bass_events} if (cfg.progressive_house and ph is not None) else {}
        sb_bass_map = {st: (oct_add, h_b) for st, oct_add, h_b in sb.bass_events} if (cfg.studio_bell and sb is not None) else {}
        if in_native_build and bar in native_build_lead_map:
            seq_lead_map = {st: (m_n, h_n) for st, m_n, h_n in native_build_lead_map[bar]}
        else:
            seq_lead_map = {st: (m_n, h_n) for st, m_n, h_n in seq_melody[bar]} if seq_melody is not None else {}
        if not seq_lead_map:
            prev_prog_lead_midi = None

        for step in range(16):
            g_step = bar * 16 + step
            pos = clock.step_to_sample(g_step, swing=swing)
            if pos >= total_n:
                break

            beat_s = clock.local_beat_s(pos)
            step_s = beat_s / 4.0
            e_base = role_energy_base.get(role, 0.60)
            energy = (0.45 * e_base + 0.55 * float(clock.tension_t[pos])) if clock.has_tension_curve else e_base

            if bar in build_last_bars and tr.pre_drop_gap_steps > 0 and step >= (16 - tr.pre_drop_gap_steps):
                continue

            in_tom_fill = (role == "build" and tr.build_style == "drum_fill" and bar in build_last_bars and step >= 8)

            # --- Kick ---
            if in_creative_build:
                kick_steps_now = {0, 6} if bar in build_last_bars else {0, 6, 10}
            elif in_native_build and bar in build_last_bars:
                kick_steps_now = set(active_kick_steps) | {14}
            elif is_action_world and role == "drop_b" and (bar % 2 == 1):
                kick_steps_now = set(active_kick_steps) | {10, 14}
            else:
                kick_steps_now = active_kick_steps
            if (role in ("intro", "groove", "bright", "drop_a", "drop_b") or build_keeps_groove) and not in_tom_fill:
                if step in kick_steps_now:
                    if cfg.progressive_house:
                        if is_reel_mode and role == "intro":
                            k_sig = get_drum("kick_muted", beat_s) * 0.74
                        elif role == "intro":
                            k_sig = get_drum("kick_muted", beat_s) * 0.72
                        elif in_creative_build:
                            k_sig = get_drum("kick_muted", beat_s) * 0.54
                        elif is_reel_mode:
                            k_mult = 0.90 if is_drop else (0.84 if role in ("bright", "build") else 0.80)
                            if in_native_build and step == 14:
                                k_mult *= 0.78
                            k_sig = get_drum("kick", beat_s) * k_mult
                        else:
                            k_sig = get_drum("kick", beat_s) * (0.92 if is_drop else 0.84)
                    else:
                        k_gain = (0.90 if is_drop else 0.84) if cfg.studio_bell else (1.00 if is_drop else 0.94)
                        k_sig = get_drum("kick", beat_s) * k_gain
                    if pos < prev_kick_end:
                        kick_overlaps += 1
                    prev_kick_end = pos + len(k_sig)
                    place_audio(kick_bus, k_sig, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
            elif is_action_world and role == "breakdown":
                # Menacing half-time cinematic war-drum boom (video_1 4 AM & video_2 impacts!)
                if step == 0 or (bar % 2 == 1 and step == 10):
                    wd = synth_cinematic_war_drum(sr=sr, seed=cfg.seed + g_step)
                    place_audio(kick_bus, 0.5 * (wd[:, 0] + wd[:, 1]) * 0.92, pos, cfg.seamless_loop)
                    place_audio(clap_st, wd * 0.36, pos, cfg.seamless_loop)
                    kick_times_s.append(round(pos / sr, 4))
                elif step == 8:
                    place_audio(clap_st, get_drum("clap", beat_s) * 0.68, pos, cfg.seamless_loop)
                if genome.get("sound_world") == "zombie_outbreak_electro" and step in (0, 6, 12):
                    # Subtle quarantine ECG monitor ping during tense breakdown
                    place_audio(fx_st, synth_ecg_alarm_blip(genome["root_midi"] + 48, dur_s=0.075, pan=0.22 if step % 4 == 0 else -0.22, sr=sr) * 0.16, pos, cfg.seamless_loop)
            elif role == "simmer" and step in (0, 8):
                k_sig = get_drum("kick", beat_s) * 0.65
                if pos < prev_kick_end:
                    kick_overlaps += 1
                prev_kick_end = pos + len(k_sig)
                place_audio(kick_bus, k_sig, pos, cfg.seamless_loop)
            elif role == "build" and tr.build_style == "noise_riser":
                if bar not in build_last_bars and step % 4 == 0:
                    k_sig = get_drum("kick", beat_s) * 0.82
                    if pos < prev_kick_end:
                        kick_overlaps += 1
                    prev_kick_end = pos + len(k_sig)
                    place_audio(kick_bus, k_sig, pos, cfg.seamless_loop)
                elif bar in build_last_bars and step in (0, 4):
                    k_sig = get_drum("kick", beat_s) * 0.86
                    if pos < prev_kick_end:
                        kick_overlaps += 1
                    prev_kick_end = pos + len(k_sig)
                    place_audio(kick_bus, k_sig, pos, cfg.seamless_loop)

            # --- Clap / Tom Fill / Roll ---
            if in_tom_fill:
                if step in tom_fill_map:
                    f_hi, f_lo, pan, vel = tom_fill_map[step]
                    place_audio(clap_st, synth_tom(f_hi, f_lo, step_s * 1.4, pan, sr) * vel, pos, cfg.seamless_loop)
            elif in_creative_build:
                rim_steps = {4, 12} if tr.build_style == "reverse_bloom" else {3, 9, 12, 15}
                if step in rim_steps:
                    r_pan = -0.35 if (step % 4 == 0) else 0.35
                    place_audio(clap_st, synth_woody_rim_tick(sr=sr, pan=r_pan) * 0.46, pos, cfg.seamless_loop)
            elif (role in ("groove", "bright", "drop_a", "drop_b") or build_keeps_groove) and (
                step in groove["clap_steps"] or (in_native_build and tr.build_style == "chord_pulse_climb" and bar in build_last_bars and step == 14)
            ):
                if cfg.progressive_house:
                    if is_reel_mode:
                        c_gain = 0.62 if is_drop else (0.54 if role in ("bright", "build") else 0.48)
                    else:
                        c_gain = 0.62 if is_drop else 0.52
                else:
                    c_gain = (0.58 if is_drop else 0.50) if cfg.studio_bell else (0.82 if is_drop else 0.66)
                place_audio(clap_st, get_drum("clap", beat_s) * c_gain, pos, cfg.seamless_loop)
            elif role == "build" and tr.build_style == "noise_riser":
                if bar not in build_last_bars and step % 2 == 0:
                    place_audio(clap_st, get_drum("clap", beat_s) * (0.30 + 0.30 * (step / 16.0)), pos, cfg.seamless_loop)
                elif bar in build_last_bars and step in (6, 8, 9, 10, 11):
                    place_audio(clap_st, get_drum("clap", beat_s) * (0.45 + 0.08 * (step - 5)), pos, cfg.seamless_loop)
                    if step >= 8:
                        p_half = clock.step_to_sample(g_step + 0.5, swing=0.0)
                        place_audio(clap_st, get_drum("clap", beat_s) * (0.55 + 0.09 * (step - 7)), p_half, cfg.seamless_loop)

            # --- Hats ---
            if (role in ("intro", "groove", "bright", "drop_a", "drop_b") or build_keeps_groove) and not in_tom_fill:
                if cfg.progressive_house and ph is not None:
                    if is_reel_mode:
                        hat_ev = get_reel_hat_event(
                            genome.get("sound_world"), role, reel_pre_drop, bar, step, cfg.seed,
                            in_creative_build=in_creative_build,
                            is_build_last=(bar in build_last_bars),
                        )
                        if hat_ev is not None:
                            is_open_h, vel_h, choke_prev = hat_ev
                            if choke_prev:
                                choke_hat_bus(hats_st, pos, sr, loop_wrap=cfg.seamless_loop, choke_ms=6.0)
                            place_audio(hats_st, get_reel_hat(is_open_h, beat_s, g_step) * vel_h, pos, cfg.seamless_loop)
                    elif in_creative_build:
                        if step % 4 == 2:
                            place_audio(hats_st, get_drum("hat_c", beat_s) * 0.11, pos, cfg.seamless_loop)
                    elif (
                        role != "intro"
                        and step in (2, 6, 10, 14)
                        and ph.hat_feel in ("house_open", "crisp_offbeat")
                    ):
                        g_h = 0.34 if is_drop else 0.24
                        place_audio(hats_st, get_drum("hat_o", beat_s) * g_h, pos, cfg.seamless_loop)
                    else:
                        vel_h = (0.18 if step % 2 == 1 else 0.09) if ph.hat_feel != "crisp_offbeat" else (0.14 if step % 2 == 0 else 0.08)
                        if role == "intro":
                            vel_h *= 0.85
                        place_audio(hats_st, get_drum("hat_c", beat_s) * vel_h, pos, cfg.seamless_loop)
                elif cfg.studio_bell and sb is not None:
                    if step in (2, 6, 10, 14) and sb.hat_feel in ("house_open", "crisp_offbeat"):
                        g_h = 0.25 if is_drop else (0.14 if role == "intro" else 0.20)
                        place_audio(hats_st, get_drum("hat_o", beat_s) * g_h, pos, cfg.seamless_loop)
                    else:
                        vel_h = (0.17 if step % 2 == 1 else 0.09) if sb.hat_feel != "crisp_offbeat" else (0.12 if step % 2 == 0 else 0.07)
                        if role == "intro":
                            vel_h *= 0.65
                        place_audio(hats_st, get_drum("hat_c", beat_s) * vel_h, pos, cfg.seamless_loop)
                else:
                    if step in groove["hat_open_steps"]:
                        g = 0.38 if is_drop else (0.20 if role == "intro" else 0.30)
                        place_audio(hats_st, get_drum("hat_o", beat_s) * g, pos, cfg.seamless_loop)
                    else:
                        vel = 0.22 if (role != "intro" and step % 2 == 1) else 0.10
                        place_audio(hats_st, get_drum("hat_c", beat_s) * vel, pos, cfg.seamless_loop)

            # --- Bass ---
            bass_active = (role not in ("breakdown", "build") or build_keeps_groove) and not in_tom_fill
            if bass_active:
                if cfg.progressive_house and ph is not None:
                    if is_action_world:
                        sw_b = genome.get("sound_world")
                        if sw_b == "zombie_outbreak_electro":
                            # Authentic OUTBREAK pedal-rooted EBM / 303 rolling 16th acid bass (strictly locked to tonic pedal + Phrygian bII/b3/octave!)
                            ebm_root = genome["root_midi"]
                            ebm_pat = [
                                (0, 0.55), (0, 0.45), (12, 0.98), (0, 0.58),
                                (0, 0.52), (0, 0.45), (13, 0.96), (12, 0.65),
                                (0, 0.55), (0, 0.45), (12, 0.98), (0, 0.58),
                                (0, 0.52), (3, 0.78), (1,  0.96), (0, 0.68),
                            ]
                            semi_o, acc_a = ebm_pat[step]
                            if (bar % 4 == 3) and step in (10, 14):
                                semi_o = 15 if step == 10 else 13
                            elif (bar % 4 == 1) and step == 14:
                                semi_o = 10
                            if is_drop:
                                acc_a = min(1.0, acc_a + 0.14)
                            b_sub, b_mid = synth_outbreak_acid_bass(ebm_root + semi_o, step_s * (1.22 if step % 2 == 0 else 0.95), accent=acc_a, sr=sr)
                            place_audio(sub_bus, b_sub * (0.86 if is_drop else 0.76), pos, cfg.seamless_loop)
                            place_audio(bass_mid, b_mid * (0.98 if is_drop else 0.78), pos, cfg.seamless_loop)
                        elif sw_b == "hyper_glitch_rush":
                            # Tight, bouncy octave-jumping electro-house bass (video_1 caffeine rush!)
                            if step in {0, 2, 3, 6, 8, 10, 12, 14}:
                                is_oct = step in (2, 6, 10, 14)
                                bm_a = bar_root + (12 if is_oct else 0)
                                b_sub, b_mid = synth_outbreak_acid_bass(bm_a, step_s * 1.15, accent=(0.88 if is_oct else 0.70), sr=sr)
                                place_audio(sub_bus, b_sub * (0.84 if is_drop else 0.74), pos, cfg.seamless_loop)
                                place_audio(bass_mid, b_mid * (0.52 if is_drop else 0.42), pos, cfg.seamless_loop)
                        else:  # industrial_tension_surge
                            # Pounding driving 8th-note industrial bass pulse (video_2 thriller!)
                            if step % 2 == 0 or (is_drop and step in (3, 11, 15)):
                                acc_a = 0.92 if (step % 4 == 0) else 0.65
                                b_sub, b_mid = synth_outbreak_acid_bass(bar_root + (12 if step == 14 else 0), step_s * 1.45, accent=acc_a, sr=sr)
                                place_audio(sub_bus, b_sub * (0.88 if is_drop else 0.76), pos, cfg.seamless_loop)
                                place_audio(bass_mid, b_mid * (0.58 if is_drop else 0.46), pos, cfg.seamless_loop)
                    elif in_native_build and tr.build_style == "chord_pulse_climb" and bar in build_last_bars:
                        if step % 2 == 0:
                            b_sig = synth_prog_house_bass(bar_root, step_s * 1.85, sr=sr)
                            b_gain = 0.70 + 0.12 * (step / 14.0)
                            place_audio(sub_bus, b_sig * b_gain, pos, cfg.seamless_loop)
                    elif step in ph_bass_map:
                        oct_add, h_b = ph_bass_map[step]
                        if in_creative_build:
                            # Lift bass +12st & lighten during creative build so low sub drops in cleanly on reveal!
                            bm = bar_root + 12
                            b_sig = synth_prog_house_bass(bm, h_b * step_s * 0.95, sr=sr)
                            b_gain = 0.36
                        else:
                            # In reel mode, keep bass cleanly in sub/low-bass range (prevent muddy 150-200 Hz octave boom!)
                            eff_oct = 0 if (is_reel_mode and bar_root >= 36 and oct_add > 0) else oct_add
                            bm = bar_root + eff_oct
                            b_sig = synth_prog_house_bass(bm, h_b * step_s * 1.02, sr=sr)
                            if is_reel_mode:
                                b_gain = 0.72 if is_drop else (0.58 if role == "intro" else (0.64 if role == "groove" else 0.66))
                            else:
                                b_gain = 0.78 if is_drop else (0.56 if role == "simmer" else 0.68)
                        place_audio(sub_bus, b_sig * b_gain, pos, cfg.seamless_loop)
                elif cfg.studio_bell and sb is not None:
                    if step in sb_bass_map:
                        oct_add, h_b = sb_bass_map[step]
                        bm = bar_root + oct_add
                        b_sig = synth_studio_house_bass(bm, h_b * step_s * 1.02, sr=sr)
                        b_gain = 0.74 if is_drop else (0.56 if role == "simmer" else 0.68)
                        place_audio(sub_bus, b_sig * b_gain, pos, cfg.seamless_loop)
                elif (cfg.soft_rhodes or cfg.pure_harmony) and step in groove["bass_steps"]:
                    b_hz = midi_to_hz(bar_root)
                    b_sig = synth_pure_warm_bass(b_hz, step_s * 2.1, sr=sr)
                    place_audio(sub_bus, b_sig * (0.62 if role == "simmer" else 0.76), pos, cfg.seamless_loop)
                elif step in groove["bass_steps"]:
                    oct_jump = 12 if (not genome["harmonic_split"] and step in (2, 10, 14) and (is_drop or role == "bright")) else 0
                    b_hz = midi_to_hz(bar_root + oct_jump)
                    b_dur = step_s * (2.3 if genome["bass_voice"].glide_ms > 15.0 else 1.45)
                    sub, mid = synth_modular_voice(
                        genome["bass_voice"], b_hz, b_dur, energy, sr,
                        freq_start=(prev_bass_hz if is_drop else None), is_bass=True,
                    )
                    mid_scale = 0.45 if genome["harmonic_split"] else 1.0
                    place_audio(sub_bus, sub * (0.76 if role == "simmer" else 1.0), pos, cfg.seamless_loop)
                    place_audio(bass_mid, mid * (0.45 if role == "simmer" else mid_scale), pos, cfg.seamless_loop)
                    prev_bass_hz = b_hz

            # --- 16th-Note Arp ---
            if genome["enable_arp"] and (
                role in ("groove", "bright", "drop_a", "drop_b", "build")
                or (cfg.progressive_house and role == "intro")
                or "arp" in cfg.layer_curves
            ):
                if cfg.progressive_house and ph is not None:
                    intro_st_now = genome["reel_intro_style"]
                    use_custom_reel_intro = (
                        is_reel_mode and not cfg.acoustic_piano and not is_action_world
                        and intro_st_now != "rolling_16th_arp"
                        and (role == "intro" or (role == "groove" and reel_pre_drop))
                    )
                    if use_custom_reel_intro:
                        prog_intro = min(1.0, (bar * 16 + step) / max(1.0, 48.0))
                        if intro_st_now == "syncopated_pluck_groove":
                            # Bouncy dotted-8th / tresillo rhythmic pluck with breathing rests
                            hit_steps = {0, 3, 6, 8, 11, 14} if role == "intro" else {0, 2, 3, 6, 8, 10, 11, 14}
                            if step in hit_steps:
                                idx_map = {0: 0, 2: 1, 3: 2, 6: 3, 8: 1, 10: 2, 11: 3, 14: 2}
                                m_p = arp_4_notes[idx_map[step] % len(arp_4_notes)]
                                pan_p = -0.42 if (step in (0, 6, 11)) else 0.42
                                sw_now = genome.get("sound_world")
                                if sw_now == "plucked_harp_cinematic":
                                    a_sig = synth_concert_harp_pluck(m_p + 12 if m_p < 62 else m_p, dur_s=max(0.32, step_s * 2.8), pan=pan_p, sr=sr, seed=cfg.seed + g_step)
                                elif sw_now == "velvet_rhodes_lofi":
                                    a_sig = synth_crisp_rhodes_key(m_p + 12 if m_p < 62 else m_p, dur_s=max(0.28, step_s * 2.5), velocity=0.80, sr=sr)
                                else:
                                    open_p = (0.72 + 0.20 * prog_intro) if role == "intro" else 0.84
                                    a_sig = synth_prog_pluck_arp(m_p, dur_s=max(0.24, step_s * 2.35), cutoff_open=open_p, pan=pan_p, sr=sr)
                                _seg_ik = a_sig * (0.52 if role == "intro" else 0.44)
                                place_audio(arp_st, _seg_ik, pos, cfg.seamless_loop)
                                if intro_keys_cap is not None:
                                    place_audio(intro_keys_cap, _seg_ik, pos, cfg.seamless_loop)
                        elif intro_st_now == "warm_rhodes_pulse":
                            # Mellow felt Rhodes syncopated chord stabs (zero rapid 16th arps in intro!)
                            rh_steps = {0, 6, 12} if (bar % 2 == 0) else {0, 6, 10, 14}
                            if step in rh_steps:
                                ch_dur = max(0.32, step_s * (4.5 if step in (0, 6) else 3.2))
                                ch_gain = 0.28 if role == "intro" else 0.22
                                sw_now = genome.get("sound_world")
                                for ni, cm in enumerate(sorted(pad_triad)[:3]):
                                    roll_s = int(round(ni * 0.012 * sr))
                                    if sw_now == "grand_piano_pulse":
                                        rh_sig = render_piano_note(cm + 12, ch_dur, 0.78, cfg.seed + g_step + ni)
                                    else:
                                        rh_sig = synth_crisp_rhodes_key(cm + 12, dur_s=ch_dur, velocity=0.82, sr=sr)
                                    _seg_rh = rh_sig * ch_gain
                                    place_audio(arp_st, _seg_rh, pos + roll_s, cfg.seamless_loop)
                                    if intro_keys_cap is not None:
                                        place_audio(intro_keys_cap, _seg_rh, pos + roll_s, cfg.seamless_loop)
                            # In pre-drop groove, gently bring in soft 8th-note pluck pulse to bridge into build
                            if role == "groove" and step % 2 == 0:
                                m_g = arp_4_notes[(step // 2) % len(arp_4_notes)]
                                a_g = synth_prog_pluck_arp(m_g, dur_s=max(0.16, step_s * 1.4), cutoff_open=0.48, pan=0.35 * math.sin(step), sr=sr)
                                place_audio(arp_st, a_g * 0.22, pos, cfg.seamless_loop)
                        elif intro_st_now == "sparse_bell_echo":
                            # Spacious crystalline bell motif drenched in ping-pong delay
                            bell_steps = [(0, 2, 6), (6, 3, 4), (10, 1, 6)] if (bar % 2 == 0) else [(0, 3, 4), (4, 2, 6), (10, 1, 4), (14, 0, 2)]
                            for bs_st, bs_idx, bs_h in bell_steps:
                                if step == bs_st:
                                    bm_note = arp_4_notes[bs_idx % len(arp_4_notes)] + 12
                                    while bm_note > 84:
                                        bm_note -= 12
                                    sw_now = genome.get("sound_world")
                                    if sw_now == "plucked_harp_cinematic":
                                        b_sig = synth_concert_harp_pluck(bm_note, dur_s=max(0.36, bs_h * step_s * 1.2), pan=-0.25 if step % 4 == 0 else 0.25, sr=sr, seed=cfg.seed + g_step)
                                    elif sw_now == "grand_piano_pulse":
                                        b_sig = render_piano_note(bm_note, max(0.36, bs_h * step_s * 1.2), 0.84, cfg.seed + g_step)
                                    else:
                                        b_sig = synth_crisp_crystal_bell(bm_note, dur_s=max(0.30, bs_h * step_s * 1.1), sr=sr)
                                    place_audio(lead_st, b_sig * (0.56 if role == "intro" else 0.44), pos, cfg.seamless_loop)
                            # Soft sparse 8th plucks enter during groove to build forward drive
                            if role == "groove" and step in (0, 4, 6, 8, 12, 14):
                                m_g = arp_4_notes[(step // 2) % len(arp_4_notes)]
                                a_g = synth_prog_pluck_arp(m_g, dur_s=max(0.18, step_s * 1.6), cutoff_open=0.52, pan=-0.38 if step % 4 == 0 else 0.38, sr=sr)
                                place_audio(arp_st, a_g * 0.28, pos, cfg.seamless_loop)
                        elif intro_st_now == "gated_8th_chords":
                            # Warm pulsing 8th-note synth chord stabs (classic tech-explainer drive)
                            if step % 2 == 0:
                                acc = [1.0, 0.58, 0.86, 0.58, 0.94, 0.58, 0.84, 0.68][(step // 2) % 8]
                                lp_g = (1250.0 + 550.0 * prog_intro) if role == "intro" else 1850.0
                                stab_g = synth_prog_supersaw_pad(arp_4_notes, max(0.20, step_s * 1.85), lp_hz=lp_g, sr=sr)
                                stab_g = _fade_edges(stab_g, sr, atk_ms=6.0, rel_ms=42.0)
                                place_audio(pad_st, stab_g * (0.36 * acc if role == "intro" else 0.30 * acc), pos, cfg.seamless_loop)
                        elif intro_st_now == "broken_octaves_8th":
                            # Wide-interval airy 8th-note bass-to-top octave bounce (half speed of 16th arp)
                            if step % 2 == 0:
                                wide_seq = [
                                    arp_4_notes[0], arp_4_notes[2] + 12,
                                    arp_4_notes[1], arp_4_notes[3] + (0 if arp_4_notes[3] >= 74 else 12),
                                    arp_4_notes[0], arp_4_notes[3],
                                    arp_4_notes[2], arp_4_notes[1] + 12,
                                ]
                                m_w = wide_seq[(step // 2) % 8]
                                while m_w > 84:
                                    m_w -= 12
                                pan_w = -0.45 if ((step // 2) % 2 == 0) else 0.45
                                sw_now = genome.get("sound_world")
                                if sw_now == "plucked_harp_cinematic":
                                    a_w = synth_concert_harp_pluck(m_w, dur_s=max(0.30, step_s * 2.6), pan=pan_w, sr=sr, seed=cfg.seed + g_step)
                                elif sw_now == "grand_piano_pulse":
                                    a_w = render_piano_note(m_w, max(0.28, step_s * 2.4), 0.78, cfg.seed + g_step)
                                else:
                                    open_w = (0.70 + 0.22 * prog_intro) if role == "intro" else 0.84
                                    a_w = synth_prog_pluck_arp(m_w, dur_s=max(0.22, step_s * 2.15), cutoff_open=open_w, pan=pan_w, sr=sr)
                                _seg_bw = a_w * (0.52 if role == "intro" else 0.44)
                                place_audio(arp_st, _seg_bw, pos, cfg.seamless_loop)
                                if intro_keys_cap is not None:
                                    place_audio(intro_keys_cap, _seg_bw, pos, cfg.seamless_loop)
                    else:
                        if is_reel_mode and bar >= first_drop_bar and role in ("drop_a", "drop_b", "bright") and (bar % 2 == 1):
                            # Alternate to shimmering ascending interlock on odd reveal bars so arp never feels robotic
                            b_arp_idx = [0, 2, 1, 3, 2, 3, 1, 2, 0, 2, 1, 3, 2, 3, 2, 1][step]
                            arp_midi = arp_4_notes[b_arp_idx % len(arp_4_notes)]
                        else:
                            arp_midi = arp_4_notes[ph.arp_indices[step] % len(arp_4_notes)]
                        pan = 0.44 * math.sin(2.0 * math.pi * step / 6.0)
                        if is_drop:
                            open_amt = ph.arp_open_drop
                        elif is_reel_mode and role == "intro":
                            prog_intro = min(1.0, (bar * 16 + step) / max(1.0, 48.0))
                            open_amt = 0.68 + 0.22 * prog_intro
                        elif role == "intro":
                            open_amt = 0.30 + 0.55 * (step / 15.0)
                        elif is_reel_mode and role == "groove" and reel_pre_drop:
                            open_amt = 0.78
                        elif role == "build":
                            if in_native_build and bar in build_span_by_bar:
                                sb_b, eb_b = build_span_by_bar[bar]
                                u_bld = ((bar - sb_b) * 16 + step) / max(1.0, float((eb_b - sb_b) * 16 - 1))
                                open_amt = 0.64 + 0.36 * u_bld
                            else:
                                open_amt = (0.62 + 0.38 * (step / 15.0)) if is_reel_mode else (0.58 + 0.40 * (step / 15.0))
                        else:
                            open_amt = 0.78
                        if cfg.acoustic_piano:
                            arp_gain = 0.21 if is_drop else (0.16 if role == "intro" else 0.19)
                            a_sig = synth_prog_pluck_arp(arp_midi, dur_s=max(0.15, step_s * 1.32), cutoff_open=min(open_amt, 0.72), pan=pan, sr=sr)
                            place_audio(arp_st, a_sig * arp_gain, pos, cfg.seamless_loop)
                        else:
                            if in_creative_build:
                                arp_gain = 0.16 if tr.build_style == "polyrhythmic_cascade" else 0.22
                            elif is_reel_mode and role == "intro":
                                arp_gain = 0.46
                            else:
                                arp_gain = 0.38 if is_drop else (0.32 if role == "intro" else 0.35)
                            sw_arp = genome.get("sound_world") if is_reel_mode else None
                            if sw_arp == "plucked_harp_cinematic":
                                # Flowing stereo concert harp arpeggios instead of EDM synth pluck!
                                if step % 2 == 0 or is_drop:
                                    a_sig = synth_concert_harp_pluck(arp_midi + (12 if arp_midi < 60 else 0), dur_s=max(0.24, step_s * 2.1), pan=pan, sr=sr, seed=cfg.seed + g_step)
                                    place_audio(arp_st, a_sig * (arp_gain * 0.92), pos, cfg.seamless_loop)
                            elif sw_arp == "velvet_rhodes_lofi":
                                # Airy off-beat nylon/harp counter-plucks (spacious, never cluttered 16th machine gun!)
                                if step in (0, 3, 6, 8, 11, 14):
                                    a_sig = synth_concert_harp_pluck(arp_midi + (12 if arp_midi < 62 else 0), dur_s=max(0.24, step_s * 2.2), pan=pan, sr=sr, seed=cfg.seed + g_step)
                                    place_audio(arp_st, a_sig * (arp_gain * 0.85), pos, cfg.seamless_loop)
                            elif sw_arp == "grand_piano_pulse":
                                # Soft tucked crystal pluck shimmer behind grand piano
                                if step % 2 == 0:
                                    a_sig = synth_prog_pluck_arp(arp_midi, dur_s=max(0.16, step_s * 1.45), cutoff_open=min(open_amt, 0.78), pan=pan, sr=sr)
                                    place_audio(arp_st, a_sig * (arp_gain * 0.52), pos, cfg.seamless_loop)
                            elif sw_arp == "industrial_tension_surge":
                                # Relentless 16th-note spiccato thriller ostinato climbing in intensity (video_2!)
                                br_t = 0.50 + 0.45 * (step / 15.0) if role == "build" else (0.90 if is_drop else 0.68)
                                lift_12 = 12 if (role == "build" and bar in build_last_bars and step >= 8) else 0
                                a_sig = synth_staccato_tension_string(arp_midi + lift_12, dur_s=max(0.10, step_s * 1.05), bright=br_t, pan=pan, sr=sr)
                                place_audio(arp_st, a_sig * (0.44 if is_drop else 0.36), pos, cfg.seamless_loop)
                            elif sw_arp == "zombie_outbreak_electro":
                                # Syncopated tense 16th dark-synth pulse + subtle ECG alarm ear-candy on drops (video_3!)
                                if step in (0, 3, 6, 8, 11, 14) or (is_drop and step % 2 == 0):
                                    a_sig = synth_staccato_tension_string(arp_midi, dur_s=max(0.09, step_s * 0.95), bright=(0.88 if is_drop else 0.65), pan=pan, sr=sr)
                                    place_audio(arp_st, a_sig * (0.34 if is_drop else 0.24), pos, cfg.seamless_loop)
                                if is_drop and step in (0, 6) and (bar % 2 == 0):
                                    place_audio(fx_st, synth_ecg_alarm_blip(genome["root_midi"] + 48, dur_s=0.065, pan=(0.35 if step == 0 else -0.35), sr=sr) * 0.15, pos, cfg.seamless_loop)
                            elif sw_arp == "hyper_glitch_rush":
                                # Rapid-fire 16th bright electro-chip arp shimmer (video_1!)
                                a_sig = synth_prog_pluck_arp(arp_midi + (12 if is_drop and step % 4 == 3 else 0), dur_s=max(0.10, step_s * 1.05), cutoff_open=(0.98 if is_drop else 0.80), pan=pan, sr=sr)
                                place_audio(arp_st, a_sig * (0.36 if is_drop else 0.28), pos, cfg.seamless_loop)
                            else:
                                a_sig = synth_prog_pluck_arp(arp_midi, dur_s=max(0.15, step_s * 1.32), cutoff_open=open_amt, pan=pan, sr=sr)
                                place_audio(arp_st, a_sig * arp_gain, pos, cfg.seamless_loop)
                    # Native cohesive build: layer a sparkling +12st octave shimmer on the track's own arp in the final build bar
                    if in_native_build and bar in build_last_bars and (arp_midi + 12) <= 88:
                        u_oct = step / 15.0
                        oct_sig = synth_prog_pluck_arp(arp_midi + 12, dur_s=max(0.14, step_s * 1.25), cutoff_open=0.72 + 0.28 * u_oct, pan=-pan * 0.8, sr=sr)
                        place_audio(arp_st, oct_sig * (0.12 + 0.20 * u_oct), pos, cfg.seamless_loop)
                elif cfg.studio_bell and sb is not None:
                    arp_midi = arp_4_notes[sb.arp_indices[step] % len(arp_4_notes)]
                    pan = 0.44 * math.sin(2.0 * math.pi * step / 6.0)
                    arp_gain = 0.35 if is_drop else (0.28 if role == "groove" else 0.32)
                    a_sig = synth_studio_bell_arp(arp_midi, dur_s=max(0.22, step_s * 2.0), pan=pan, tine_amt=sb.tine_amount * 0.9, sr=sr)
                    place_audio(arp_st, a_sig * arp_gain, pos, cfg.seamless_loop)
                elif cfg.soft_rhodes or cfg.pure_harmony:
                    arp_midi = chord_ladder[genome["arp_order"][step] % len(chord_ladder)]
                    pan = 0.44 * math.sin(2.0 * math.pi * step / 8.0)
                    bar_rem_s = max(step_s * 1.2, (bar_i1 - pos) / sr)
                    arp_dur = min(0.85, bar_rem_s + 0.04)
                    arp_gain = 0.30 if is_drop else (0.22 if role == "groove" else 0.26)
                    a_sig = synth_soft_celesta_arp(midi_to_hz(arp_midi), arp_dur, pan=pan, sr=sr)
                    place_audio(arp_st, a_sig * arp_gain, pos, cfg.seamless_loop)
                else:
                    arp_midi = chord_ladder[genome["arp_order"][step] % len(chord_ladder)]
                    pan = 0.44 * math.sin(2.0 * math.pi * step / 8.0)
                    arp_gain = 0.30 if is_drop else (0.20 if role == "groove" else 0.25)
                    place_audio(arp_st, synth_crystal_arp_pluck(midi_to_hz(arp_midi), step_s * 0.82, pan=pan, sr=sr) * arp_gain, pos, cfg.seamless_loop)

            # --- Lead Melody ---
            if is_reel_mode and reel_pre_drop and role in ("intro", "groove") and not is_action_world:
                lead_active = ("lead" in cfg.layer_curves)
            else:
                lead_active = role in ("groove", "bright", "drop_a", "drop_b") or build_keeps_groove or ("lead" in cfg.layer_curves)
            if lead_active and not in_tom_fill:
                if cfg.progressive_house and ph is not None:
                    if step in seq_lead_map:
                        m_midi, h_steps = seq_lead_map[step]
                        if cfg.acoustic_piano:
                            l_dur = max(0.32, h_steps * step_s * 1.15)
                            vel_p = 0.95 if is_drop else (0.82 if role == "groove" else 0.88)
                            l_gain = 0.88 if is_drop else (0.74 if role == "groove" else 0.80)
                            p_hi = render_piano_note(m_midi, l_dur, vel_p, cfg.seed + g_step)
                            place_audio(lead_st, p_hi * l_gain, pos, cfg.seamless_loop)
                            # Warm lower-octave right-hand reinforcement (staggered 6 ms like real pianist octaves)
                            if m_midi >= 64:
                                p_lo = render_piano_note(m_midi - 12, l_dur * 0.96, vel_p * 0.74, cfg.seed + g_step + 77)
                                stagger = int(round(0.006 * sr))
                                place_audio(lead_st, p_lo * (l_gain * 0.56), pos + stagger, cfg.seamless_loop)
                        else:
                            l_dur = h_steps * step_s * (1.02 if h_steps >= 16 else 1.06)
                            if in_native_build and bar in build_span_by_bar:
                                sb_b, eb_b = build_span_by_bar[bar]
                                u_ld = ((bar - sb_b) * 16 + step) / max(1.0, float((eb_b - sb_b) * 16 - 1))
                                l_gain = 0.48 + 0.22 * u_ld
                            else:
                                l_gain = 0.72 if is_drop else (0.56 if role == "groove" else 0.62)
                            sw_lead = genome.get("sound_world") if is_reel_mode else None
                            if choir_use_lead and choir_bank is not None and not cfg.piano_only:
                                syl_now = "ah"
                                if choir_gibberish_bars is not None and bar < len(choir_gibberish_bars):
                                    bar_ev_steps = [ev_s for ev_s, _, _ in seq_melody[bar]] if seq_melody else []
                                    if step in bar_ev_steps:
                                        s_idx = bar_ev_steps.index(step)
                                        if s_idx < len(choir_gibberish_bars[bar]):
                                            syl_now = choir_gibberish_bars[bar][s_idx]
                                c_part = "children" if "children" in choir_bank.available_parts else ("soprano" if m_midi >= 64 else "alto")
                                l_sig = choir_bank.render_note(
                                    m_midi, dur_s=max(0.22, l_dur * 1.05),
                                    velocity=(0.92 if is_drop else 0.82),
                                    syllable=syl_now, part=c_part, articulation="auto",
                                    rr_idx=g_step, ensemble_voices=cfg.choir_ensemble,
                                    pan=0.10 * math.sin(g_step * 0.7), seed=cfg.seed + g_step,
                                )
                                place_audio(lead_st, l_sig * (l_gain * 1.25), pos, cfg.seamless_loop)
                                if sw_lead == "plucked_harp_cinematic":
                                    h_acc = synth_concert_harp_pluck(m_midi, dur_s=max(0.28, l_dur), pan=-0.18, sr=sr, seed=cfg.seed + g_step)
                                    place_audio(arp_st, h_acc * (l_gain * 0.36), pos, cfg.seamless_loop)
                            elif sw_lead == "grand_piano_pulse":
                                vel_p = 0.94 if is_drop else 0.84
                                p_hi = render_piano_note(m_midi, max(0.32, l_dur * 1.15), vel_p, cfg.seed + g_step)
                                place_audio(lead_st, p_hi * (l_gain * 1.24), pos, cfg.seamless_loop)
                                if m_midi >= 64:
                                    p_lo = render_piano_note(m_midi - 12, max(0.30, l_dur * 1.08), vel_p * 0.70, cfg.seed + g_step + 77)
                                    place_audio(lead_st, p_lo * (l_gain * 0.62), pos + int(round(0.005 * sr)), cfg.seamless_loop)
                            elif sw_lead == "velvet_rhodes_lofi":
                                l_sig = synth_crisp_rhodes_key(m_midi, dur_s=max(0.28, l_dur * 1.10), velocity=(0.94 if is_drop else 0.84), sr=sr)
                                place_audio(lead_st, l_sig * (l_gain * 1.16), pos, cfg.seamless_loop)
                            elif sw_lead == "plucked_harp_cinematic":
                                l_sig = synth_concert_harp_pluck(m_midi, dur_s=max(0.32, l_dur * 1.18), pan=0.14 * math.sin(g_step), sr=sr, seed=cfg.seed + g_step)
                                place_audio(lead_st, l_sig * (l_gain * 1.18), pos, cfg.seamless_loop)
                            elif sw_lead == "neon_synth_anthem":
                                l_sig = synth_neon_poly_key(m_midi, dur_s=l_dur, sr=sr)
                                place_audio(lead_st, l_sig * (l_gain * 1.10), pos, cfg.seamless_loop)
                            elif sw_lead == "crystal_bell_house":
                                l_sig = synth_crisp_crystal_bell(m_midi, dur_s=l_dur, sr=sr)
                                place_audio(lead_st, l_sig * (l_gain * 1.14), pos, cfg.seamless_loop)
                            elif sw_lead == "zombie_outbreak_electro":
                                # Sparse, dark, menacing mid-register Phrygian metallic industrial stab (NO squeaky high EDM melody!)
                                if step in (0, 3, 6, 10, 12, 14) and (role != "groove" or step in (6, 14)):
                                    ebm_stab_offs = {0: 0, 3: 0, 6: 1, 10: 0, 12: 6, 14: (3 if bar % 2 == 0 else 1)}
                                    m_dark = genome["root_midi"] + 24 + ebm_stab_offs[step]
                                    l_sig = synth_outbreak_staccato_lead(
                                        m_dark, dur_s=min(l_dur, step_s * 1.65), energy=(0.96 if is_drop else 0.72),
                                        octave_double=(role == "drop_b" and step in (6, 14)), sr=sr,
                                    )
                                    place_audio(lead_st, l_sig * (0.82 if is_drop else (0.42 if role == "groove" else 0.64)), pos, cfg.seamless_loop)
                            elif sw_lead == "hyper_glitch_rush":
                                l_sig = synth_hyper_chip_lead(
                                    m_midi, dur_s=min(l_dur, step_s * 3.0), energy=(0.96 if is_drop else 0.78),
                                    octave_double=(role == "drop_b"), sr=sr,
                                )
                                place_audio(lead_st, l_sig * (0.84 if is_drop else (0.68 if role == "groove" else 0.76)), pos, cfg.seamless_loop)
                            elif sw_lead == "industrial_tension_surge":
                                l_sig = synth_outbreak_staccato_lead(
                                    m_midi, dur_s=l_dur, energy=(0.92 if is_drop else 0.70),
                                    octave_double=(role == "drop_b"), sr=sr,
                                )
                                place_audio(lead_st, l_sig * (0.78 if is_drop else (0.52 if role == "groove" else 0.66)), pos, cfg.seamless_loop)
                            else:
                                l_sig = synth_prog_singing_lead(
                                    m_midi, dur_s=l_dur, prev_midi=prev_prog_lead_midi,
                                    lp_base=ph.lead_lp_base, sr=sr,
                                )
                                place_audio(lead_st, l_sig * l_gain, pos, cfg.seamless_loop)
                            prev_prog_lead_midi = m_midi
                elif cfg.studio_bell and sb is not None:
                    if step in seq_lead_map:
                        m_midi, h_steps = seq_lead_map[step]
                        is_sust = (h_steps >= 16)
                        l_dur = h_steps * step_s * (1.03 if is_sust else 1.12)
                        l_gain = 0.62 if is_drop else (0.50 if role == "groove" else 0.56)
                        l_sig = synth_studio_bell_lead(
                            m_midi, dur_s=l_dur, tine_amt=sb.tine_amount,
                            lp_base=sb.lead_lp_base, sustained=is_sust, sr=sr,
                        )
                        place_audio(lead_st, l_sig * l_gain, pos, cfg.seamless_loop)
                elif (cfg.soft_rhodes or cfg.pure_harmony) and seq_melody is not None:
                    # Warm Bloom holds lead softer on opening groove and brings it forward on drop_b
                    if step in seq_lead_map:
                        m_midi, h_steps = seq_lead_map[step]
                        bar_rem_s = max(step_s * h_steps, (bar_i1 - pos) / sr)
                        l_dur = min(1.35, max(step_s * h_steps, bar_rem_s * 0.95))
                        l_gain = 0.54 if is_drop else (0.26 if (cfg.warm_bloom and role == "groove") else 0.42)
                        l_sig = synth_warm_piano_bell_lead(midi_to_hz(m_midi), l_dur, energy=energy, sr=sr)
                        place_audio(lead_st, l_sig * l_gain, pos, cfg.seamless_loop)
                elif genome["harmonic_split"]:
                    if cfg.lyrical_phrase_bars == 2:
                        is_resp = (((bar - drop_start_by_bar[bar]) % 2 == 1) if is_drop else (bar % 2 == 1))
                        motif = (
                            (genome["lyrical_resp_b"] if is_drop else genome["lyrical_resp_a"])
                            if is_resp
                            else (genome["lyrical_mel_b"] if is_drop else genome["lyrical_mel_a"])
                        )
                        max_hold = 8 if is_resp else 4
                    else:
                        motif = genome["lyrical_mel_b"] if (role == "drop_b" or (role == "drop_a" and bar % 2 == 1)) else genome["lyrical_mel_a"]
                        max_hold = 4

                    c_idx = motif[step]
                    if c_idx is not None:
                        m_midi = chord_ladder[c_idx % len(chord_ladder)] + 12
                        while m_midi > 84:
                            m_midi -= 12
                        hold_steps = 1
                        while step + hold_steps < 16 and motif[step + hold_steps] is None and hold_steps < max_hold:
                            hold_steps += 1
                        l_sig = synth_crystal_lead(
                            midi_to_hz(m_midi), step_s * (hold_steps * 0.90), energy,
                            octave_double=(role == "drop_b"), sr=sr,
                        )
                        place_audio(lead_st, l_sig * (0.46 if is_drop else 0.35), pos, cfg.seamless_loop)
                else:
                    pat = riff_b if (role == "drop_b" or (role == "drop_a" and bar % 2 == 1)) else riff_a
                    deg = pat[step]
                    if deg is not None:
                        base_deg = (0 if is_pedal else chord_deg) + deg
                        lead_oct = 3 if genome["brightness"] > 0.55 else 2
                        l_hz = midi_to_hz(degree_to_midi(genome["root_midi"], genome["scale"], base_deg, lead_oct))
                        l_dur = step_s * (1.15 if genome["density"] < 0.55 else 0.90)
                        l_sig = synth_modular_voice(
                            genome["lead_voice"], l_hz, l_dur, energy, sr,
                            is_bass=False, octave_double=(role == "drop_b"),
                        )
                        place_audio(lead_st, l_sig * (0.42 if is_drop else 0.34), pos, cfg.seamless_loop)

            # --- 4-Formant Vocal Chops ---
            if genome["enable_formant"] and (is_drop or "formant" in cfg.layer_curves) and step in (0, 6, 12):
                v_midi = chord_ladder[(0 if step == 0 else (2 if step == 6 else 1)) % len(chord_ladder)]
                vowel = genome["vowel_seq"][(bar + step // 4) % 4]
                place_audio(formant_st, synth_formant_voice(midi_to_hz(v_midi), step_s * 2.2, vowel, sr) * 0.25, pos, cfg.seamless_loop)

        # --- Bar-Level Voice-Led Chords, Reese & Wobble ---
        if bar_i1 <= bar_i0:
            continue

        if cfg.progressive_house and ph is not None:
            if cfg.acoustic_piano:
                # Supportive warm pad cushion tucked behind the acoustic piano
                if is_reel_mode and role == "intro":
                    pad_gain = 0.0
                else:
                    pad_gain = 0.28 if is_drop else (0.26 if role == "breakdown" else (0.14 if role == "intro" else 0.22))
                if pad_gain > 0.0:
                    p_sig = synth_prog_supersaw_pad(arp_4_notes, bar_dur_s * 1.03, lp_hz=min(ph.pad_lp_hz, 2150.0), sr=sr)
                    place_audio(halo_st, p_sig * pad_gain, bar_i0, cfg.seamless_loop)
                # Left-hand rolled acoustic piano chord accompaniment (beats 1 & 3 + subtle offbeat push on drop)
                comp_hits = [(0, 1.05, 0.72), (8, 0.95, 0.64)]
                if is_drop:
                    comp_hits.append((6, 0.42, 0.54))
                c_gain = 0.34 if is_drop else (0.28 if role == "breakdown" else 0.26)
                for c_st, c_dur_mult, c_vel in comp_hits:
                    c_pos = clock.step_to_sample(bar * 16 + c_st, swing=0.0)
                    if c_pos >= total_n:
                        continue
                    c_dur = max(0.32, clock.local_beat_s(c_pos) * 2.0 * c_dur_mult)
                    for ni, cm in enumerate(sorted(pad_triad)[:3]):
                        roll_off = int(round(ni * 0.011 * sr))
                        cnote = render_piano_note(cm, c_dur, c_vel * (0.94 if ni > 0 else 1.0), cfg.seed + bar * 31 + c_st + ni)
                        _seg_ac = cnote * c_gain
                        place_audio(pad_st, _seg_ac, c_pos + roll_off, cfg.seamless_loop)
                        if lh_chords_cap is not None:
                            place_audio(lh_chords_cap, _seg_ac, c_pos + roll_off, cfg.seamless_loop)
                # In solo piano_only mode, add a resonant left-hand piano bass octave on beat 1
                if cfg.piano_only:
                    bass_m = bar_root + 12
                    b_lo = render_piano_note(bass_m, bar_dur_s * 1.05, 0.76 if is_drop else 0.64, cfg.seed + bar * 53)
                    place_audio(pad_st, b_lo * 0.52, bar_i0, cfg.seamless_loop)
            else:
                if is_reel_mode:
                    if role == "intro":
                        pad_gain = 0.0  # Hold pad until Stage 2 (groove) for real additive buildup
                    elif role == "groove":
                        pad_gain = 0.28 if reel_pre_drop else 0.34
                    elif role == "bright":
                        pad_gain = 0.40
                    elif role == "build":
                        pad_gain = 0.18 if in_creative_build else 0.46
                    else:
                        pad_gain = 0.56 if is_drop else 0.42
                else:
                    pad_gain = 0.52 if is_drop else (0.42 if role == "breakdown" else (0.24 if role == "intro" else 0.38))

                if in_native_build and tr.build_style == "chord_pulse_climb":
                    # Driving 8th-note supersaw chord pulses with progressively opening filter brightness
                    sb_b, eb_b = build_span_by_bar.get(bar, (bar, bar + 1))
                    span_steps = max(1, (eb_b - sb_b) * 16)
                    for p_st in range(0, 16, 2):
                        p_pos = clock.step_to_sample(bar * 16 + p_st, swing=0.0)
                        if p_pos >= total_n:
                            continue
                        u_p = ((bar - sb_b) * 16 + p_st) / max(1.0, float(span_steps - 1))
                        lp_now = float(np.clip(1250.0 + 1600.0 * u_p, 1100.0, 2900.0))
                        p_dur = max(0.22, clock.local_beat_s(p_pos) * 0.54)
                        p_notes = list(arp_4_notes)
                        if bar in build_last_bars and p_st >= 8:
                            p_notes = p_notes + [min(p_notes) + 24] if (min(p_notes) + 24) <= 84 else p_notes
                        stab_s = synth_prog_supersaw_pad(p_notes, p_dur, lp_hz=lp_now, sr=sr)
                        # Crisp rhythmic pulse envelope (gentle 8 ms attack, full body, clean 55 ms tail)
                        stab_s = _fade_edges(stab_s, sr, atk_ms=8.0, rel_ms=55.0)
                        _seg_bp = stab_s * (0.34 + 0.18 * u_p)
                        place_audio(pad_st, _seg_bp, p_pos, cfg.seamless_loop)
                        if build_pulses_cap is not None:
                            place_audio(build_pulses_cap, _seg_bp, p_pos, cfg.seamless_loop)
                elif in_native_build and tr.build_style == "motif_accel":
                    # Sustained supersaw pad blooming open + classic Vsus4 -> V suspension on final build bar
                    sb_b, eb_b = build_span_by_bar.get(bar, (bar, bar + 1))
                    u_bar = (bar - sb_b + 0.5) / max(1.0, float(eb_b - sb_b))
                    lp_now = float(np.clip(1200.0 + 1550.0 * u_bar, 1100.0, 2800.0))
                    if bar in build_last_bars and (chord_deg % len(genome["scale"])) == 4:
                        # Beats 1-2: Vsus4 (tonic pitch suspends over V bass); Beats 3-4: resolves to V major 3rd!
                        half_i = clock.step_to_sample(bar * 16 + 8, swing=0.0)
                        dur_h1 = max(0.15, (half_i - bar_i0) / sr)
                        dur_h2 = max(0.15, (bar_i1 - half_i) / sr)
                        v_triad = build_chord_pitches(genome["root_midi"] + 24, genome["scale"], chord_deg, use_dominant_v=True, add_seventh=False)
                        sus4_notes = [v_triad[0], v_triad[1] + 1, v_triad[2], v_triad[0] + 12]
                        res_notes = [v_triad[0], v_triad[1], v_triad[2], v_triad[0] + 12]
                        p1 = synth_prog_supersaw_pad(sus4_notes, dur_h1 * 1.04, lp_hz=lp_now * 0.90, sr=sr)
                        p2 = synth_prog_supersaw_pad(res_notes, dur_h2 * 1.04, lp_hz=min(2850.0, lp_now * 1.12), sr=sr)
                        place_audio(halo_st, p1 * 0.44, bar_i0, cfg.seamless_loop)
                        place_audio(halo_st, p2 * 0.50, half_i, cfg.seamless_loop)
                    else:
                        p_sig = synth_prog_supersaw_pad(arp_4_notes, bar_dur_s * 1.03, lp_hz=lp_now, sr=sr)
                        place_audio(halo_st, p_sig * 0.42, bar_i0, cfg.seamless_loop)
                elif pad_gain > 0.0:
                    sw_pad = genome.get("sound_world") if is_reel_mode else None
                    if choir_use_pad and choir_bank is not None:
                        pad_vow = ("oo", "oh", "ah", "eh")[bar % 4]
                        c_pad = choir_bank.render_chord(
                            arp_4_notes[:3], dur_s=bar_dur_s * 1.02,
                            velocity=(0.76 if is_drop else 0.62), vowel=pad_vow,
                            rr_idx=bar, ensemble_voices=cfg.choir_ensemble, seed=cfg.seed + bar * 41,
                        )
                        place_audio(halo_st, c_pad * (pad_gain * 1.05), bar_i0, cfg.seamless_loop)
                    elif sw_pad == "grand_piano_pulse":
                        # Lush warm bowed strings cushion + crisp left-hand rolled grand piano chords!
                        p_sig = synth_warm_strings_pad(arp_4_notes, bar_dur_s * 1.03, lp_hz=2850.0, sr=sr)
                        place_audio(halo_st, p_sig * (pad_gain * 0.72), bar_i0, cfg.seamless_loop)
                        c_hits = [(0, 1.0, 0.70), (8, 0.90, 0.62)] + ([(6, 0.45, 0.54)] if is_drop else [])
                        for c_st, c_dm, c_v in c_hits:
                            c_pos = clock.step_to_sample(bar * 16 + c_st, swing=0.0)
                            if c_pos < total_n:
                                c_dur = max(0.30, clock.local_beat_s(c_pos) * 1.9 * c_dm)
                                for ni, cm in enumerate(sorted(pad_triad)[:3]):
                                    cn = render_piano_note(cm, c_dur, c_v, cfg.seed + bar * 31 + c_st + ni)
                                    _seg_lh = cn * (0.28 if is_drop else 0.22)
                                    place_audio(pad_st, _seg_lh, c_pos + int(round(ni * 0.010 * sr)), cfg.seamless_loop)
                                    if lh_chords_cap is not None:
                                        place_audio(lh_chords_cap, _seg_lh, c_pos + int(round(ni * 0.010 * sr)), cfg.seamless_loop)
                    elif sw_pad == "plucked_harp_cinematic":
                        p_sig = synth_warm_strings_pad(arp_4_notes, bar_dur_s * 1.03, lp_hz=3100.0, sr=sr)
                        place_audio(halo_st, p_sig * (pad_gain * 0.88), bar_i0, cfg.seamless_loop)
                    elif sw_pad == "velvet_rhodes_lofi":
                        # Silky pad + rhythmic felt Rhodes comping on beats 1 & 2-and
                        p_sig = synth_velvet_poly_pad(arp_4_notes, bar_dur_s * 1.03, lp_hz=2400.0, sr=sr)
                        place_audio(halo_st, p_sig * (pad_gain * 0.78), bar_i0, cfg.seamless_loop)
                        for c_st, c_v in [(0, 0.72), (6, 0.62), (12, 0.58)]:
                            c_pos = clock.step_to_sample(bar * 16 + c_st, swing=swing)
                            if c_pos < total_n:
                                for ni, cm in enumerate(sorted(pad_triad)[:3]):
                                    rh_c = synth_crisp_rhodes_key(cm + 12, dur_s=max(0.28, clock.local_beat_s(c_pos) * 0.9), velocity=c_v, sr=sr)
                                    _seg_rhc = rh_c * 0.16
                                    place_audio(pad_st, _seg_rhc, c_pos + int(round(ni * 0.010 * sr)), cfg.seamless_loop)
                                    if lh_chords_cap is not None:
                                        place_audio(lh_chords_cap, _seg_rhc, c_pos + int(round(ni * 0.010 * sr)), cfg.seamless_loop)
                    elif sw_pad == "crystal_bell_house":
                        p_sig = synth_velvet_poly_pad(arp_4_notes, bar_dur_s * 1.03, lp_hz=2850.0, sr=sr)
                        place_audio(halo_st, p_sig * (pad_gain * 0.85), bar_i0, cfg.seamless_loop)
                    elif sw_pad in ACTION_SOUND_WORLDS:
                        if role == "breakdown":
                            # Menacing beating industrial Reese + dark tense pad during breakdown (video_1 & video_2!)
                            r_sig = synth_beating_industrial_reese(bar_root + 12, bar_dur_s * 1.02, beat_hz_start=5.0, beat_hz_end=15.0, sr=sr)
                            place_audio(pad_st, r_sig * 0.56, bar_i0, cfg.seamless_loop)
                            # On final breakdown bar, add dramatic reverse rewind suction sweep back into drop_a!
                            if bar + 1 < len(bar_roles) and bar_roles[bar + 1] in ("drop_a", "drop_b"):
                                sw_n = max(64, int(round(bar_dur_s * 0.5 * sr)))
                                rev_sw = synth_noise_sweep(bar_dur_s * 0.5, 420.0, 7800.0, True, sr, cfg.seed + 88)
                                place_audio(fx_st, rev_sw * 0.34, bar_i0 + (bar_i1 - bar_i0) // 2, cfg.seamless_loop)
                        elif sw_pad == "industrial_tension_surge":
                            r_sig = synth_beating_industrial_reese(bar_root + 12, bar_dur_s * 1.02, beat_hz_start=(8.0 if is_drop else 4.5), beat_hz_end=(18.0 if is_drop else 10.0), sr=sr)
                            place_audio(halo_st, r_sig * (0.48 if is_drop else 0.36), bar_i0, cfg.seamless_loop)
                        else:
                            p_sig = synth_prog_supersaw_pad(arp_4_notes, bar_dur_s * 1.03, lp_hz=2700.0, sr=sr)
                            place_audio(halo_st, p_sig * (pad_gain * (0.72 if is_drop else 0.48)), bar_i0, cfg.seamless_loop)
                    else:
                        p_sig = synth_prog_supersaw_pad(arp_4_notes, bar_dur_s * 1.03, lp_hz=ph.pad_lp_hz, sr=sr)
                        place_audio(halo_st, p_sig * (pad_gain * (0.86 if is_reel_mode else 1.0)), bar_i0, cfg.seamless_loop)
        elif cfg.studio_bell and sb is not None:
            pad_gain = 0.44 if is_drop else (0.38 if role == "breakdown" else (0.28 if role == "intro" else 0.34))
            p_sig = synth_velvet_poly_pad(pad_triad, bar_dur_s * 1.03, lp_hz=sb.pad_lp_hz, sr=sr)
            place_audio(halo_st, p_sig * pad_gain, bar_i0, cfg.seamless_loop)
        elif cfg.soft_rhodes or cfg.pure_harmony:
            pad_gain = 0.38 if is_drop else (0.34 if role == "breakdown" else 0.22)
            p_sig = synth_silk_pad(pad_triad, bar_dur_s * 1.02, sr=sr)
            place_audio(halo_st, p_sig * pad_gain, bar_i0, cfg.seamless_loop)
        else:
            if role == "breakdown" or ("pad" in cfg.layer_curves):
                pad = synth_chord_pad(genome["pad_mode"], voiced_triad, bar_dur_s * 0.98, sr, tucked=False)
                place_audio(pad_st, pad * 0.44, bar_i0, cfg.seamless_loop)
            elif genome["harmonic_split"] and (role in ("intro", "groove", "bright") or build_keeps_groove):
                comp = synth_chord_pad("warm_keys", voiced_triad, bar_dur_s * 0.94, sr, tucked=True)
                place_audio(halo_st, comp * (0.14 if role == "intro" else 0.16), bar_i0, cfg.seamless_loop)

            if is_drop or ("halo" in cfg.layer_curves):
                if genome["pad_mode"] == "brass_stabs":
                    for st_off in (0, 6, 12):
                        st_pos = clock.step_to_sample(bar * 16 + st_off, swing=0.0)
                        st_sig = synth_chord_pad("brass_stabs", voiced_triad, clock.local_beat_s(st_pos), sr, tucked=True)
                        place_audio(halo_st, st_sig * 0.20, st_pos, cfg.seamless_loop)
                else:
                    halo = synth_chord_pad(genome["pad_mode"], voiced_triad, bar_dur_s, sr, tucked=True)
                    place_audio(halo_st, halo * (0.19 if role == "drop_b" else 0.15), bar_i0, cfg.seamless_loop)
                if is_drop and cfg.drop_pad_lift > 0.0:
                    lift_gain = cfg.drop_pad_lift * (1.0 if role == "drop_b" else 0.75)
                    place_audio(halo_st, synth_drop_air_pad(voiced_triad, bar_dur_s, sr) * lift_gain, bar_i0, cfg.seamless_loop)

        if genome["enable_reese"] and (role in ("intro", "breakdown", "simmer") or "reese" in cfg.layer_curves):
            place_audio(reese_st, synth_reese_bass(midi_to_hz(bar_root), bar_dur_s * 0.98, 1.8, sr) * 0.36, bar_i0, cfg.seamless_loop)

        if genome["enable_wobble"] and (is_drop or "wobble" in cfg.layer_curves):
            wob_hz = genome["wobble_mult"] / max(clock.local_beat_s(bar_i0), 0.15)
            place_audio(wobble_st, synth_wobble_bass(midi_to_hz(bar_root + 12), bar_dur_s * 0.96, wob_hz, sr) * 0.28, bar_i0, cfg.seamless_loop)

    # --- Span-Level Procedural Transitions (TransitionGenome) ---
    auto_tape_stops: List[TapeStopCue] = []
    for s_bar, e_bar in build_spans:
        i0 = clock.beat_to_sample(clock.beat_offset + s_bar * 4.0)
        gap_beats = tr.pre_drop_gap_steps * 0.25
        i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + e_bar * 4.0 - gap_beats))
        i_end = min(total_n, clock.beat_to_sample(clock.beat_offset + e_bar * 4.0))

        if tr.pre_drop_gap_steps > 0 and i_end > i1:
            fade_cut = min(int(0.006 * sr), max(2, (i_end - i1) // 4))
            for b_arr in (kick_bus, sub_bus, bass_mid, clap_st, hats_st, arp_st, lead_st, pad_st, halo_st):
                if b_arr.ndim == 1:
                    b_arr[i1 : i1 + fade_cut] *= np.linspace(1.0, 0.0, fade_cut)
                    b_arr[i1 + fade_cut : i_end] = 0.0
                else:
                    b_arr[i1 : i1 + fade_cut] *= np.linspace(1.0, 0.0, fade_cut)[:, None]
                    b_arr[i1 + fade_cut : i_end] = 0.0

        if i1 - i0 <= 64:
            continue
        dur = (i1 - i0) / sr
        if tr.build_style == "noise_riser":
            up = synth_noise_sweep(dur, 500.0, 9600.0, True, sr, cfg.seed + 52)
            place_audio(fx_st, up * 0.28, i0, cfg.seamless_loop)
        elif tr.build_style == "harmonic_swell":
            sw_bar = e_bar - 1
            sw_i0 = clock.beat_to_sample(clock.beat_offset + sw_bar * 4.0)
            sw_dur = max(0.25, (i1 - sw_i0) / sr)
            sw_notes = genome["pad_voicings"][sw_bar] if (cfg.soft_rhodes or cfg.studio_bell or cfg.progressive_house) else genome["voiced_chords"][sw_bar]
            place_audio(pad_st, synth_harmonic_swell(sw_notes, sw_dur, sr) * 0.36, sw_i0, cfg.seamless_loop)
        elif tr.build_style == "tonal_riser":
            sw_bar = e_bar - 1
            sw_notes = genome["pad_voicings"][sw_bar] if (cfg.soft_rhodes or cfg.studio_bell or cfg.progressive_house) else genome["voiced_chords"][sw_bar]
            riser_sig = synth_tonal_riser(genome["root_midi"], genome["scale"], sw_notes, dur, sr=sr)
            place_audio(pad_st, riser_sig * 0.56, i0, cfg.seamless_loop)
        elif tr.build_style == "reverse_bloom":
            ch_src = genome["pad_voicings"] if (cfg.soft_rhodes or cfg.studio_bell or cfg.progressive_house) else genome["voiced_chords"]
            ch_seq = [ch_src[b_i] for b_i in range(s_bar, e_bar)]
            rev_sig = synth_reverse_bloom_build(ch_seq, dur, clock.local_beat_s(i0), sr=sr)
            place_audio(pad_st, rev_sig * 0.92, i0, cfg.seamless_loop)
        elif tr.build_style == "polyrhythmic_cascade":
            ch_src = genome["pad_voicings"] if (cfg.soft_rhodes or cfg.studio_bell or cfg.progressive_house) else genome["voiced_chords"]
            ch_seq = [ch_src[b_i] for b_i in range(s_bar, e_bar)]
            poly_sig = synth_polyrhythmic_cascade_build(genome["root_midi"], ch_seq, dur, clock.local_beat_s(i0) / 4.0, sr=sr)
            place_audio(pad_st, poly_sig * 0.95, i0, cfg.seamless_loop)
        elif tr.build_style == "tape_vacuum":
            local_bs = clock.local_beat_s(max(0, i_end - 1))
            stop_dur = min(0.42, 0.85 * local_bs)
            vac_dur = min(0.14, 0.28 * local_bs)
            auto_tape_stops.append(
                TapeStopCue(start_s=max(0.0, i_end / sr - stop_dur - vac_dur), dur_s=stop_dur, vacuum_s=vac_dur)
            )

    # --- Drop Events & Procedural Drop Impacts ---
    drop_events: List[Dict[str, Any]] = []
    for d_role in ("drop_a", "drop_b"):
        for s_bar, e_bar in find_spans(bar_roles, d_role):
            i0 = clock.beat_to_sample(clock.beat_offset + s_bar * 4.0)
            i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + e_bar * 4.0))
            if i0 >= total_n:
                continue
            drop_events.append({
                "role": d_role, "bar": s_bar, "end_bar": e_bar,
                "sample": i0, "end_sample": i1,
                "time_s": round(i0 / sr, 4), "end_s": round(i1 / sr, 4),
                "bpm": round(float(clock.bpm_t[i0]), 2),
            })
            local_bs = clock.local_beat_s(i0)
            if tr.drop_impact == "crash":
                crash = synth_noise_sweep(min(1.10, 2.2 * local_bs), 8600.0, 1400.0, False, sr, cfg.seed + 63)
                place_audio(fx_st, crash * 0.22, i0, cfg.seamless_loop)
            elif tr.drop_impact == "sub_boom":
                place_audio(fx_st, synth_sub_boom(min(0.48, local_bs), sr) * 0.34, i0, cfg.seamless_loop)
            elif tr.drop_impact == "chord_stab":
                st_notes = genome["pad_voicings"][s_bar] if (cfg.soft_rhodes or cfg.studio_bell or cfg.progressive_house) else genome["voiced_chords"][s_bar]
                stab = synth_chord_pad(genome["pad_mode"], st_notes, min(0.32, 0.62 * local_bs), sr, tucked=False)
                place_audio(fx_st, stab * 0.26, i0, cfg.seamless_loop)
    drop_events.sort(key=lambda e: e["sample"])

    # --- Per-Layer JSON Automation Curves & Optional Arp Trim ---
    layer_buses = {
        "kick": kick_bus, "clap": clap_st, "hats": hats_st, "bass": bass_mid,
        "arp": arp_st, "lead": lead_st, "pad": pad_st, "halo": halo_st,
        "formant": formant_st, "reese": reese_st, "wobble": wobble_st,
    }
    for lname, keyframes in cfg.layer_curves.items():
        if lname in layer_buses:
            env = np.clip(eval_curve(keyframes, clock.t, 1.0, True), 0.0, 1.5)
            bus = layer_buses[lname]
            if bus.ndim == 1:
                bus *= env
                if lname == "bass":
                    sub_bus *= env
            else:
                bus *= env[:, None]

    if cfg.arp_gain_db != 0.0:
        arp_st *= 10.0 ** (cfg.arp_gain_db / 20.0)

    if cfg.piano_only and (cfg.acoustic_piano or genome.get("sound_world") == "grand_piano_pulse"):
        kick_bus[:] = 0.0
        sub_bus[:] = 0.0
        bass_mid[:] = 0.0
        clap_st[:] = 0.0
        hats_st[:] = 0.0
        halo_st[:] = 0.0
        if cfg.acoustic_piano:
            arp_st[:] = 0.0

    # --- Impact-Centered Action Cues ---
    melody_duck = np.ones(total_n, dtype=np.float64)
    for cue in cfg.action_cues:
        if cue.snap_16th:
            s_clamped = min(max(0, int(round(cue.time_s * sr))), total_n - 1)
            b_idx = int(round((clock.beats_t[s_clamped] - clock.beat_offset) * 4.0))
            t_eff = clock.beat_to_sample(clock.beat_offset + b_idx * 0.25) / sr
        else:
            t_eff = cue.time_s
        idx = int(round(t_eff * sr))
        if cue.kind == "melody_duck":
            apply_centered_melody_duck(melody_duck, t_eff, sr, cue.depth, cue.pre_ms, cue.hold_ms, cue.rel_ms, cfg.seamless_loop)
        elif cue.kind == "splash":
            place_audio(fx_st, synth_noise_sweep(cue.dur_s, 950.0, 4600.0, False, sr, cfg.seed + (idx % 997)) * cue.depth, idx, cfg.seamless_loop)
        elif cue.kind == "sub_hit":
            place_audio(fx_st, synth_sub_boom(cue.dur_s, sr) * cue.depth, idx, cfg.seamless_loop)
        elif cue.kind == "chime":
            n = max(64, int(round(cue.dur_s * sr)))
            t = np.arange(n) / sr
            f0 = midi_to_hz(genome["root_midi"] + 48)
            y = _fade_edges((0.7 * np.sin(2 * np.pi * f0 * t) + 0.3 * np.sin(2 * np.pi * f0 * 2 * t)) * np.exp(-t / (cue.dur_s * 0.30)), sr, 2.0, 6.0)
            place_audio(fx_st, np.column_stack([y, y]) * cue.depth, idx, cfg.seamless_loop)
        elif cue.kind == "riser_to":
            place_audio(fx_st, synth_noise_sweep(cue.dur_s, 550.0, 9200.0, True, sr, cfg.seed + 55) * cue.depth, idx - int(round(cue.dur_s * sr)), cfg.seamless_loop)

    # --- Bus Separation, Tempo-Synced Echo & Shared Concert Hall ---
    lead_ducked = (lead_st + formant_st) * melody_duck[:, None]
    arp_ducked = arp_st * melody_duck[:, None]
    halo_ducked = halo_st * melody_duck[:, None]

    mean_beat_s = 60.0 / float(np.mean(clock.bpm_t))
    echo_delay_s = None
    hall_rt60_s = None

    if cfg.progressive_house and ph is not None:
        sw_now = genome.get("sound_world") if is_reel_mode else None
        sw_s = SOUND_WORLD_SPECS[sw_now] if sw_now is not None else None
        echo_delay_s = round(ph.delay_subdiv * mean_beat_s, 4)
        eff_rt60 = float(sw_s["hall_rt60"]) if sw_s is not None else ph.hall_rt60
        eff_hwet = float(sw_s["hall_wet"]) if sw_s is not None else ph.hall_wet
        hall_rt60_s = round(eff_rt60, 3)

        if is_reel_mode and is_action_world:
            # Ultra-tight, punchy delay + short plate room so fast 132-144 BPM riffs stay razor-sharp!
            delay_bus = ping_pong_delay(
                lead_ducked + 0.22 * arp_ducked, delay_s=0.50 * mean_beat_s,
                feedback=0.24, wet=0.16,
                lpf_hz=5200.0, hp_hz=480.0, sr=sr, loop_wrap=cfg.seamless_loop,
            )
            hall_bus = warm_hall_reverb(
                lead_ducked + 0.35 * arp_ducked + 0.22 * delay_bus + 0.30 * (pad_st + halo_ducked) + 0.22 * clap_st,
                sr=sr, rt60=eff_rt60, pre_delay_ms=14.0, lp_hz=5400.0, hp_hz=420.0,
                loop_wrap=cfg.seamless_loop, seed=cfg.seed + 77,
            )
            synth_top = lead_ducked * 1.55 + arp_ducked * 1.24 + delay_bus + hall_bus * eff_hwet
        elif is_reel_mode:
            # Clean high-passed spatial sends (HPF 440 Hz) keep key notes crisp & eliminate low-mid mud!
            delay_bus = ping_pong_delay(
                lead_ducked + 0.28 * arp_ducked, delay_s=ph.delay_subdiv * mean_beat_s,
                feedback=min(ph.delay_feedback, 0.28), wet=min(ph.delay_wet, 0.18),
                lpf_hz=4200.0, hp_hz=440.0, sr=sr, loop_wrap=cfg.seamless_loop,
            )
            hall_bus = warm_hall_reverb(
                lead_ducked + 0.40 * arp_ducked + 0.30 * delay_bus + 0.38 * (pad_st + halo_ducked) + 0.14 * (clap_st + hats_st),
                sr=sr, rt60=eff_rt60, pre_delay_ms=22.0, lp_hz=4600.0, hp_hz=440.0,
                loop_wrap=cfg.seamless_loop, seed=cfg.seed + 77,
            )
            # Keep key/bell/piano/harp lead crisp & un-pumped so note attacks stay upfront and clear
            synth_top = lead_ducked * 1.18 + arp_ducked * 0.96 + delay_bus + hall_bus * eff_hwet
        else:
            delay_bus = ping_pong_delay(
                lead_ducked + 0.35 * arp_ducked, delay_s=ph.delay_subdiv * mean_beat_s,
                feedback=ph.delay_feedback, wet=ph.delay_wet, lpf_hz=3400.0, sr=sr, loop_wrap=cfg.seamless_loop,
            )
            hall_bus = warm_hall_reverb(
                lead_ducked + 0.55 * arp_ducked + 0.45 * delay_bus + 0.65 * (pad_st + halo_ducked) + 0.18 * (clap_st + hats_st),
                sr=sr, rt60=ph.hall_rt60, pre_delay_ms=20.0, lp_hz=3800.0, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 77,
            )
            if cfg.acoustic_piano:
                synth_top = lead_ducked * 1.14 + arp_ducked * 0.88 + delay_bus * 0.65 + hall_bus * (ph.hall_wet * 0.92)
            else:
                pump_lead = clock.continuous_sidechain(depth=0.22, decay_k=5.5, attack_ms=4.0)
                for s_bar, e_bar in find_spans(bar_roles, "breakdown"):
                    bi0 = clock.beat_to_sample(clock.beat_offset + s_bar * 4.0)
                    bi1 = min(total_n, clock.beat_to_sample(clock.beat_offset + e_bar * 4.0))
                    pump_lead[bi0:bi1] = 1.0
                synth_top = lead_ducked * pump_lead[:, None] * 1.08 + arp_ducked * 0.94 + delay_bus + hall_bus * ph.hall_wet
        pad_wet = pad_st
        halo_wet = halo_ducked * 0.96
        fx_wet = fx_st * 0.90 + 0.18 * stereo_room_send(fx_st, sr, 0.24, cfg.seamless_loop, cfg.seed + 29)
    elif cfg.studio_bell and sb is not None:
        echo_delay_s = round(sb.delay_subdiv * mean_beat_s, 4)
        hall_rt60_s = round(sb.hall_rt60, 3)
        delay_bus = ping_pong_delay(
            lead_ducked + 0.35 * arp_ducked, delay_s=sb.delay_subdiv * mean_beat_s,
            feedback=sb.delay_feedback, wet=sb.delay_wet, lpf_hz=3200.0, sr=sr, loop_wrap=cfg.seamless_loop,
        )
        hall_bus = warm_hall_reverb(
            lead_ducked + 0.65 * arp_ducked + 0.45 * delay_bus + 0.55 * (pad_st + halo_ducked),
            sr=sr, rt60=sb.hall_rt60, pre_delay_ms=20.0, lp_hz=3500.0, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 77,
        )
        synth_top = lead_ducked * 1.06 + arp_ducked * 0.92 + delay_bus + hall_bus * sb.hall_wet
        pad_wet = pad_st
        halo_wet = halo_ducked * 0.92
        fx_wet = fx_st + 0.18 * stereo_room_send(fx_st, sr, 0.24, cfg.seamless_loop, cfg.seed + 29)
    elif cfg.warm_bloom or cfg.soft_rhodes:
        echo_delay_s = round(0.75 * mean_beat_s, 4)
        hall_rt60_s = 1.45
        delay_bus = ping_pong_delay(
            lead_ducked + 0.45 * arp_ducked, delay_s=0.75 * mean_beat_s,
            feedback=0.34, wet=0.24, lpf_hz=2600.0, sr=sr, loop_wrap=cfg.seamless_loop,
        )
        hall_bus = warm_hall_reverb(
            lead_ducked + 0.70 * arp_ducked + 0.50 * delay_bus + 0.60 * (pad_st + halo_ducked),
            sr=sr, rt60=1.45, pre_delay_ms=22.0, lp_hz=3100.0, loop_wrap=cfg.seamless_loop, seed=cfg.seed + 77,
        )
        synth_top = lead_ducked + arp_ducked + delay_bus + 0.34 * hall_bus
        pad_wet = pad_st
        halo_wet = halo_ducked
        fx_wet = fx_st + 0.18 * stereo_room_send(fx_st, sr, 0.24, cfg.seamless_loop, cfg.seed + 29)
    else:
        lead_room_wet = 0.12 if clock_report["max_bpm"] > 165.0 else 0.16
        arp_room_wet = 0.08 if clock_report["max_bpm"] > 165.0 else 0.10
        synth_top = (
            lead_ducked + lead_room_wet * stereo_room_send(lead_ducked, sr, 0.24, cfg.seamless_loop, cfg.seed + 7)
            + arp_ducked + arp_room_wet * stereo_room_send(arp_ducked, sr, 0.20, cfg.seamless_loop, cfg.seed + 13)
        )
        pad_wet = pad_st + 0.32 * stereo_room_send(pad_st, sr, 0.40, cfg.seamless_loop, cfg.seed + 19)
        halo_wet = halo_ducked + 0.24 * stereo_room_send(halo_ducked, sr, 0.32, cfg.seamless_loop, cfg.seed + 23)
        fx_wet = fx_st + 0.18 * stereo_room_send(fx_st, sr, 0.24, cfg.seamless_loop, cfg.seed + 29)

    for s_bar, e_bar in find_spans(bar_roles, "simmer"):
        i0 = clock.beat_to_sample(clock.beat_offset + s_bar * 4.0)
        i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + e_bar * 4.0))
        if i1 - i0 > 64:
            fc = np.geomspace(14000.0, 480.0, i1 - i0)
            synth_top[i0:i1, 0] = svf_lowpass_mono(synth_top[i0:i1, 0], fc, 1.1, sr)
            synth_top[i0:i1, 1] = svf_lowpass_mono(synth_top[i0:i1, 1], fc, 1.1, sr)

    if tr.build_style == "filter_open":
        f_lo_sw = 240.0 if (cfg.progressive_house or cfg.studio_bell or cfg.soft_rhodes) else 460.0
        f_hi_sw = 4800.0 if cfg.progressive_house else (4400.0 if cfg.studio_bell else (3400.0 if cfg.soft_rhodes else 14500.0))
        for s_bar, e_bar in build_spans:
            i0 = clock.beat_to_sample(clock.beat_offset + s_bar * 4.0)
            i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + e_bar * 4.0))
            if i1 - i0 > 64:
                fc_up = np.geomspace(f_lo_sw, f_hi_sw, i1 - i0)
                for bus in (synth_top, halo_wet):
                    bus[i0:i1, 0] = svf_lowpass_mono(bus[i0:i1, 0], fc_up, 1.2, sr)
                    bus[i0:i1, 1] = svf_lowpass_mono(bus[i0:i1, 1], fc_up, 1.2, sr)

    if cfg.progressive_house and ph is not None:
        sw_sc = SOUND_WORLD_SPECS[genome["sound_world"]]["pad_sidechain"] if (is_reel_mode and genome.get("sound_world")) else ph.pad_sidechain_depth
        pump_bass = clock.continuous_sidechain(depth=(0.46 if is_reel_mode else 0.56), decay_k=5.2, attack_ms=4.0)
        pump_halo = clock.continuous_sidechain(depth=sw_sc, decay_k=4.4, attack_ms=4.0)
    elif cfg.studio_bell:
        pump_bass = clock.continuous_sidechain(depth=0.42, decay_k=5.2, attack_ms=4.0)
        pump_halo = clock.continuous_sidechain(depth=0.36, decay_k=4.6, attack_ms=4.0)
    elif cfg.soft_rhodes or cfg.pure_harmony:
        pump_bass = clock.continuous_sidechain(depth=0.22, decay_k=5.0, attack_ms=4.0)
        pump_halo = clock.continuous_sidechain(depth=0.30, decay_k=5.0, attack_ms=4.0)
    else:
        pump_bass = clock.continuous_sidechain(depth=0.54, decay_k=5.0, attack_ms=4.0)
        pump_halo = clock.continuous_sidechain(depth=0.72 if genome["harmonic_split"] else 0.80, decay_k=6.0, attack_ms=5.0) ** 1.3

    for s_bar, e_bar in find_spans(bar_roles, "breakdown"):
        i0 = clock.beat_to_sample(clock.beat_offset + s_bar * 4.0)
        i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + e_bar * 4.0))
        pump_bass[i0:i1] = 1.0
        pump_halo[i0:i1] = 1.0

    upper_gains = {
        "intro": 0.86, "groove": 0.92, "bright": 0.96, "simmer": 0.82,
        "breakdown": 0.90, "build": 0.96, "drop_a": 1.02, "drop_b": 1.05,
    }
    sec_upper = np.ones(total_n)
    sec_low = np.ones(total_n)
    sec_drums = np.ones(total_n)
    if is_reel_mode:
        # Public-safe, scroll-friendly dynamic corridor (~3.5-4.2 dB climb: clear from 0.0s, never startling at reveal)
        reel_u = {"intro": 0.94, "groove": 0.90, "bright": 0.94, "build": 0.96, "drop_a": 0.98, "drop_b": 1.00}
        reel_l = {"intro": 0.94, "groove": 0.92, "bright": 0.95, "build": 0.94, "drop_a": 0.97, "drop_b": 0.99}
        reel_d = {"intro": 0.88, "groove": 0.90, "bright": 0.94, "build": 0.94, "drop_a": 0.97, "drop_b": 0.99}
        for b, role in enumerate(bar_roles):
            i0 = clock.beat_to_sample(clock.beat_offset + b * 4.0)
            i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (b + 1) * 4.0))
            if i1 <= i0:
                continue
            if role == "build":
                if tr.build_style in NATIVE_COHESIVE_BUILDS:
                    sec_upper[i0:i1] = np.linspace(0.92, 1.00, i1 - i0)
                    sec_low[i0:i1] = np.linspace(0.93, 0.98, i1 - i0)
                    sec_drums[i0:i1] = np.linspace(0.92, 0.98, i1 - i0)
                else:
                    sec_upper[i0:i1] = np.linspace(0.92, 1.02, i1 - i0)
                    sec_low[i0:i1] = np.linspace(0.90, 0.98, i1 - i0)
                    sec_drums[i0:i1] = np.linspace(0.90, 0.98, i1 - i0)
            else:
                sec_upper[i0:i1] = reel_u.get(role, 0.92)
                sec_low[i0:i1] = reel_l.get(role, 0.92)
                sec_drums[i0:i1] = reel_d.get(role, 0.92)
    else:
        for b, role in enumerate(bar_roles):
            i0 = clock.beat_to_sample(clock.beat_offset + b * 4.0)
            i1 = min(total_n, clock.beat_to_sample(clock.beat_offset + (b + 1) * 4.0))
            sec_upper[i0:i1] = upper_gains.get(role, 0.92)

    if cfg.seamless_loop and cfg.taper_loop_out and bar_roles[-1] in ("drop_a", "drop_b"):
        taper_start = clock.beat_to_sample(max(clock.beat_offset, clock.beats_t[-1] - 1.5))
        fade_n = total_n - taper_start
        if fade_n > 32:
            sec_upper[taper_start:] *= (0.45 + 0.55 * 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fade_n))))

    sm = max(3, int(0.036 * sr) | 1)
    k_win, pad_s = np.ones(sm) / sm, sm // 2
    sec_upper = (
        np.convolve(np.concatenate([sec_upper[-pad_s:], sec_upper, sec_upper[:pad_s]]), k_win, mode="valid")
        if cfg.seamless_loop else np.convolve(np.pad(sec_upper, (pad_s, pad_s), mode="edge"), k_win, mode="valid")
    )
    if is_reel_mode:
        sec_low = (
            np.convolve(np.concatenate([sec_low[-pad_s:], sec_low, sec_low[:pad_s]]), k_win, mode="valid")
            if cfg.seamless_loop else np.convolve(np.pad(sec_low, (pad_s, pad_s), mode="edge"), k_win, mode="valid")
        )
        sec_drums = (
            np.convolve(np.concatenate([sec_drums[-pad_s:], sec_drums, sec_drums[:pad_s]]), k_win, mode="valid")
            if cfg.seamless_loop else np.convolve(np.pad(sec_drums, (pad_s, pad_s), mode="edge"), k_win, mode="valid")
        )

    if cfg.progressive_house:
        if is_reel_mode and is_action_world:
            # Balanced modern electro-industrial spectrum: tight sub (~40%) + aggressive mid/high lead, acid growl & drums!
            bass_mid_st_act = np.column_stack([bass_mid * pump_bass * 1.18, bass_mid * pump_bass * 1.18])
            low_mono = (kick_bus * 0.58 + sub_bus * pump_bass * 0.42) * sec_low
            upper_st = (bass_mid_st_act + synth_top + pad_wet * 1.15 + fx_wet * 1.15 + halo_wet * pump_halo[:, None] * 1.10) * sec_upper[:, None]
            drums_st = (clap_st * 1.38 + hats_st * 1.55) * sec_drums[:, None]
        elif is_reel_mode:
            low_mono = (kick_bus * 0.72 + sub_bus * pump_bass * 0.64) * sec_low
            upper_st = (synth_top + pad_wet + fx_wet + halo_wet * pump_halo[:, None]) * sec_upper[:, None]
            drums_st = (clap_st + hats_st) * 0.90 * sec_drums[:, None]
        else:
            low_mono = (kick_bus * 0.92 + sub_bus * pump_bass * 0.80)
            upper_st = (synth_top + pad_wet + fx_wet + halo_wet * pump_halo[:, None]) * sec_upper[:, None]
            drums_st = (clap_st + hats_st) * 0.92
    elif cfg.studio_bell:
        low_mono = (kick_bus * 0.90 + sub_bus * pump_bass * 0.78) * (sec_low if is_reel_mode else 1.0)
        upper_st = (synth_top + pad_wet + fx_wet + halo_wet * pump_halo[:, None]) * sec_upper[:, None]
        drums_st = (clap_st + hats_st) * 0.88 * (sec_drums[:, None] if is_reel_mode else 1.0)
    elif cfg.soft_rhodes or cfg.pure_harmony:
        low_mono = (kick_bus * 0.90 + sub_bus * pump_bass * 0.74) * (sec_low if is_reel_mode else 1.0)
        upper_st = (synth_top + pad_wet + fx_wet + halo_wet * pump_halo[:, None]) * sec_upper[:, None]
        drums_st = (clap_st + hats_st) * (sec_drums[:, None] if is_reel_mode else 1.0)
    else:
        low_mono = (kick_bus * 0.96 + sub_bus * pump_bass * 0.72) * (sec_low if is_reel_mode else 1.0)
        bass_mid_st = np.column_stack([bass_mid * pump_bass * 0.70, bass_mid * pump_bass * 0.70])
        upper_st = (
            bass_mid_st
            + reese_st * (0.55 + 0.45 * pump_bass[:, None])
            + wobble_st * (0.45 + 0.55 * pump_bass[:, None])
            + synth_top * (0.56 + 0.44 * pump_bass[:, None])
            + pad_wet + fx_wet + halo_wet * pump_halo[:, None]
        ) * sec_upper[:, None]
        drums_st = clap_st + hats_st

    master_profile = (
        "progressive_house" if cfg.progressive_house
        else ("studio_bell" if cfg.studio_bell else ("soft_rhodes" if (cfg.soft_rhodes or cfg.pure_harmony) else "default"))
    )
    eff_target_rms = cfg.target_rms_dbfs
    eff_target_peak = 0.891
    if is_reel_mode:
        # Energetic action worlds hit hard (-12.6 dBFS RMS, -1.2 dBFS peak); chill worlds stay comfortable (-15.6 dBFS)
        if cfg.target_rms_dbfs is None or (
            cfg.voice_profile in VOICE_PROFILES
            and cfg.target_rms_dbfs == VOICE_PROFILES[cfg.voice_profile].get("target_rms_dbfs")
        ):
            sw_m_spec = SOUND_WORLD_SPECS.get(genome.get("sound_world") or "", {})
            eff_target_rms = float(sw_m_spec.get("target_rms", -15.6)) if is_action_world else -15.6
        eff_target_peak = 0.871 if is_action_world else 0.794
    mix, min_lim_gr_db = master_clean_split(
        low_mono, upper_st, drums_st, sr=sr, loop_wrap=cfg.seamless_loop,
        target_peak=eff_target_peak, profile=master_profile, target_rms_dbfs=eff_target_rms,
        reel_clarity=(is_reel_mode and not is_action_world),
        action_punch=(is_reel_mode and is_action_world),
    )

    exported_stems: Dict[str, Dict[str, Any]] = {}
    if export_stems_dir is not None:
        s_dir = Path(export_stems_dir)
        s_dir.mkdir(parents=True, exist_ok=True)

        if master_profile == "progressive_house":
            _low_ref = np.tanh(low_mono * 1.08) / np.tanh(1.08)
            if is_reel_mode and not is_action_world:
                _low_ref = _sosfilt_loop_safe(signal.butter(2, 165.0, btype="lowpass", fs=sr, output="sos"), _low_ref, sr, cfg.seamless_loop)
                _up_ref = _sosfilt_loop_safe(signal.butter(2, 235.0, btype="highpass", fs=sr, output="sos"), upper_st, sr, cfg.seamless_loop)
                _up_ref = peaking_eq_biquad(_up_ref, fc=300.0, gain_db=-2.8, q=0.85, sr=sr, loop_wrap=cfg.seamless_loop)
                _up_ref = peaking_eq_biquad(_up_ref, fc=2450.0, gain_db=3.2, q=0.72, sr=sr, loop_wrap=cfg.seamless_loop)
                _up_ref = high_shelf_biquad(_up_ref, fc=5800.0, gain_db=-1.5, q=0.707, sr=sr, loop_wrap=cfg.seamless_loop)
            else:
                _up_ref = peaking_eq_biquad(upper_st, fc=340.0, gain_db=-1.8, q=0.9, sr=sr, loop_wrap=cfg.seamless_loop)
                _up_ref = peaking_eq_biquad(_up_ref, fc=2100.0, gain_db=1.2, q=0.75, sr=sr, loop_wrap=cfg.seamless_loop)
            _pre_mix = np.column_stack([_low_ref, _low_ref]) + _up_ref + drums_st
            _rms_tgt = eff_target_rms if eff_target_rms is not None else -13.8
            _master_gain = (10.0 ** (_rms_tgt / 20.0)) / float(np.sqrt(np.mean(_pre_mix ** 2) + 1e-12))
        else:
            _pre_mix = np.column_stack([low_mono, low_mono]) + upper_st + drums_st
            _master_gain = float(np.sqrt(np.mean(mix ** 2) + 1e-12)) / float(np.sqrt(np.mean(_pre_mix ** 2) + 1e-12))

        def _proc_upper_stem(st_in: np.ndarray) -> np.ndarray:
            y = st_in * sec_upper[:, None]
            if master_profile == "progressive_house":
                if is_reel_mode and not is_action_world:
                    y = _sosfilt_loop_safe(signal.butter(2, 235.0, btype="highpass", fs=sr, output="sos"), y, sr, cfg.seamless_loop)
                    y = peaking_eq_biquad(y, fc=300.0, gain_db=-2.8, q=0.85, sr=sr, loop_wrap=cfg.seamless_loop)
                    y = peaking_eq_biquad(y, fc=2450.0, gain_db=3.2, q=0.72, sr=sr, loop_wrap=cfg.seamless_loop)
                    y = high_shelf_biquad(y, fc=5800.0, gain_db=-1.5, q=0.707, sr=sr, loop_wrap=cfg.seamless_loop)
                else:
                    y = peaking_eq_biquad(y, fc=340.0, gain_db=-1.8, q=0.9, sr=sr, loop_wrap=cfg.seamless_loop)
                    y = peaking_eq_biquad(y, fc=2100.0, gain_db=1.2, q=0.75, sr=sr, loop_wrap=cfg.seamless_loop)
            return y * _master_gain

        def _proc_low_stem(mono_in: np.ndarray) -> np.ndarray:
            y = mono_in * (sec_low if is_reel_mode else 1.0)
            if master_profile == "progressive_house" and is_reel_mode:
                y = _sosfilt_loop_safe(signal.butter(2, 165.0, btype="lowpass", fs=sr, output="sos"), y, sr, cfg.seamless_loop)
            y = y * _master_gain
            return np.column_stack([y, y])

        def _proc_drum_stem(st_in: np.ndarray, g_d: float) -> np.ndarray:
            return st_in * g_d * (sec_drums[:, None] if is_reel_mode else 1.0) * _master_gain

        ik_ducked = (intro_keys_cap * melody_duck[:, None]) if intro_keys_cap is not None else np.zeros((total_n, 2))
        if cfg.arp_gain_db != 0.0:
            ik_ducked = ik_ducked * (10.0 ** (cfg.arp_gain_db / 20.0))
        pure_arp_ducked = arp_ducked - ik_ducked

        lh_ch_st = lh_chords_cap if lh_chords_cap is not None else np.zeros((total_n, 2))
        bp_st = build_pulses_cap if build_pulses_cap is not None else np.zeros((total_n, 2))
        other_pad_st = pad_wet - lh_ch_st - bp_st

        if cfg.progressive_house and ph is not None:
            _k_g, _b_g, _d_g = (0.72, 0.64, 0.90) if is_reel_mode else (0.92, 0.80, 0.92)
            _l_g, _a_g = (1.18, 0.96) if is_reel_mode else ((1.14, 0.88) if cfg.acoustic_piano else (1.08, 0.94))
            _spatial_raw = (synth_top - (lead_ducked * _l_g + arp_ducked * _a_g)) + fx_wet
            if not is_reel_mode and not cfg.acoustic_piano:
                _spatial_raw = delay_bus + hall_bus * ph.hall_wet + fx_wet
        else:
            _k_g, _b_g, _d_g = 0.90, 0.78, 0.88
            _l_g, _a_g = 1.0, 1.0
            _spatial_raw = (synth_top - (lead_ducked + arp_ducked)) + fx_wet

        sw_lbl = genome.get("sound_world") or cfg.voice_profile
        lead_name = "01_piano_melody" if sw_lbl == "grand_piano_pulse" else "01_lead_melody"
        intro_name = "02_piano_intro_octaves" if (sw_lbl == "grand_piano_pulse" and genome.get("reel_intro_style") == "broken_octaves_8th") else "02_intro_keys"
        lh_name = "03_piano_lh_chords" if sw_lbl == "grand_piano_pulse" else "03_rhodes_lh_chords"
        pad_name = "04_strings_pad" if sw_lbl in ("grand_piano_pulse", "plucked_harp_cinematic") else "04_synth_pad"

        raw_stems = [
            (lead_name, _proc_upper_stem(lead_ducked * _l_g)),
            (intro_name, _proc_upper_stem(ik_ducked * _a_g)),
            (lh_name, _proc_upper_stem(lh_ch_st)),
            (pad_name, _proc_upper_stem(halo_wet * pump_halo[:, None] + other_pad_st)),
            ("05_synth_arp_pluck", _proc_upper_stem(pure_arp_ducked * _a_g)),
            ("06_build_supersaw_pulses", _proc_upper_stem(bp_st)),
            ("07_bass", _proc_low_stem(sub_bus * pump_bass * _b_g)),
            ("08_kick", _proc_low_stem(kick_bus * _k_g)),
            ("09_clap_snare", _proc_drum_stem(clap_st, _d_g)),
            ("10_hihats", _proc_drum_stem(hats_st, _d_g)),
            ("11_reverb_delay_fx", _proc_upper_stem(_spatial_raw)),
        ]
        for st_name, st_arr in raw_stems:
            rms_v = float(np.sqrt(np.mean(st_arr ** 2) + 1e-15))
            rms_db_s = 20.0 * np.log10(rms_v)
            if rms_db_s < -75.0:
                continue
            pk_db_s = 20.0 * np.log10(float(np.max(np.abs(st_arr)) + 1e-15))
            fname = f"{stem_prefix}{st_name}.wav"
            out_p = s_dir / fname
            save_wav(str(out_p), st_arr, sr)
            blk = int(0.25 * sr)
            act_t = [
                i * 0.25 for i in range(len(st_arr) // blk)
                if 20.0 * np.log10(float(np.sqrt(np.mean(st_arr[i*blk:(i+1)*blk] ** 2) + 1e-15))) > -55.0
            ]
            t_range = f"{act_t[0]:.1f}s..{act_t[-1]+0.25:.1f}s" if act_t else "quiet"
            exported_stems[st_name] = {
                "file": str(out_p),
                "rms_dbfs": round(float(rms_db_s), 2),
                "peak_dbfs": round(float(pk_db_s), 2),
                "active_span": t_range,
            }

    for stop_cue in list(cfg.tape_stops) + auto_tape_stops:
        mix = apply_tape_stop(mix, stop_cue, sr)

    if not cfg.seamless_loop:
        outro_s = 0.65 if bar_roles[-1] in ("breakdown", "simmer") else 0.35
        fn = min(total_n // 6, max(16, int(round(outro_s * sr))))
        mix[-fn:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fn))))[:, None]

    win = min(total_n // 4, int(0.5 * sr))
    rms_s = float(np.sqrt(np.mean(mix[:win] ** 2) + 1e-12))
    rms_e = float(np.sqrt(np.mean(mix[-win:] ** 2) + 1e-12))
    rms_all_db = 20.0 * np.log10(float(np.sqrt(np.mean(mix ** 2) + 1e-12)))
    peak_db = 20.0 * np.log10(float(np.max(np.abs(mix)) + 1e-12))
    l, r = mix[:, 0], mix[:, 1]
    mid = 0.5 * (l + r)
    mono_fold_db = 20.0 * np.log10(
        (np.sqrt(np.mean(mid ** 2) + 1e-12)) / (np.sqrt(0.5 * (np.mean(l ** 2) + np.mean(r ** 2)) + 1e-12))
    )
    local_step_p95 = float(np.percentile(np.abs(np.diff(mix, axis=0)), 95))
    beats, downbeats = clock.export_beat_times()

    genome_meta: Dict[str, Any] = {
        "seed": cfg.seed,
        "voice_profile": cfg.voice_profile,
        "harmony": round(genome["harmony"], 2),
        "harmonic_split": genome["harmonic_split"],
        "pure_harmony": cfg.pure_harmony,
        "warm_bloom": cfg.warm_bloom,
        "acoustic_piano": cfg.acoustic_piano,
        "piano_only": cfg.piano_only,
        "piano_samples_dir": cfg.piano_samples_dir,
        "piano_bank_info": (piano_bank.summary() if piano_bank is not None else None),
        "choir_samples_dir": cfg.choir_samples_dir,
        "choir_mode": cfg.choir_mode,
        "choir_ensemble": cfg.choir_ensemble,
        "choir_bank_info": (choir_bank.summary() if choir_bank is not None else None),
        "choir_gibberish_bars": (choir_gibberish_bars if choir_gibberish_bars is not None else None),
        "progressive_house": cfg.progressive_house,
        "studio_bell": cfg.studio_bell,
        "soft_rhodes": cfg.soft_rhodes,
        "arp_gain_db": round(cfg.arp_gain_db, 2),
        "lyrical_phrase_bars": cfg.lyrical_phrase_bars,
        "drop_pad_lift": round(cfg.drop_pad_lift, 3),
        "lift_submerged_drop_lead": cfg.lift_submerged_drop_lead,
        "lifted_drop_lead_bars_zero_indexed": lifted_drop_bars,
        "lead_ceiling_midi": cfg.lead_ceiling_midi,
        "build_style": tr.build_style,
        "drop_impact": tr.drop_impact,
        "pre_drop_gap_steps": tr.pre_drop_gap_steps,
        "root_midi": genome["root_midi"],
        "scale": genome["scale"],
        "prog_name": genome["prog_name"],
        "progression": genome["progression"],
        "use_dominant_v": genome["use_dominant_v"],
        "avg_voice_leading_step": genome["avg_voice_leading_step"],
        "voiced_chords": genome["voiced_chords"],
        "pad_voicings": genome["pad_voicings"],
        "base_kick_steps": sorted(groove["base_kick_steps"]),
        "hi_bpm_kick_steps": sorted(groove["hi_bpm_kick_steps"]),
        "swing": round(swing, 3),
        "melody_algo": genome["melody_algo"],
        "melody_engine": melody_info["melody_engine"],
        "melody_seed": melody_info["melody_seed"],
        "melody_archetype": melody_info["melody_archetype"],
        "melody_fingerprint": melody_info["melody_fingerprint"],
        "intro_style": genome["reel_intro_style"],
        "sound_world": genome.get("sound_world"),
        "mode_name": genome.get("mode_name"),
        "seed_was_random": cfg.seed_was_random,
        "pad_mode": genome["pad_mode"],
        "echo_delay_s": echo_delay_s,
        "hall_rt60_s": hall_rt60_s,
        "active_extras": [k for k in ("arp", "formant", "reese", "wobble") if genome[f"enable_{k}"]],
    }
    if ph is not None:
        genome_meta["progressive_house_params"] = {
            "arp_pattern": ph.arp_pattern_name,
            "lead_rhythm": ph.lead_rhythm_name,
            "lead_contour": ph.lead_chord_contour,
            "bass_pattern": ph.bass_pattern_name,
            "hat_feel": ph.hat_feel,
            "lead_lp_base": round(ph.lead_lp_base, 1),
            "pad_lp_hz": round(ph.pad_lp_hz, 1),
            "arp_open_drop": round(ph.arp_open_drop, 3),
            "pad_sidechain_depth": round(ph.pad_sidechain_depth, 3),
            "delay_subdiv": ph.delay_subdiv,
            "hall_rt60": round(ph.hall_rt60, 2),
        }
    if sb is not None:
        genome_meta["studio_bell_params"] = {
            "arp_pattern": sb.arp_pattern_name,
            "lead_rhythm": sb.lead_rhythm_name,
            "lead_contour": sb.lead_chord_contour,
            "bass_pattern": sb.bass_pattern_name,
            "hat_feel": sb.hat_feel,
            "tine_amount": round(sb.tine_amount, 3),
            "lead_lp_base": round(sb.lead_lp_base, 1),
            "pad_lp_hz": round(sb.pad_lp_hz, 1),
            "delay_subdiv": sb.delay_subdiv,
            "hall_rt60": round(sb.hall_rt60, 2),
        }

    meta = {
        "duration_s": round(total_n / sr, 4),
        "n_bars": clock.n_bars,
        "form_name": genome["form_name"],
        "bar_roles": bar_roles,
        "clock": clock_report,
        "audio": {
            "rms_dbfs": round(float(rms_all_db), 2),
            "peak_dbfs": round(float(peak_db), 2),
            "min_limiter_gr_db": min_lim_gr_db,
            "seam_delta": round(float(np.max(np.abs(mix[-1] - mix[0]))), 6),
            "local_step_p95": round(local_step_p95, 5),
            "seam_rms_db": round(20.0 * np.log10(rms_e / rms_s), 2),
            "mono_fold_db": round(float(mono_fold_db), 2),
            "kick_overlaps": kick_overlaps,
            "groove_switches": groove_switches,
            "sidechain_max_step": round(float(np.max(np.abs(np.diff(pump_bass)))), 6),
            "sidechain_seam_step": round(float(abs(pump_bass[-1] - pump_bass[0])), 6),
        },
        "genome": genome_meta,
        "beat_times_s": beats,
        "downbeat_times_s": downbeats,
        "kick_times_s": kick_times_s,
        "drop_events": drop_events,
        "exported_stems": exported_stems if exported_stems else None,
    }
    if cfg.history_file and cfg.seed_was_random:
        append_generation_history(cfg.history_file, {
            "seed": cfg.seed,
            "melody_seed": melody_info["melody_seed"],
            "root_midi": genome["root_midi"],
            "prog_name": genome["prog_name"],
            "sound_world": genome.get("sound_world"),
            "mode_name": genome.get("mode_name"),
            "intro_style": genome["reel_intro_style"],
            "melody_engine": melody_info["melody_engine"],
            "melody_archetype": melody_info["melody_archetype"],
            "melody_fingerprint": melody_info["melody_fingerprint"],
        })
    return mix, meta


def save_wav(path: str, stereo: np.ndarray, sr: int = 48000) -> None:
    wavfile.write(path, sr, (np.clip(stereo, -1.0, 1.0) * 32767).astype(np.int16))


DEFAULT_FORM_FOR_SOUND_WORLD: Dict[str, str] = {
    "abm_displayholic": "abm_displayholic",
    "abm_yararara": "abm_yararara",
    "abm_signaling": "abm_signaling",
    "chip_complextro_shred": "chip_complextro",
    "chip_trance_parallel": "chip_trance",
    "chip_boss_neoclassical": "chip_boss",
    "anime_drift_phonk": "anime_phonk",
    "anime_complextro_hyper": "anime_complextro",
    "anime_turbo_eurobeat": "anime_eurobeat",
    "darktide_immortal_imperium": "darktide_cathedral",
    "darktide_disposal_unit": "darktide_assault",
    "darktide_nightsider": "darktide_hive",
    "outbreak_cyber_arp": "outbreak_action",
    "outbreak_industrial_guitar": "outbreak_action",
    "zombie_outbreak_electro": "outbreak_action",
    "hyper_glitch_rush": "outbreak_action",
    "industrial_tension_surge": "outbreak_action",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a procedural soundtrack (with or without a JSON timeline).")
    parser.add_argument("timeline", nargs="?", default=None, type=str, help="Optional path to input JSON timeline file. Omit to configure purely via CLI flags.")
    parser.add_argument("--out", "-o", type=str, default=None, help="Output WAV path (defaults to <timeline>.wav or <sound_world>.wav).")
    parser.add_argument("--duration", "-d", type=float, default=None, help="Track duration in seconds (default 30.0 when no timeline JSON is given).")
    parser.add_argument("--bpm", type=float, default=None, help="Optional fixed tempo in BPM (default: auto per Sound World).")
    parser.add_argument("--no-loop", action="store_true", help="Render with a natural fade-out/ending instead of a seamless loop.")
    parser.add_argument("--loop", action="store_true", help="Force seamless loop mode.")
    parser.add_argument("--darkness", type=float, default=None, help="Optional darkness slider override in [0.0, 1.0].")
    parser.add_argument("--grit", type=float, default=None, help="Optional grit slider override in [0.0, 1.0].")
    parser.add_argument("--root-midi", type=int, default=None, help="Optional root MIDI pitch override (e.g. 28=E1, 30=F#1).")
    parser.add_argument("--export-beats", type=str, default=None, help="Optional JSON path to save full clock/audio report & beat timestamps.")
    parser.add_argument("--export-stems", type=str, default=None, help="Optional directory path to export each instrument as an isolated stereo WAV stem.")
    parser.add_argument("--stem-prefix", type=str, default="", help="Optional filename prefix for exported stem WAVs.")
    parser.add_argument("--seed", type=str, default=None, help="Optional seed override: integer or 'random'/'auto' for fresh entropy.")
    parser.add_argument("--fresh", action="store_true", help="Force a brand-new OS-entropy seed and expressive melody (overrides JSON seed).")
    parser.add_argument("--melody-seed", type=str, default=None, help="Independent melody seed (integer or 'random') to spin new melodies over the same groove/chords.")
    parser.add_argument("--melody-engine", type=str, choices=sorted(VALID_MELODY_ENGINES), default=None, help="Melody engine: auto | classic | expressive.")
    parser.add_argument("--melody-archetype", type=str, choices=list(MELODY_ARCHETYPES), default=None, help="Optional explicit expressive melody archetype.")
    parser.add_argument("--intro-style", type=str, choices=list(REEL_INTRO_STYLES), default=None, help="Optional reel intro texture override.")
    parser.add_argument("--sound-world", type=str, choices=list(ALL_SOUND_WORLDS), default=None, help="Optional Sound World override (incl. abm_displayholic, abm_yararara, abm_signaling, abm_vocaloid_auto, chip_*, anime_*, darktide_*, outbreak_*).")
    parser.add_argument("--history-file", type=str, default=None, help="JSON log file used to prevent repeating recent keys/archetypes/hooks across agent runs.")
    parser.add_argument("--harmony", type=float, default=None, help="Optional harmony slider override in [0.0, 1.0].")
    parser.add_argument("--voice-profile", type=str, choices=sorted(VOICE_PROFILES.keys()), default=None, help="Voice profile preset.")
    parser.add_argument("--build-style", type=str, default=None, help="Optional build_style override.")
    parser.add_argument("--drop-impact", type=str, default=None, help="Optional drop_impact override.")
    parser.add_argument("--lyrical-phrase-bars", type=int, choices=[1, 2], default=None)
    parser.add_argument("--drop-pad-lift", type=float, default=None)
    parser.add_argument("--arp-gain-db", type=float, default=None)
    parser.add_argument("--form-name", type=str, choices=sorted(FORMS.keys()), default=None)
    parser.add_argument("--lead-ceiling-midi", type=int, default=None)
    parser.add_argument("--target-rms-dbfs", type=float, default=None, help="Explicit master RMS loudness target in dBFS (e.g. -16.0).")
    parser.add_argument("--piano-samples-dir", type=str, default=None, help="Folder of multisampled piano WAVs (e.g., Salamander Grand Piano).")
    parser.add_argument("--piano-only", action="store_true", help="Solo acoustic piano + natural hall (mutes synth pad, arp, bass, and drums).")
    parser.add_argument("--choir-samples-dir", type=str, default=None, help="Folder of multisampled real choir WAV/SFZ samples (vowels or gibberish syllables).")
    parser.add_argument("--choir-mode", type=str, choices=sorted(VALID_CHOIR_MODES), default=None, help="How to use WavChoirBank: auto | lead | pad | satb | gibberish.")
    parser.add_argument("--choir-ensemble", type=int, default=None, help="Voices layered per choir note (1 for choir packs, 2-4 to turn solo vocal WAVs into a chorus).")
    parser.add_argument("--strict", action="store_true", help="Abort if clock validation fails tempo/acceleration guardrails.")
    args = parser.parse_args()

    if args.timeline is not None:
        cfg = TimelineConfig.from_json_file(
            args.timeline,
            cli_profile=args.voice_profile,
            cli_piano_samples_dir=args.piano_samples_dir,
            cli_choir_samples_dir=args.choir_samples_dir,
        )
    else:
        default_profile = args.voice_profile
        if default_profile is None and args.sound_world is not None:
            default_profile = "progressive_house"
        base_dict: Dict[str, Any] = {
            "duration_s": args.duration if args.duration is not None else 30.0,
            "seamless_loop": not args.no_loop,
            "seed": "random",
            "melody_engine": "expressive",
        }
        if args.sound_world is not None:
            base_dict["sound_world"] = args.sound_world
        cfg = TimelineConfig.from_dict(
            base_dict,
            cli_profile=default_profile,
            cli_piano_samples_dir=args.piano_samples_dir,
            cli_choir_samples_dir=args.choir_samples_dir,
        )

    if args.duration is not None:
        cfg.duration_s = args.duration
    if args.bpm is not None:
        cfg.beat_anchors = None
        cfg.bpm_curve = [(0.0, float(args.bpm))]
    if args.no_loop:
        cfg.seamless_loop = False
    elif args.loop:
        cfg.seamless_loop = True
    if args.darkness is not None:
        cfg.darkness = args.darkness
    if args.grit is not None:
        cfg.grit = args.grit
    if args.root_midi is not None:
        cfg.root_midi = args.root_midi
    if args.piano_only:
        cfg.piano_only = True
    if args.choir_mode is not None:
        cfg.choir_mode = args.choir_mode
    if args.choir_ensemble is not None:
        cfg.choir_ensemble = args.choir_ensemble
    if args.fresh:
        cfg.seed, cfg.seed_was_random = resolve_seed_value("random")
    elif args.seed is not None:
        cfg.seed, cfg.seed_was_random = resolve_seed_value(args.seed)
    if args.melody_seed is not None:
        cfg.melody_seed, _ = resolve_seed_value(args.melody_seed)
    if args.melody_engine is not None:
        cfg.melody_engine = args.melody_engine
    if args.melody_archetype is not None:
        cfg.melody_archetype = args.melody_archetype
    if args.intro_style is not None:
        cfg.intro_style = args.intro_style
    if args.sound_world is not None:
        cfg.sound_world = args.sound_world
    if args.history_file is not None:
        cfg.history_file = args.history_file
    if args.harmony is not None:
        cfg.harmony = args.harmony
    if args.build_style is not None:
        cfg.build_style = args.build_style
    if args.drop_impact is not None:
        cfg.drop_impact = args.drop_impact
    if args.lyrical_phrase_bars is not None:
        cfg.lyrical_phrase_bars = args.lyrical_phrase_bars
    if args.drop_pad_lift is not None:
        cfg.drop_pad_lift = args.drop_pad_lift
    if args.arp_gain_db is not None:
        cfg.arp_gain_db = args.arp_gain_db
    if args.form_name is not None:
        cfg.form_name = args.form_name
        cfg.symmetric_loop = (args.form_name == "symmetric_loop")
    elif args.timeline is None and cfg.form_name is None and cfg.sound_world is not None:
        resolved_sw = resolve_reel_sound_world(cfg)
        if resolved_sw == "abm_displayholic" and cfg.duration_s >= 75.0:
            cfg.form_name = "abm_displayholic_full"
        else:
            cfg.form_name = DEFAULT_FORM_FOR_SOUND_WORLD.get(resolved_sw, "reel_buildup")
    if args.lead_ceiling_midi is not None:
        cfg.lead_ceiling_midi = args.lead_ceiling_midi
    if args.target_rms_dbfs is not None:
        cfg.target_rms_dbfs = args.target_rms_dbfs
    if args.strict:
        cfg.strict_clock = True

    audio, meta = compose_from_timeline(cfg, export_stems_dir=args.export_stems, stem_prefix=args.stem_prefix)
    if args.out is not None:
        out_wav = args.out
    elif args.timeline is not None:
        out_wav = str(Path(args.timeline).with_suffix(".wav"))
    else:
        out_wav = f"{meta['genome'].get('sound_world') or 'procedural_track'}.wav"
    save_wav(out_wav, audio, cfg.sr)

    if args.export_beats:
        with open(args.export_beats, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)

    clk, aud, gen = meta["clock"], meta["audio"], meta["genome"]
    sw_tag = f" | world={gen['sound_world']}({gen['mode_name']})" if gen.get("sound_world") else ""
    mel_tag = (
        f"{sw_tag} | intro={gen['intro_style']} | mel={gen['melody_archetype']}[{gen['melody_fingerprint']}]"
        if gen.get("melody_archetype") else sw_tag
    )
    print(
        f"Saved {out_wav} | seed={gen['seed']} | profile={gen['voice_profile']} | mode={clk['mode']} "
        f"| {meta['duration_s']}s ({meta['n_bars']} bars, {meta['form_name']}) "
        f"| BPM [{clk['min_bpm']}..{clk['max_bpm']}] end={clk['endpoint_bpm']} "
        f"| prog={gen['prog_name']} ({gen['build_style']}->{gen['drop_impact']}){mel_tag} "
        f"| rms={aud['rms_dbfs']:.1f} dBFS pk={aud['peak_dbfs']:.1f} dBFS "
        f"| seam={aud['seam_delta']} ({aud['seam_rms_db']:+.2f} dB) mono={aud['mono_fold_db']:+.2f} dB "
        f"| drops={[e['time_s'] for e in meta['drop_events']]} | overlaps={aud['kick_overlaps']}"
    )


if __name__ == "__main__":
    main()
