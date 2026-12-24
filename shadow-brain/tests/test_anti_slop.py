from orchestrator import ANTI_SLOP, FORMAT_RULE, LENGTHS, TONES, stable_prompt
from assistants import PROFILE_DEFAULTS, get_profile


def _prompt(tone, length="balanced"):
    return stable_prompt(profile={**get_profile(), "tone": tone, "response_length": length})


def test_dry_brings_anti_slop_and_formatting_with_any_length(data_dir):
    for length in LENGTHS:
        prompt = _prompt("dry", length)
        assert ANTI_SLOP in prompt and FORMAT_RULE in prompt


def test_other_tones_dont(data_dir):
    for tone in set(TONES) - {"dry"}:
        assert ANTI_SLOP not in _prompt(tone)


def test_dry_is_off_by_default():
    assert PROFILE_DEFAULTS["tone"] != "dry"
