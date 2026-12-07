import json

from sft_video_flow.metadata import _page_metadata


def test_page_metadata_parses_resolution_and_duration():
    payload = {
        "videoDetails": {
            "title": "Test video",
            "author": "Test channel",
            "channelId": "UC123",
            "lengthSeconds": "219",
        },
        "streamingData": {
            "adaptiveFormats": [
                {"height": 720, "width": 1280},
                {"height": 2160, "width": 3840},
                {"height": 1080, "width": 1920},
            ]
        },
    }
    html = f"<script>ytInitialPlayerResponse = {json.dumps(payload)};</script>"
    metadata = _page_metadata(html)
    assert metadata is not None
    assert metadata.title == "Test video"
    assert metadata.channel_id == "UC123"
    assert metadata.duration_ms == 219000
    assert metadata.height == 2160
    assert metadata.width == 3840
    assert metadata.resolution_label == "4K"
