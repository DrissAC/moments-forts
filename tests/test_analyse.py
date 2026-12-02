"""Tests de la logique de détection (sans vidéo : signaux synthétiques)."""

import numpy as np

from moments_forts.analyse import (
    SR_ANALYSE, calculer_score, choisir_pics, rms_par_seconde, seuil_depuis_sensibilite, zscore_robuste,
)


def test_rms_par_seconde():
    signal = np.concatenate([np.zeros(SR_ANALYSE), np.ones(SR_ANALYSE) * 0.5])
    assert np.allclose(rms_par_seconde(signal), [0.0, 0.5])


def test_zscore_relatif_a_la_video():
    # Même pic relatif sur une vidéo calme et une vidéo bruyante → même score.
    calme = np.r_[np.full(100, 1.0) + np.random.default_rng(0).normal(0, 0.1, 100), 3.0]
    bruyante = calme * 10
    assert np.isclose(zscore_robuste(calme)[-1], zscore_robuste(bruyante)[-1])


def test_zscore_borne():
    z = zscore_robuste(np.r_[np.ones(50), 1e6, -1e6])
    assert z.min() >= 0 and z.max() <= 10


def test_pics_separes_et_tries():
    score = np.zeros(300)
    score[[50, 52, 55, 200, 280]] = [5, 4.9, 4.8, 4, 3]
    # 52 et 55 sont trop proches de 50 : un seul clip pour cette scène
    assert choisir_pics(score, seuil=1, distance_min=30, max_clips=0) == [50, 200, 280]


def test_pics_limites_aux_meilleurs():
    score = np.zeros(300)
    score[[50, 200, 280]] = [3, 5, 4]
    assert choisir_pics(score, seuil=1, distance_min=30, max_clips=2) == [200, 280]


def test_aucun_pic_sous_le_seuil():
    assert choisir_pics(np.full(100, 0.2), seuil=1, distance_min=10, max_clips=0) == []


def test_sensibilite():
    assert seuil_depuis_sensibilite(1) > seuil_depuis_sensibilite(10)
    assert np.isclose(seuil_depuis_sensibilite(10), 0.5)


def test_score_detecte_un_moment_fort():
    rng = np.random.default_rng(1)
    rms = 0.1 + rng.normal(0, 0.01, 120)
    voix = 0.05 + rng.normal(0, 0.005, 120)
    rms[60:63] = 0.6   # éclat de voix / applaudissements à 1 min
    voix[60:63] = 0.4
    score = calculer_score(rms, voix, np.zeros(120), np.zeros(120))
    pics = choisir_pics(score, seuil_depuis_sensibilite(6), distance_min=30, max_clips=8)
    assert pics and 59 <= pics[0] <= 63
