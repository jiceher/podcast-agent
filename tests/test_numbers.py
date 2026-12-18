import re

import pytest

from podcast_agent.tts.normalize import normalize_for_speech
from podcast_agent.tts.numbers import int_to_fr, ordinal_fr


@pytest.mark.parametrize("n,words", [
    (0, "zéro"), (1, "un"), (16, "seize"), (17, "dix-sept"), (21, "vingt et un"), (22, "vingt-deux"),
    (70, "soixante-dix"), (71, "soixante et onze"), (77, "soixante-dix-sept"), (80, "quatre-vingts"),
    (81, "quatre-vingt-un"), (91, "quatre-vingt-onze"), (99, "quatre-vingt-dix-neuf"), (100, "cent"),
    (101, "cent un"), (180, "cent quatre-vingts"), (200, "deux cents"), (280, "deux cent quatre-vingts"),
    (1000, "mille"), (1001, "mille un"), (2000, "deux mille"), (2026, "deux mille vingt-six"),
    (1999, "mille neuf cent quatre-vingt-dix-neuf"), (80000, "quatre-vingt mille"), (200000, "deux cent mille"),
    (1_000_000, "un million"), (2_500_000, "deux millions cinq cent mille"), (80_000_000, "quatre-vingts millions"),
    (3_000_000_000, "trois milliards"),
])
def test_cardinals(n, words):
    assert int_to_fr(n) == words


@pytest.mark.parametrize("n,words", [(1, "premier"), (2, "deuxième"), (3, "troisième"), (4, "quatrième"), (5, "cinquième"),
                                     (9, "neuvième"), (12, "douzième"), (21, "vingt et unième"), (80, "quatre-vingtième")])
def test_ordinals(n, words):
    assert ordinal_fr(n) == words


@pytest.mark.parametrize("src,out", [
    ("13,3 km/h, 10 %, 7°C", "treize virgule trois kilomètres par heure, dix pour cent, sept degrés"),
    ("Le 17 décembre 2026", "Le dix-sept décembre deux mille vingt-six"),
    ("jeudi 17 décembre à 20h00", "jeudi dix-sept décembre à vingt heures"),
    ("rendez-vous à 14h30 puis 12h30", "rendez-vous à quatorze heures trente puis midi trente"),
    ("le 1er décembre, la 2e fois, la 1re", "le premier décembre, la deuxième fois, la première"),
    ("180B Rue de Charenton, 75012 Paris", "cent quatre-vingts bis, Rue de Charenton, soixante-quinze zéro douze Paris"),
    ("un projecteur de 2 000 watts", "un projecteur de deux mille watts"),
    ("0,05 et 10.5 et 6,75", "zéro virgule zéro cinq et dix virgule cinq et six virgule soixante-quinze"),
    ("12.000 personnes", "douze mille personnes"),
    ("-3 degrés", "moins trois degrés"),
    ("les 49.3 déclenchés au G20", "les quarante-neuf trois déclenchés au G vingt"),
    ("Locarno 72 et 25 €", "Locarno soixante-douze et vingt-cinq euros"),
    ("92100 Boulogne", "quatre-vingt-douze cent Boulogne"),
    ("1234567890123", "un deux trois quatre cinq six sept huit neuf zéro un deux trois"),
])
def test_normalize_french(src, out):
    assert normalize_for_speech(src) == out


def test_no_digit_survives_a_realistic_script():
    text = ("Bonjour Julien, mercredi 16 décembre. Il fait 7,9 degrés, 65 % de pluie, 12 km/h. Rendez-vous à 16h30 au 180B Rue de "
            "Charenton, 75012 Paris. Locarno 72, 49.3, G20, 2 000 watts, 1er mai, 3e étage, 2027, Wembanyama 29 points, -2°C, 3 messages.")
    assert not re.search(r"\d", normalize_for_speech(text))


def test_english_is_left_untouched():
    assert normalize_for_speech("It is 7.5 degrees at 14h30", "en") == "It is 7.5 degrees at 14h30"


def test_abbreviations_acronyms_and_lexicon():
    out = normalize_for_speech("Dr Jeremy et Mme Ebner, M. Dupont, le RN, la TVA, bd Voltaire, n° 5", lexicon={"Ebner": "Èbnère"})
    assert out == "docteur Jeremy et madame Èbnère, monsieur Dupont, le R N, la T V A, boulevard Voltaire, numéro cinq"
    assert normalize_for_speech("PUYRAIMOND-ZEMMOUR", lexicon={"puyraimond": "Puiraimon", "zemmour": "Zémour"}) == "Puiraimon-Zémour"
    assert normalize_for_speech("Drôle de Mmenu") == "Drôle de Mmenu"  # no partial-word replacements


def test_street_number_suffix_b_becomes_bis():
    assert normalize_for_speech("au 180B Rue de Charenton") == "au cent quatre-vingts bis, Rue de Charenton"
    assert normalize_for_speech("le 12B est vendu") == "le douze B est vendu"
