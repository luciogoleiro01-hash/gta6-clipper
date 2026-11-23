

def test_records_source_quality_and_sharpens_small_cams() -> None:
    from clipper.ingest import recorder
    from clipper.postprocess.vertical import cam_sharpen

    assert recorder.QUALITY.startswith("1080p60")          # 18/11: rosto nítido como nos cortes da KaBuM
    assert "best[height<=1080]" in " ".join(recorder.source_command("kick", "https://kick.com/x"))
    assert cam_sharpen(800, 830) == ""                      # quase sem ampliar: sem filtro
    assert "unsharp" in cam_sharpen(134, 830)


def test_youtube_falls_back_to_ytdlp_when_streamlink_fails() -> None:
    """Spec 014/T1403: 22/11 o streamlink falhou no YouTube ("technical difficulties / No playable streams")."""
    from clipper.ingest import recorder

    sl = " ".join(recorder.source_command("youtube", "https://youtu.be/x"))
    yd = " ".join(recorder.source_command("youtube", "https://youtu.be/x", tool="yt-dlp"))
    assert "streamlink" in sl and "yt_dlp" in yd and "best[height<=1080]" in yd
    assert recorder.next_tool("youtube", "streamlink", failed_fast=True) == "yt-dlp"
    assert recorder.next_tool("youtube", "yt-dlp", failed_fast=True) == "streamlink"
    assert recorder.next_tool("youtube", "yt-dlp", failed_fast=False) == "yt-dlp"   # estava gravando: mantém
    assert recorder.next_tool("kick", "yt-dlp", failed_fast=True) == "yt-dlp"
    assert recorder.next_tool("twitch", "streamlink", failed_fast=True) == "streamlink"
