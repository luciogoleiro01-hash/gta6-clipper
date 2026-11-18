

def test_records_source_quality_and_sharpens_small_cams() -> None:
    from clipper.ingest import recorder
    from clipper.postprocess.vertical import cam_sharpen

    assert recorder.QUALITY.startswith("1080p60")          # 18/11: rosto nítido como nos cortes da KaBuM
    assert "best[height<=1080]" in " ".join(recorder.source_command("kick", "https://kick.com/x"))
    assert cam_sharpen(800, 830) == ""                      # quase sem ampliar: sem filtro
    assert "unsharp" in cam_sharpen(134, 830)
