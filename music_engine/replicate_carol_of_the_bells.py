#!/usr/bin/env python3
"""
Carol of the Bells (Mykola Leontovych) — Procedural Choral & Silver-Bell Replica
Built directly on top of `procedural_symphony_v2.py` DSP, voices, hall reverb, and mastering.

Structure (Key: G minor | Meter: 3/4 | Tempo: 140 BPM | Duration: 16.5 s):
- 0.00 - 0.70 s : Dark atmospheric swell & opening silver chime (matching reference intro)
- Bars  1 -  4  : Phrase 1 ("Hark! how the bells, sweet silver bells, all seem to say, throw cares away")
                  Soprano ostinato (Bb4-A4-Bb4-G4), soft Alto descending line (G4-F4-Eb4-D4), silver bell shimmer
- Bars  5 -  8  : Phrase 2 ("Christmas is here, bringing good cheer, to young and old, meek and the bold")
                  Full SATB entry: Soprano ostinato + Alto/Tenor/Bass descending Gm -> F -> Eb -> D + warm strings
- Bars  9 - 12  : Phrase 3 ("Ding, dong, ding, dong, that is their song, with joyful ring, all caroling")
                  Soprano 1 leaps to D5-C5-D5-Bb4 in parallel 3rds over Soprano 2/Alto (Bb4-A4-Bb4-G4),
                  Tenor bell pulse, full Bass tetrachord, sparkling high silver bells + cathedral hall release
"""

import argparse
import math
from typing import Dict, List, Tuple

import numpy as np
from scipy import signal

import procedural_symphony_v2 as ps2


# Extended vowel formant table (F1, F2, F3, F4) derived from ps2.VOWEL_FORMANTS
CHOIR_FORMANTS: Dict[str, List[Tuple[float, float, float]]] = {
    # vowel: [(fc_hz, rel_gain, q_val), ...] (male/neutral base; scaled 1.14x for Soprano/Alto, with choral singer's formant ring)
    "ah": [(730.0, 1.00, 6.0), (1120.0, 0.85, 7.0), (2550.0, 0.48, 8.5), (3450.0, 0.24, 9.5)],
    "oh": [(520.0, 1.00, 6.0), (860.0,  0.76, 7.0), (2480.0, 0.36, 8.5), (3350.0, 0.18, 9.5)],
    "oo": [(320.0, 1.00, 5.8), (880.0,  0.60, 7.0), (2350.0, 0.28, 8.5), (3250.0, 0.14, 9.5)],
    "eh": [(540.0, 1.00, 6.0), (1860.0, 0.82, 7.5), (2560.0, 0.44, 8.5), (3520.0, 0.22, 9.5)],
    "ee": [(290.0, 0.88, 5.8), (2280.0, 0.86, 8.0), (3020.0, 0.46, 9.0), (3700.0, 0.22, 9.5)],
}


def synth_choir_syllable(
    midi_note: int,
    dur_s: float,
    vowel: str = "ah",
    part: str = "soprano",
    velocity: float = 0.85,
    sr: int = 48000,
    seed: int = 0,
    breath_attack: float = 0.08,
) -> np.ndarray:
    """
    Multi-singer angelic choral syllable synthesizer using ps2 primitives:
    - 6 detuned singers per voice part with human onset jitter, natural vibrato, and formant spread
    - Soft LF-like glottal harmonic rolloff (1/k^1.42, zero harsh sawtooth buzz)
    - Parallel resonant vowel formant bank scaled by voice register (treble vs bass/tenor)
    - Subtle consonant/breath onset puff for crisp rhythmic articulation
    """
    f0 = ps2.midi_to_hz(midi_note)
    tail_s = 0.085
    n = max(128, int(round((dur_s + tail_s) * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng((int(seed) * 131 + int(midi_note) * 37 + len(part) * 19) & 0x7FFFFFFF)

    # Voice-part acoustic character & stage seating
    part_cfg = {
        "soprano1": (1.16, -0.34, 0.42, 340.0, 6200.0, 1.15),
        "soprano2": (1.12,  0.26, 0.42, 300.0, 5800.0, 1.20),
        "alto":     (1.08,  0.38, 0.44, 240.0, 5200.0, 1.26),
        "tenor":    (0.98, -0.26, 0.40, 160.0, 4400.0, 1.32),
        "bass":     (0.92,  0.08, 0.34,  95.0, 3600.0, 1.38),
    }
    f_scale, pan_center, pan_spread, hp_hz, lp_hz, tilt_exp = part_cfg.get(
        part, (1.05, 0.0, 0.40, 220.0, 4200.0, 1.45)
    )

    # Smooth choral syllable envelope: crisp breathy attack -> expressive sustain -> natural release
    atk_s = min(0.028, dur_s * 0.22)
    rel_start = min(n - 1, int(round(dur_s * sr)))
    env = np.ones(n, dtype=np.float64)
    atk_n = max(8, int(round(atk_s * sr)))
    env[:atk_n] = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, atk_n)))
    if rel_start > atk_n + 8:
        u_hold = np.linspace(0.0, 1.0, rel_start - atk_n)
        env[atk_n:rel_start] *= (0.94 + 0.09 * np.sin(np.pi * u_hold))
    if rel_start < n - 4:
        t_rel = np.arange(n - rel_start, dtype=np.float64) / sr
        env[rel_start:] = env[max(0, rel_start - 1)] * np.exp(-t_rel / 0.042)

    formants = CHOIR_FORMANTS.get(vowel, CHOIR_FORMANTS["ah"])
    detunes_cents = (-7.5, -4.2, -1.4, 1.6, 4.4, 7.8)
    l_sum = np.zeros(n, dtype=np.float64)
    r_sum = np.zeros(n, dtype=np.float64)

    max_h = min(18, max(4, int((lp_hz * 1.15) / max(f0, 55.0))))
    for si, dc in enumerate(detunes_cents):
        delay_n = int(round(float(rng.uniform(0.0, 0.011)) * sr))
        vib_hz = float(rng.uniform(4.7, 5.7))
        vib_ph = float(rng.uniform(0.0, 2.0 * np.pi))
        vib_depth_c = float(rng.uniform(7.5, 13.5))
        vib_env = 1.0 - np.exp(-t / 0.14)
        f_inst = (f0 * (2.0 ** (dc / 1200.0))) * (2.0 ** ((vib_depth_c * vib_env * np.sin(2.0 * np.pi * vib_hz * t + vib_ph)) / 1200.0))
        ph = 2.0 * np.pi * np.cumsum(f_inst) / sr

        glottis = np.zeros(n, dtype=np.float64)
        for k in range(1, max_h + 1):
            glottis += (1.0 / (k ** tilt_exp)) * np.sin(k * ph + float(rng.uniform(0.0, 0.25)))

        f_jit = float(rng.uniform(0.972, 1.028)) * f_scale
        vox = np.zeros(n, dtype=np.float64)
        for fc, g_f, q_f in formants:
            fc_s = min(0.42 * sr, fc * f_jit)
            bw = max(55.0, fc_s / q_f)
            f_lo = max(60.0, fc_s - 0.5 * bw)
            f_hi = min(0.44 * sr, fc_s + 0.5 * bw)
            if f_hi > f_lo + 15.0:
                bp = signal.butter(2, [f_lo, f_hi], btype="bandpass", fs=sr, output="sos")
                vox += g_f * signal.sosfilt(bp, glottis)

        lp_fund = signal.butter(2, min(1200.0, f0 * 2.4), btype="lowpass", fs=sr, output="sos")
        vox += 0.14 * signal.sosfilt(lp_fund, glottis)
        vox *= env

        if delay_n > 0 and delay_n < n - 8:
            vox = np.pad(vox, (delay_n, 0))[:n]

        pan = float(np.clip(pan_center + pan_spread * ((si / (len(detunes_cents) - 1)) - 0.5), -0.82, 0.82))
        ang = (pan + 1.0) * (np.pi / 4.0)
        l_sum += vox * math.cos(ang)
        r_sum += vox * math.sin(ang)

    if breath_attack > 0.0:
        b_n = min(n, int(0.040 * sr))
        bp_br = signal.butter(2, [1600.0, 5200.0], btype="bandpass", fs=sr, output="sos")
        br_l = signal.sosfilt(bp_br, rng.standard_normal(b_n)) * np.exp(-t[:b_n] / 0.011)
        br_r = signal.sosfilt(bp_br, rng.standard_normal(b_n)) * np.exp(-t[:b_n] / 0.011)
        pk_v = max(float(np.max(np.abs(l_sum))), float(np.max(np.abs(r_sum))), 1e-9)
        br_scale = (breath_attack * pk_v) / max(float(np.max(np.abs(br_l))), 1e-9)
        l_sum[:b_n] += br_l * br_scale
        r_sum[:b_n] += br_r * br_scale

    bp_clean = signal.butter(2, [hp_hz, lp_hz], btype="bandpass", fs=sr, output="sos")
    out = np.column_stack([signal.sosfilt(bp_clean, l_sum), signal.sosfilt(bp_clean, r_sum)])
    out = ps2._fade_edges(out, sr, atk_ms=3.0, rel_ms=22.0)

    rms_v = float(np.sqrt(np.mean(out ** 2) + 1e-12))
    eq_loud = (392.0 / max(f0, 140.0)) ** 0.22
    out = (out / (rms_v * 3.8 + 1e-9)) * velocity * eq_loud
    return out


def synth_tubular_bell(midi_note: int, dur_s: float = 2.4, sr: int = 48000) -> np.ndarray:
    """Resonant silver/church tubular bell chime with classic bell partial ratios."""
    f0 = ps2.midi_to_hz(midi_note)
    n = max(128, int(round(dur_s * sr)))
    t = np.arange(n, dtype=np.float64) / sr
    partials = [
        (0.50, 0.28, dur_s * 0.65),
        (1.00, 0.85, dur_s * 0.52),
        (1.20, 0.14, dur_s * 0.28),
        (1.50, 0.24, dur_s * 0.34),
        (2.00, 0.48, dur_s * 0.32),
        (3.01, 0.18, dur_s * 0.16),
        (4.02, 0.08, dur_s * 0.09),
    ]
    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    for ratio, amp, tau in partials:
        fk = f0 * ratio
        if fk < 0.42 * sr:
            l += amp * np.sin(2.0 * np.pi * (fk * 1.0007) * t) * np.exp(-t / max(tau, 0.03))
            r += amp * np.sin(2.0 * np.pi * (fk * 0.9993) * t) * np.exp(-t / max(tau, 0.03))
    bp = signal.butter(2, [160.0, 5400.0], btype="bandpass", fs=sr, output="sos")
    out = ps2._fade_edges(np.column_stack([signal.sosfilt(bp, l), signal.sosfilt(bp, r)]), sr, atk_ms=2.0, rel_ms=60.0)
    return out / (float(np.max(np.abs(out))) + 1e-9)


def render_carol_of_the_bells(
    bpm: float = 140.0,
    root_midi: int = 55,
    intro_s: float = 0.70,
    n_bars: int = 12,
    sr: int = 48000,
    seed: int = 1225,
    choir_samples_dir: str = None,
    choir_ensemble: int = 1,
) -> Tuple[np.ndarray, dict]:
    beat_s = 60.0 / bpm
    bar_s = 3.0 * beat_s
    outro_tail_s = 1.65
    dur_s = intro_s + n_bars * bar_s + outro_tail_s
    total_n = int(round(dur_s * sr))
    choir_bank = ps2.WavChoirBank(choir_samples_dir, target_sr=sr) if choir_samples_dir else None

    def render_voice(midi_note, dur_v, vowel="ah", part="soprano1", velocity=0.85, v_seed=0, breath_attack=0.08):
        if choir_bank is not None:
            pan_map = {"soprano1": -0.30, "soprano2": 0.24, "alto": 0.34, "tenor": -0.24, "bass": 0.05}
            return choir_bank.render_note(
                midi_note=midi_note, dur_s=dur_v, velocity=velocity,
                syllable=vowel, part=part, articulation="auto",
                rr_idx=v_seed, ensemble_voices=choir_ensemble,
                pan=pan_map.get(part, 0.0), seed=v_seed,
            )
        return synth_choir_syllable(
            midi_note, dur_v, vowel=vowel, part=part, velocity=velocity,
            sr=sr, seed=v_seed, breath_attack=breath_attack,
        )

    G2, F2, Eb2, D2 = root_midi - 12, root_midi - 14, root_midi - 16, root_midi - 17
    G3, A3, Bb3, C4, D4 = root_midi, root_midi + 2, root_midi + 3, root_midi + 5, root_midi + 7
    Eb4, F4, Fs4, G4 = root_midi + 8, root_midi + 10, root_midi + 11, root_midi + 12
    A4, Bb4, C5, D5 = root_midi + 14, root_midi + 15, root_midi + 17, root_midi + 19

    choir_s1 = np.zeros((total_n, 2), dtype=np.float64)
    choir_s2 = np.zeros((total_n, 2), dtype=np.float64)
    choir_at = np.zeros((total_n, 2), dtype=np.float64)
    choir_bs = np.zeros((total_n, 2), dtype=np.float64)
    bells_st = np.zeros((total_n, 2), dtype=np.float64)
    strings_st = np.zeros((total_n, 2), dtype=np.float64)
    intro_fx = np.zeros((total_n, 2), dtype=np.float64)

    if intro_s > 0.1:
        sw_raw = ps2.synth_noise_sweep(intro_s + 0.12, 220.0, 1450.0, is_up=True, sr=sr, seed=seed + 1)
        lp_sw = signal.butter(2, 1250.0, btype="lowpass", fs=sr, output="sos")
        sw_soft = np.column_stack([signal.sosfilt(lp_sw, sw_raw[:, 0]), signal.sosfilt(lp_sw, sw_raw[:, 1])])
        ps2.place_audio(intro_fx, sw_soft * 0.46, 0, loop_wrap=False)

        pad_intro = ps2.synth_warm_strings_pad([G3, D4, Bb4], intro_s + 0.35, lp_hz=1850.0, sr=sr)
        env_in = np.linspace(0.28, 1.0, len(pad_intro)) ** 1.25
        ps2.place_audio(intro_fx, pad_intro * env_in[:, None] * 0.48, 0, loop_wrap=False)

        chime0 = synth_tubular_bell(G4, dur_s=2.2, sr=sr)
        ps2.place_audio(bells_st, chime0 * 0.28, int(round(0.04 * sr)), loop_wrap=False)

    bar_vowels = [
        ("ah", "ah", "eh", "eh"),
        ("ee", "ee", "eh", "eh"),
        ("oh", "ee", "oo", "eh"),
        ("oh", "eh", "ah", "eh"),
        ("ee", "ah", "ee", "ee"),
        ("ee", "ee", "oo", "ee"),
        ("oo", "ah", "ah", "oh"),
        ("ee", "ah", "eh", "oh"),
        ("ee", "oh", "ee", "oh"),
        ("ah", "ee", "eh", "oh"),
        ("ee", "oh", "oo", "ee"),
        ("oh", "ah", "oh", "ee"),
    ]

    desc_alto = [G4, F4, Eb4, D4]
    desc_tenor = [D4, C4, Bb3, A3]
    desc_bass = [G2, F2, Eb2, D2]
    bar_chords = [
        [G3, Bb3, D4, G4],
        [root_midi - 2, A3, C4, F4],
        [root_midi - 4, G3, Bb3, Eb4],
        [root_midi - 5, Fs4 - 12, A3, D4],
    ]

    motif_times = [(0.0, 0.90), (1.0, 0.44), (1.5, 0.44), (2.0, 0.92)]
    ostinato_low = [Bb4, A4, Bb4, G4]
    ostinato_hi = [D5, C5, D5, Bb4]

    bar_times_s = []
    for bar in range(n_bars):
        b_t0 = intro_s + bar * bar_s
        bar_times_s.append(round(b_t0, 4))
        b_i0 = int(round(b_t0 * sr))
        phrase = bar // 4
        slot4 = bar % 4
        vows = bar_vowels[bar % len(bar_vowels)]

        phrase_dyn = (0.88, 0.96, 1.08)[min(phrase, 2)]
        bar_cresc = 0.94 + 0.04 * slot4

        for ni, ((b_off, dur_b), vow) in enumerate(zip(motif_times, vows)):
            pos = int(round((b_t0 + b_off * beat_s) * sr))
            n_dur = dur_b * beat_s
            acc = 1.08 if ni == 0 else (0.94 if ni == 3 else 0.86)

            if phrase < 2:
                m_note = ostinato_low[ni]
                sig = render_voice(
                    m_note, n_dur, vowel=vow, part="soprano1",
                    velocity=0.82 * phrase_dyn * bar_cresc * acc,
                    v_seed=seed + bar * 17 + ni, breath_attack=0.09,
                )
                ps2.place_audio(choir_s1, sig, pos, loop_wrap=False)

                b_gain = 0.17 if phrase == 0 else 0.20
                bell_sig = ps2.synth_crisp_crystal_bell(m_note + 12, dur_s=max(0.24, n_dur * 1.1), sr=sr)
                ps2.place_audio(bells_st, bell_sig * (b_gain * acc), pos, loop_wrap=False)
            else:
                m_hi = ostinato_hi[ni]
                m_lo = ostinato_low[ni]
                s1 = render_voice(
                    m_hi, n_dur, vowel=vow, part="soprano1",
                    velocity=0.88 * phrase_dyn * bar_cresc * acc,
                    v_seed=seed + bar * 19 + ni, breath_attack=0.10,
                )
                s2 = render_voice(
                    m_lo, n_dur, vowel=vow, part="soprano2",
                    velocity=0.68 * phrase_dyn * bar_cresc * acc,
                    v_seed=seed + bar * 23 + ni, breath_attack=0.06,
                )
                ps2.place_audio(choir_s1, s1, pos, loop_wrap=False)
                ps2.place_audio(choir_s2, s2, pos, loop_wrap=False)

                bell_hi = ps2.synth_crisp_crystal_bell(m_hi + 12, dur_s=max(0.26, n_dur * 1.15), sr=sr)
                ps2.place_audio(bells_st, bell_hi * (0.22 * acc), pos, loop_wrap=False)

        if phrase == 0:
            a_vel = 0.34 if slot4 < 2 else 0.50
            a_sig = render_voice(
                desc_alto[slot4], bar_s * 0.94, vowel=("oo" if slot4 < 2 else "oh"), part="alto",
                velocity=a_vel, v_seed=seed + bar * 31, breath_attack=0.03,
            )
            ps2.place_audio(choir_at, a_sig, b_i0, loop_wrap=False)
            if slot4 >= 2:
                t_sig = render_voice(
                    desc_tenor[slot4], bar_s * 0.92, vowel="oo", part="tenor",
                    velocity=0.38, v_seed=seed + bar * 37, breath_attack=0.02,
                )
                ps2.place_audio(choir_at, t_sig, b_i0, loop_wrap=False)
        elif phrase == 1:
            a_sig = render_voice(
                desc_alto[slot4], bar_s * 0.95, vowel=vows[0], part="alto",
                velocity=0.64 * bar_cresc, v_seed=seed + bar * 41, breath_attack=0.05,
            )
            t_sig = render_voice(
                desc_tenor[slot4], bar_s * 0.95, vowel=vows[0], part="tenor",
                velocity=0.58 * bar_cresc, v_seed=seed + bar * 43, breath_attack=0.04,
            )
            bs_sig = render_voice(
                desc_bass[slot4] + 12, bar_s * 0.96, vowel="oh", part="bass",
                velocity=0.62 * bar_cresc, v_seed=seed + bar * 47, breath_attack=0.03,
            )
            ps2.place_audio(choir_at, a_sig + t_sig * 0.85, b_i0, loop_wrap=False)
            ps2.place_audio(choir_bs, bs_sig, b_i0, loop_wrap=False)
        else:
            for bi_h, (b_off, h_b, b_vow) in enumerate([(0.0, 1.40, "ee"), (1.5, 1.38, "oh")]):
                p_tb = int(round((b_t0 + b_off * beat_s) * sr))
                tn_note = desc_tenor[slot4] if bi_h == 0 else (desc_tenor[slot4] - 5 if slot4 == 0 else desc_tenor[slot4])
                t_sig = render_voice(
                    tn_note, h_b * beat_s, vowel=b_vow, part="tenor",
                    velocity=0.66 * bar_cresc, v_seed=seed + bar * 53 + bi_h, breath_attack=0.06,
                )
                ps2.place_audio(choir_at, t_sig, p_tb, loop_wrap=False)
            bs_lo = render_voice(
                desc_bass[slot4] + 12, bar_s * 0.96, vowel="oh", part="bass",
                velocity=0.76 * bar_cresc, v_seed=seed + bar * 59, breath_attack=0.04,
            )
            ps2.place_audio(choir_bs, bs_lo, b_i0, loop_wrap=False)

        if slot4 == 0:
            ch_bell = synth_tubular_bell(G4 if phrase < 2 else D5, dur_s=2.4, sr=sr)
            ps2.place_audio(bells_st, ch_bell * (0.14 if phrase == 0 else (0.18 if phrase == 1 else 0.22)), b_i0, loop_wrap=False)

        if phrase >= 1:
            str_pad = ps2.synth_warm_strings_pad(bar_chords[slot4], bar_s * 1.06, lp_hz=(2200.0 if phrase == 1 else 2850.0), sr=sr)
            ps2.place_audio(strings_st, str_pad * (0.20 if phrase == 1 else 0.28), b_i0, loop_wrap=False)
            sub_b = ps2.synth_pure_warm_bass(ps2.midi_to_hz(desc_bass[slot4]), bar_s * 0.96, sr=sr)
            ps2.place_audio(choir_bs, np.column_stack([sub_b, sub_b]) * (0.18 if phrase == 1 else 0.24), b_i0, loop_wrap=False)

    fin_i0 = int(round((intro_s + n_bars * bar_s) * sr))
    if fin_i0 < total_n - 64:
        fin_dur = max(0.6, (total_n - fin_i0) / sr - 0.35)
        for p_nm, m_n, v_w, g_w in [
            ("soprano1", Bb4, "ah", 0.72),
            ("soprano2", G4,  "ah", 0.62),
            ("alto",     D4,  "oh", 0.54),
            ("bass",     G3,  "oh", 0.64),
        ]:
            f_sig = render_voice(m_n, fin_dur, vowel=v_w, part=p_nm, velocity=g_w, v_seed=seed + 900 + m_n)
            ps2.place_audio(choir_s1 if "soprano" in p_nm else choir_bs, f_sig, fin_i0, loop_wrap=False)
        ps2.place_audio(bells_st, synth_tubular_bell(G4, dur_s=fin_dur + 0.3, sr=sr) * 0.24, fin_i0, loop_wrap=False)
        ps2.place_audio(bells_st, ps2.synth_crisp_crystal_bell(G4 + 12, dur_s=fin_dur, sr=sr) * 0.16, fin_i0, loop_wrap=False)

    choir_dry = choir_s1 * 1.12 + choir_s2 * 0.95 + choir_at * 0.90 + choir_bs * 0.92
    choir_dry = ps2.peaking_eq_biquad(choir_dry, fc=320.0, gain_db=-2.6, q=0.85, sr=sr, loop_wrap=False)
    choir_dry = ps2.peaking_eq_biquad(choir_dry, fc=2800.0, gain_db=3.2, q=0.72, sr=sr, loop_wrap=False)
    choir_dry = ps2.high_shelf_biquad(choir_dry, fc=4800.0, gain_db=1.8, q=0.707, sr=sr, loop_wrap=False)

    hall_send = choir_dry * 0.88 + bells_st * 1.00 + strings_st * 0.45 + intro_fx * 0.50
    hall_wet = ps2.warm_hall_reverb(
        hall_send, sr=sr, rt60=1.75, pre_delay_ms=24.0, lp_hz=5400.0, hp_hz=340.0,
        loop_wrap=False, seed=seed + 77,
    )

    mix_raw = choir_dry + bells_st * 0.90 + strings_st * 0.72 + intro_fx + hall_wet * 0.36
    mix_raw = ps2.mono_lows_ms(mix_raw, cutoff_hz=130.0, sr=sr, loop_wrap=False)

    fade_n = min(total_n // 8, int(round(0.30 * sr)))
    mix_raw[-fade_n:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fade_n))))[:, None]

    mix, min_gr = ps2.transparent_lookahead_limit(
        mix_raw, sr=sr, loop_wrap=False, target_rms_dbfs=-14.6, ceiling=0.84, max_peak=0.891
    )

    rms_db = 20.0 * np.log10(float(np.sqrt(np.mean(mix ** 2) + 1e-12)))
    pk_db = 20.0 * np.log10(float(np.max(np.abs(mix)) + 1e-12))
    l, r = mix[:, 0], mix[:, 1]
    mid = 0.5 * (l + r)
    mono_fold_db = 20.0 * np.log10(
        (np.sqrt(np.mean(mid ** 2) + 1e-12)) / (np.sqrt(0.5 * (np.mean(l ** 2) + np.mean(r ** 2)) + 1e-12))
    )
    meta = {
        "piece": "Carol of the Bells (Mykola Leontovych) — procedural_symphony_v2 replica",
        "key": "G minor",
        "meter": "3/4",
        "bpm": bpm,
        "intro_s": intro_s,
        "n_bars": n_bars,
        "duration_s": round(total_n / sr, 3),
        "bar_times_s": bar_times_s,
        "rms_dbfs": round(float(rms_db), 2),
        "peak_dbfs": round(float(pk_db), 2),
        "min_limiter_gr_db": min_gr,
        "mono_fold_db": round(float(mono_fold_db), 2),
    }
    return mix, meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Replicate Carol of the Bells using procedural_symphony_v2.")
    parser.add_argument("--out", "-o", type=str, default="carol_of_the_bells_replica.wav", help="Output WAV path.")
    parser.add_argument("--bpm", type=float, default=140.0, help="Tempo in 3/4 quarter-note BPM (default 140).")
    parser.add_argument("--seed", type=int, default=1225, help="Deterministic seed.")
    parser.add_argument("--choir-samples-dir", type=str, default=None, help="Folder of real multisampled choir WAV/SFZ samples.")
    parser.add_argument("--choir-ensemble", type=int, default=1, help="Voices layered per part (1 for choir packs, 2-4 for solo voice WAVs).")
    args = parser.parse_args()

    audio, meta = render_carol_of_the_bells(
        bpm=args.bpm, seed=args.seed,
        choir_samples_dir=args.choir_samples_dir, choir_ensemble=args.choir_ensemble,
    )
    ps2.save_wav(args.out, audio, sr=48000)
    print(
        f"Saved {args.out} | {meta['duration_s']}s | {meta['key']} | {meta['meter']} @ {meta['bpm']} BPM "
        f"| rms={meta['rms_dbfs']} dBFS pk={meta['peak_dbfs']} dBFS gr={meta['min_limiter_gr_db']} dB "
        f"| mono={meta['mono_fold_db']:+.2f} dB"
    )


if __name__ == "__main__":
    main()
