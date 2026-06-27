from app import paths
from app.config import settings


def test_api_in_wav():
    assert paths.api_in_wav("abc123") == f"{settings.data_dir}/face2face/api_in/abc123.wav"


def test_api_out_mp4():
    assert paths.api_out_mp4("abc123") == f"{settings.data_dir}/face2face/temp/abc123-r.mp4"


def test_gen_audio_path():
    assert paths.gen_audio_path("abc") == "/code/data/api_in/abc.wav"


def test_gen_video_path_strips_dirs():
    assert paths.gen_video_path("20260415135129976.mp4") == "/code/data/temp/20260415135129976.mp4"
    assert paths.gen_video_path("some/nested/20260415135129976.mp4") == "/code/data/temp/20260415135129976.mp4"


def test_tts_reference_audio_passthrough():
    assert paths.tts_reference_audio("origin_audio/foo.wav") == "origin_audio/foo.wav"
